"""The classical detector: every object in the dish, whatever its size.

No model. The cuboid YOLO was trained on cuboids of one size and misses large
pieces, and a piece it misses is not only a wrong count: the spacing is checked
between detections, so a small piece beside a missed large one reads as
isolated and the tip goes down right next to it. Here everything that stands
out of the background is found, and what is found is kept in two forms:

**The occupancy mask** says where the tip would meet something. It is
everything above the frame's own noise, debris, glare and the dish's rim
included, because an obstacle wrongly added costs a candidate and one wrongly
left out costs a pickup. One thing is left out: a speck both too small to be
selected and faint (`FAINT_SPECK`), dust on the glass under the dish mostly.
With it in the mask hardly a cuboid has room around it.

**The objects** are the rows of the table, laid out as
`cuboids.build_cuboid_df` lays them out, so the windows, the bubble filter,
the overlays and the picking loop take them as they are.

Background and threshold, from the frame itself
-----------------------------------------------
There is no reference frame: the camera's pose does not repeat and the light
changes. The background is a median over a disc wider than the largest piece
(`classical_background_mm`), taken over the dish only, so the bright rim does
not leak in. It is taken twice, the second time without what the first pass
found, so a crowded dish or a large piece does not raise it. The threshold is
median + k * MAD of what is left (`classical_threshold_k`).

Why an object's outline is not the threshold's
----------------------------------------------
The threshold is low so that nothing is missed, and at that level a cuboid
comes with its own reflection in the dish's bottom, which is dimmer and about
as large: the outline would hold both, and would move with the noise from
frame to frame. The outline is therefore taken where the object falls to half
of its own contrast (`CORE_FRACTION`), which moves neither with the noise nor
with the light. The contrast is the brightest within `CORE_REACH_MM`, inside the
same component only, so a dim piece touching a bright one is an object of its
own rather than the bright one's halo. What lies between the two levels stays
in the occupancy mask and belongs to the nearest object.

**Anything using it has to say so** (`CLASSICAL_NOTE`), as with the stand-in:
a table from here looks exactly like the model's.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
import pandas as pd
from scipy import ndimage

from ...config.schema import PickingConfig
from . import bubbles
from .cuboids import contour_metrics, local_scale

__all__ = ["CLASSICAL_NOTE", "Scene", "detect", "describe", "background",
           "noise_threshold", "changes_around"]

CLASSICAL_NOTE = ("classical detector: bright or dark objects by threshold, "
                  "not the trained model. It gives no confidences.")

# An object's outline is where it falls to this fraction of its own contrast,
# the brightest within CORE_REACH_MM. The reach covers a cuboid and its
# reflection; anything farther is judged by its own brightness.
CORE_FRACTION = 0.5
CORE_REACH_MM = 0.6
# Smaller than `classical_min_area_px` and nowhere this many times over the
# threshold: a speck, not an obstacle.
FAINT_SPECK = 3.0
# Something along the working zone's border for longer than this is the
# dish's rim or the light on it, not a piece: an obstacle, not an object.
RIM_CONTACT_MM = 2.0
# The background is measured on a grid of this many cells to the kernel.
_CELLS = 13
_OPEN = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))

# How far around a pickup its neighbors are compared, how far one moves
# before it is reported (the gantry's own repeatability is under it), and how
# much of a footprint still occupied means the object is still there.
NEIGHBOR_MM = 3.0
MOVED_MM = 0.2
STILL_THERE = 0.5


@dataclass
class Scene:
    """One frame: the objects, and everything the tip could meet.

    `owner` covers the working zone only, from `origin` in the frame: 0 is
    free, `object_id` of a row in `df` its object, anything else debris or
    the rim. `obstacles` are the outlines of those, in frame coordinates.
    """

    df: pd.DataFrame
    owner: np.ndarray
    origin: tuple[int, int]
    mm_per_px: float
    obstacles: list = field(default_factory=list)
    threshold: float = 0.0
    noise: float = 0.0

    @property
    def debris(self) -> pd.DataFrame:
        """The obstacles as the overlays take them."""
        return pd.DataFrame({"contour": self.obstacles})

    @property
    def boxes(self) -> np.ndarray:
        """The objects' bounding boxes, as a model would have given them."""
        if len(self.df) == 0:
            return np.zeros((0, 4), np.float32)
        rects = [cv2.boundingRect(c) for c in self.df["contour"]]
        return np.array([[x, y, x + w, y + h] for x, y, w, h in rects],
                        np.float32)


