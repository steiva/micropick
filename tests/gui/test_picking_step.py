"""The Picking step (REDESIGN §6.5): the footer is the run's status.

The main window under --mock, on Auto pick's Picking step. The run itself
is scripted - a stand-in for `PickingSession` that hands back the events
the test gives it - so the footer can be followed through every state a
run goes through without a dish, a model and a calibrated tip.
"""

import os
import queue
import time

import pytest

pytest.importorskip("PySide6", reason="the gui extra is not installed")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication                       # noqa: E402

from micropick.config.labware import resolve_definition          # noqa: E402
from micropick.core.routine import Destination, Routine          # noqa: E402
from micropick.gui import tasks                                  # noqa: E402
from micropick.gui.app import Options                            # noqa: E402
from micropick.gui.pages import picking as picking_page          # noqa: E402
from micropick.gui.shell import MainWindow                       # noqa: E402
from micropick.workflows.picking import (PickEvent, PickView,    # noqa: E402
                                         RobotState)

PLATE = "corning_96_wellplate_360ul_flat"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class ScriptedRun:
    """What the page asks of a `PickingSession`, its steps given by the
    test: each `step()` waits for the next (state, status) put in
    `ScriptedRun.script`."""

    script: "queue.Queue" = None
    made: list = []

    def __init__(self, *_args, routine=None, **_kw):
        self.state = RobotState.IDLE
        self.shake_pending = False
        self.can_shake_now = True
        self.routine = _args[4] if len(_args) > 4 else routine
        ScriptedRun.made.append(self)

    def start(self):
        self.state = RobotState.DETECT_FLOATERS

    status = "Watching the dish settle."

    def resume(self):
        self.resumed = True

    def request_shake(self):
        self.shake_pending = True

    def close(self):
        pass

    @property
    def done(self):
        return self.state in (RobotState.COMPLETED, RobotState.CANCELED)

    @property
    def view(self):
        return PickView(live=True)

    def step(self, pause=None, stop=None):
        while True:
            if stop is not None and stop.is_set():
                self.state = RobotState.CANCELED
                return PickEvent(self.state, "canceled", "stopped", {},
                                 self.view, "Stopped.")
            try:
                state, status = self.script.get(timeout=0.02)
                break
            except queue.Empty:
                continue
        self.state = state
        return PickEvent(state, state.value, status, {}, self.view, status)


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("MICROPICK_ROOT", str(tmp_path))
    ScriptedRun.script = queue.Queue()
    ScriptedRun.made = []
    monkeypatch.setattr(picking_page, "PickingSession", ScriptedRun)
    # The mock profile has no pixel map, and the scripted run needs none.
    monkeypatch.setattr(picking_page.PixelMap, "from_config",
                        staticmethod(lambda _config: None))
    w = MainWindow(Options(mock=True))
    session = w.session
    session.probe_robot()
    session.new_run()
    session.load_labware(resolve_definition(PLATE), 5)
    _settle(app, w)
    definition = resolve_definition(PLATE)
    session.set_routine(Routine(Destination.from_definition(definition, 5),
                                {"A1": 1, "A2": 1}, name="test plate"))
    w.open_task("auto")
    w.show_step("picking")
    yield w
    session.request_stop()
    _until(app, lambda: not w.picking_page._running())
    session.shutdown()
    w.deleteLater()


def _robot_free(window):
    """No job holds the robot, and every jog panel knows it: the lease is
    let go on the worker's thread, a panel's busy only once its finish is
    delivered here, and a job given to a busy panel is refused."""
    panels = [getattr(p, "jog", None) for p in (*window.pages.values(),
                                                 *window.sheets.values())]
    return not window.session.robot_lease.busy and not any(
        j is not None and j.busy for j in panels)


def _settle(app, window, timeout_s=5.0):
    _until(app, lambda: _robot_free(window), timeout_s)


def _until(app, condition, timeout_s=5.0):
    end = time.monotonic() + timeout_s
    while not condition() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    return condition()


def _footer(window):
    footer = window.footer
    return footer.tag.text(), footer.sentence.text()


def _buttons(window):
    layout = window.footer._buttons
    return [layout.itemAt(i).widget().text() for i in range(layout.count())]


