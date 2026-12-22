"""Profile schema.

A profile describes one physical installation: its camera calibration, its
pipette offset, and its picking parameters. Profiles carry a schema version and
are validated on load, so a format mismatch fails at load time rather than
surfacing later as a positioning error.

Files inside a profile directory are split by what writes them, not by topic:
the calibration routine owns calibration.json, the operator owns picking.json.
Splitting this way means re-running a calibration cannot clobber hand-edited
picking parameters.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (AliasChoices, BaseModel, ConfigDict, Field,
                      computed_field, field_validator, model_validator)

from ..core.liquid import Location

# 3: the variance-map floater fields were removed rather than deprecated, and
# extra="forbid" makes an old picking.json fatal, so the version has to move with
# them. A profile from 2 is corrected by deleting those five keys; there is
# nothing to convert, since the numbers meant something else entirely.
SCHEMA_VERSION = 3

Vec2 = Annotated[list[float], Field(min_length=2, max_length=2)]
Vec3 = Annotated[list[float], Field(min_length=3, max_length=3)]


def _n_basis_terms(degree: int) -> int:
    """Monomials of total degree 1..degree in two variables. No constant term."""
    return sum(d + 1 for d in range(1, degree + 1))


class PixelMap(BaseModel):
    """Pixel to millimetre offset map, zero at the reference pixel.

    Fitted from a robot-driven sweep of a static marker. Absorbs lens
    distortion, scale and perspective in one model, so no camera intrinsics and
    no separate undistortion stage are involved.

    Valid only for the optical configuration and the object plane it was fitted
    at. Touching focus, zoom or camera height invalidates it, as does changing
    the height of the plane being observed.
    """

    model_config = ConfigDict(extra="forbid")

    degree: int = Field(ge=1, le=5)
    cu: float
    cv: float
    s: float = Field(gt=0)
    coef: list[Vec2]
    zero: Vec2
    ref: Vec2
    bounds: Annotated[list[float], Field(min_length=4, max_length=4)]
    image_size: Annotated[list[int], Field(min_length=2, max_length=2)]

    sweep_z: float
    camera_label: str | None = None
    camera_controls: dict[str, float | str] = Field(default_factory=dict)
    marker_side_mm: float | None = None
    marker_side_measured_mm: float | None = None
    holdout_mean_um: float | None = None
    holdout_max_um: float | None = None
    n_poses: int | None = None
    fitted_at: datetime | None = None

    @model_validator(mode="after")
    def _check_shape(self):
        expected = _n_basis_terms(self.degree)
        if len(self.coef) != expected:
            raise ValueError(
                f"degree {self.degree} needs {expected} basis terms, got {len(self.coef)}"
            )
        u0, v0, u1, v1 = self.bounds
        if u1 <= u0 or v1 <= v0:
            raise ValueError(f"degenerate bounds {self.bounds}")
        return self

    @model_validator(mode="after")
    def _warn_on_marker_mismatch(self):
        """The measured marker side is an independent check on the fit: the map
        never uses the marker size, so a large disagreement means bad data."""
        if self.marker_side_mm and self.marker_side_measured_mm:
            rel = abs(self.marker_side_measured_mm - self.marker_side_mm) / self.marker_side_mm
            if rel > 0.05:
                raise ValueError(
                    f"measured marker side {self.marker_side_measured_mm:.4f} mm differs "
                    f"from nominal {self.marker_side_mm:.4f} mm by {rel*100:.1f} %, "
                    f"the sweep is probably bad"
                )
        return self

    def check_camera(self, resolution, controls: dict | None = None) -> list[str]:
        """Reasons the map may not apply to the camera as currently configured.

        Resolution is fatal: fitting at 2592 and running at 1920 misplaces
        everything by a third of the field with no other symptom. Focus and
        zoom changes are equally fatal but can only be detected for controls
        the driver reports back.
        """
        problems = []
        if tuple(resolution) != tuple(self.image_size):
            problems.append(
                f"map was fitted at {tuple(self.image_size)} but the camera is "
                f"at {tuple(resolution)}"
            )
        for key, was in (self.camera_controls or {}).items():
            now = (controls or {}).get(key)
            if now is not None and str(now) != str(was):
                problems.append(f"{key} was {was} at calibration, now {now}")
        return problems

    def covers(self, u: float, v: float, margin_px: float = 0.0) -> bool:
        """True if a pixel lies inside the swept area, so no extrapolation."""
        u0, v0, u1, v1 = self.bounds
        return (u0 - margin_px <= u <= u1 + margin_px
                and v0 - margin_px <= v <= v1 + margin_px)



class CameraSpec(BaseModel):
    """One camera of an installation.

    The device index is deliberately absent: it changes between reboots and USB
    ports, while the name does not, so the index is resolved at open time.

    controls are re-applied on every open. That is what keeps a pixel map valid
    across restarts, since the map is only correct for the focus it was fitted
    at.

    crop is a property of the *view*, never of the sensor: the fraction of the
    frame worth looking at when this camera is displayed or recorded. Frames
    handed to detection and to any fit stay whole, so nothing geometric depends
    on it. The lower camera earns 0.5 because the disc and the dish sit in the
    middle of a field that is mostly empty; the old code applied the same crop
    inside the grab loop, where it leaked into the detections and the
    homography.

    backend is which OpenCV capture backend opens the device; None is
    DirectShow on Windows, whose device list gives the index, and OpenCV's
    default elsewhere (`hardware.camera._default_backend`). It is per camera because
    the drivers differ per device: on the bench the Arducam's motorised
    focus is set fine through Media Foundation but reads back as 1 whatever
    it is, so the read-back check reports it rejected and nothing built on
    "does this camera have a focus" can see it. Through DirectShow the same
    lens reads back what was set, at the same frame rate. The name is
    lower-case and is the OpenCV constant without its prefix.
    """

    model_config = ConfigDict(extra="forbid")

    device_name: str
    resolutions: list[Annotated[list[int], Field(min_length=2, max_length=2)]] = []
    default_resolution: Annotated[list[int], Field(min_length=2, max_length=2)]
    fps: int | None = None
    fourcc: str | None = "MJPG"
    controls: dict[str, float | str] = Field(default_factory=dict)
    crop: float = Field(default=1.0, gt=0.0, le=1.0)
    backend: Literal["dshow", "msmf", "v4l2", "avfoundation", "any"] | None = None
    notes: str = ""

    @model_validator(mode="after")
    def _default_is_listed(self):
        if self.resolutions:
            listed = [tuple(r) for r in self.resolutions]
            if tuple(self.default_resolution) not in listed:
                raise ValueError(
                    f"default_resolution {self.default_resolution} is not in "
                    f"resolutions {self.resolutions}"
                )
        return self


class PipetteOffset(BaseModel):
    """Offset from the camera reference point to the pipette tip.

    Independent of the optical calibration: produced by the tip calibration
    module and replaceable on its own. A new tip, or a tip seated differently,
    changes this and nothing else.

    On a fresh installation the values must be filled in by hand, roughly, with
    a ruler. The automatic routine drives the tip to where it believes the
    target is before looking for it, so an offset that is wrong by tens of
    millimetres puts the tip outside the lower camera's view and the run cannot
    recover.

    under_resolution is the lower camera's mode the measurement was taken at.
    Recorded for the same reason `CameraHomography` records its two modes: the
    scale of everything read off that camera follows its resolution, and a
    calibration taken at the wrong one is not wrong by a flag but by a factor.
    The routine now refuses any other mode, so this says which one that was.
    Optional so that a profile written before this change still loads; a manual
    offset measured with a ruler has no camera mode at all.

    robot_session and tip_pickup say which tip was measured: the robot
    session's id and the id of the pickUpTip command that put the tip on.
    The offset belongs to that tip. Another tip sits differently on the
    pipette, and a restarted robot is a new session, so the Operation
    checklist counts the calibration done only while that same tip is on
    (`gui.readiness`). The numbers stay: the next calibration starts from
    them.
    """

    model_config = ConfigDict(extra="forbid")

    dx: float
    dy: float
    tip_type: str | None = None
    measured_at: datetime | None = None
    method: Literal["manual", "auto", "auto+manual"] = "manual"
    residual_mm: float | None = None
    n_samples: int | None = None
    spread_mm: float | None = None
    under_resolution: Annotated[list[int],
                                Field(min_length=2, max_length=2)] | None = None
    robot_session: str | None = None
    tip_pickup: str | None = None


class TipTarget(BaseModel):
    """The crosshair disc used for tip calibration.

    axes maps a unit pixel displacement in the lower camera onto a robot
    displacement, as a 2x2 matrix in row-major order. Scale is not included:
    it is recomputed from the crosshair spacing on every run.

    The default swaps x and y. That follows from the module geometry: the lower
    camera is turned ninety degrees relative to the upper one and looks up from
    the opposite side, so the transform is a rotation combined with a mirror.
    Its determinant is therefore -1, and a matrix with determinant +1 here would
    mean the mirror had been forgotten. Fixed by the hardware, so this should
    never need editing; it lives in the profile because the previous version
    expressed it as two lines of code with the variable names crossed over,
    where it was invisible.

    under_rotation_deg is a different fact about the same two cameras: how the
    lower view is turned relative to the upper one in *pixels*, with no mirror
    (west above is north below, north is east, east is south, south is west).
    It is what matches the four crosshairs to each other, and it is separate
    from axes because axes maps pixels to millimetres, where the v axis pointing
    down contributes a flip of its own. Angles here are measured as
    atan2(dv, du) with v growing downwards, so +90 is clockwise on screen; the
    sign is the one place a ninety-degree error hides, which is why it is data.
    """

    model_config = ConfigDict(extra="forbid")

    spacing_mm: float = 20.25
    module_height: float = 67.1
    approach_offset: Vec2 = [3.0, 0.0]
    axes: Annotated[list[Vec2], Field(min_length=2, max_length=2)] = [[0.0, 1.0],
                                                                     [1.0, 0.0]]
    under_rotation_deg: float = 90.0
    axes_measured_at: datetime | None = None
    model_file: str = "tip_detector_v1.pt"
    imgsz: int = 2016
    conf: float = 0.25

    @model_validator(mode="after")
    def _axes_are_sane(self):
        import math
        a, b = self.axes
        det = a[0] * b[1] - a[1] * b[0]
        if abs(abs(det) - 1.0) > 0.05:
            raise ValueError(
                f"axes has determinant {det:.3f}; it should be a pure rotation "
                f"or reflection with determinant +/-1, since scale comes from "
                f"the crosshair spacing"
            )
        if self.spacing_mm <= 0:
            raise ValueError("spacing_mm must be positive")
        return self


class CameraHomography(BaseModel):
    """Pixel-to-pixel map from the upper (gantry) camera to the lower one.

    Fitted from the five crosshair points the pipette calibration already sees
    in both cameras. It is valid only for the marker plane and only for the
    gantry pose the upper frame was taken at, since the upper camera moves and
    the lower one is fixed, so gantry_xy is stored with the matrix. Optional: an
    installation without a lower camera never fills it in.

    A matrix is in the pixels of the two camera modes it was fitted at, and
    those modes are not the ones used for recording: the tip calibration runs
    the lower camera at 4000x3000 for precision, the pickup clip at 2000x1500.
    Nothing recorded that, so the ROI box was placed at twice its coordinate and
    landed outside the frame, silently. Both resolutions are stored now and the
    matrix is rescaled to whatever mode is in use. They are optional only so
    that a profile written before this change still loads; a matrix without them
    is refused rather than guessed at.

    center_error_px is the reprojection error of the central crosshair, which is
    deliberately left out of the fit. Four points determine a homography
    exactly, so their own residual is zero whatever the correspondence; the
    held-out center is the only number that can disagree.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    matrix: Annotated[list[Vec3], Field(min_length=3, max_length=3)]
    gantry_xy: Vec2
    over_resolution: Annotated[list[int], Field(min_length=2, max_length=2)] | None = None
    under_resolution: Annotated[list[int], Field(min_length=2, max_length=2)] | None = None
    # accepts "centre_error_px", the key calibration.json was written with
    # up to 0.4.0
    center_error_px: float | None = Field(
        default=None,
        validation_alias=AliasChoices("center_error_px", "centre_error_px"))
    rotation_deg: float | None = None
    det: float | None = None
    reproj_mean_px: float | None = None
    reproj_max_px: float | None = None
    n_points: int | None = None
    measured_at: datetime | None = None