def describe(cfg: PickingConfig) -> str:
    """Which detector and with what, in one line for the log."""
    return (f"detector=classical polarity={cfg.classical_polarity} "
            f"background_mm={cfg.classical_background_mm:g} "
            f"k={cfg.classical_threshold_k:g} "
            f"min_area_px={cfg.classical_min_area_px} "
            f"max_long_side_mm={cfg.max_long_side_mm:g} "
            f"min_edge_clearance_mm={cfg.min_edge_clearance_mm:g}")


# ---------------------------------------------------------------------------
# background and threshold
# ---------------------------------------------------------------------------

def background(gray: np.ndarray, valid: np.ndarray,
               kernel_px: float) -> np.ndarray:
    """The median over a disc `kernel_px` wide, of the `valid` pixels only.

    On a grid of cells the size of a small object: what varies slower than
    the kernel loses nothing by it, and a full-size median of 200 px takes
    seconds.
    """
    cell = max(1, int(round(kernel_px / _CELLS)))
    height, width = gray.shape
    rows, cols = -(-height // cell), -(-width // cell)
    total = np.zeros((rows * cell, cols * cell), np.float32)
    weight = np.zeros_like(total)
    weight[:height, :width] = valid > 0
    total[:height, :width] = gray * weight[:height, :width]
    total = cv2.resize(total, (cols, rows), interpolation=cv2.INTER_AREA)
    weight = cv2.resize(weight, (cols, rows), interpolation=cv2.INTER_AREA)
    cells = np.where(weight > 0.25, total / np.maximum(weight, 1e-6), np.nan)

    r = _CELLS // 2
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    disc = yy * yy + xx * xx <= (r + 0.3) ** 2
    windows = np.lib.stride_tricks.sliding_window_view(
        np.pad(cells, r, constant_values=np.nan), disc.shape)[..., disc]
    # NaN sorts last, so the first `n` of each window are its valid cells.
    ordered = np.sort(windows, axis=-1)
    n = np.isfinite(ordered).sum(axis=-1)
    middle = np.maximum(n - 1, 0) // 2
    out = np.take_along_axis(ordered, middle[..., None], axis=-1)[..., 0]
    out[n < 3] = np.nan
    empty = ~np.isfinite(out)
    if empty.all():
        return np.zeros(gray.shape, np.float32)
    if empty.any():
        nearest = ndimage.distance_transform_edt(
            empty, return_distances=False, return_indices=True)
        out = out[tuple(nearest)]
    return cv2.resize(out.astype(np.float32), (cols * cell, rows * cell),
                      interpolation=cv2.INTER_LINEAR)[:height, :width]


def noise_threshold(residual: np.ndarray, roi: np.ndarray,
                    k: float) -> tuple[float, float]:
    """(threshold, noise): median + k * noise, the noise from the MAD. Never
    under one gray level, which is the camera's own step."""
    values = residual[roi > 0][::7]
    if len(values) == 0:
        return float("inf"), 0.0
    middle = float(np.median(values))
    noise = max(1.0, 1.4826 * float(np.median(np.abs(values - middle))))
    return middle + k * noise, noise


# ---------------------------------------------------------------------------
# detection
# ---------------------------------------------------------------------------

def detect(gray: np.ndarray, cfg: PickingConfig, pixel_map) -> Scene:
    """One grayscale frame -> its `Scene`.

    `pixel_map` gives the scale at each object and is required: the kernel
    and the clearance are in millimeters.
    """
    if cfg.classical_polarity == "dark":
        gray = 255 - gray              # and the bubble features on it too
    height, width = gray.shape
    cx, cy = cfg.circle_center
    mm = float(np.mean(local_scale(pixel_map, cx, cy)))
    radius = cfg.circle_radius + int(np.ceil(cfg.min_edge_clearance_mm / mm))
    x0, y0 = max(0, cx - radius), max(0, cy - radius)
    x1, y1 = min(width, cx + radius + 1), min(height, cy + radius + 1)
    if x1 <= x0 or y1 <= y0:                       # the dish is off the frame
        return Scene(pd.DataFrame(), np.zeros((0, 0), np.int32), (0, 0), mm)
    crop = gray[y0:y1, x0:x1]
    roi = np.zeros(crop.shape, np.uint8)
    cv2.circle(roi, (cx - x0, cy - y0), radius, 1, -1)

    valid = roi
    for _ in range(2):
        residual = crop - background(crop, valid,
                                     cfg.classical_background_mm / mm)
        threshold, noise = noise_threshold(residual, roi,
                                           cfg.classical_threshold_k)
        low = ((residual > threshold) & (roi > 0)).astype(np.uint8)
        low = cv2.morphologyEx(low, cv2.MORPH_OPEN, _OPEN)
        valid = roi & (1 - cv2.dilate(low, _OPEN, iterations=2))

    owner, cores, obstacles = _split(low, residual, roi, mm, threshold, cfg)
    shift = np.array([[x0, y0]], np.int32)
    rows = []
    for object_id, contour in cores:
        rows.append(_row(gray, contour + shift, object_id, cfg, pixel_map))
    df = pd.DataFrame(rows)
    if len(df):
        df["edge_clearance_mm"] = _clearances(owner, df, (x0, y0), mm, cfg)
    return Scene(df, owner, (x0, y0), mm, [c + shift for c in obstacles],
                 float(threshold), float(noise))


def _split(low, residual, roi, mm: float, threshold: float,
           cfg: PickingConfig):
    """The mask above the noise -> (owner map, [(id, contour)], obstacles)."""
    n, labels, stats, _ = cv2.connectedComponentsWithStats(low, connectivity=8)
    smooth = cv2.medianBlur(residual.astype(np.float32), 3)
    border = roi & (1 - cv2.erode(roi, _OPEN, borderType=cv2.BORDER_CONSTANT,
                                  borderValue=0))
    reach = 2 * int(round(CORE_REACH_MM / mm)) + 1
    largest = cfg.classical_background_mm / mm
    owner = np.zeros(low.shape, np.int32)
    cores, obstacles, fills = [], [], []
    next_id = 1

    for label in range(1, n):
        x, y, w, h, area = stats[label]
        window = np.s_[y:y + h, x:x + w]
        mine = (labels[window] == label).astype(np.uint8)
        if (area < cfg.classical_min_area_px and
                smooth[window][mine > 0].max() < FAINT_SPECK * threshold):
            continue
        found = ([] if area < cfg.classical_min_area_px
                 else _cores(mine, smooth[window], reach, cfg))
        if found and int((mine & border[window]).sum()) * mm > RIM_CONTACT_MM:
            # The rim. A piece in front of its glare is still a piece.
            found = [c for c in found if not (c & border[window]).any()]

        part = owner[window]
        if not found:
            part[mine > 0] = next_id
            next_id += 1
            obstacles.append(_outline(mine) + np.array([[x, y]], np.int32))
        else:
            ids = list(range(next_id, next_id + len(found)))
            next_id += len(found)
            part[mine > 0] = _nearest(mine, found, ids)[mine > 0]
            for object_id, core in zip(ids, found):
                cores.append((object_id,
                              _outline(core) + np.array([[x, y]], np.int32)))
            # What lies farther from every object than its reflection
            # reaches is nobody's halo: glare, or a dim piece's body.
            away = None
            if max(w, h) > CORE_REACH_MM / mm:
                away = (mine > 0) & (cv2.distanceTransform(
                    1 - np.maximum.reduce(found), cv2.DIST_L2,
                    cv2.DIST_MASK_PRECISE) > CORE_REACH_MM / mm)
            if away is not None and away.any():
                part[away] = next_id
                next_id += 1
                for contour in _outlines(away.astype(np.uint8)):
                    obstacles.append(contour + np.array([[x, y]], np.int32))
        if max(w, h) <= largest:
            fills.append((window, mine))

    # The holes last, so that filling a ring never takes over what is in it.
    for window, mine in fills:
        hole = _filled(mine) & (1 - mine)
        if hole.any():
            part = owner[window]
            inside = (hole > 0) & (part == 0)
            part[inside] = part[mine > 0][0]
    return owner, cores, obstacles


def _cores(mine, smooth, reach: int, cfg: PickingConfig) -> list[np.ndarray]:
    """The objects in one component, as filled masks: what is above half of
    the contrast around it. Those too small to select are left out."""
    level = np.where(mine > 0, smooth, 0).astype(np.float32)
    # A square window, which OpenCV slides in constant time a pixel.
    peak = cv2.dilate(level, np.ones((min(reach, 2 * mine.shape[0] + 1),
                                      min(reach, 2 * mine.shape[1] + 1)),
                                     np.uint8))
    core = ((level > CORE_FRACTION * peak) & (mine > 0)).astype(np.uint8)
    core = cv2.morphologyEx(core, cv2.MORPH_OPEN, _OPEN)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(core, connectivity=8)
    out = []
    for label in range(1, n):
        if stats[label, cv2.CC_STAT_AREA] < cfg.classical_min_area_px:
            continue
        filled = _filled((labels == label).astype(np.uint8))
        if contour_metrics(_outline(filled)) is not None:
            out.append(filled)
    return out


def _outlines(mask) -> list[np.ndarray]:
    return list(cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                 cv2.CHAIN_APPROX_NONE)[0])