def _panel(window):
    """The run's buttons shown in the side panel."""
    page = window.picking_page
    return [b.text() for b in (page.start_button, page.pause_button,
                               page.stop_button) if b.isVisibleTo(page)]


def _ready(window, monkeypatch):
    """The steps before Picking done and the page's own set-up in place:
    what a tip calibration, a dish and a model would give."""
    real = tasks.step_state

    def step_state(session, task, step):
        state = real(session, task, step)
        if step == "picking":
            return tasks.StepState(state.done, None, state.optional)
        return state

    monkeypatch.setattr(tasks, "step_state", step_state)
    page = window.picking_page
    monkeypatch.setattr(page, "_run_problems", lambda: [])
    monkeypatch.setattr(page, "_confirm_start", lambda: True)
    window._refresh()
    # Shown, the page's panel reads the pose; Start waits for it.
    assert _until(QApplication.instance(), lambda: _robot_free(window))


def _start(app, window):
    assert _until(app, lambda: _robot_free(window))   # else Start is refused
    window.picking_page.start_button.click()
    assert _until(app, lambda: window.picking_page._running())


def _event(app, window, state, status):
    ScriptedRun.script.put((state, status))
    assert _until(app, lambda: _footer(window)[1] == status), _footer(window)


def test_not_ready_names_the_first_thing_missing(app, window):
    tag, sentence = _footer(window)
    assert tag == "NOT READY"
    assert sentence == window._need.text          # the banner's need
    assert _buttons(window) == ["Back"]
    assert _panel(window) == ["Start picking"]
    assert not window.picking_page.start_button.isEnabled()


def test_ready_offers_start(app, window, monkeypatch):
    _ready(window, monkeypatch)
    assert _footer(window)[0] == "READY"
    assert _buttons(window) == ["Back"]
    assert _panel(window) == ["Start picking"]
    assert window.picking_page.start_button.isEnabled()


def test_the_footer_follows_the_run(app, window, monkeypatch):
    alerts = []
    monkeypatch.setattr(QApplication, "alert",
                        staticmethod(lambda w, ms=0: alerts.append(w)))
    _ready(window, monkeypatch)
    _start(app, window)
    page = window.picking_page
    assert _footer(window)[0] == "PICKING"
    assert _panel(window) == ["Pause", "Stop run"]
    assert _buttons(window) == ["Back"]           # the run's are the panel's

    _event(app, window, RobotState.PICKUP_SAMPLE,
           "Well A1 of 2 · taking a cuboid")
    assert _footer(window)[0] == "PICKING"

    page.pause_button.click()
    app.processEvents()
    assert _footer(window)[0] == "PAUSED"
    assert _panel(window) == ["Resume", "Stop run"]
    assert page.pause_button.property("tone") == "warn"
    page.pause_button.click()
    app.processEvents()
    assert _footer(window)[0] == "PICKING"
    assert _panel(window) == ["Pause", "Stop run"]
    assert not alerts

    _event(app, window, RobotState.NEEDS_OPERATOR,
           "No cuboids found after 3 shakes. Add cuboids, or finish by hand.")
    assert _footer(window)[0] == "WAITING FOR YOU"
    assert _panel(window) == ["Resume", "Stop run"]
    assert alerts == [window]                  # the taskbar flashes, once
    page.pause_button.click()                  # Resume: out of the wait
    assert ScriptedRun.made[-1].resumed

    _event(app, window, RobotState.TRANSFER_TO_WELL,
           "Well A2 of 2 · putting the cuboid in")
    ScriptedRun.script.put((RobotState.COMPLETED,
                            "The plan is filled."))
    assert _until(app, lambda: not page._running())
    assert _footer(window) == ("DONE", "The plan is filled.")
    assert _buttons(window)[0] == "Back"


def test_stop_run_ends_it(app, window, monkeypatch):
    _ready(window, monkeypatch)
    _start(app, window)
    page = window.picking_page
    assert page.stop_button.text() == "Stop run"
    page.stop_button.click()
    assert _until(app, lambda: not page._running())
    tag, sentence = _footer(window)
    assert tag == "READY"
    assert sentence.startswith("Stopped.")


