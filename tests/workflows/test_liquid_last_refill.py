"""A refill draws no more than the wells still to do take."""
from __future__ import annotations

import threading

import pytest

from micropick.core.liquid import (Aspirate, BlowOut, Dispense, Group,
                                   Location, Program, aspirate_volume)
from micropick.hardware.mock import MockRobot
from micropick.workflows import liquid
from micropick.workflows.liquid import LiquidState, Plate, Stopped
from micropick.workflows.motion import Motion

WELLS = [f"A{n}" for n in range(1, 13)]
PLATES = {"5": Plate("5", "plate-id", "plate", [[w] for w in WELLS]),
          "3": Plate("3", "source-id", "res", [["A1"]])}
SOURCE = Location(kind="well", slot="3", load_name="res", well="A1")
STEPS = [Aspirate(volume_ul=200, location=SOURCE), Dispense(volume_ul=20)]


def _program(wells=WELLS) -> Program:
    return Program(groups=[Group(name="g", slot="5", load_name="plate",
                                 wells=wells, steps=STEPS)])


def _drawn(robot) -> list:
    return [c[3] for c in robot.calls if c[0] == "aspirate"]


@pytest.mark.parametrize("count, in_tip, drawn", [
    (12, 0, [200, 40]), (10, 0, [200]), (2, 0, [40]), (1, 0, [20]),
    (2, 10, [30]), (2, 40, [])])
def test_a_run_draws_what_its_wells_take(count, in_tip, drawn):
    robot, state = MockRobot(), LiquidState(in_tip=in_tip)
    program = _program(WELLS[:count])
    assert liquid.play(program, PLATES, in_tip) == ([], 0)
    liquid.run(Motion(robot), program, PLATES, {}, state)
    assert _drawn(robot) == drawn
    assert state.in_tip == 0


def test_carried_on_after_a_stop_it_counts_the_wells_not_done():
    robot, state, stop = MockRobot(), LiquidState(), threading.Event()
    with pytest.raises(Stopped):
        liquid.run(Motion(robot), _program(), PLATES, {}, state, stop=stop,
                   on_progress=lambda done, *_: done == 10 and stop.set())
    robot.calls.clear()
    stop.clear()
    liquid.run(Motion(robot), _program(), PLATES, {}, state, stop=stop)
    assert _drawn(robot) == [40]


def test_a_dispense_before_the_refill_is_done_already():
    steps = [Dispense(volume_ul=20), STEPS[0], Dispense(volume_ul=30)]
    assert aspirate_volume(steps[1], steps, 1, 0, 2) == 80
    assert aspirate_volume(steps[1], steps, 1, 0, 1) == 30


def test_dispensing_everything_still_draws_the_whole_volume():
    steps = [STEPS[0], Dispense(), BlowOut()]
    assert aspirate_volume(steps[0], steps, 0, 0, 1) == 200