class FloaterBaseline(BaseModel):
    """The floater noise floor, measured once on cuboids known to be still.

    A calibration like the pixel map, not a setting: it is what the detector
    compares against, and it is the number that lets an empty dish answer "no
    floaters" instead of labelling its own top class.

    pad_frac and sigma_frac are the window geometry it was measured with, and
    they are stored because the floor is only valid for that geometry — widening
    the window lets neighbours in and raises the floor measurably. Keeping them
    is what lets `Profile.floater_baseline()` refuse a baseline being used under
    different parameters, which is the same failure the homography had when
    nothing recorded the camera mode its pixels belonged to.
    """

    model_config = ConfigDict(extra="forbid")

    rms_p50_um: float
    rms_p95_um: float
    rms_max_um: float
    n_objects: int
    n_clips: int
    window_s: float
    n_frames: int
    pad_frac: float
    sigma_frac: float
    measured_at: str


class Calibration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pixel_map: PixelMap | None = None
    pipette_offset: PipetteOffset | None = None
    tip_target: TipTarget = Field(default_factory=lambda: TipTarget())
    floater_baseline: FloaterBaseline | None = None
    homography: CameraHomography | None = None
    # The tip offset the shake position was taught with. The robot reports
    # the nozzle's X and Y, so a stored tip pose holds only for the tip that
    # was on when it was saved; another tip sits differently on the nozzle,
    # and its end would come down beside the hole. `Profile.shake_pose`
    # shifts the pose by how far the tip measured now differs from this one.
    # None: no shake position, or one saved before this was recorded.
    shake_tip: PipetteOffset | None = None
    # When the dish bottom (PickingConfig.dish_bottom) was last set by
    # touching the dish with the tip, on the Picking page. The value is a
    # picking setting; when it was measured is a calibration's fact.
    dish_bottom_set_at: datetime | None = None

    @property
    def is_ready(self) -> bool:
        return self.pixel_map is not None and self.pipette_offset is not None


