"""Running a liquid handling program on the mock robot."""
from __future__ import annotations

import threading

import pytest

from micropick.core.liquid import (Aspirate, BlowOut, Dispense, Group,
                                   Location, Mix, MoveTo, Pause, Program)
from micropick.hardware.mock import MockRobot
from micropick.workflows import liquid
from micropick.workflows.liquid import LiquidState, Plate, Stopped
from micropick.workflows.motion import Motion

PLATE = Plate("5", "plate-id", "plate", [["A1", "B1"], ["A2", "B2"]])
RESERVOIR = Plate("2", "res-id", "res", [["A1"]])
PLATES = {"5": PLATE, "2": RESERVOIR}
POSITIONS = {"waste": (200.0, 100.0, 50.0)}
WASTE = Location(kind="well", slot="2", load_name="res", well="A1")


def _program(steps, wells=("A1", "A2")) -> Program:
    return Program(groups=[Group(name="g", slot="5", load_name="plate",
                                 wells=list(wells), steps=steps)])


def _liquid_calls(robot):
    return [c for c in robot.calls if c[0] != "retract_axis"]


def test_every_well_gets_the_whole_chain_before_the_next():
    robot, state = MockRobot(), LiquidState()
    motion = Motion(robot)
    program = _program([Aspirate(volume_ul=20),
                        Dispense(location=WASTE)])
    liquid.run(motion, program, PLATES, POSITIONS, state)
    # In a well the robot's well-based commands take the tip there
    # themselves: no move before them, and no retract between them.
    assert _liquid_calls(robot) == [
        ("aspirate", "plate-id", "A1", 20.0, 50.0),
        ("dispense", "res-id", "A1", 20.0, 50.0),
        ("aspirate", "plate-id", "A2", 20.0, 50.0),
        ("dispense", "res-id", "A1", 20.0, 50.0)]
    assert state.done == [(0, "A1"), (0, "A2")]
    assert state.in_tip == 0.0
    # Once to learn the top before the first well, once at the end.
    assert robot.calls.count(("retract_axis", "leftZ")) == 2
    assert robot.calls[-1] == ("retract_axis", "leftZ")


def test_the_same_place_and_here_do_not_move():
    robot = MockRobot()
    motion = Motion(robot)
    program = _program([Aspirate(volume_ul=10), Mix(cycles=2, volume_ul=5),
                        BlowOut(), Dispense(location=Location(kind="here"))],
                       wells=["A1"])
    liquid.run(motion, program, PLATES, POSITIONS, LiquidState())
    # One move only: after the blow out, straight up to the well's top for
    # the shake, which a well-based aspirate would otherwise go up for and
    # come back down from.
    assert [c for c in robot.calls if c[0] == "move_to_well"] == [
        ("move_to_well", "plate-id", "A1", "top")]
    # The blow out is in the well, so it is the well-based one and the
    # shake that prepares the plunger.
    assert [c[0] for c in _liquid_calls(robot)] == [
        "aspirate", "aspirate", "dispense", "aspirate", "dispense",
        "blow_out", "move_to_well", "prepare_to_aspirate", "aspirate",
        "dispense"]


def test_an_older_program_with_a_slow_lift_runs_with_one_slow_move():
    older = {"action": "aspirate", "volume_ul": 20, "lift_steps": 4,
             "lift_step_mm": 0.1, "lift_pause_s": 0.2,
             "location": {"kind": "this_well", "level": "measured_bottom",
                          "offset": [0, 0, 2.5]}}
    measured = Plate("5", "plate-id", "plate", [["A1", "B1"], ["A2", "B2"]],
                     center=(0.0, 0.0, 0.0), depth=10.0)
    robot = MockRobot()
    liquid.run(Motion(robot), _program([Aspirate.model_validate(older)],
                                       wells=["A1"]),
               {"5": measured}, POSITIONS, LiquidState())
    assert len([c for c in robot.calls if c[0] == "move_with_speed"]) == 1
    assert not [c for c in robot.calls if c[0] == "move_relative"]


