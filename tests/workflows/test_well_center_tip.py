"""A measured well center with another tip (`well_center.for_tip`), and the
measured heights of a liquid step's Top and Middle."""

import pytest

from micropick.config import store
from micropick.config.schema import CenterTip, PipetteOffset, WellCenter
from micropick.core.liquid import BlowOut, Group, Location, MoveTo
from micropick.core.liquid_plan import (Height, LiquidPlan, MixStep, Place,
                                        compile_step)
from micropick.hardware.mock import MockRobot
from micropick.workflows import liquid
from micropick.workflows.liquid import LiquidState, Plate
from micropick.workflows.motion import Motion
from micropick.workflows.well_center import adjusted_to, for_tip


def tip(pickup="p1", dx=None, dy=None):
    return CenterTip(robot_session="s1", tip_pickup=pickup, dx=dx, dy=dy)


def center(measured_with):
    return WellCenter(slot=5, load_name="plate", offset=(1.0, -0.5, -0.8),
                      tip=measured_with)


def test_another_tip_shifts_x_and_y_by_the_difference():
    got = for_tip(center(tip(dx=16.6, dy=60.4)), tip("p2", 16.3, 61.4))
    assert tuple(got.offset) == pytest.approx((0.7, 0.5, -0.8))


@pytest.mark.parametrize("then, now, adjusted", [
    (tip(), tip(), True),                              # the same tip
    (tip(dx=16.6, dy=60.4), None, True),               # no tip on
    (tip(dx=16.6, dy=60.4), tip("p2"), False),
    (tip(), tip("p2", 16.3, 61.4), False),
    (None, tip("p2", 16.3, 61.4), False),              # an older record
])
def test_with_nothing_to_go_by_it_stays(then, now, adjusted):
    measured = center(then)
    assert for_tip(measured, now) is measured
    assert adjusted_to(measured, now) is adjusted


def test_a_tip_calibrated_after_the_plate_is_filled_in(tmp_path, monkeypatch):
    monkeypatch.setenv("MICROPICK_ROOT", str(tmp_path))
    profile = store.create_profile("bench")
    profile.deck.well_centers = [center(tip())]
    profile.set_pipette_offset(PipetteOffset(dx=16.6, dy=60.4, tip_pickup="p1",
                                             robot_session="s1"))
    profile.set_pipette_offset(PipetteOffset(dx=16.3, dy=61.4, tip_pickup="p2",
                                             robot_session="s1"))
    kept = store.load_profile("bench").deck.well_centers[0].tip
    assert (kept.dx, kept.dy) == (16.6, 60.4)


def plate(rim, depth=10.0, drawn=10.0):
    return Plate("5", "plate-id", "plate", [["A1"]], center=(0.7, -0.5, rim),
                 depth=depth, drawn_depth=drawn)


GROUP = Group(name="g", slot="5", load_name="plate", wells=["A1"])


@pytest.mark.parametrize("level, z", [("top", 0.2), ("center", -3.8)])
def test_top_and_middle_are_from_the_measured_rim(level, z):
    robot = MockRobot()
    step = MoveTo(location=Location(level=level, offset=[0, 0, 1.0]))
    liquid.do_step(Motion(robot), step, GROUP, "A1",
                   {"5": plate(-0.8, depth=10.0 if level == "top" else 8.0)},
                   {}, LiquidState())
    assert robot.calls[-1] == ("move_to_well", "plate-id", "A1", "top")
    assert robot.well_offset == pytest.approx((0.7, -0.5, z))


@pytest.mark.parametrize("rim", [-0.8, 0.8])
def test_after_a_blow_out_the_top_is_the_same_place(rim):
    """The tip is left at the robot's top or the rim, the higher one; going
    to "here" from there adds the rim once."""
    robot, state, plates = MockRobot(), LiquidState(), {"5": plate(rim)}
    liquid.do_step(Motion(robot), BlowOut(location=Location()), GROUP, "A1",
                   plates, {}, state)
    assert robot.well_offset == pytest.approx((0.7, -0.5, max(0.0, rim)))
    where = liquid._well_target(Location(kind="here"), GROUP, "A1", plates,
                                state)
    assert where[3] == pytest.approx(robot.well_offset)


@pytest.mark.parametrize("offset, level, z", [
    (-9.0, "top", -9.0),              # over the drawing's bottom
    (-9.5, "measured_bottom", 0.5),   # under it, over the measured one
    (-10.5, "top", -10.5),            # under both: the robot refuses it
])
def test_under_the_drawings_bottom_goes_by_the_measured_one(offset, level, z):
    plan = LiquidPlan(steps=[MixStep(
        wells=Place(slot="5", load_name="plate", wells=["A1"]),
        at=Height(ref="top", offset_mm=offset))])
    at = compile_step(plan, 0, {"5": plate(-0.8)}).groups[0].steps[0].location
    assert (at.level, at.offset[2]) == (level, pytest.approx(z))
