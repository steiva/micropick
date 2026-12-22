"""The classical detector on synthetic dishes: what it finds, how it measures
it, and what the occupancy mask does to a small piece beside a large one."""

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from micropick.config.schema import PickingConfig
from micropick.core.vision import classical, cuboids as cb

MM = 0.025
SIZE = 1000


class FlatMap:
    """The same scale everywhere, unless `slope` tilts it along x."""

    def __init__(self, sx=MM, sy=MM, slope=0.0, bounds=(0, 0, SIZE, SIZE)):
        self.sx, self.sy, self.slope = sx, sy, slope
        self.config = SimpleNamespace(bounds=bounds)

    def mm_per_px(self, u, v):
        return self.sx + self.slope * u, self.sy


def config(**over) -> PickingConfig:
    base = dict(detector="classical", circle_center=(500, 500),
                circle_radius=400, cuboid_size_threshold=(250, 650),
                aspect_ratio_window=(1.0, 1.4), max_radial_cv=0.3)
    return PickingConfig(**{**base, **over})


def dish(*, level=20.0, tilt=0.0, noise=1.5, seed=0) -> np.ndarray:
    """An empty dish with noise, `tilt` gray levels brighter side to side."""
    ramp = np.linspace(0.0, tilt, SIZE)[None, :]
    rng = np.random.default_rng(seed)
    return level + ramp + rng.normal(0.0, noise, (SIZE, SIZE))


def square(img, cx, cy, side, bright=150.0):
    h = side // 2
    img[cy - h:cy - h + side, cx - h:cx - h + side] += bright


def gray(img) -> np.ndarray:
    return np.clip(np.round(img), 0, 255).astype(np.uint8)


def analyse(frame, cfg, pixel_map=None):
    pixel_map = pixel_map or FlatMap()
    scene = classical.detect(frame, cfg, pixel_map)
    df = cb.add_derived(scene.df, MM * MM, MM, cfg.circle_center, pixel_map,
                        corrected=True)
    return scene, df.join(cb.label_rejections(df, cfg))


def at(df, x, y):
    row = df.iloc[int(np.argmin(np.hypot(df.cX - x, df.cY - y)))]
    assert np.hypot(row.cX - x, row.cY - y) < 4, "nothing found there"
    return row


@pytest.mark.parametrize("polarity", ["bright", "dark"])
def test_both_polarities_find_the_same_objects(polarity):
    img = dish()
    for x, y in ((300, 400), (500, 600), (700, 450)):
        square(img, x, y, 16)
    frame = gray(img)
    if polarity == "dark":
        frame = 255 - frame
    _, df = analyse(frame, config(classical_polarity=polarity))
    assert len(df) == 3
    assert set(df.reject_reason) == {""}
    assert df.area_px.tolist() == pytest.approx([256] * 3, rel=0.08)


def test_the_table_has_build_cuboid_dfs_columns():
    img = dish()
    square(img, 500, 500, 16)
    frame = gray(img)
    model = cb.build_cuboid_df(frame, [[490, 490, 510, 510]], [0.9])
    found = classical.detect(frame, config(), FlatMap()).df
    assert set(model.columns) <= set(found.columns)


@pytest.mark.parametrize("side_mm", [2.0, 4.0])
def test_a_small_piece_beside_a_large_one_is_crowded(side_mm):
    """The case the model fails: 0.8 mm of room, though the centers are more
    than minimum_distance apart."""
    img = dish()
    side = int(side_mm / MM)
    square(img, 450, 500, side)
    small = 450 + side // 2 + int(0.8 / MM) + 8
    square(img, small, 500, 16)
    square(img, 500, 800, 16)                      # alone
    _, df = analyse(gray(img), config())
    assert at(df, 450, 500).reject_reason == "too_large"
    assert at(df, 450, 500).long_side_um == pytest.approx(1000 * side_mm,
                                                          rel=0.05)
    near = at(df, small, 500)
    assert near.min_dist_mm > 1.7                  # the old rule takes it
    assert near.edge_clearance_mm == pytest.approx(0.8, abs=0.06)
    assert near.reject_reason == "crowded"
    assert at(df, 500, 800).reject_reason == ""


def test_debris_is_an_obstacle_and_not_an_object():
    img = dish()
    square(img, 500, 500, 16)
    square(img, 530, 500, 4)
    scene, df = analyse(gray(img), config())
    assert len(df) == 1 and len(scene.obstacles) == 1
    assert df.reject_reason.iloc[0] == "crowded"


def test_a_dim_piece_is_an_obstacle_and_a_faint_speck_is_not():
    img = dish()
    square(img, 500, 500, 16)
    square(img, 530, 500, 4, bright=20.0)
    _, df = analyse(gray(img), config())
    assert at(df, 500, 500).reject_reason == ""
    square(img, 530, 540, 16, bright=20.0)
    _, df = analyse(gray(img), config())
    assert at(df, 500, 500).reject_reason == "crowded"


def test_uneven_light_changes_neither_the_count_nor_the_size():
    img = dish(tilt=80.0)
    spots = [(200, 500), (400, 300), (600, 700), (800, 500)]
    for x, y in spots:
        square(img, x, y, 16, bright=120.0)
    scene, df = analyse(gray(img), config())
    assert len(df) == len(spots) and not scene.obstacles
    assert df.diameter_microns.max() / df.diameter_microns.min() < 1.04


