"""Detect cuboids with the classical detector: no model, and it says so."""

import os

import numpy as np
import pytest

pytest.importorskip("PySide6", reason="the gui extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from micropick.config.schema import PickingConfig                # noqa: E402
from micropick.config.schema import PixelMap as PixelMapConfig   # noqa: E402
from micropick.gui.detector import DetectorService               # noqa: E402
from micropick.viz import overlays                               # noqa: E402

W, H, MM = 1000, 800, 0.025


@pytest.fixture()
def pixel_map():
    s = max(W, H) / 2.0
    return PixelMapConfig(
        degree=1, cu=W / 2, cv=H / 2, s=s, coef=[[0.0, MM * s], [MM * s, 0.0]],
        zero=[0.0, 0.0], ref=[W / 2, H / 2], bounds=[0, 0, W, H],
        image_size=[W, H], sweep_z=0.0)


@pytest.fixture()
def frame():
    rng = np.random.default_rng(0)
    img = np.clip(20 + rng.normal(0, 1.5, (H, W)), 0, 255)
    img[392:408, 292:308] = 180                     # 400 um, alone
    img[300:380, 600:680] = 170                     # 2 mm
    img[330:346, 712:728] = 180                     # 0.8 mm from it
    img[500:504, 500:504] = 180                     # dust
    return np.repeat(img.astype(np.uint8)[..., None], 3, axis=2)


@pytest.fixture()
def cfg():
    return PickingConfig(detector="classical", circle_center=(W // 2, H // 2),
                         circle_radius=330)


def test_it_needs_no_model_and_names_itself(frame, cfg, pixel_map):
    detection = DetectorService().detect(frame, cfg, pixel_map)
    assert detection.counts == {"accepted": 1, "too_large": 1, "shape": 0,
                                "bubble": 0, "floater": 0, "crowded": 1}
    assert detection.classical and not detection.standin
    assert "classical detector" in detection.found
    assert "classical detector" in detection.summary
    assert len(detection.debris) == 1


def test_a_moved_size_window_keeps_what_the_detector_was(frame, cfg, pixel_map):
    service = DetectorService()
    detection = service.detect(frame, cfg, pixel_map)
    again = service.relabel(detection, cfg.model_copy(
        update={"cuboid_size_threshold": (10, 100)}))
    assert again.counts["accepted"] == 0 and again.counts["too_large"] == 1
    assert again.classical and len(again.debris) == 1


def test_without_a_pixel_map_it_says_why(frame, cfg):
    detection = DetectorService().detect(frame, cfg, None)
    assert not detection.classified and len(detection.df) == 0
    assert "no pixel map" in detection.summary


def test_large_pieces_and_debris_have_their_own_colors(frame, cfg, pixel_map):
    detection = DetectorService().detect(frame, cfg, pixel_map)
    items = overlays.items(frame.shape, cuboid_df=detection.df,
                           too_large=detection.too_large,
                           debris=detection.debris)
    colors = [item.color for item in items]
    assert colors.count(overlays.TOO_LARGE) == 1
    assert colors.count(overlays.DEBRIS) == 1


def test_the_model_is_still_asked_for_by_default(frame, pixel_map):
    with pytest.raises(RuntimeError, match="no detector loaded"):
        DetectorService().detect(frame, PickingConfig(), pixel_map)