def _outline(mask) -> np.ndarray:
    return max(_outlines(mask), key=len)


def _filled(mask) -> np.ndarray:
    out = np.zeros_like(mask)
    cv2.drawContours(out, _outlines(mask), -1, 1, -1)
    return out


def _nearest(mine, found, ids) -> np.ndarray:
    """Each pixel's nearest object, by id."""
    if len(found) == 1:
        return np.full(mine.shape, ids[0], np.int32)
    seeds = np.zeros(mine.shape, np.int32)
    for object_id, core in zip(ids, found):
        seeds[core > 0] = object_id
    index = ndimage.distance_transform_edt(
        seeds == 0, return_distances=False, return_indices=True)
    return seeds[tuple(index)]


def _row(gray, contour, object_id, cfg: PickingConfig, pixel_map) -> dict:
    """One object, with `build_cuboid_df`'s columns and its id."""
    row = contour_metrics(contour)
    row["conf"] = np.nan                     # there is none to report
    row["at_box_edge"] = False
    features = bubbles.bubble_features(
        gray, contour, center=(row["cX"], row["cY"]),
        core_r=cfg.bubble_core_r, ring_window=cfg.bubble_ring_window,
        min_area_px=cfg.bubble_min_area_px)
    for key in bubbles.FEATURES:
        row[key] = np.nan if features is None else features[key]
    row["object_id"] = object_id
    return row