class PickingConfig(BaseModel):
    """Picking, detection and deposition parameters.

    Loaded from and dumped to plain dicts so it stays convenient in a notebook,
    but validated on the way in: an unknown key or an out-of-order window is an
    error rather than a silently ignored value.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    vol: float = 10.0
    dish_bottom: float = 66.1          # 10.60 for 300 ul, 9.5 for 200 ul
    pickup_offset: float = 0.5
    flow_rate: float = 50.0
    # accepts the historical misspelling "cuboid_size_theshold" from saved dicts
    cuboid_size_threshold: tuple[int, int] = Field(
        default=(250, 500),
        validation_alias=AliasChoices("cuboid_size_threshold", "cuboid_size_theshold"),
    )
    failure_threshold: float = 0.5
    minimum_distance: float = 1.7
    wait_time_after_deposit: float = 0.5
    # Tip liquid, drawn into the tip before a run (the Auto pick step): the
    # volume, and the height above the dish bottom when from the dish center.
    tip_liquid_vol: float = 20.0
    tip_liquid_above_bottom: float = 1.5
    one_by_one: bool = False

    # ---------------------- deposit ----------------------
    well_offset_x: float = 0.0        # 384 well plate
    well_offset_y: float = 0.0        # 384 well plate
    deposit_offset_z: float = 0.5
    # Where the cuboids go is the plate plan's: its destination names the
    # plate and the slot. The `destination_slot` this replaced was read by
    # nothing; see `_drop_derived` for the saved files that still carry it.
    deposit_z_optional: float = 67.0

    # ---------------------- video ----------------------
    circle_center: tuple[int, int] = (1296, 972)
    circle_radius: int = 900

    # ---------------------- YOLO detection ----------------------
    # The cuboid detector's weights, by file name in ml_models/. Empty means
    # none chosen, which is not an error until something tries to detect:
    # an installation without the weights still loads its profile, drives
    # the robot and plans a plate. It lives here rather than in a notebook
    # cell for the same reason TipTarget.model_file does - the model a run
    # used is part of what the run was.
    model_file: str = ""
    yolo_imgsz: int = 1536             # must match the training size
    yolo_conf: float = 0.25            # low: recall first, shape filters later
    yolo_iou: float = 0.80             # above default: touching cuboids labelled singly
    yolo_max_det: int = 600

    # ---------------------- which detector ----------------------
    # yolo is the trained model above. classical (core/vision/classical.py)
    # needs no model and finds everything that stands out of the background,
    # whatever its size: for irregular pieces, which the model was not trained
    # on and whose large ones it misses.
    # In the GUI this is `AppSettings.detector`, put here by the session when a
    # profile is loaded or the setting changes: what picking.json says is not
    # read there, and the picking settings' sheet does not show it.
    detector: Literal["yolo", "classical"] = "yolo"
    # Sizes from the pixel count and the scale where the object is, instead of
    # the contour's polygon at the dish center's scale, which reads cuboids
    # several percent small. The classical detector always measures so; off
    # restores the older sizes for yolo, and the size window with them.
    corrected_area: bool = True

    # ---------------------- classical detection ----------------------
    # bright: objects brighter than the background (dark field, this rig).
    # dark: the reverse (brightfield); the frame is inverted.
    classical_polarity: Literal["bright", "dark"] = "bright"
    classical_background_mm: float = Field(default=6.0, gt=0)
                                       # the background's median is taken over a
                                       # disc this wide. It has to be wider than
                                       # the largest piece, or the piece becomes
                                       # its own background.
    classical_threshold_k: float = Field(default=8.0, gt=0)
                                       # an object is this many times the frame's
                                       # own noise over the background. On 31
                                       # saved dishes 8 left none of the model's
                                       # objects out of the occupancy mask; 15
                                       # left out 17 dim ones, one of them a
                                       # cuboid. Sizes do not follow it.
    classical_min_area_px: int = Field(default=25, ge=1)
                                       # smaller is debris: never picked, and
                                       # still an obstacle. 25 px is a piece of
                                       # about 150 um.
    max_long_side_mm: float = Field(default=0.8, gt=0)
                                       # longer is too_large: the tip is 1 mm
                                       # wide inside. Classical only.
    min_edge_clearance_mm: float = Field(default=1.6, ge=0)
                                       # from an object's edge to the edge of
                                       # anything else, debris included. 1.6 is
                                       # minimum_distance 2.0 for two cuboids of
                                       # 400 um. Classical only; yolo keeps
                                       # minimum_distance.

    # ---------------------- picking loop ----------------------
    max_batch: int = 10                # cap on cuboids aspirated before a deposit
    max_shake_retries: int = 3         # shakes with no isolated cuboids before
                                       # handing back to the operator
    max_empty_pickups: int = 3         # pickups in a row that held nothing before
                                       # handing back to the operator. Without a
                                       # cap, cuboids the detector sees but the
                                       # tip never catches loop for ever.
    lift_mm: float = 20.0              # clearance raised above pickup_height and
                                       # after each aspirate
    capture_settle_s: float = 0.3      # pause after parking before a frame
    verify_settle_s: float = 0.75      # pause after parking before the check frame
    clip_max_frames: int = 3000        # a pickup clip is cut after this
    homography_drift_warn_mm: float = 1.0
                                       # the upper camera rides on the gantry, so
                                       # the ROI box goes stale as the pose moves
                                       # away from where the map was fitted. A
                                       # warning, not a refusal: an approximate
                                       # box beats the silence that hid this.
    # A cuboid a pickup missed is tried once more, at once, lower and faster;
    # missed again it is marked stuck and left alone until the dish is
    # shaken. Experimental: see `workflows.picking`, "A cuboid that will not
    # come up".
    stuck_retry: bool = True
    retry_pickup_offset: float = 0.3   # over dish_bottom, for the retry
    retry_flow_rate: float = 100.0     # ul/s, the retry's aspirate
    # what to do with a partial miss. keep_successful deposits the held cuboids
    # into the well and returns only the missed volume to the dish, so the
    # per-well concentration stays constant; return_all sends everything back.
    miss_policy: Literal["return_all", "keep_successful"] = "keep_successful"

    # ---------------------- Otsu and shape ----------------------
    otsu_pad: int = 6                  # margin around the box, Otsu needs background
    otsu_open_k: int = 3               # breaks bridges to the rim or a neighbour
    aspect_ratio_window: tuple[float, float] = (1.0, 1.30)   # minAreaRect: always >= 1
    circularity_window: tuple[float, float] = (0.60, 1.00)
    min_solidity: float = 0.90         # catches concave and merged blobs
    max_radial_cv: float = 0.22        # symmetry: accepts both circle and square

    # ---------------------- floater detection ----------------------
    # Centroid motion inside fixed per-object windows, scored against a noise
    # floor measured once on still cuboids (core/vision/floaters.py). The
    # variance-map detector this replaces had no such anchor: multi-Otsu always
    # has a top class, so a still dish labelled itself.
    #
    # observe measures and records without acting on the answer, which is how a
    # threshold earns trust on a real dish; enforce also keeps the flagged
    # regions out of the candidates.
    floater_mode: Literal["off", "observe", "enforce"] = "off"
    floater_window_s: float = 2.0      # how long one measurement watches
    floater_fps: float = 12.0          # frames taken during that window
    # Window geometry. Both are measured optima, not tuning knobs: widening the
    # window to 1.6 let neighbours in and raised the floor, and the Gaussian
    # taper at 0.20 of the side beat a flat disc by 1.61 -> 1.22 um at p95. A
    # baseline is only valid for the pair it was measured with.
    floater_pad_frac: float = 1.2
    floater_sigma_frac: float = 0.20
    floater_k: float = 4.0             # threshold = k x the worst still object
    floater_floor_um: float = 10.0     # ...but never below this
    floater_interval_s: float = 15.0   # how often to re-measure
    floater_horizon_s: float = 15.0    # how far a floater could drift by then,
                                       # which is what sizes its exclusion zone

    # ---------------------- bubble filter ----------------------
    # A bubble passes every shape window above, so it has to be separated
    # optically: a dark core against a bright rim, and a caustic. The physics and
    # the provenance of the two thresholds are in core/vision/bubbles.py.
    bubble_filter_enabled: bool = True
                                       # gates the rejection only. The features
                                       # are measured on every detection either
                                       # way, because eight crops is not enough
                                       # to fix the thresholds and only recorded
                                       # features can replace them.
    bubble_core_r: float = 0.30        # the "center", in fractions of R
    bubble_ring_window: tuple[float, float] = (0.40, 0.85)
                                       # the rim it is compared against
    bubble_max_core_ratio: float = 0.85   # cuboids measured >= 1.00
    bubble_min_spec_ratio: float = 1.60   # cuboids measured <= 1.41, so 13% of
                                       # margin. Watch the rejection counts on a
                                       # real run before trusting this one.
    bubble_min_area_px: int = 20       # below this the core is too few pixels to
                                       # average; the object is left unjudged
    bubble_require_both: bool = True   # AND of the two features. A cuboid has to
                                       # breach both to be discarded, which is
                                       # what makes the thin margin safe; OR
                                       # would spend it twice.

    @computed_field
    @property
    def pickup_height(self) -> float:
        """Derived, not stored. In the old dataclass this was a field whose
        default was evaluated once at class definition, so it never tracked
        dish_bottom except inside from_dict."""
        return self.dish_bottom + self.pickup_offset

    @model_validator(mode="before")
    @classmethod
    def _drop_derived(cls, data):
        """pickup_height is serialised for readability but is derived, so it is
        accepted and discarded on the way in. This has to sit here rather than
        in from_dict, because model_validate_json is also an entry path.

        destination_slot is retired - the plate plan says where cuboids go -
        and is dropped the same way, so a picking.json saved before still
        loads under extra="forbid"."""
        retired = ("pickup_height", "destination_slot")
        if isinstance(data, dict) and any(k in data for k in retired):
            data = {k: v for k, v in data.items() if k not in retired}
        return data

    @field_validator("cuboid_size_threshold", "aspect_ratio_window",
                     "circularity_window", "bubble_ring_window")
    @classmethod
    def _ordered(cls, v):
        if v[0] >= v[1]:
            raise ValueError(f"expected (min, max) with min < max, got {v}")
        return v

    @model_validator(mode="after")
    def _bubble_zones_nest(self):
        """The core has to sit inside the rim, and the rim inside the object.

        A cross-field constraint, so it cannot live in `_ordered`. Checked rather
        than trusted because the two zones overlapping, or the rim reaching past
        the contour, does not raise anywhere downstream: it silently returns a
        core_ratio measured on the wrong pixels, which is indistinguishable from
        a cuboid.
        """
        r0, r1 = self.bubble_ring_window
        if not 0 < self.bubble_core_r <= r0:
            raise ValueError(
                f"expected 0 < bubble_core_r <= {r0} (the inner rim), "
                f"got {self.bubble_core_r}")
        if r1 > 1.0:
            raise ValueError(
                f"bubble_ring_window reaches past the contour: {r1} > 1.0")
        return self

    # ---------------------- notebook convenience ----------------------

    @classmethod
    def from_dict(cls, data: dict) -> "PickingConfig":
        return cls.model_validate(data)

    def to_dict(self) -> dict:
        return self.model_dump()


class DeckModule(BaseModel):
    """Something bolted to the deck that the robot does not know about.

    The picking platform and the tip calibration module sit in slots and
    raise whatever labware is put on them; the robot's own model of the deck
    has the slot's floor where it always was. Without being told, it plans
    every well move 64 mm too low and drives the tip into the module. The
    telling is a labware offset on the run: `ot2_api.add_slot_offsets`
    registers it per slot, and `load_labware` attaches it to each labware
    loaded there afterwards - *afterwards* is the word, which is why this is
    in the profile and registered at connect rather than typed in a cell.

    `offset` is the labware's displacement from the slot's own origin, in
    the deck frame; a module that only raises the plate is (0, 0, height).
    """

    model_config = ConfigDict(extra="forbid")

    slots: Annotated[list[Annotated[int, Field(ge=1, le=11)]], Field(min_length=1)]
    offset: Vec3
    name: str = ""

    @property
    def height_mm(self) -> float:
        return float(self.offset[2])

    def describe(self) -> str:
        slots = ", ".join(str(s) for s in self.slots)
        x, y, z = self.offset
        where = f"({x:+g}, {y:+g}, {z:+g}) mm" if (x or y) else f"+{z:g} mm"
        return f"slot{'s' if len(self.slots) > 1 else ''} {slots}: {where}" \
               + (f" - {self.name}" if self.name else "")


class ModuleType(BaseModel):
    """A kind of deck module, to choose from rather than type in: a name and
    how much it usually raises the labware. Placing one on the deck copies
    the height into a `DeckModule`, where it can still be changed, so editing
    or deleting a type never moves a module that is already placed."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    height_mm: float


