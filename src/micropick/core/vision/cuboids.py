"""Cuboid detection: frames in, tables and masks out.

The picking pipeline turns a dish image into a table of candidate microtissues
and a subset judged safe to pick. Each step here is a plain function that takes
a frame (or a var-map, or a DataFrame) and returns a DataFrame, a mask or a
list. There are no windows, no cameras and no keyboard: this module is `core`
and obeys the layering in DESIGN section 2, so the whole pipeline runs on
synthetic pixels with no robot attached.

YOLO is not loaded here. `detect_boxes` takes an already-constructed
`ultralytics.YOLO` object, so the weights, the device and their lifetime belong
to the caller and the module stays importable without ultralytics installed.

Colour order
------------
Frames are OpenCV-order **BGR** throughout, the same array `build_cuboid_df`
greyscales. `detect_boxes` is the single point that hands a frame to the model,
and it converts to RGB there, because YOLO expects RGB. In the old notebook the
standalone predicts converted explicitly while the pipeline did not, so the
model silently saw swapped channels on the pipeline path; doing the conversion
in one place removes that split.

Ported from the pre-rewrite `main.py`. Fixes made in the move are noted at the
functions they touch.
"""

from __future__ import annotations

import cv2
import numpy as np
import pandas as pd
from scipy import ndimage
from scipy.spatial import cKDTree
from skimage.filters import threshold_multiotsu

from ...config.schema import PickingConfig
from . import bubbles

__all__ = [
    "detect_boxes", "otsu_contour", "contour_metrics", "build_cuboid_df",
    "add_derived", "select_pickable", "shape_windows", "roi_mask",
    "filled_area", "local_scale", "size_shift",
    "REJECT_REASONS", "STAGE_COLUMNS", "WINDOWS", "label_rejections",
    "reject_counts", "window_counts",
    "temporal_variance", "analyze_mask", "check_distance_from_center",
    "detect_floater_zones", "in_zones", "drop_in_zones",
    "center_crop", "center_crop_box",
]

# Why a detection is not eligible, in the order the reasons are decided. A row
# takes the first one that applies, so the reasons partition the detections and
# their counts add up to the number of rows - which is what makes "the filter ate
# every cuboid" distinguishable from "there were no bubbles".
#
# `bubble` comes before `floater` deliberately. A bubble drifts, so it is nearly
# always inside a floater zone as well; ordering floater first would label almost
# every bubble `floater` and drive the bubble count to zero exactly when bubbles
# are the problem. Nothing is lost either way, because `label_rejections` also
# returns the four tests as independent columns, so no count depends on the order
# and it can be changed later without invalidating recorded data.
#
# `too_large` is the classical detector's alone and comes first: a large piece
# fails the size window too, and "shape" would hide the one thing the operator
# has to see, that the large pieces are known.
REJECT_REASONS = ("too_large", "shape", "bubble", "floater", "crowded")

# The four tests behind those reasons, kept per row. `shape_ok` is the only one
# stated positively, because that is the direction `select_pickable` answers in.
STAGE_COLUMNS = ("too_large", "shape_ok", "is_bubble", "in_floater_zone",
                 "crowded")

# The windows behind `shape_ok`, each kept per row as `out_<name>`, so that the
# effect of relaxing one of them can be read off the counts.
WINDOWS = ("size", "aspect_ratio", "circularity", "solidity", "radial_cv",
           "dish")


# ---------------------------------------------------------------------------
# detection
# ---------------------------------------------------------------------------

def detect_boxes(model, frame: np.ndarray, cfg: PickingConfig):
    """Run YOLO and return (boxes_xyxy, confidences) as numpy arrays.

    `frame` is OpenCV-order BGR; it is converted to RGB here, in the one place
    that touches the model, because YOLO was trained on RGB. `model` is a
    ready-to-use `ultralytics.YOLO`; nothing is loaded inside this module.
    """
    rgb = frame[..., ::-1]
    r = model.predict(rgb, imgsz=cfg.yolo_imgsz, conf=cfg.yolo_conf,
                      iou=cfg.yolo_iou, max_det=cfg.yolo_max_det,
                      verbose=False)[0]
    return r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy()