def test_the_size_does_not_follow_the_threshold():
    """A dim reflection beside the cuboid is above the low threshold and not
    above the high one; the outline is the cuboid's at both."""
    img = dish()
    square(img, 500, 500, 16, bright=180.0)
    img[492:508, 508:524] += 45.0
    frame = gray(img)
    areas = [analyse(frame, config(classical_threshold_k=k))[1].area_px.iloc[0]
             for k in (6.0, 15.0, 30.0)]
    assert areas == pytest.approx([256] * 3, rel=0.06)


def test_a_dim_piece_touching_a_bright_one_stays_an_obstacle():
    img = dish()
    square(img, 500, 500, 16, bright=200.0)
    img[440:560, 508:640] += 60.0                  # 3 mm, a third as bright
    _, df = analyse(gray(img), config())
    assert at(df, 500, 500).reject_reason == "crowded"


def test_touching_pieces_are_one_large_object():
    img = dish()
    square(img, 500, 500, 24)
    square(img, 524, 510, 24)
    _, df = analyse(gray(img), config())
    assert len(df) == 1
    assert df.reject_reason.iloc[0] == "too_large"


def test_the_rim_is_an_obstacle_and_not_an_object():
    img = dish()
    cv2.circle(img, (500, 500), 462, 200.0, 30)
    square(img, 500, 500, 16)
    scene, df = analyse(gray(img), config())
    assert len(df) == 1 and df.reject_reason.iloc[0] == ""
    assert scene.obstacles


def test_an_empty_dish_has_nothing_in_it():
    scene, df = analyse(gray(dish()), config())
    assert len(df) == 0 and len(scene.debris) == 0
    assert cb.reject_counts(df)["accepted"] == 0


# -- sizes ------------------------------------------------------------------

def test_the_corrected_area_counts_pixels_at_the_local_scale():
    img = dish()
    square(img, 300, 500, 16)
    square(img, 700, 500, 16)
    tilted = FlatMap(slope=1e-5)
    _, df = analyse(gray(img), config(), tilted)
    for x in (300, 700):
        row = at(df, x, 500)
        want = 2000 * np.sqrt(row.area_px * (MM + 1e-5 * row.cX) * MM / np.pi)
        assert row.diameter_corrected == pytest.approx(want)
        assert row.diameter_corrected > row.diameter_polygon


def test_the_local_scale_is_held_inside_the_calibrated_area():
    tilted = FlatMap(slope=1e-5, bounds=(100, 100, 900, 900))
    assert cb.local_scale(tilted, 5000, 500) == cb.local_scale(tilted, 900, 500)
    assert cb.local_scale(tilted, -50, 500) == cb.local_scale(tilted, 100, 500)


def test_yolo_keeps_its_sizes_and_its_spacing_with_the_switch_off():
    img = dish(noise=0.0)
    square(img, 500, 500, 16)
    df = cb.build_cuboid_df(gray(img), [[490, 490, 510, 510]], [0.9])
    cfg = config(detector="yolo", corrected_area=False)
    out = cb.add_derived(df, MM * MM, MM, cfg.circle_center, FlatMap(),
                         corrected=cfg.corrected_area)
    assert out.diameter_microns.iloc[0] == pytest.approx(
        2000 * np.sqrt(out.area.iloc[0] * MM * MM / np.pi))
    labels = cb.label_rejections(out.assign(min_dist_mm=1.0), cfg)
    assert labels.crowded.all() and not labels.too_large.any()


def test_an_outline_cut_by_its_box_is_flagged():
    img = dish(noise=0.0)
    square(img, 500, 500, 80)
    square(img, 700, 700, 16)
    df = cb.build_cuboid_df(gray(img), [[480, 480, 530, 520],
                                        [690, 690, 710, 710]], [0.9, 0.9])
    assert df.at_box_edge.tolist() == [True, False]


def test_each_window_says_how_many_it_rejects():
    img = dish()
    square(img, 300, 500, 16)
    img[492:508, 688:718] += 150.0                  # 16 x 30: only too long
    _, df = analyse(gray(img), config(cuboid_size_threshold=(100, 2000)))
    counts = cb.window_counts(df)
    assert counts["aspect_ratio"] == (1, 1)
    assert counts["size"] == (0, 0)


# -- before and after a pickup ----------------------------------------------

def _pickup(after):
    """A pickup at (500, 500) with a neighbor at (560, 500)."""
    img = dish()
    square(img, 500, 500, 16)
    square(img, 560, 500, 16)
    before, df = analyse(gray(img), config())
    chosen = df[np.hypot(df.cX - 500, df.cY - 500) < 5]
    now, _ = analyse(gray(after), config())
    return classical.changes_around(before, now, chosen)


def test_a_clean_pickup_changes_nothing_else():
    img = dish(seed=1)
    square(img, 560, 500, 16)
    assert _pickup(img) == ([False], [])


def test_a_neighbor_that_moved_or_went_is_said():
    img = dish(seed=1)
    square(img, 580, 500, 16)
    there, lines = _pickup(img)
    assert there == [False]
    assert len(lines) == 1 and "moved 0.50 mm" in lines[0]
    there, lines = _pickup(dish(seed=1))
    assert there == [False]
    assert len(lines) == 1 and "disappeared" in lines[0]


def test_a_piece_merged_with_its_neighbor_is_still_there():
    img = dish(seed=1)
    img[492:508, 492:568] += 150.0
    there, lines = _pickup(img)
    assert there == [True]
    assert "merged" in lines[0]
