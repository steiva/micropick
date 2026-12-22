"""The shell (REDESIGN §4): Home and its task tiles, a task's steps under
the StepBar with Back and Next, the one banner naming a dimmed step's
first unmet need, and the breadcrumb."""

import os
import time

import pytest

pytest.importorskip("PySide6", reason="the gui extra is not installed")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton        # noqa: E402

from micropick.gui.app import Options                          # noqa: E402
from micropick.gui.shell import MainWindow                     # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("MICROPICK_ROOT", str(tmp_path))
    w = MainWindow(Options(mock=True))
    w.show()
    yield w
    w.hide()
    w.session.shutdown()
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
    end = time.monotonic() + timeout_s
    while not _robot_free(window) and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def _connect(app, window):
    window.session.probe_robot()
    window.session.new_run()
    _settle(app, window)


def test_the_window_opens_on_home_with_the_three_tasks(window):
    assert window.current_page() is window.home
    assert window.top.path == []
    tiles = window.home.tiles
    assert [tiles[t].title for t in ("auto", "manual", "liquid")] == [
        "Auto pick", "Manual pick", "Liquid"]
    assert tiles["auto"].text == ("Cuboids from a dish into a plate, by the "
                                  "robot, following your plan.")
    assert tiles["manual"].text == ("Move cuboids one at a time: you choose "
                                    "which and where.")
    assert tiles["liquid"].text == "Add or remove liquid in many wells at once."


def test_homes_tiles_sit_on_no_card_and_the_column_is_centered(app, window):
    home = window.home
    assert home.tile_row.parentWidget() is home.tasks_box
    assert home.tasks_box.objectName() != "card"
    # One size for every title on Home: the tiles' and the cards'.
    assert {t.name.objectName() for t in home.tiles.values()} == {
        home.robot_title.objectName()}
    window.resize(1600, 1200)
    window.show()
    app.processEvents()
    try:
        from PySide6.QtCore import QPoint
        column = home.holder.geometry()
        assert abs(column.center().x() - home.rect().center().x()) <= 2
        top = home.robot_box.mapTo(home, QPoint(0, 0)).y()
        bottom = home.below.mapTo(home, QPoint(0, home.below.height())).y()
        assert abs(top - (home.height() - bottom)) <= 2
    finally:
        window.hide()


def _chips(window):
    return [(chip.text(), chip.done) for chip in window.step_bar.chips]


@pytest.mark.parametrize("task, marked", [
    ("auto", ["Well center"]),
    ("manual", ["Well center", "Dish bottom"]),
    ("liquid", ["Well center"]),
])
def test_the_step_bar_marks_the_tasks_optional_steps(app, window, task,
                                                     marked):
    window.home.tiles[task].clicked.emit()
    assert [chip.text() for chip in window.step_bar.chips
            if chip.optional] == marked


def test_a_tile_opens_its_task_and_home_goes_back(app, window):
    window.home.tiles["auto"].clicked.emit()
    assert window.top.path == ["Auto pick"]
    assert [name for name, _done in _chips(window)] == [
        "Deck", "Tip", "Dish bottom", "Plan", "Well center", "Run"]
    assert window.step_bar.isVisible() and window.footer.isVisible()
    assert window.current_page() is window.labware_page
    window.top.home_clicked.emit()
    assert window.current_page() is window.home
    assert window.top.path == []
    assert not window.step_bar.isVisible()


def _banner(window):
    if not window.banner.isVisible():
        return None
    buttons = window.banner.findChildren(QPushButton)
    return window.banner.label.text(), [b for b in buttons if b.isVisible()]


def test_a_step_without_its_needs_is_dimmed_under_one_banner(app, window):
    window.home.tiles["auto"].clicked.emit()
    text, (go,) = _banner(window)
    assert text == "The robot is not connected."
    assert go.text() == "Go to Home"
    assert not window.labware_page.isEnabled()
    go.click()
    assert window.current_page() is window.home


def test_the_banner_names_only_the_first_need_and_goes_there(app, window):
    _connect(app, window)
    window.home.tiles["auto"].clicked.emit()
    assert _banner(window) is None                 # Deck needs the robot only
    assert window.labware_page.isEnabled()
    window.step_bar.clicked.emit(4)                # Picking: everything missing
    text, (go,) = _banner(window)
    assert text == "Check the deck first."
    go.click()
    assert window.current_page() is window.labware_page
    assert _banner(window) is None


def test_plans_banner_asks_for_a_plate_and_goes_to_deck(app, window):
    _connect(app, window)
    window.home.tiles["auto"].clicked.emit()
    window.step_bar.clicked.emit(3)                # Plan
    assert window.step == "plan"
    text, (go,) = _banner(window)
    assert (text, go.text()) == ("Put a plate on the deck first.",
                                 "Go to Deck")
    go.click()
    assert window.step == "deck"