def test_camera_to_dish_center_waits_for_a_pause(app, window, monkeypatch):
    page = window.picking_page
    _ready(window, monkeypatch)
    _start(app, window)
    assert not page.center_button.isEnabled()
    assert page.center_button.text() == "Pause to move the camera"
    page.pause_button.click()
    app.processEvents()
    assert page.center_button.text() == "Camera to dish center"


def test_camera_to_dish_center_is_answered_in_a_toast(app, window):
    page = window.picking_page
    window.session.profile.positions[picking_page.DISH_POSITION] = (
        200.0, 150.0, 90.0)
    _settle(app, window)
    page._goto_dish()
    assert _until(app, lambda: window.toast.text()
                  == "Camera over the dish center.")
    assert window.toast.property("tone") == "answer"
    assert len(page.jog.position_lines) == 1


def test_camera_to_dish_center_comes_back_after_the_pose_is_read(
        app, window, robot_free):
    """Opening the page reads the pose, and the panel is busy meanwhile. The
    read takes no lease, so only its end tells the page that the button can
    be used: it stayed gray until Detect cuboids refreshed the page."""
    page = window.picking_page
    window.session.profile.positions[picking_page.DISH_POSITION] = (
        200.0, 150.0, 90.0)
    robot_free(window)
    page.jog.refresh_position()
    page._refresh()                            # as the page does when shown
    assert page.jog.job_pending
    assert not page.center_button.isEnabledTo(page)
    robot_free(window)
    assert page.center_button.isEnabledTo(page)


def test_and_list_names_the_wells():
    assert picking_page.and_list(["A7"]) == "A7"
    assert picking_page.and_list(["A7", "A18"]) == "A7 and A18"
    assert picking_page.and_list(["A1", "A2", "A3"]) == "A1, A2 and A3"
    assert picking_page.and_list([f"A{i}" for i in range(1, 11)], most=3) \
        == "A1, A2, A3 and 7 more"


def _filled(window, *wells):
    """What a run that put one cuboid in each of `wells` recorded."""
    for well in wells:
        window.session.routine.record(delivered=1, target=well)


def test_a_filled_plan_ends_on_picking_done(app, window, monkeypatch):
    """A large card over the page (#54): what went where, Choose plan."""
    _ready(window, monkeypatch)
    page = window.picking_page
    assert page.done_card.isHidden()               # no run yet
    _start(app, window)
    _filled(window, "A1", "A2")
    ScriptedRun.script.put((RobotState.COMPLETED, "The plan is filled."))
    assert _until(app, lambda: not page._running())
    assert page.done_card.isVisibleTo(page)
    assert page.done_title.text() == "Picking done"
    assert page.done_count.text() == "2 cuboids in 2 wells"
    assert page.choose_button.isVisibleTo(page)
    assert not page.finish_button.isVisibleTo(page)
    # The plan is done: it is not run again over a full plate.
    assert not page.start_button.isVisibleTo(page)
    page.close_button.click()
    assert page.done_card.isHidden()
    assert not page.start_button.isVisibleTo(page)


def test_choose_plan_opens_plan_with_the_same_plan_not_in_use(
        app, window, monkeypatch):
    _ready(window, monkeypatch)
    page = window.picking_page
    _start(app, window)
    _filled(window, "A1", "A2")
    ScriptedRun.script.put((RobotState.COMPLETED, "The plan is filled."))
    assert _until(app, lambda: not page._running())
    page.choose_button.click()
    app.processEvents()
    assert (window.task, window.step) == ("auto", "plan")
    assert window.session.routine is None          # not in use
    plan_page = window.current_page()
    assert plan_page.plan() == {"A1": 1, "A2": 1}
    assert plan_page.destination.slot == 5
    assert plan_page.use_button.text() == "Use this plan"
    assert plan_page.use_button.isEnabled()
    plan_page.use_button.click()
    routine = window.session.routine
    assert routine.plan == {"A1": 1, "A2": 1}
    assert routine.remaining("A1") == 1 and not routine.is_done()