class CenterTip(BaseModel):
    """The tip a well center was measured with: which pickUpTip, in which
    robot session, and its calibration (`PipetteOffset`), None while that tip
    was not calibrated."""

    model_config = ConfigDict(extra="forbid")

    robot_session: str
    tip_pickup: str
    dx: float | None = None
    dy: float | None = None

    def is_tip_of(self, other) -> bool:
        """Whether `other`, a `CenterTip` or a `PipetteOffset`, is of this
        same tip."""
        return (other is not None and self.tip_pickup == other.tip_pickup
                and self.robot_session == other.robot_session)


class WellCenter(BaseModel):
    """Where the wells of one plate really are, measured on the deck.

    The robot's idea of a well comes from the labware definition - the
    catalogue part - and the slot; the plate on the deck sits a fraction of a
    millimetre off it, and a long tip bends. Washing draws beside a cuboid
    near the bottom, where that fraction matters. So the tip is walked onto
    one well's real center, level with its rim, and `offset` is that pose
    less the robot's own `move_to_well(well, "top")`.

    Its x and y are added to every well command on this plate, so a step's
    sideways offset is from the real center (notebook 03's "center offset").
    Its z is the measured rim, and with `depth_mm` - the well's depth, as
    the operator knows it, the definition's only a starting value - it gives
    the measured bottom: rim less depth, the level a step can be measured
    from (`core.liquid.MEASURED_BOTTOM`). The robot's own top, center and
    bottom keep the definition's heights.

    Per slot and load name: the same kind of plate in another slot, or
    another kind in this one, is not the plate that was measured. `well` is
    the one it was measured on, for the operator to look at again.

    `module_height_mm` is the height of the deck module in the slot when it
    was measured, 0 for none: on another height it is not this plate's rim,
    and `DeckConfig.well_center` does not give it. None is a record from
    before it was kept, accepted as it is.

    `offset` is the nozzle's, so it holds for the tip it was measured with,
    `tip`: another sits askew its own way. `workflows.well_center.for_tip`
    shifts it to the tip on now. None is a record from before it was kept, or
    a tip not known.
    """

    model_config = ConfigDict(extra="forbid")

    slot: Annotated[int, Field(ge=1, le=11)]
    load_name: str
    offset: Vec3
    well: str = ""
    measured_at: datetime | None = None
    depth_mm: float | None = Field(default=None, gt=0)
    module_height_mm: float | None = None
    tip: CenterTip | None = None

    def describe(self) -> str:
        x, y, z = self.offset
        when = (f", {self.measured_at:%Y-%m-%d}" if self.measured_at
                else "")
        return (f"measured on {self.well or '?'}{when}: ({x:+.2f}, {y:+.2f}, "
                f"{z:+.2f}) mm from the robot's well top")