def test_a_robot_setup_need_opens_its_page_and_its_crumb_comes_back(
        app, window):
    from micropick.config.labware import resolve_definition
    _connect(app, window)
    window.session.load_labware(
        resolve_definition("opentrons_96_tiprack_300ul"), 10)
    window.home.tiles["auto"].clicked.emit()       # opens on Tip
    assert window.step == "tip"
    text, (go,) = _banner(window)
    assert text == "Calibrate the camera first."
    go.click()
    sheet = window.calibration_sheet
    assert sheet.isVisible()
    assert sheet.title_label.text() == "Camera calibration"
    assert window.top.path == ["Auto pick", "Camera calibration"]
    window.top.crumb_clicked.emit(0)
    assert not sheet.isVisible()
    assert window.step == "tip"
    assert window.top.path == ["Auto pick"]


def _tip_calibrated(window):
    """A tip on, and the tip calibration measured on it in this robot
    session, as the pipette calibration leaves it."""
    from micropick.config.labware import LabwareDefinition
    from micropick.config.schema import PipetteOffset
    session = window.session
    rack = LabwareDefinition(load_name="opentrons_96_tiprack_300ul",
                             namespace="opentrons", version=1,
                             display_name="tips", ordering=[["A1"]], data={},
                             source="shared")
    session.load_labware(rack, 10)
    session.pick_up_tip(10, "A1")
    session.profile.calibration.pipette_offset = PipetteOffset(
        dx=0.0, dy=0.0, robot_session=session.run_state.run_id,
        tip_pickup=session.tip.pickup)
    session.profile_changed.emit(session.profile)


def test_next_is_enabled_when_the_step_is_done_and_marks_it(app, window):
    from micropick.config.labware import resolve_definition
    _connect(app, window)
    window.home.tiles["manual"].clicked.emit()
    assert window.step == "deck"
    assert not window.footer.next.isEnabled()      # nothing on the deck
    assert _chips(window)[0] == ("Deck", False)
    window.session.load_labware(
        resolve_definition("opentrons_96_tiprack_300ul"), 10)
    assert _chips(window)[0] == ("Deck", True)     # done without Next
    assert window.footer.next.isEnabled()
    window.footer.next.click()
    assert window.step == "tip"
    assert _chips(window)[0] == ("Deck", True)
    assert window.footer.next.isEnabled()          # passed with no tip on
    _tip_calibrated(window)
    assert _chips(window)[1] == ("Tip", True)
    assert window.footer.next.isEnabled()
    window.footer.back.click()
    assert window.step == "deck"
    window.footer.back.click()
    assert window.current_page() is window.home


def test_autos_well_center_shows_the_plates_with_no_plan(app, window):
    """Optional, so the task opens past it; not dimmed for lack of a plan."""
    _connect(app, window)
    _tip_calibrated(window)
    window.home.tiles["auto"].clicked.emit()
    window.step_bar.clicked.emit(4)                # Well center
    assert window.step == "well_center"
    assert window.current_page() is window.well_center_page
    app.processEvents()                            # Dish bottom's banner gone
    assert _banner(window) is None
    assert window.well_center_page.isEnabled()
    assert window.footer.next.isEnabled()          # optional


def test_switching_from_auto_to_manual_keeps_the_shared_steps(app, window):
    _connect(app, window)
    _tip_calibrated(window)                        # the rack on the deck first
    window.home.tiles["auto"].clicked.emit()
    assert window.step == "dish_bottom"            # the first not done
    window.session.confirm("dish_bottom")
    window.top.home_clicked.emit()
    window.home.tiles["manual"].clicked.emit()
    assert window.top.path == ["Manual pick"]
    assert window.step == "work"                   # Well center optional
    assert window.current_page() is window.manual_page
    assert _chips(window) == [("Deck", True), ("Tip", True),
                              ("Well center", False),
                              ("Dish bottom", True), ("Run", False)]
    assert window.footer.isVisible() and not window.footer.next.isVisible()


def test_manual_pick_opens_on_run_with_only_the_deck_and_the_tip(app, window):
    _connect(app, window)
    _tip_calibrated(window)
    window.home.tiles["manual"].clicked.emit()
    assert window.step == "work"
    assert [title for title, _done in _chips(window)] == [
        "Deck", "Tip", "Well center", "Dish bottom", "Run"]
    assert window.manual_page.isEnabled() and not window.dim.isVisible()