def test_an_older_program_without_a_slow_lift_has_none():
    older = {"action": "aspirate", "lift_steps": 0, "lift_step_mm": 0.1,
             "lift_pause_s": 0.2}
    assert not Aspirate.model_validate(older).slow_rise


def test_a_point_is_reached_with_its_offset():
    robot = MockRobot()
    motion = Motion(robot)
    program = _program([MoveTo(location=Location(kind="point", point="waste",
                                                 offset=[1, 2, 3]))],
                       wells=["A1"])
    state = LiquidState()
    liquid.run(motion, program, PLATES, POSITIONS, state)
    assert (201.0, 102.0, 53.0) in [tuple(round(v) for v in p)
                                    for p in robot.log]


def test_a_stop_keeps_the_place_and_continue_does_not_repeat_a_step():
    robot, state = MockRobot(), LiquidState()
    motion = Motion(robot)
    stop = threading.Event()
    calls = []

    def log(text):
        calls.append(text)
        if text.startswith("aspirate") and len(
                [c for c in calls if c.startswith("aspirate")]) == 1:
            stop.set()

    program = _program([Aspirate(volume_ul=20), Dispense(location=WASTE)])
    with pytest.raises(Stopped):
        liquid.run(motion, program, PLATES, POSITIONS, state, stop=stop, log=log)
    assert state.in_tip == 20.0
    assert state.done == []
    assert state.resume == {(0, "A1"): 1}

    robot.calls.clear()
    stop.clear()
    liquid.run(motion, program, PLATES, POSITIONS, state, stop=stop)
    aspirates = [c for c in robot.calls if c[0] == "aspirate"]
    # A1's aspirate is not done again; only A2's.
    assert len(aspirates) == 1
    assert state.done == [(0, "A1"), (0, "A2")]


def test_here_after_a_stop_goes_back_first():
    robot, state = MockRobot(), LiquidState()
    motion = Motion(robot)
    stop = threading.Event()
    program = _program([Aspirate(volume_ul=20),
                        Dispense(location=Location(kind="here"))],
                       wells=["A1"])

    def log(text):
        if text.startswith("aspirate"):
            stop.set()

    with pytest.raises(Stopped):
        liquid.run(motion, program, PLATES, POSITIONS, state, stop=stop, log=log)
    robot.calls.clear()
    stop.clear()
    liquid.run(motion, program, PLATES, POSITIONS, state)
    assert _liquid_calls(robot) == [("move_to_well", "plate-id", "A1", "top"),
                                    ("dispense_in_place", 20.0, 50.0)]


def test_a_pause_step_holds_the_run_until_continue():
    robot, state = MockRobot(), LiquidState()
    motion = Motion(robot)
    pause, said = threading.Event(), []

    def paused(message):
        said.append(message)
        pause.clear()                   # the operator presses Continue

    program = _program([Pause(message="look"), Aspirate(volume_ul=5)],
                       wells=["A1"])
    liquid.run(motion, program, PLATES, POSITIONS, state, pause=pause,
               on_paused=paused)
    assert said == ["look"]
    assert state.done == [(0, "A1")]


def test_a_pause_sleeps_rather_than_spins():
    """`pause.wait` returns at once while the pause is set; a gate that
    looped on it held the GIL and the window crawled."""
    polls = []

    class Counting(threading.Event):
        def is_set(self):
            polls.append(1)
            return super().is_set()

    pause = Counting()
    pause.set()
    threading.Timer(0.3, pause.clear).start()
    liquid.gate(pause, threading.Event())
    assert len(polls) < 100                 # ~6 at 50 ms a poll


def test_problems_name_what_is_missing():
    program = Program(groups=[
        Group(name="g", slot="7", load_name="plate", wells=["A1"],
              steps=[Aspirate()]),
        Group(name="h", slot="5", load_name="plate", wells=["Z9"],
              steps=[MoveTo(location=Location(kind="point", point="nowhere")),
                     MoveTo(location=Location(kind="well", slot="2",
                                              load_name="other", well="A1"))]),
    ])
    found = "\n".join(liquid.problems(program, PLATES, POSITIONS))
    assert "slot 7 holds nothing" in found
    assert "no well Z9" in found
    assert "no saved point 'nowhere'" in found
    assert "holds res, not other" in found
    assert liquid.problems(Program(), PLATES, POSITIONS)