def _clearances(owner, df, origin, mm: float, cfg) -> list[float]:
    """Millimeters from each object's outline to the nearest pixel of
    anything else, edge to edge. `inf` is nothing within half a millimeter
    more than the clearance asked for: how much farther decides nothing, and
    looking for it takes most of the time."""
    reach = int(np.ceil((cfg.min_edge_clearance_mm + 0.5) / mm))
    out = []
    for object_id, contour in zip(df["object_id"], df["contour"]):
        points = contour.reshape(-1, 2) - np.array(origin)
        x0, y0 = np.maximum(points.min(axis=0) - reach, 0)
        x1, y1 = points.max(axis=0) + reach + 1
        near = owner[y0:y1, x0:x1]
        other = (near != 0) & (near != object_id)
        if not other.any():
            out.append(np.inf)
            continue
        away = cv2.distanceTransform((~other).astype(np.uint8), cv2.DIST_L2,
                                     cv2.DIST_MASK_PRECISE)
        # Between centers of pixels: two that touch are 1 apart, not 0.
        gap = float(away[points[:, 1] - y0, points[:, 0] - x0].min()) - 1.0
        out.append(max(0.0, gap) * mm if gap <= reach else np.inf)
    return out


# ---------------------------------------------------------------------------
# before and after a pickup
# ---------------------------------------------------------------------------