def test_wells_left_empty_are_finished_by_hand_on_manual_work(
        app, window, monkeypatch):
    _ready(window, monkeypatch)
    page = window.picking_page
    _start(app, window)
    page.stop_button.click()
    assert _until(app, lambda: not page._running())
    assert page.done_card.isVisibleTo(page)
    assert page.done_title.text() == "Picking stopped"
    assert page.done_count.text() == "0 cuboids in 0 wells"
    assert page.unfilled_title.text() == "2 wells were not filled"
    assert page.unfilled_wells.text() == "A1 and A2."
    assert not page.choose_button.isVisibleTo(page)
    assert page.start_button.isVisibleTo(page)           # the plan is not done

    routine = window.session.routine
    page.finish_button.click()
    app.processEvents()
    assert (window.task, window.step) == ("manual", "work")
    assert window.current_page() is window.manual_page
    manual = window.manual_page
    assert window.session.routine is routine       # the plan carried over
    assert manual.dispense_card.is_open()
    assert manual.target.current() == 0            # In a well
    assert not manual.target_wells.isHidden()
    assert manual.target_wells.chosen()[-1] == "A1"


def test_the_start_question_is_short_and_start_is_the_default(app, window):
    """Two sentences, no run details, Enter starts (#53)."""
    box = window.picking_page._start_question()
    assert box.text() == "Start picking?"
    assert box.informativeText() == (
        "Dish and plate in place, lids off, picking settings checked.\n\n"
        "The robot starts moving on Start.")
    assert box.defaultButton().text() == "Start"
    box.deleteLater()


def test_without_a_shake_position_the_button_sets_it(app, window,
                                                     monkeypatch):
    page = window.picking_page
    _ready(window, monkeypatch)
    window.session.profile.forget("shake")
    page._refresh()
    assert page.shake_button.text() == "Set shake position"
    assert page.shake_button.isEnabled()
    page.shake_button.click()
    assert window.top.path[-1] == "Shake position"
    assert not window.position_sheet.isHidden()
    window.session.remember("shake", (200.0, 150.0, 60.0))
    page._refresh()
    assert page.shake_button.text() == "Shake the dish"


def test_liquid_in_tip_waits_for_a_pause_during_a_run(app, window,
                                                      monkeypatch):
    page = window.picking_page
    assert page.liquid_card.summary.text() == "Tip empty"
    assert not page.liquid_card.is_open()
    _ready(window, monkeypatch)
    _start(app, window)
    hold = page.liquid.run_hold
    assert hold.why() == "Pause to use the tip."
    page.liquid.refresh()
    assert page.liquid.aspirate_button.toolTip() == "Pause to use the tip."
    page.pause_button.click()
    assert _until(app, lambda: hold.why() == "")


def _typed_volume(page, ul):
    box = page.liquid
    page.liquid_card.set_open(True)
    box.change_button.click()
    box.volume.setValue(ul)


def test_leaving_with_a_value_not_saved_asks_and_save_saves_it(app, window,
                                                              monkeypatch):
    page = window.picking_page
    _ready(window, monkeypatch)
    _typed_volume(page, 33.0)
    window.show_step("plan")
    # Gone, and asked over what is shown next.
    question = window.unsaved_question
    assert question is not None and not question.isHidden()
    question.safe.click()                                  # Save
    assert window.unsaved_question is None
    assert window.session.profile.picking.tip_liquid_vol == 33.0
    assert page.liquid.change_box.isHidden()


def test_leaving_with_a_value_not_saved_and_discard_drops_it(app, window,
                                                             monkeypatch):
    page = window.picking_page
    _ready(window, monkeypatch)
    _typed_volume(page, 33.0)
    window.open_home()
    window.unsaved_question.destructive.click()            # Discard
    assert window.session.profile.picking.tip_liquid_vol == 20.0
    assert page.liquid.change_box.isHidden()


def test_leaving_with_nothing_typed_asks_nothing(app, window, monkeypatch):
    page = window.picking_page
    _ready(window, monkeypatch)
    page.liquid_card.set_open(True)
    page.liquid.change_button.click()                      # open, unchanged
    assert not page.liquid.change_box.isHidden()
    window.show_step("plan")
    assert window.unsaved_question is None