def test_problems_catch_a_dispense_of_more_than_the_tip_holds():
    program = _program([Aspirate(volume_ul=10, refill=False),
                        Dispense(volume_ul=15)])
    found = liquid.problems(program, PLATES, POSITIONS)
    assert any("dispenses 15 µl" in p for p in found)
    ok = _program([Aspirate(volume_ul=10), Dispense()])
    ok.trash = WASTE
    assert liquid.problems(ok, PLATES, POSITIONS) == []


def test_a_run_needs_a_trash_and_a_tried_step_does_not():
    program = _program([Aspirate(volume_ul=10), Dispense()])
    assert any("no trash" in p
               for p in liquid.problems(program, PLATES, POSITIONS))
    assert liquid.problems(program, PLATES, POSITIONS, trash=False) == []
    program.trash = Location(kind="well", slot="7", load_name="res", well="A1")
    assert liquid.problems(program, PLATES, POSITIONS) == [
        "trash: slot 7 holds nothing now; load res there on the Deck "
        "step."]
    program.trash = Location(kind="point", point="waste")
    assert liquid.problems(program, PLATES, POSITIONS) == []
    assert "waste" in liquid.points_used(program)    # its reach is checked
    program.trash = WASTE
    assert "2" in liquid.slots_used(program)         # and its slot's deck


def test_a_trash_empties_what_the_tip_held_before_the_first_well():
    """Played through from an empty tip, so a run that starts with a
    dispense of what an earlier run left is refused on paper."""
    program = _program([Dispense(volume_ul=20, location=WASTE)])
    program.trash = WASTE
    found = liquid.problems(program, PLATES, POSITIONS, in_tip=50.0)
    assert any("dispenses 20 µl" in p for p in found)


def test_start_blows_out_over_the_trash_first_and_continue_does_not():
    robot, state = MockRobot(), LiquidState()
    motion = Motion(robot)
    state.in_tip = 30.0                        # left by a step tried earlier
    program = _program([Aspirate(volume_ul=20), Dispense(location=WASTE)],
                       wells=["A1"])
    program.trash = WASTE
    liquid.run(motion, program, PLATES, POSITIONS, state, clear_first=True)
    calls = _liquid_calls(robot)
    assert calls[0][:3] == ("blow_out", "res-id", "A1")
    assert ("aspirate", "plate-id", "A1", 20.0, 50.0) in calls
    assert state.in_tip == 0.0

    robot, state = MockRobot(), LiquidState()

    motion = Motion(robot)
    liquid.run(motion, program, PLATES, POSITIONS, state)
    assert not any(c[0] == "blow_out" for c in _liquid_calls(robot))


def test_slots_and_points_used():
    program = _program([Dispense(location=WASTE),
                        MoveTo(location=Location(kind="point", point="waste"))])
    assert liquid.slots_used(program) == {"5", "2"}
    assert liquid.points_used(program) == {"waste"}


def test_a_blow_out_away_from_a_well_prepares_the_plunger():
    robot = MockRobot()
    motion = Motion(robot)
    program = _program([MoveTo(location=Location(kind="point", point="waste")),
                        BlowOut(location=Location(kind="here")),
                        Aspirate(volume_ul=5)], wells=["A1"])
    liquid.run(motion, program, PLATES, POSITIONS, LiquidState())
    names = [c[0] for c in robot.calls]
    at = names.index("blow_out_in_place")
    assert names[at + 1] == "prepare_to_aspirate"


def _two_groups() -> Program:
    return Program(trash=WASTE, groups=[
        Group(name="g", slot="5", load_name="plate", wells=["A1", "A2"],
              steps=[Aspirate(volume_ul=10), Dispense(location=WASTE)]),
        Group(name="h", slot="5", load_name="plate", wells=["B1"],
              steps=[Aspirate(volume_ul=5), Dispense(location=WASTE)])])


