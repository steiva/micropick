"""The one thing that owns a detector.

A model is a file of weights, seconds to load and hundreds of milliseconds to
run, and both of those in the GUI thread are a frozen window. Both therefore
happen in a `Worker`; this class holds no thread of its own and every method on
it blocks, like the session's, so it can be exercised with no event loop.

When the weights are not there
------------------------------
`core/vision/standin.py` finds bright blobs. It is not the model and the
interface says so on every screen that shows its output — `description` is
written to be displayed, not logged. A stand-in result looks exactly like a real
one, which is the whole reason it has to be labelled: an operator comparing two
runs must not have to remember which had weights installed.

The cuboid weights have no home in the profile — unlike
`TipTarget.model_file`, the notebook carries the name in a cell — so the file is
chosen from whatever is in `ml_models/` rather than guessed at.

Scale, or nothing
-----------------
The shape windows are in micrometres, so `add_derived` needs millimetres per
pixel, and that comes from the profile's pixel map. Two things have to hold
before it may be used: the profile must have one, and the frame must be the size
it was fitted at. A map fitted at 4000x3000 and applied to a 2000x1500 frame puts
every point at half its coordinate — DESIGN section 3 on camera modes, which
cost a whole run of the machine in silence. Without both, the detections come
back unclassified and the reason is on the screen.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

import cv2
import numpy as np
import pandas as pd
from PySide6.QtCore import QObject, Signal

from .. import paths
from ..config.schema import PickingConfig
from ..core.calibration.pixel_map import PixelMap
from ..core.vision import classical, cuboids
from ..core.vision.standin import IS_STANDIN_NOTE, StandInDetector

__all__ = ["DetectorService", "Detection", "STANDIN", "wanted_model"]

log = logging.getLogger(__name__)

# What the weights chooser calls the stand-in. Not a filename, so it cannot be
# confused with one.
STANDIN = "(stand-in: bright blobs, no model)"



def wanted_model(profile, mock: bool) -> str:
    """What the profile says this installation detects cuboids with.

    In --mock there are no weights and the stand-in is the only thing that
    can run, so it is what an unnamed model means there; on the bench an
    unnamed model is a thing to be chosen in Settings rather than
    guessed at.
    """
    named = profile.picking.model_file if profile is not None else ""
    if named:
        return named
    return STANDIN if mock else ""

def _lap(timings: dict[str, float], name: str, start: float) -> float:
    """Note the milliseconds since `start` under `name`; return now."""
    now = time.perf_counter()
    timings[name] = (now - start) * 1000.0
    return now


def format_timings(timings: dict[str, float]) -> str:
    """'model 160 ms, contours 130 ms, total 290 ms', for the log."""
    parts = [f"{name} {ms:.0f} ms" for name, ms in timings.items()]
    parts.append(f"total {sum(timings.values()):.0f} ms")
    return ", ".join(parts)


@dataclass
class Detection:
    """One frame's worth of detection, and what could not be worked out."""

    boxes: np.ndarray
    confs: np.ndarray
    df: pd.DataFrame
    pickable: pd.DataFrame
    isolated: pd.DataFrame
    bubbles: pd.DataFrame
    counts: dict
    classified: bool
    standin: bool
    # The classical detector made it (`core.vision.classical`), not the model:
    # every screen that shows it says so.
    classical: bool = False
    # What that detector found and never picks: dust, glare, the rim.
    debris: pd.DataFrame | None = None
    notes: list[str] = field(default_factory=list)
    # The measured table before the picking filters labelled it: what a
    # changed window is applied to again (`relabel`) without inference.
    measured: pd.DataFrame | None = None
    # Milliseconds each part of `detect` took, in the order they ran, for the
    # log: the model, the contours and the labels. Empty after `relabel`.
    timings: dict[str, float] = field(default_factory=dict)

    @property
    def found(self) -> str:
        """How many were found, for the picture's line."""
        if self.classical:
            return f"{len(self.df)} objects found · classical detector"
        return f"{len(self.df)} cuboids found"

    @property
    def too_large(self) -> pd.DataFrame | None:
        if not self.classified or "too_large" not in self.df:
            return None
        return self.df[self.df.too_large]

    @property
    def summary(self) -> str:
        lines = [f"{len(self.boxes)} boxes, {len(self.df)} with a contour"]
        if self.classified:
            lines.append(f"pickable {len(self.pickable)}, "
                         f"isolated {len(self.isolated)}, "
                         f"bubbles {len(self.bubbles)}")
            lines.append("  ".join(f"{k} {v}" for k, v in self.counts.items()))
            lines.append("outside each window (that one alone): " + ", ".join(
                f"{name} {out} ({alone})" for name, (out, alone)
                in cuboids.window_counts(self.df).items()))
            lines.append(cuboids.size_shift(self.df))
            truncated = (int(self.df.at_box_edge.sum())
                         if "at_box_edge" in self.df else 0)
            if truncated:
                lines.append(f"{truncated} outlines cut by their box")
        return "\n".join([line for line in lines if line] + self.notes)