def test_manual_pick_reaches_run_by_next_with_no_tip_on(app, window):
    from micropick.config.labware import resolve_definition
    _connect(app, window)
    window.session.load_labware(
        resolve_definition("opentrons_96_tiprack_300ul"), 10)
    window.home.tiles["manual"].clicked.emit()
    assert window.step == "tip"
    for step in ("well_center", "dish_bottom", "work"):
        window.footer.next.click()
        assert window.step == step
    assert window.manual_page.isEnabled() and not window.dim.isVisible()


def test_next_passes_well_center_and_a_dimmed_dish_bottom(app, window):
    _connect(app, window)
    _tip_calibrated(window)
    window.open_task_step("manual", "well_center")
    window.footer.next.click()
    assert window.step == "dish_bottom"
    assert window.banner.label.text() == (
        "Set the position over the dish first.")
    assert not window.dish_bottom_page.isEnabled()
    window.footer.next.click()
    assert window.step == "work"


def test_liquid_opens_past_well_center_with_nothing_measured(app, window):
    from micropick.config.labware import resolve_definition
    _connect(app, window)
    _tip_calibrated(window)
    window.session.load_labware(
        resolve_definition("corning_96_wellplate_360ul_flat"), 5)
    window.home.tiles["liquid"].clicked.emit()
    assert window.step == "liquid_plan"
    window.step_bar.clicked.emit(2)                # Well center
    assert window.step == "well_center"
    assert window.footer.next.isEnabled()


def test_finish_by_hand_opens_run_with_the_robot_lost(app, window):
    from micropick.gui.session import RunState
    _connect(app, window)
    window.session._lose_run(RunState(), restarted=True)
    window.picking_page._finish_by_hand()
    assert (window.task, window.step) == ("manual", "work")


def test_no_profile_is_named_or_chosen(app, window):
    from PySide6.QtWidgets import QComboBox, QLabel
    assert window.session.profile is not None      # loaded by itself
    shown = [w for kind in (QLabel, QPushButton)
             for w in window.home.findChildren(kind) if w.isVisible()]
    assert not [w.text() for w in shown if "profile" in w.text().lower()]
    assert not [box for box in window.findChildren(QComboBox)
                if "profile" in box.objectName().lower()
                or type(box).__name__ == "_ProfileChooser"]


def test_a_page_asked_for_from_a_step_keeps_the_task(app, window):
    window.home.tiles["auto"].clicked.emit()
    window.step_bar.clicked.emit(4)                # Picking
    window.session.page_requested.emit("picking")
    assert window.step == "picking"                # not Dish bottom
    window.session.page_requested.emit("settings")
    assert window.top.path == ["Auto pick", "Settings"]
    assert window.settings_sheet.isVisible()
    window.session.page_requested.emit("labware")   # closes the sheet
    assert not window.settings_sheet.isVisible()
    assert window.step == "deck" and window.top.path == ["Auto pick"]


def test_dish_bottom_is_its_own_page_and_done_by_use_it_not_by_next(
        app, window):
    from datetime import datetime, timezone
    _connect(app, window)
    _tip_calibrated(window)
    window.session.profile.positions["observe"] = (200.0, 150.0, 120.0)
    window.session.profile.calibration.dish_bottom_set_at = datetime.now(
        timezone.utc)
    window.home.tiles["auto"].clicked.emit()       # opens on Dish bottom
    page = window.dish_bottom_page
    assert window.current_page() is page
    assert window.top.path == ["Auto pick"]
    assert not window.footer.next.isEnabled()
    page.use_button.click()
    assert window.footer.next.isEnabled()
    assert _chips(window)[2] == ("Dish bottom", True)


def test_dish_bottom_shows_the_z_a_raise_from_the_tip_step_ends_at(
        app, window, monkeypatch):
    """#56: Tip left while its raise is still going - Dish bottom, shown
    meanwhile, reads the pose again once the raise lets the robot go."""
    import threading
    from micropick.hardware.protocols import move_to, xyz
    _connect(app, window)
    session = window.session
    robot = session.robot
    move_to(robot, (100.0, 100.0, 70.0), force_direct=True)
    gate = threading.Event()

    def slow_raise(*, log=None):
        gate.wait(10)
        x, y, _z = xyz(robot)
        move_to(robot, (x, y, 118.0), force_direct=True)
        return 118.0

    monkeypatch.setattr(session.motion, "raise_tip", slow_raise)
    window.home.tiles["auto"].clicked.emit()
    window.step_bar.clicked.emit(1)                # Tip
    assert window.current_page() is window.tip_calibration_page
    _settle(app, window)        # its pose read, else leaving it raises nothing
    window.step_bar.clicked.emit(2)                # Dish bottom, mid-raise
    page = window.dish_bottom_page
    assert window.current_page() is page
    assert session.robot_lease.holder == "raising the tip"
    _settle_reads(app, page)
    gate.set()
    _settle(app, window)
    end = time.monotonic() + 5
    while page.z_readout.text() != "Z 118.00" and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    assert page.z_readout.text() == f"Z {float(xyz(robot)[2]):.2f}"
    assert page.z_readout.text() == "Z 118.00"