# The height a module starts with, until it is measured: the picking
# platform's, which is what this rig's modules raise the labware by.
DEFAULT_MODULE_HEIGHT_MM = 64.2

# The module the tip is calibrated over: no labware stands on it (#40).
CALIBRATION_MODULE = "Calibration module"

# The catalogue a profile starts with.
DEFAULT_MODULE_TYPES = (("Picking platform", DEFAULT_MODULE_HEIGHT_MM),
                        (CALIBRATION_MODULE, DEFAULT_MODULE_HEIGHT_MM))

# How many load names "Recently used" keeps.
RECENT_LABWARE = 5


def _default_module_types() -> list[ModuleType]:
    return [ModuleType(name=name, height_mm=height)
            for name, height in DEFAULT_MODULE_TYPES]


class DeckConfig(BaseModel):
    """deck.json: the modules on this installation's deck, the kinds of
    module there are to choose from, the labware loaded most recently, and
    the measured well centers of the plates on it (`WellCenter`), and the
    trash a new liquid plan starts with.

    All but the modules are optional, so a deck.json from before them reads
    as the default catalogue, an empty history and no centers."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    modules: list[DeckModule] = Field(default_factory=list)
    module_types: list[ModuleType] = Field(default_factory=_default_module_types)
    recent_labware: list[str] = Field(default_factory=list)
    # accepts "well_centres", the key a deck.json was written with up to
    # 0.4.0; written as "well_centers" from then on
    well_centers: list[WellCenter] = Field(
        default_factory=list,
        validation_alias=AliasChoices("well_centers", "well_centres"))
    default_trash: Location | None = None

    def module_type(self, name: str) -> ModuleType | None:
        return next((t for t in self.module_types if t.name == name), None)

    def remember_labware(self, load_name: str) -> None:
        """Put `load_name` first in the recent list, keeping RECENT_LABWARE."""
        rest = [n for n in self.recent_labware if n != load_name]
        self.recent_labware = [load_name] + rest[:RECENT_LABWARE - 1]

    def well_center(self, slot, load_name: str) -> WellCenter | None:
        """The plate's measurement, or None: also while the slot's module
        is not the height it was measured on. Every reader asks here."""
        wanted = int(slot)
        center = next((c for c in self.well_centers
                       if c.slot == wanted and c.load_name == load_name), None)
        if center is None or center.module_height_mm in (
                None, self.module_height(slot)):
            return center
        return None

    def module_height(self, slot) -> float:
        """The height of the module in `slot`, 0 with none."""
        module = self.module_for(slot)
        return 0.0 if module is None else module.height_mm

    def module_for(self, slot) -> DeckModule | None:
        wanted = int(slot)
        for module in self.modules:
            if wanted in module.slots:
                return module
        return None

    @model_validator(mode="after")
    def _one_module_per_slot(self):
        seen: dict[int, int] = {}
        for index, module in enumerate(self.modules):
            for slot in module.slots:
                if slot in seen:
                    raise ValueError(
                        f"slot {slot} is claimed by two modules; a slot can "
                        f"carry one offset")
                seen[slot] = index
        names = [t.name for t in self.module_types]
        if len(names) != len(set(names)):
            raise ValueError("two module types have the same name")
        return self


class ProfileMeta(BaseModel):
    """profile.json. Read first, before anything else in the directory."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[3] = SCHEMA_VERSION
    name: str
    created_at: datetime | None = None
    camera_label: str | None = None
    notes: str = ""