class DetectorService(QObject):
    changed = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._model = None
        self._name: str | None = None
        self._runs_on = ""

    # -- what is available ---------------------------------------------------

    @staticmethod
    def available_weights() -> list[str]:
        """Every `.pt` in ml_models/, and an `.onnx` with no `.pt` beside it
        (an export beside its `.pt` is how that `.pt` is run, not a model of
        its own; see `core.vision.yolo`). The directory is not created on
        demand: a missing one is a real problem and an empty folder that
        looks correct is worse than an error."""
        directory = paths.ml_models_dir()
        if not directory.is_dir():
            return []
        weights = {p.stem: p.name for p in directory.glob("*.onnx")}
        weights.update({p.stem: p.name for p in directory.glob("*.pt")})
        return sorted(weights.values())

    @property
    def model(self):
        return self._model

    @property
    def name(self) -> str | None:
        """What is loaded, by the name it was asked for. A page that loads
        the profile's model when it opens compares against this rather than
        loading it again every time it is looked at."""
        return self._name

    @property
    def is_standin(self) -> bool:
        return isinstance(self._model, StandInDetector)

    @property
    def description(self) -> str:
        """Written to be shown to an operator, not logged."""
        if self._model is None:
            return "no detector loaded"
        if self.is_standin:
            return IS_STANDIN_NOTE
        return f"model: {self._name}, {self._runs_on}"

    # -- loading -------------------------------------------------------------

    def forget(self) -> None:
        """Unload, so the next page that needs the model loads it again - on
        the device the settings now ask for."""
        self._model, self._name, self._runs_on = None, None, ""
        self.changed.emit()

    def load(self, name: str, *, device: str = "auto",
             imgsz: int = 640) -> str:
        """Blocking: seconds, and more when Auto measures the devices (see
        `core.vision.yolo`). Use a Worker."""
        if name == STANDIN:
            self._model, self._name = StandInDetector(), STANDIN
            log.info("using the %s", IS_STANDIN_NOTE)
            self.changed.emit()
            return self.description

        path = paths.ml_models_dir() / name
        if not path.is_file():
            raise FileNotFoundError(
                f"no weights at {path}. Put the .pt file in "
                f"{paths.ml_models_dir()}; weights are not tracked in the "
                f"repository.")
        from ..core.vision.yolo import load_detector   # seconds, and optional

        loaded = load_detector(path, device=device, imgsz=imgsz)
        self._model, self._name = loaded.model, name
        self._runs_on = loaded.device
        log.info("loaded cuboid weights %s", name)
        self.changed.emit()
        return self.description

    # -- running -------------------------------------------------------------

    def detect(self, frame: np.ndarray, cfg: PickingConfig,
               pixel_map=None) -> Detection:
        """Blocking: this is the inference. Use a Worker."""
        if cfg.detector == "classical":
            return self._detect_classical(frame, cfg, pixel_map)
        if self._model is None:
            raise RuntimeError("no detector loaded")

        timings: dict[str, float] = {}
        start = time.perf_counter()
        boxes, confs = cuboids.detect_boxes(self._model, frame, cfg)
        start = _lap(timings, "model", start)
        gray = (cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3
                else frame)

        df = cuboids.build_cuboid_df(gray, boxes, confs,
                                     pad=cfg.otsu_pad, open_k=cfg.otsu_open_k)
        start = _lap(timings, "contours", start)
        notes: list[str] = []
        if self.is_standin:
            notes.append(IS_STANDIN_NOTE)

        one_d = self._mm_per_px(frame, pixel_map, notes)
        if one_d is None or len(df) == 0:
            empty = df.iloc[0:0]
            return Detection(boxes, confs, df, empty, empty, empty, {},
                             classified=False, standin=self.is_standin,
                             notes=notes, timings=timings)

        df = cuboids.add_derived(df, one_d ** 2, one_d, cfg.circle_center,
                                 PixelMap.from_config(pixel_map),
                                 corrected=cfg.corrected_area)
        detection = self._labelled(boxes, confs, df, cfg, notes)
        _lap(timings, "labels", start)
        detection.timings = timings
        return detection

    def _detect_classical(self, frame, cfg, pixel_map) -> Detection:
        """The same without the model. Its kernel and clearance are in
        millimeters, so without a scale it finds nothing and says why."""
        timings: dict[str, float] = {}
        start = time.perf_counter()
        log.info("%s", classical.describe(cfg))
        notes = [classical.CLASSICAL_NOTE]
        one_d = self._mm_per_px(frame, pixel_map, notes)
        if one_d is None:
            empty = pd.DataFrame()
            return Detection(np.zeros((0, 4), np.float32),
                             np.zeros(0, np.float32), empty, empty, empty,
                             empty, {}, classified=False, standin=False,
                             classical=True, notes=notes, timings=timings)
        gray = (cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3
                else frame)
        pmap = PixelMap.from_config(pixel_map)
        scene = classical.detect(gray, cfg, pmap)
        start = _lap(timings, "classical", start)
        boxes, confs = scene.boxes, np.full(len(scene.df), np.nan, np.float32)
        if len(scene.df) == 0:
            empty = scene.df
            return Detection(boxes, confs, empty, empty, empty, empty, {},
                             classified=False, standin=False, classical=True,
                             debris=scene.debris, notes=notes, timings=timings)
        df = cuboids.add_derived(scene.df, one_d ** 2, one_d,
                                 cfg.circle_center, pmap, corrected=True)
        detection = self._labelled(boxes, confs, df, cfg, notes,
                                   debris=scene.debris, is_classical=True)
        _lap(timings, "labels", start)
        detection.timings = timings
        return detection

    def relabel(self, detection: Detection, cfg: PickingConfig) -> Detection:
        """The same detection under other picking settings - the size
        window dragged on the histogram: the filters again, not the model."""
        if not detection.classified or detection.measured is None:
            return detection
        return self._labelled(detection.boxes, detection.confs,
                              detection.measured, cfg, list(detection.notes),
                              debris=detection.debris,
                              is_classical=detection.classical)

    def _labelled(self, boxes, confs, measured, cfg, notes, *, debris=None,
                  is_classical: bool = False) -> Detection:
        labels = cuboids.label_rejections(measured, cfg)
        df = measured.join(labels)

        # The same three selections `PickingSession._analyze` makes, and for the
        # same reason: every detection is labelled once and pickable/isolated
        # are selections on that label (DESIGN section 11). Written here rather
        # than imported because the session owns a run and this owns a frame;
        # if a third caller appears it should become a helper in
        # core/vision/cuboids.py instead of a third copy.
        pickable = df[df.reject_reason.isin(("", "crowded"))].copy()
        isolated = df[df.reject_reason == ""].copy()
        bubbles = df[df.is_bubble].copy()
        return Detection(boxes, confs, df, pickable, isolated, bubbles,
                         cuboids.reject_counts(df), classified=True,
                         standin=self.is_standin and not is_classical,
                         classical=is_classical, debris=debris, notes=notes,
                         measured=measured)

    @staticmethod
    def _mm_per_px(frame, pixel_map, notes: list[str]) -> float | None:
        """Millimetres per pixel at the dish center, or None with the reason.

        Refuses a map fitted at another resolution instead of scaling it. The
        two camera modes on this rig share a field of view and could in
        principle be rescaled, but a mode that crops the sensor scales the axes
        unequally, and telling those apart is not something to do silently on a
        frame someone opened from disk.
        """
        if pixel_map is None:
            notes.append("no pixel map in the profile, so nothing is measured "
                         "in millimeters and the shape windows cannot run: "
                         "detections only.")
            return None
        height, width = frame.shape[:2]
        # `profile.pixel_map` hands back the stored schema model, not the
        # runtime PixelMap; `from_config` below is what wraps it.
        fitted = tuple(pixel_map.image_size)
        if (width, height) != fitted:
            notes.append(
                f"the pixel map was fitted at {fitted[0]}x{fitted[1]} and this "
                f"frame is {width}x{height}. Refusing to rescale it: "
                f"detections only.")
            return None
        pmap = PixelMap.from_config(pixel_map)
        return float(np.mean(pmap.mm_per_px(width / 2, height / 2)))
