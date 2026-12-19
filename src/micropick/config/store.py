"""Reading and writing profiles.

A profile is a directory under the profiles root:

    profiles/<name>/
        profile.json        metadata and schema version, read first
        calibration.json    written by the calibration routine
        picking.json        edited by the operator
        history/            timestamped copies of previous calibrations

Files are split by what writes them rather than by topic, so re-running a
calibration cannot clobber hand-edited picking parameters.

Writes are atomic: content goes to a temporary file in the same directory and is
then renamed over the target. A crash mid-write leaves the previous file intact
rather than a truncated one, which matters because a half-written calibration
would be loaded on the next run and silently misdirect the robot.

This module imports no hardware and no numpy: it deals in validated models only.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ValidationError

from .. import paths
from .schema import (SCHEMA_VERSION, Calibration, CameraSpec, DeckConfig,
                     PickingConfig,
                     ProfileMeta)

__all__ = ["Profile", "ProfileError", "LegacyProfileError",
           "list_profiles", "create_profile", "copy_profile", "delete_profile",
           "last_profile", "load_profile", "profile_dir",
           "remember_last_profile"]

META_FILE = "profile.json"
CALIBRATION_FILE = "calibration.json"
PICKING_FILE = "picking.json"
CAMERAS_FILE = "cameras.json"
POSITIONS_FILE = "positions.json"
DECK_FILE = "deck.json"
# The tip pose the dish is stirred at (`Profile.shake_pose`).
SHAKE = "shake"
HISTORY_DIR = "history"
KEEP_HISTORY = 10

# Keys that only ever appeared in the pre-rewrite format.
LEGACY_KEYS = {"tf_mtx", "size_conversion_ratio", "one_d_ratio", "camera_mtx"}


class ProfileError(RuntimeError):
    """A profile could not be read or written. `path`: the file at fault,
    when it is one file."""

    def __init__(self, message: str, path: Path | None = None):
        super().__init__(message)
        self.path = Path(path) if path is not None else None


class LegacyProfileError(ProfileError):
    """The directory holds a profile from the previous repository.

    Raised rather than attempted, because the old affine transform and the new
    pixel map are not convertible: the old one has no distortion term and was
    fitted over a small part of the frame. The only correct action is a new
    sweep.
    """


# ---------------------------------------------------------------------------
# paths
# ---------------------------------------------------------------------------

def profile_dir(name: str) -> Path:
    if not name or "/" in name or "\\" in name or name.startswith("."):
        raise ProfileError(f"invalid profile name: {name!r}")
    return paths.profiles_dir() / name


def list_profiles() -> list[str]:
    root = paths.profiles_dir()
    if not root.is_dir():
        return []
    return sorted(d.name for d in root.iterdir()
                  if d.is_dir() and (d / META_FILE).is_file())


# Which profile was loaded last, by name: a dot file under the profiles
# root, so `list_profiles` never takes it for a profile.
LAST_FILE = ".last-profile"


def remember_last_profile(name: str) -> None:
    _write_atomic(paths.profiles_dir(create=True) / LAST_FILE, name + "\n")


def last_profile() -> str | None:
    """The profile loaded last, if it is still there; else the one written
    to most recently (a profile from before this record was kept); else
    None."""
    names = list_profiles()
    record = paths.profiles_dir() / LAST_FILE
    if record.is_file():
        name = record.read_text(encoding="utf-8").strip()
        if name in names:
            return name

    def written(name: str) -> float:
        return max(f.stat().st_mtime for f in profile_dir(name).iterdir())

    return max(names, key=written, default=None)


# ---------------------------------------------------------------------------
# low level io
# ---------------------------------------------------------------------------

def _read_json(path: Path) -> dict:
    """The object a profile file holds. Anything else - not JSON, not
    UTF-8, unreadable, or JSON of another shape (`[]`) - is a ProfileError
    naming the file, never a Python error further on (GUI-13)."""
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ProfileError(f"{path} is not valid JSON: {exc}",
                           path) from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise ProfileError(f"{path} could not be read: {exc}", path) from exc
    if not isinstance(data, dict):
        raise ProfileError(f"{path} does not hold an object", path)
    return data


def _write_atomic(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _write_model(path: Path, model: BaseModel) -> None:
    _write_atomic(path, model.model_dump_json(indent=2) + "\n")


def _validate(model_cls, data: dict, path: Path):
    try:
        return model_cls.model_validate(data)
    except ValidationError as exc:
        raise ProfileError(f"{path} does not match the expected format:\n{exc}",
                           path) from exc


# ---------------------------------------------------------------------------
# profile
# ---------------------------------------------------------------------------

class Profile:
    """One installation's configuration.

    Sections are saved independently. Calibration and picking are always
    present as objects; an uncalibrated profile simply has empty fields inside
    Calibration, which keeps callers from having to handle None at the top
    level.
    """

    def __init__(self, meta: ProfileMeta, calibration: Calibration,
                 picking: PickingConfig, cameras: dict[str, CameraSpec],
                 positions: dict[str, tuple[float, float, float]], path: Path,
                 deck: DeckConfig | None = None):
        self.meta = meta
        self.calibration = calibration
        self.picking = picking
        self.cameras = cameras
        self.positions = positions
        self.path = path
        # Optional in the signature so a profile built in a test or in the
        # mock needs no deck; an installation without deck.json has none.
        self.deck = deck if deck is not None else DeckConfig()

    # -- convenience --------------------------------------------------------

    @property
    def name(self) -> str:
        return self.meta.name

    @property
    def pixel_map(self):
        """Serialised map, or None. Wrap with
        micropick.core.calibration.pixel_map.PixelMap to apply it."""
        return self.calibration.pixel_map

    def floater_baseline(self):
        """The stored noise floor as a runtime `floaters.Baseline`, or None.

        Unlike `pixel_map`, which hands back the stored model and leaves
        `PixelMap.from_config` to the caller, the conversion happens here:
        `Baseline` is a plain dataclass with no constructor of its own, and
        core/vision/floaters.py is deliberately free of anything that knows what
        a profile is. The import is local for the same reason — config does not
        depend on core at module level, and this is the one place it needs a
        type from it.

        Refuses a baseline measured with a different window geometry rather than
        applying it. The floor is only the number it was measured to be for the
        pad and taper it was measured at; a matrix used in the wrong camera mode
        taught us what a calibration silently applied under changed parameters
        costs.
        """
        stored = self.calibration.floater_baseline
        if stored is None:
            return None

        cfg = self.picking
        drift = [(name, was, now)
                 for name, was, now in (("pad_frac", stored.pad_frac, cfg.floater_pad_frac),
                                        ("sigma_frac", stored.sigma_frac, cfg.floater_sigma_frac))
                 if abs(was - now) > 1e-9]
        if drift:
            detail = "; ".join(f"{n}: measured at {w:g}, configured {c:g}"
                               for n, w, c in drift)
            raise ProfileError(
                f"profile {self.name!r} has a floater baseline measured with a "
                f"different window geometry ({detail}). The noise floor does not "
                f"carry across: either restore the values it was measured at, or "
                f"re-measure the baseline."
            )

        from ..core.vision.floaters import Baseline
        return Baseline(
            rms_p50_um=stored.rms_p50_um, rms_p95_um=stored.rms_p95_um,
            rms_max_um=stored.rms_max_um, n_objects=stored.n_objects,
            n_clips=stored.n_clips, window_s=stored.window_s,
            n_frames=stored.n_frames)

    def require_calibration(self):
        """Fail early with a useful message rather than at the first bad move."""
        if self.calibration.pixel_map is None:
            raise ProfileError(
                f"profile '{self.name}' has no pixel map, run the calibration sweep"
            )
        if self.calibration.pipette_offset is None:
            raise ProfileError(
                f"profile '{self.name}' has no pipette offset, run the pipette "
                f"calibration"
            )
        return self.calibration

    # -- saving -------------------------------------------------------------

    def save(self) -> None:
        self.save_meta()
        self.save_calibration()
        self.save_picking()
        self.save_cameras()
        self.save_positions()
        self.save_deck()

    def save_deck(self) -> None:
        _write_model(self.path / DECK_FILE, self.deck)

    def save_meta(self) -> None:
        _write_model(self.path / META_FILE, self.meta)

    def save_calibration(self, *, backup: bool = True) -> None:
        """A sweep costs minutes of robot time, so the previous calibration is
        archived before being replaced."""
        target = self.path / CALIBRATION_FILE
        if backup and target.is_file():
            self._archive(target)
        _write_model(target, self.calibration)

    def save_picking(self, *, backup: bool = True) -> None:
        """The previous settings are archived first, as a calibration's are:
        a typo saved over a working value is otherwise gone
        (`previous_picking`)."""
        target = self.path / PICKING_FILE
        if backup and target.is_file():
            self._archive(target)
        _write_model(target, self.picking)

    def previous_picking(self) -> tuple[str, "PickingConfig"] | None:
        """The newest archived picking settings and when they were replaced
        (the UTC stamp of the archive), or None. Unreadable ones are
        skipped, newest first."""
        hist = self.path / HISTORY_DIR
        stem, suffix = Path(PICKING_FILE).stem, Path(PICKING_FILE).suffix
        for path in sorted(hist.glob(f"{stem}_*{suffix}"), reverse=True):
            try:
                config = PickingConfig.model_validate_json(
                    path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            return path.stem[len(stem) + 1:], config
        return None

    def save_positions(self) -> None:
        _write_atomic(self.path / POSITIONS_FILE,
                      json.dumps({k: list(v) for k, v in self.positions.items()},
                                 indent=2) + "\n")

    def remember(self, name: str, position) -> tuple[float, float, float]:
        """Record a named pose. Deck landmarks are re-used across sessions and
        across routines, so they belong in the profile rather than in whichever
        notebook happened to find them."""
        self.positions[name] = tuple(float(v) for v in position)
        self.save_positions()
        if name == SHAKE:
            # The tip on now is the one the hole was found with.
            self.calibration.shake_tip = self.calibration.pipette_offset
            self.save_calibration(backup=False)
        return self.positions[name]

    def forget(self, name: str) -> None:
        """Drop a named pose. Missing is not an error: the caller asked for
        it to be gone and it is gone."""
        if self.positions.pop(name, None) is not None:
            self.save_positions()
        if name == SHAKE and self.calibration.shake_tip is not None:
            self.calibration.shake_tip = None
            self.save_calibration(backup=False)

    def rename(self, old: str, new: str) -> tuple[float, float, float]:
        """Rename a pose, keeping its coordinates. Refuses to overwrite:
        two positions with one name is how the wrong one gets driven to."""
        if old not in self.positions:
            raise ProfileError(f"profile {self.name!r} has no position {old!r}")
        new = new.strip()
        if not new:
            raise ProfileError("a position needs a name")
        if new != old and new in self.positions:
            raise ProfileError(f"profile {self.name!r} already has a position "
                               f"{new!r}")
        self.positions[new] = self.positions.pop(old)
        self.save_positions()
        return self.positions[new]

    def shake_pose(self) -> tuple[float, float, float] | None:
        """The shake position for the tip on now, or None without one.

        The pose is the robot's, the nozzle's X and Y, saved with one tip
        lowered into the holder's hole. A tip sits on the nozzle a little
        askew, each its own way, and the tip calibration measures it: the
        offset from the camera to the tip's end. The camera is fixed to the
        head, so the difference between the offset measured now and the one
        the pose was saved with (`Calibration.shake_tip`) is how far this
        tip's end lies from that one's, and the pose is shifted by it. Not
        compensated without either offset (a pose from before they were
        recorded, until the next tip calibration: `set_pipette_offset`)."""
        pose = self.positions.get(SHAKE)
        if pose is None:
            return None
        then = self.calibration.shake_tip
        now = self.calibration.pipette_offset
        if then is None or now is None:
            return pose
        x, y, z = pose
        return (x + now.dx - then.dx, y + now.dy - then.dy, z)

    def set_pipette_offset(self, offset) -> None:
        """A tip calibration's result, saved, the shake position keeping
        the tip it was taught with (`shake_pose`). A shake position saved
        before that was recorded takes the offset being replaced, the tip
        measured before this one, as the best guess there is. A new
        measurement of that same tip (a Redo, an adjustment by hand) replaces
        it there too: the tip did not move, only the measure of it did."""
        cal = self.calibration
        if SHAKE in self.positions:
            if cal.shake_tip is None:
                cal.shake_tip = cal.pipette_offset
            if _same_tip(cal.shake_tip, offset):
                cal.shake_tip = offset
        cal.pipette_offset = offset
        # A plate measured with this tip, before it was calibrated or since:
        # what its center is shifted from for the next tip.
        measured = [c.tip for c in self.deck.well_centers
                    if c.tip is not None and c.tip.is_tip_of(offset)]
        for tip in measured:
            tip.dx, tip.dy = offset.dx, offset.dy
        if measured:
            self.save_deck()

    def where(self, name: str) -> tuple[float, float, float]:
        try:
            return self.positions[name]
        except KeyError:
            raise ProfileError(
                f"profile {self.name!r} has no position {name!r}; "
                f"known: {', '.join(sorted(self.positions)) or 'none'}"
            ) from None

    def save_cameras(self) -> None:
        payload = {k: v.model_dump() for k, v in self.cameras.items()}
        _write_atomic(self.path / CAMERAS_FILE,
                      json.dumps(payload, indent=2) + "\n")

    def archive(self) -> Path:
        """The whole folder, history included, zipped beside it and dated
        (`archive_folder`)."""
        return archive_folder(self.path)

    def reset_setup(self, positions) -> Path:
        """Reset setup: archive the folder (`archive`), then clear the
        robot setup - the cameras, the camera calibration (the pixel map),
        the deck modules and the named `positions` - and save. Everything
        else is kept: the picking settings, the tip calibration, the other
        positions (saved points a liquid plan may name) and the rest of
        deck.json (module types, recent labware, well centers). Returns
        the archive."""
        archive = self.archive()
        self.cameras = {}
        self.meta.camera_label = None
        self.calibration.pixel_map = None
        for name in positions:
            self.positions.pop(name, None)
        if SHAKE not in self.positions:
            self.calibration.shake_tip = None
        self.deck = DeckConfig(modules=[],
                               module_types=list(self.deck.module_types),
                               recent_labware=list(self.deck.recent_labware),
                               well_centers=list(self.deck.well_centers),
                               default_trash=self.deck.default_trash)
        self.save_meta()
        self.save_cameras()
        self.save_calibration()
        self.save_positions()
        self.save_deck()
        return archive

    def _archive(self, target: Path) -> None:
        hist = self.path / HISTORY_DIR
        hist.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        shutil.copy2(target, hist / f"{target.stem}_{stamp}{target.suffix}")
        old = sorted(hist.glob(f"{target.stem}_*{target.suffix}"))
        for path in old[:-KEEP_HISTORY]:
            path.unlink(missing_ok=True)

    def __repr__(self) -> str:
        pm = self.calibration.pixel_map
        state = "uncalibrated" if pm is None else f"degree {pm.degree}, {pm.n_poses} poses"
        return f"<Profile {self.name!r} ({state}) at {self.path}>"


def _same_tip(a, b) -> bool:
    """Whether two tip calibrations measured one tip: the same pickUpTip in
    the same robot session. Unknown is not the same."""
    return (a is not None and b is not None and a.tip_pickup is not None
            and a.tip_pickup == b.tip_pickup
            and a.robot_session == b.robot_session)


# ---------------------------------------------------------------------------
# loading and creation
# ---------------------------------------------------------------------------

def _check_not_legacy(path: Path) -> None:
    legacy = path / CALIBRATION_FILE
    if not legacy.is_file():
        return
    try:
        data = _read_json(legacy)
    except ProfileError:
        return
    hit = LEGACY_KEYS.intersection(data)
    if hit:
        raise LegacyProfileError(
            f"{path} is a profile from the previous repository "
            f"(found {sorted(hit)}). Formats are not convertible: the old "
            f"transform carries no distortion term. Create a new profile and "
            f"run a calibration sweep. The old profile is left untouched."
        )


def load_profile(name: str, *, directory: Path | None = None) -> Profile:
    """Load a profile by name, or from a directory given outright.

    `directory` names the profile's own folder and bypasses the profiles root.
    A profile is a directory of JSON files and nothing about it requires living
    under `profiles/`; the GUI keeps a scratch profile for its mock mode under
    `outputs/`, where it cannot be mistaken for an installation. The naming
    follows `config.labware`, which takes a `directory` for the same reason.
    """
    path = Path(directory) if directory is not None else profile_dir(name)
    if not path.is_dir():
        if directory is not None:
            raise ProfileError(f"no profile directory at {path}")
        known = list_profiles()
        raise ProfileError(
            f"no profile {name!r} under {paths.profiles_dir()}"
            + (f"; available: {', '.join(known)}" if known else "")
        )

    meta_path = path / META_FILE
    if not meta_path.is_file():
        _check_not_legacy(path)
        raise ProfileError(f"{path} has no {META_FILE}, so it is not a valid profile")

    raw = _read_json(meta_path)
    version = raw.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ProfileError(
            f"{meta_path} has schema_version {version!r}, this build reads "
            f"{SCHEMA_VERSION}. Refusing to guess at the format.", meta_path
        )
    meta = _validate(ProfileMeta, raw, meta_path)

    cal_path = path / CALIBRATION_FILE
    calibration = (_validate(Calibration, _read_json(cal_path), cal_path)
                   if cal_path.is_file() else Calibration())

    pick_path = path / PICKING_FILE
    picking = (_validate(PickingConfig, _read_json(pick_path), pick_path)
               if pick_path.is_file() else PickingConfig())

    cam_path = path / CAMERAS_FILE
    cameras: dict[str, CameraSpec] = {}
    if cam_path.is_file():
        for label, spec in _read_json(cam_path).items():
            if not isinstance(spec, dict):
                raise ProfileError(f"{cam_path}: camera {label!r} is not an "
                                   f"object", cam_path)
            cameras[label] = _validate(CameraSpec, spec, cam_path)

    pos_path = path / POSITIONS_FILE
    positions = {}
    if pos_path.is_file():
        for name, value in _read_json(pos_path).items():
            try:
                if len(value) != 3:
                    raise ValueError
                positions[name] = tuple(float(v) for v in value)
            except (TypeError, ValueError):
                raise ProfileError(f"{pos_path}: position {name!r} is not "
                                   f"x, y, z", pos_path) from None

    deck_path = path / DECK_FILE
    deck = (_validate(DeckConfig, _read_json(deck_path), deck_path)
            if deck_path.is_file() else DeckConfig())

    return Profile(meta, calibration, picking, cameras, positions, path,
                   deck=deck)


def archive_folder(path: Path) -> Path:
    """A profile's folder, history included, zipped beside it and dated
    (`<name>-<UTC stamp>.zip`). A zip and not a copied folder: a copy would
    hold a profile.json and be listed, and maybe loaded, as a profile of its
    own. For a folder that cannot be read as a profile too."""
    path = Path(path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    base = path.parent / f"{path.name}-{stamp}"
    return Path(shutil.make_archive(str(base), "zip", root_dir=path.parent,
                                    base_dir=path.name))


def create_profile(name: str, *, camera_label: str | None = None,
                   notes: str = "", exist_ok: bool = False,
                   directory: Path | None = None) -> Profile:
    """Create a profile directory with defaults. Does not touch the robot.

    `directory` overrides the location, as in `load_profile`.
    """
    path = Path(directory) if directory is not None else profile_dir(name)
    if path.exists():
        _check_not_legacy(path)
        if not exist_ok:
            raise ProfileError(f"profile {name!r} already exists at {path}")
        return load_profile(name, directory=directory)

    profile = Profile(
        meta=ProfileMeta(name=name, camera_label=camera_label, notes=notes,
                         created_at=datetime.now(timezone.utc)),
        calibration=Calibration(),
        picking=PickingConfig(),
        cameras={},
        positions={},
        path=path,
    )
    path.mkdir(parents=True)
    profile.save()
    return profile


def copy_profile(source: str, name: str, *, notes: str = "") -> Profile:
    """A new profile `name` holding everything `source` holds but its history.

    The usual way to start a second profile on the same bench: the cameras,
    the calibration and the taught positions are the bench's, and a profile
    started empty would have to measure all of them again. The archived
    calibrations stay behind; they describe the source's past, not the copy's.
    """
    src = profile_dir(source)
    dst = profile_dir(name)
    if dst.exists():
        raise ProfileError(f"profile {name!r} already exists at {dst}")
    original = load_profile(source)          # refuses a broken source up front
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(
        HISTORY_DIR, "*.bak", "*.tmp"))
    copy = load_profile(name)
    copy.meta = ProfileMeta(
        name=name, camera_label=original.meta.camera_label,
        notes=notes or f"copied from {source}",
        created_at=datetime.now(timezone.utc))
    copy.save_meta()
    return copy


def delete_profile(name: str) -> Path:
    """Remove a profile's directory, history and all. Returns where it was.

    Only a directory that is a profile: `profile_dir` refuses a name with a
    separator in it, and a directory without profile.json is left alone, so
    a typo cannot take anything else under the profiles root with it.
    """
    path = profile_dir(name)
    if not (path / META_FILE).is_file():
        raise ProfileError(f"{path} is not a profile, so it is not deleted")
    shutil.rmtree(path)
    return path