def _settle_reads(app, page, timeout_s=5.0):
    end = time.monotonic() + timeout_s
    while page.jog.busy and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def test_a_step_of_another_task_is_gone_as_the_task_changes(app, window,
                                                            monkeypatch):
    """Finish by hand goes from Auto's Run to Manual's: "picking" is no step
    of Manual, and a refresh during the change must not read it as one taken
    away, which opened the task again and again."""
    window.open_task_step("auto", "picking")
    shown = []
    show_step = window.show_step
    monkeypatch.setattr(window, "show_step",
                        lambda step: (shown.append(step), show_step(step)))
    window.session.task_requested.emit("manual", "work")
    app.processEvents()
    assert shown == ["work"]
    assert (window.task, window.step) == ("manual", "work")


def test_manual_picks_run_ends_with_finish_which_goes_home(app, window):
    _connect(app, window)
    window.open_task("manual")
    window.show_step("work")
    _settle(app, window)
    footer = window.footer
    assert footer.finish.isVisible() and footer.finish.text() == "Finish"
    assert footer.back.isVisible() and not footer.next.isVisible()
    # No status line: not a tag, not a sentence.
    assert not footer.tag.isVisible() and not footer.sentence.isVisible()
    footer.finish.click()
    assert window.current_page() is window.home
    assert window.task is None


def test_finish_is_manual_picks_run_only(app, window):
    _connect(app, window)
    window.open_task("manual")
    window.show_step("deck")
    assert not window.footer.finish.isVisible()
    window.open_task("liquid")
    window.show_step("run")
    assert not window.footer.finish.isVisible()


def test_back_from_manual_picks_run_goes_to_the_step_before(app, window):
    _connect(app, window)
    window.open_task("manual")
    window.show_step("work")
    _settle(app, window)
    steps = window._steps
    window.footer.back.click()
    assert window.step == steps[steps.index("work") - 1]


def test_an_exception_in_a_slot_is_logged_and_said(app, window, until):
    """PySide hands it to the excepthook: in the log, and a red toast, not
    a button that seemed to do nothing (GUI-09). Said once in 5 s."""
    from PySide6.QtCore import QTimer
    from micropick.gui import shell

    lines = []
    window.log_bridge.record.connect(lines.append)

    def fails():
        raise ZeroDivisionError("a slot failed")

    QTimer.singleShot(0, fails)
    until(lambda: any("uncaught ZeroDivisionError" in line
                      for line in lines), what="the failure logged")
    assert window.toast.text() == shell.UNCAUGHT_TEXT
    window.say("Something else.")
    QTimer.singleShot(0, fails)
    until(lambda: sum("uncaught" in line for line in lines) == 2,
          what="the second failure logged")
    assert window.toast.text() == "Something else."


@pytest.fixture
def unreadable(app, tmp_path, monkeypatch):
    """A window started on a profile whose positions.json is `[]`."""
    from micropick.config import store
    monkeypatch.setenv("MICROPICK_ROOT", str(tmp_path))
    profile = store.create_profile("bench")
    (profile.path / store.POSITIONS_FILE).write_text("[]", encoding="utf-8")
    w = MainWindow(Options(mock=True, profile="bench"))
    w.show()
    yield w
    w.hide()
    w.session.shutdown()
    w.deleteLater()


def test_no_task_opens_without_a_profile(app, unreadable):
    """The file is named on Home, nothing opens, and the way on is there
    (GUI-13)."""
    window = unreadable
    home = window.home
    assert window.session.profile is None
    assert home.profile_banner.isVisible()
    assert "positions.json" in home.profile_banner.label.text()
    # Itself, not only for want of a robot as the cards under it are.
    assert not home.tile_row.isEnabledTo(home.below)
    assert not home.setup_card.isEnabledTo(home.below)
    assert home.empty_button.isEnabled() and home.report_button.isEnabled()
    window.open_task("auto")
    assert window.current_page() is home
    assert window.toast.text() == "The setup could not be read. See Home."


def test_start_with_an_empty_setup_keeps_the_old_one_zipped(app, unreadable):
    window = unreadable
    home = window.home
    folder = window.session.profile_problem_dir
    home.empty_button.click()
    assert window.session.profile is not None
    assert window.session.profile.name == "bench"
    assert not home.profile_banner.isVisible()
    assert home.setup_card.isEnabledTo(home.below)
    assert home.tile_row.isEnabledTo(home.below)
    assert list(folder.parent.glob("bench-*.zip"))