def _padded_box(shape, box, pad: int):
    """The box grown by `pad` and cut to the frame: where Otsu runs."""
    H, W = shape[:2]
    x1, y1, x2, y2 = (int(v) for v in box)
    return max(0, x1 - pad), max(0, y1 - pad), min(W, x2 + pad), min(H, y2 + pad)


def _at_box_edge(shape, box, pad: int, cnt) -> bool:
    """Whether a contour reaches the padded box's edge: the object goes on
    past it, and its outline and size are cut short."""
    X1, Y1, X2, Y2 = _padded_box(shape, box, pad)
    pts = cnt.reshape(-1, 2)
    return bool((pts.min(axis=0) <= (X1, Y1)).any()
                or (pts.max(axis=0) >= (X2 - 1, Y2 - 1)).any())


def otsu_contour(gray: np.ndarray, box, pad: int = 6, open_k: int = 3):
    """Otsu inside one box -> the contour in frame coordinates, or None.

    The component covering the box center is taken, so the cuboid in the middle
    wins over a rim or a neighbour touching the box from the side.
    """
    X1, Y1, X2, Y2 = _padded_box(gray.shape, box, pad)
    crop = gray[Y1:Y2, X1:X2]
    if crop.size == 0:
        return None

    _, m = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if open_k > 1:
        m = cv2.morphologyEx(
            m, cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (open_k, open_k)))

    n, lbl, stats, _ = cv2.connectedComponentsWithStats(m)
    if n <= 1:
        return None
    h, w = m.shape
    lab = lbl[h // 2, w // 2]
    if lab == 0:
        lab = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))

    cnts, _ = cv2.findContours((lbl == lab).astype(np.uint8) * 255,
                               cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cnts:
        return None
    cnt = max(cnts, key=cv2.contourArea)
    return (cnt + np.array([[X1, Y1]], dtype=np.int32)).astype(np.int32)


def filled_area(cnt) -> int:
    """Pixels inside a contour, its own included. `cv2.contourArea` runs
    through the centers of the border pixels, so it leaves out half of each:
    about a tenth of an object 16 px across, and more of a smaller one."""
    pts = np.asarray(cnt).reshape(-1, 1, 2)
    x, y, w, h = cv2.boundingRect(pts)
    mask = np.zeros((h, w), np.uint8)
    cv2.drawContours(mask, [pts - np.array([[[x, y]]], pts.dtype)], -1, 1, -1)
    return int(mask.sum())


def contour_metrics(cnt):
    """Geometry of one contour (frame coordinates) -> dict, or None if degenerate.

    `area` is the polygon's, which the shape measures are defined on;
    `area_px` is the pixel count, which the size is taken from. `rect_px` is
    minAreaRect as (long, short, angle of the long side), through the border
    pixels' centers like the polygon.

    radial_cv is the spread of vertex distance from the centroid, a symmetry
    measure that accepts both a circle and a square while rejecting ragged blobs.
    """
    area = cv2.contourArea(cnt)
    per = cv2.arcLength(cnt, True)
    if area <= 0 or per <= 0:
        return None
    M = cv2.moments(cnt)
    if M['m00'] == 0:
        return None

    cx, cy = M['m10'] / M['m00'], M['m01'] / M['m00']
    (_, _), (rw, rh), angle = cv2.minAreaRect(cnt)
    long_angle = np.deg2rad(angle if rw >= rh else angle + 90.0)
    hull_a = cv2.contourArea(cv2.convexHull(cnt))
    pts = cnt.reshape(-1, 2).astype(np.float32)
    rad = np.hypot(pts[:, 0] - cx, pts[:, 1] - cy)

    return dict(
        cX=cx, cY=cy, contour=cnt, area=area, area_px=filled_area(cnt),
        rect_px=(max(rw, rh), min(rw, rh), float(long_angle)),
        aspect_ratio=max(rw, rh) / max(min(rw, rh), 1e-6),
        circularity=4 * np.pi * area / (per * per),
        solidity=area / hull_a if hull_a > 0 else 0.0,
        radial_cv=float(rad.std() / rad.mean()) if rad.mean() > 0 else 1.0,
    )


def build_cuboid_df(gray: np.ndarray, boxes, confs, roi_mask=None,
                    pad: int = 6, open_k: int = 3,
                    bubble_core_r: float = 0.30,
                    bubble_ring_window=(0.40, 0.85),
                    bubble_min_area_px: int = 20) -> pd.DataFrame:
    """Boxes -> a DataFrame of contour geometry and optics, one row per box.

    `roi_mask` drops objects whose center falls outside the working zone.
    `open_k` is threaded through to `otsu_contour`; in the old code the config
    value existed but never reached the morphology step.

    The bubble features are measured here, on the same contour the geometry comes
    from, and unconditionally: whether they cause a rejection is decided later by
    `label_rejections`. The thresholds they will be judged against rest on eight
    crops, so a run has to accumulate features for objects that are kept as well
    as ones that are dropped, or there is never any data to replace them with.

    Rows dropped above - no Otsu component, a degenerate contour, a center
    outside the ROI - leave no trace here, so a count of reasons adds up to
    `len(df)` and not to `len(boxes)`. Callers that report one should report both.
    """
    rows = []
    for box, cf in zip(boxes, confs):
        cnt = otsu_contour(gray, box, pad=pad, open_k=open_k)
        if cnt is None:
            continue
        mt = contour_metrics(cnt)
        if mt is None:
            continue
        if roi_mask is not None and roi_mask[int(mt['cY']), int(mt['cX'])] == 0:
            continue
        mt['conf'] = float(cf)
        # Flagged, not rejected: Otsu sees only the box, so an object larger
        # than its box is measured short.
        mt['at_box_edge'] = _at_box_edge(gray.shape, box, pad, cnt)

        f = bubbles.bubble_features(gray, cnt, center=(mt['cX'], mt['cY']),
                                    core_r=bubble_core_r,
                                    ring_window=bubble_ring_window,
                                    min_area_px=bubble_min_area_px)
        # Written even when unmeasurable, so the columns cannot go missing on a
        # frame where every object degenerates - which would leave the label step
        # below with nothing to read and turn a bad frame into a crash.
        for key in bubbles.FEATURES:
            mt[key] = np.nan if f is None else f[key]
        rows.append(mt)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# derived quantities and selection
# ---------------------------------------------------------------------------

def local_scale(pixel_map, u: float, v: float) -> tuple[float, float]:
    """Millimeters per pixel along x and y at a pixel, held to the swept
    area: the map is a cubic polynomial, and past its bounds it answers with
    a plausible wrong number. Outside, the scale at the nearest edge."""
    bounds = getattr(getattr(pixel_map, "config", None), "bounds", None)
    if bounds is not None:
        u = min(max(float(u), bounds[0]), bounds[2])
        v = min(max(float(v), bounds[1]), bounds[3])
    sx, sy = pixel_map.mm_per_px(u, v)
    return float(sx), float(sy)


def _add_measured_sizes(df: pd.DataFrame, pixel_map) -> None:
    """Sizes from the pixel count and the scale at each object."""
    scales = np.array([local_scale(pixel_map, x, y)
                       for x, y in zip(df.cX, df.cY)]).reshape(-1, 2)
    area_mm2 = df.area_px.to_numpy(float) * scales[:, 0] * scales[:, 1]
    df['diameter_corrected'] = 2000.0 * np.sqrt(area_mm2 / np.pi)
    long_um, short_um = [], []
    for (long_px, short_px, angle), (sx, sy) in zip(df.rect_px, scales):
        c, s = np.cos(angle), np.sin(angle)
        # One pixel more: from the outer edges of the border pixels, not
        # from their centers.
        long_um.append(1000.0 * (long_px + 1) * np.hypot(c * sx, s * sy))
        short_um.append(1000.0 * (short_px + 1) * np.hypot(s * sx, c * sy))
    df['long_side_um'], df['short_side_um'] = long_um, short_um


def add_derived(df: pd.DataFrame, size_ratio: float, one_d_ratio: float,
                circle_center, pixel_map=None,
                corrected: bool = False) -> pd.DataFrame:
    """Physical size, nearest-neighbour distance and distance to the dish center.

    size_ratio and one_d_ratio are the scale at the dish center. With a
    `pixel_map` the sizes are also taken from the pixel count and the scale
    where each object is (`diameter_corrected`, `long_side_um`,
    `short_side_um`), and `corrected` makes that diameter the one the size
    window judges. `diameter_polygon` is always the older one, polygon area
    at the dish center's scale, so the two can be compared (`size_shift`).
    """
    if len(df) == 0:
        return df
    df['diameter_polygon'] = 2 * np.sqrt((df.area * size_ratio * 10e5) / np.pi)
    if pixel_map is not None:
        _add_measured_sizes(df, pixel_map)
    df['diameter_microns'] = (df.diameter_corrected
                              if corrected and pixel_map is not None
                              else df.diameter_polygon)

    xy = df[['cX', 'cY']].values
    if len(xy) > 1:
        d, _ = cKDTree(xy).query(xy, k=2)
        df['min_dist'] = d[:, 1]
    else:
        df['min_dist'] = np.inf
    df['min_dist_mm'] = df.min_dist * one_d_ratio

    df['distance_to_center'] = np.hypot(df.cX - circle_center[0],
                                        df.cY - circle_center[1])
    return df


def size_shift(df: pd.DataFrame) -> str:
    """How far the corrected diameters are from the older ones, for the log."""
    if len(df) == 0 or "diameter_corrected" not in df:
        return ""
    old, new = df.diameter_polygon, df.diameter_corrected
    shift = 100.0 * (new / old - 1.0)
    return (f"diameters old median {old.median():.0f} um, corrected "
            f"{new.median():.0f} um, shift median {shift.median():+.1f} % "
            f"(10-90 %: {shift.quantile(0.1):+.1f} to "
            f"{shift.quantile(0.9):+.1f} %)")


def shape_windows(df: pd.DataFrame, cfg: PickingConfig) -> dict:
    """Each shape and position window on its own -> {name: rows inside}."""
    return {
        "size": df.diameter_microns.between(*cfg.cuboid_size_threshold),
        "aspect_ratio": df.aspect_ratio.between(*cfg.aspect_ratio_window),
        "circularity": df.circularity.between(*cfg.circularity_window),
        "solidity": df.solidity >= cfg.min_solidity,
        "radial_cv": df.radial_cv <= cfg.max_radial_cv,
        "dish": df.distance_to_center <= cfg.circle_radius,
    }


def select_pickable(df: pd.DataFrame, cfg: PickingConfig):
    """Boolean mask of rows inside every shape and position window."""
    return np.logical_and.reduce(list(shape_windows(df, cfg).values()))


def label_rejections(df: pd.DataFrame, cfg: PickingConfig,
                     floater_zones=()) -> pd.DataFrame:
    """Why each detection is not eligible: the tests, and one reason.

    Returns a frame indexed like `df` carrying `STAGE_COLUMNS` as independent
    booleans, the bubble `margin`, and a `reject_reason` string that is `""` for
    an object that passed everything. Must run after `add_derived`, whose
    spacing and dish-distance columns two of the tests read.

    `floater_zones` are `(x, y, radius_px)` circles, as `exclusion_zones`
    produces them. Empty means the detector is not running, and no row can then
    take the `floater` reason.

    A rejected object is meant to stay in the table wearing its reason rather
    than vanish from a filtered copy: without that, a frame with no bubbles and a
    frame whose cuboids were all eaten by the filter look identical, and at 13%
    of margin on `spec_ratio` the second is a real possibility.

    Both the label and the raw tests are returned because one object can fail
    several at once - a bubble also floats, and a bubble whose rim the
    morphological opening broke also fails on shape. Any single label therefore
    undercounts something. With the booleans present every count is recoverable:
    how many bubbles were seen at all, and how many objects the filter alone
    cost, which are different numbers and both worth having.

    `bubble_filter_enabled` gates only the rejection. `is_bubble` and `margin`
    are filled in either way, so a run with the filter off still records how many
    bubbles were there and what switching it on would have cost.

    Two tests follow the detector (`cfg.detector`). Classical: `too_large` by
    the long side, and crowded by the room from edge to edge, to anything in
    the occupancy mask (`edge_clearance_mm`). YOLO: nothing is too large but
    by the size window, and crowded is the distance between centers.
    """
    if len(df) == 0:
        return pd.DataFrame({
            **{c: pd.Series(dtype=bool) for c in STAGE_COLUMNS},
            **{f"out_{w}": pd.Series(dtype=bool) for w in WINDOWS},
            "margin": pd.Series(dtype=float),
            "reject_reason": pd.Series(dtype=object),
        })

    windows = {name: np.asarray(ok, dtype=bool)
               for name, ok in shape_windows(df, cfg).items()}
    shape_ok = np.logical_and.reduce(list(windows.values()))
    is_bubble = np.asarray(bubbles.select_bubbles(df, cfg), dtype=bool)
    in_zone = in_zones(df, floater_zones)
    if cfg.detector == "classical":
        too_large = np.asarray(
            df.long_side_um > 1000.0 * cfg.max_long_side_mm, dtype=bool)
        crowded = np.asarray(
            df.edge_clearance_mm < cfg.min_edge_clearance_mm, dtype=bool)
    else:
        too_large = np.zeros(len(df), dtype=bool)
        crowded = np.asarray(df.min_dist_mm <= cfg.minimum_distance, dtype=bool)

    tests = {"too_large": too_large,
             "shape": ~shape_ok,
             "bubble": is_bubble & bool(cfg.bubble_filter_enabled),
             "floater": in_zone,
             "crowded": crowded}
    reason = np.select([tests[r] for r in REJECT_REASONS], REJECT_REASONS,
                       default="")

    return pd.DataFrame({
        "too_large": too_large,
        "shape_ok": shape_ok, "is_bubble": is_bubble,
        "in_floater_zone": in_zone, "crowded": crowded,
        **{f"out_{name}": ~ok for name, ok in windows.items()},
        "margin": bubbles.bubble_margin(df, cfg).values,
        # object dtype, not the fixed-width string numpy hands back: a longer
        # reason added later would otherwise be silently truncated
        "reject_reason": reason.astype(object),
    }, index=df.index)


def reject_counts(df: pd.DataFrame) -> dict:
    """How many rows carry each reason, and how many carry none.

    Zeroes are spelled out. A missing `bubble` key reads as "the filter was not
    running" when it means "the filter rejected nothing", and telling those two
    apart is the whole point of counting. Plain ints, because a numpy integer
    renders as `np.int64(4)` inside a printed event.
    """
    empty = {"accepted": 0, **{r: 0 for r in REJECT_REASONS}}
    if len(df) == 0 or "reject_reason" not in df:
        return empty
    r = df["reject_reason"]
    return {"accepted": int((r == "").sum()),
            **{name: int((r == name).sum()) for name in REJECT_REASONS}}


def window_counts(df: pd.DataFrame) -> dict:
    """{window: (outside it, outside it alone)}, what `shape` is made of.

    An object can be outside several, so the first numbers do not add up to
    the `shape` count. The second is what relaxing that window alone gives
    back, as far as the shape goes.
    """
    out = {name: (0, 0) for name in WINDOWS}
    if len(df) == 0 or "out_size" not in df:
        return out
    flags = df[[f"out_{name}" for name in WINDOWS]].to_numpy(dtype=bool)
    alone = flags.sum(axis=1) == 1
    return {name: (int(flags[:, i].sum()), int((flags[:, i] & alone).sum()))
            for i, name in enumerate(WINDOWS)}


def roi_mask(gray: np.ndarray, cfg: PickingConfig,
             one_d_ratio: float) -> np.ndarray:
    """Filled circle of the working zone, grown by the minimum spacing."""
    mask = np.zeros(gray.shape, np.uint8)
    cv2.circle(mask, cfg.circle_center,
               cfg.circle_radius + int(cfg.minimum_distance / one_d_ratio),
               255, -1)
    return mask


# ---------------------------------------------------------------------------
# floaters: motion between frames
# ---------------------------------------------------------------------------

def temporal_variance(frames, downscale: int = 4, step: int = 3) -> np.ndarray:
    """Per-pixel std of brightness over time. `frames` is a list of greyscale
    arrays. Computed with Welford's method so a long clip needs no frame stack."""
    mean = None
    M2 = None
    n = 0
    frames = list(frames)
    for f in frames[::step]:
        if downscale > 1:
            f = cv2.resize(f, (f.shape[1] // downscale, f.shape[0] // downscale))
        f = f.astype(np.float32)
        if mean is None:
            mean = np.zeros_like(f)
            M2 = np.zeros_like(f)
        n += 1
        delta = f - mean
        mean += delta / n
        M2 += delta * (f - mean)
    return np.sqrt(M2 / max(n - 1, 1))


def analyze_mask(var_map: np.ndarray, scale: float = 1.0, min_area: int = 3,
                 mad_k: float = 5.0, require_floor: bool = True):
    """Threshold a variance map into moving blobs. Always returns (mask, df).

    require_floor=True keeps a robust MAD floor as a hard minimum, so Otsu cannot
    drop the threshold below it and invent blobs on a still frame. An empty
    result is a zero mask and a DataFrame with the right columns.
    """
    cols = ['label', 'x', 'y', 'area_px', 'area_video_px',
            'mean_var', 'max_var', 'bbox_w', 'bbox_h', 'elongation']
    empty = (np.zeros(var_map.shape, dtype=bool), pd.DataFrame(columns=cols))

    med = np.median(var_map)
    mad = np.median(np.abs(var_map - med))
    t_floor = med + mad_k * 1.4826 * mad

    try:
        t_multi = threshold_multiotsu(var_map, classes=3)[1]
    except ValueError:
        t_multi = 0.0

    if require_floor:
        t = max(t_multi, t_floor)
    else:
        t = t_multi if t_multi > 0 else t_floor

    if var_map.max() <= t:
        return empty

    mask = var_map > t
    mask = ndimage.binary_closing(mask, iterations=5)

    labels, n = ndimage.label(mask)
    if n == 0:
        return empty

    idx = range(1, n + 1)
    centroids = ndimage.center_of_mass(mask, labels, idx)
    areas = ndimage.sum(mask, labels, idx)
    mean_var = ndimage.mean(var_map, labels, idx)
    max_var = ndimage.maximum(var_map, labels, idx)
    slices = ndimage.find_objects(labels)

    rows = []
    for i, (cy, cx) in enumerate(centroids):
        if areas[i] < min_area:
            continue
        sl = slices[i]
        h = sl[0].stop - sl[0].start
        w = sl[1].stop - sl[1].start
        elong = max(w, h) / max(min(w, h), 1)
        rows.append({
            'label': i + 1,
            'x': cx * scale, 'y': cy * scale,
            'area_px': areas[i], 'area_video_px': areas[i] * scale * scale,
            'mean_var': mean_var[i], 'max_var': max_var[i],
            'bbox_w': w, 'bbox_h': h, 'elongation': elong,
        })

    if not rows:
        return empty

    df = pd.DataFrame(rows).sort_values('area_px', ascending=False).reset_index(drop=True)
    return mask, df


def check_distance_from_center(df: pd.DataFrame, img_shape, r_max: float = 930,
                               scale: float = 1.0) -> pd.DataFrame:
    """Flag rows whose (x, y) sit further than r_max from the frame center."""
    H, W = img_shape[:2]
    cx, cy = (W / 2.0) * scale, (H / 2.0) * scale

    df = df.copy()
    df['dist_from_center'] = np.sqrt((df['x'] - cx) ** 2 + (df['y'] - cy) ** 2)
    df['too_far'] = df['dist_from_center'] > r_max
    return df


def detect_floater_zones(frames, downscale: int = 2, step: int = 1,
                         scale: float | None = None, min_area: int = 3,
                         mad_k: float = 5.0):
    """A clip -> a list of (x, y) floater centers in video pixels, else empty.

    The frame shape used for the center test comes from frames[0]; the old code
    read an undeclared module-level `frame` here and raised NameError the moment
    a floater passed the earlier filters.
    """
    frames = list(frames)
    if len(frames) < 2:
        return []
    if scale is None:
        scale = float(downscale)

    var_map = temporal_variance(frames, downscale=downscale, step=step)
    _mask, df = analyze_mask(var_map, scale=scale, min_area=min_area, mad_k=mad_k)
    df = df[df['elongation'] < 2.5]
    df = check_distance_from_center(df, frames[0].shape, r_max=800)
    df = df[~df['too_far']]

    if len(df) == 0:
        return []
    return list(zip(df.x, df.y))


def in_zones(df: pd.DataFrame, zones) -> np.ndarray:
    """Boolean array: does each row's center fall inside any floater zone?

    A zone is `(x, y, radius_px)`. The radius belongs to the zone rather than to
    the configuration because a floater earns its own: `floaters.exclusion_zones`
    sizes each circle from the speed that floater was seen to have, so a drifter
    gets a wide one and one trembling in place a narrow one. A single configured
    radius could only be the worst case applied to all of them.

    An object exactly at the radius counts as inside, which is the complement of
    the strict `>` that decided what to keep when this was only ever a filter.
    """
    hit = np.zeros(len(df), bool)
    if len(df) == 0 or not zones:
        return hit
    xy = df[['cX', 'cY']].values
    for zx, zy, radius_px in zones:
        hit |= np.hypot(xy[:, 0] - zx, xy[:, 1] - zy) <= radius_px
    return hit


def drop_in_zones(df: pd.DataFrame, zones) -> pd.DataFrame:
    """Drop rows whose center lies inside any floater zone.

    The picking session goes through `label_rejections` instead, which records
    the reason on the row rather than removing it. Kept for a caller that wants
    the plain filter and no bookkeeping.
    """
    if len(df) == 0 or not zones:
        return df
    return df[~in_zones(df, zones)]


# ---------------------------------------------------------------------------
# frame utility
# ---------------------------------------------------------------------------

def center_crop_box(shape, frac: float = 0.5, ref: str = 'width'):
    """Where the centered square crop sits: (x0, y0, side), in full-frame pixels.

    Separate from center_crop because the origin is needed without a frame to
    hand: anything drawn on a cropped view has to be shifted by it, and the
    shift is computed once from the camera's resolution rather than per frame.
    """
    H, W = shape[:2]
    base = {'width': W, 'height': H, 'min': min(H, W)}[ref]
    side = min(int(base * frac), H, W)
    return (W - side) // 2, (H - side) // 2, side


def center_crop(img: np.ndarray, frac: float = 0.5, ref: str = 'width'):
    """Centered square crop. Returns (crop, x0, y0) so detections can be mapped
    back to full-frame coordinates. Deduplicated from three identical copies."""
    x0, y0, side = center_crop_box(img.shape, frac, ref)
    return img[y0:y0 + side, x0:x0 + side], x0, y0