def test_only_one_group_runs_its_wells_and_keeps_its_index():
    robot, state = MockRobot(), LiquidState()
    progress = []
    liquid.run(Motion(robot), _two_groups(), PLATES, POSITIONS, state,
               groups=[1], on_progress=lambda *a: progress.append(a))
    assert [c for c in _liquid_calls(robot) if c[0] == "aspirate"] == [
        ("aspirate", "plate-id", "B1", 5.0, 50.0)]
    assert state.done == [(1, "B1")]
    assert progress == [(1, 1, 1, "B1")]


def test_all_groups_run_when_none_is_chosen():
    state = LiquidState()
    liquid.run(Motion(MockRobot()), _two_groups(), PLATES, POSITIONS, state,
               groups=None)
    assert state.done == [(0, "A1"), (0, "A2"), (1, "B1")]
    assert [gi for gi, _g, _w in liquid.plan(_two_groups(), PLATES,
                                             groups=[0])] == [0, 0]


def test_problems_of_a_group_that_does_not_run_do_not_count():
    program = _two_groups()
    program.groups[0].wells = ["Z9"]
    assert liquid.problems(program, PLATES, POSITIONS)
    assert liquid.problems(program, PLATES, POSITIONS, groups=[1]) == []
    assert liquid.problems(program, PLATES, POSITIONS, groups=[]) == [
        "no group chosen to run."]


# ---------------------------------------------------------------------------
# what the run says
# ---------------------------------------------------------------------------

def test_the_run_says_a_sentence_per_state():
    """`LiquidState.status`, and `on_status` as it changes: the trash, the
    group, well and what happens to it, why it waits, the end."""
    pause, said = threading.Event(), []

    def paused(_message):
        pause.clear()                   # the operator presses Resume

    program = Program(trash=WASTE, groups=[
        Group(name="Wash", slot="5", load_name="plate", wells=["A1", "A2"],
              pause_after_first=True,
              steps=[Aspirate(volume_ul=20), Mix(cycles=2, volume_ul=10),
                     Dispense(location=WASTE),
                     Pause(message="look at the well")])])
    state = LiquidState()
    liquid.run(Motion(MockRobot()), program, PLATES, POSITIONS, state,
               pause=pause, on_paused=paused, on_status=said.append,
               clear_first=True)
    assert said[:6] == [
        "Blowing out the tip over the trash.",
        "Wash · A1 · aspirating 20 µl",
        "Wash · A1 · mixing 2× 10 µl",
        "Wash · A1 · dispensing all",
        "Look at the well",
        "Check A1, the first well of Wash, then press Resume.",
    ]
    assert "Wash · A2 · aspirating 20 µl" in said
    assert said[-1] == state.status == "All 2 wells done."
    for text in said:
        assert text[0].isupper(), text


def test_a_stopped_run_says_so():
    stop = threading.Event()
    state = LiquidState()

    def well(_gi, _well):
        stop.set()

    with pytest.raises(Stopped):
        liquid.run(Motion(MockRobot()), _program([Aspirate(volume_ul=5)]),
                   PLATES, POSITIONS, state, stop=stop, on_well=well)
    assert state.status == "Stopped."


def test_step_words():
    words = liquid.step_words
    assert words(Dispense(volume_ul=5, location=WASTE)) == "dispensing 5 µl"
    assert words(Dispense(auto_empty=True, location=WASTE)) == \
        "emptying the tip"
    assert words(BlowOut(location=WASTE)) == "blowing out"
    assert words(MoveTo(location=WASTE)) == "moving"


def test_the_plunger_is_prepared_before_the_shake():
    """Else the robot prepares it over the drawing's center, a step aside."""
    robot = MockRobot()
    liquid.run(Motion(robot), _program([Aspirate(volume_ul=10), BlowOut()],
                                       wells=["A1"]), PLATES,
               POSITIONS, LiquidState())
    names = [c[0] for c in robot.calls]
    at = names.index("blow_out")
    assert names[at:at + 5] == ["blow_out", "move_to_well",
                                "prepare_to_aspirate", "aspirate", "dispense"]