def changes_around(before: Scene, after: Scene, chosen: pd.DataFrame
                   ) -> tuple[list[bool], list[str]]:
    """What a pickup changed: (still there, per chosen object, and a line for
    every neighbor that moved or went).

    An object is still there when half of its footprint is still occupied,
    whatever by: one that merged with a neighbor is no detection of its own
    any more, and is not in the tip either.
    """
    there = [_occupied(after, contour) >= STILL_THERE
             for contour in chosen["contour"]]
    if len(before.df) == 0 or len(chosen) == 0:
        return there, []
    mm = before.mm_per_px
    picked = chosen[["cX", "cY"]].to_numpy(float)
    ids = set(chosen["object_id"])
    now = (after.df[["cX", "cY", "area_px"]].to_numpy(float)
           if len(after.df) else np.empty((0, 3)))
    lines = []
    for row in before.df.itertuples():
        if row.object_id in ids:
            continue
        away = float(np.hypot(picked[:, 0] - row.cX,
                              picked[:, 1] - row.cY).min()) * mm
        if away > NEIGHBOR_MM:
            continue
        where = f"neighbor at ({row.cX:.0f}, {row.cY:.0f}) px, {away:.1f} mm away"
        moved = _shift(row, now) * mm
        if moved <= MOVED_MM:
            continue
        if moved <= NEIGHBOR_MM:
            lines.append(f"{where}: moved {moved:.2f} mm")
        elif _occupied(after, row.contour) >= STILL_THERE:
            lines.append(f"{where}: changed shape or merged")
        else:
            lines.append(f"{where}: disappeared")
    return there, lines


def _shift(row, now: np.ndarray) -> float:
    """Pixels to the nearest object of about the same size, `inf` if none."""
    alike = now[np.abs(now[:, 2] - row.area_px) <= 0.35 * row.area_px]
    if len(alike) == 0:
        return float("inf")
    return float(np.hypot(alike[:, 0] - row.cX, alike[:, 1] - row.cY).min())


def _occupied(scene: Scene, contour) -> float:
    """The fraction of an outline's inside that is occupied in `scene`."""
    if scene.owner.size == 0:
        return 0.0
    points = np.asarray(contour).reshape(-1, 2) - np.array(scene.origin)
    x, y, w, h = cv2.boundingRect(points.astype(np.int32))
    footprint = np.zeros((h, w), np.uint8)
    cv2.drawContours(footprint, [(points - (x, y)).astype(np.int32)], -1, 1, -1)
    x0, y0 = max(x, 0), max(y, 0)
    part = scene.owner[y0:y + h, x0:x + w]
    footprint = footprint[y0 - y:, x0 - x:][:part.shape[0], :part.shape[1]]
    total = int(footprint.sum())
    return float((part[footprint > 0] != 0).sum()) / total if total else 0.0
