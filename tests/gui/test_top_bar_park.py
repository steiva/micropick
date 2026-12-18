"""Park from the top bar: refuses while busy, and moves the head to the
back right at the travel height - no home - through the shown page's jog
panel or on its own. Stop, its hold, and closing the window."""

import os
import time

import pytest

pytest.importorskip("PySide6", reason="the gui extra is not installed")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox          # noqa: E402

from micropick.gui.app import Options                            # noqa: E402
from micropick.gui.shell import MainWindow                       # noqa: E402
from micropick.gui.theme import SIZES                            # noqa: E402

YES, NO = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("MICROPICK_ROOT", str(tmp_path))
    w = MainWindow(Options(mock=True))
    yield w
    w.session.shutdown()
    w.deleteLater()


def _settle(app, window, timeout_s=5.0):
    end = time.monotonic() + timeout_s
    while window._robot_busy() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def _homes(window):
    return [c for c in window.session.robot.calls if c[0] == "home_robot"]


def _connect(app, window):
    window.session.probe_robot()
    window.session.new_run()
    _settle(app, window)
    assert window.top.park.isEnabled()


def test_the_toast_is_at_the_windows_bottom_left(app, window):
    window.resize(1200, 800)
    window.say("Parked.")
    place = window.toast.geometry()
    assert place.left() < 40
    assert window.height() - SIZES["footer"] <= place.top()
    assert place.bottom() < window.height()
    assert window.toast.property("tone") == "answer"


def test_the_status_pill_says_no_message(app, window):
    window.refuse("Robot busy.")
    assert not window.top.status.isVisibleTo(window.top)


def test_off_until_connected(app, window):
    assert not window.top.park.isEnabled()
    _connect(app, window)


@pytest.mark.parametrize("page", ["home", "manual"])
def test_parks_without_homing_from_any_page(app, window, page):
    from micropick.hardware.protocols import xyz
    from micropick.workflows.motion import PARK_XY
    _connect(app, window)
    window.show()
    window.show_page(page)
    robot = window.session.robot
    x, y, _ = xyz(robot)
    robot.move_to_coordinates((x, y, 20.0))       # the tip down low
    homes = len(_homes(window))
    retracts = robot.calls.count(("retract_axis", "leftZ"))
    window.top.park.click()
    _settle(app, window)
    assert len(_homes(window)) == homes
    assert robot.calls.count(("retract_axis", "leftZ")) == retracts + 1
    px, py, pz = xyz(robot)
    assert (px, py) == pytest.approx(PARK_XY, abs=0.05)
    assert pz == pytest.approx(window.session.motion.travel_z, abs=0.05)
    # At the travel height already: no retract, one move.
    window.top.park.click()
    _settle(app, window)
    assert robot.calls.count(("retract_axis", "leftZ")) == retracts + 1
    window.hide()


@pytest.mark.parametrize("page", ["home", "manual"])
def test_it_says_parked_on_every_page(app, window, robot_free, page):
    """After a home the head is a few millimeters from where Park leaves it:
    the answer is what shows that it did something."""
    _connect(app, window)
    window.show()
    window.show_page(page)
    robot_free(window)
    window.top.park.click()
    robot_free(window)
    app.processEvents()
    assert window.toast.text() == "Parked."
    assert window.toast.property("tone") == "answer"
    window.hide()


def test_refused_while_a_jog_panel_is_busy(app, window, monkeypatch):
    _connect(app, window)
    robot = window.session.robot
    before = list(robot.calls)
    # What a jog step holds while it moves, on whichever page.
    lease = window.session.robot_lease.claim("moving the robot")
    try:
        window._park()
        assert robot.calls == before
        assert "busy" in window.toast.text()
        assert window.toast.property("tone") == "refusal"
        assert not window.top.park.isEnabled()
    finally:
        lease.release()


def test_a_second_stop_holds_the_robot_and_keeps_its_session(app, window,
                                                             monkeypatch):
    from micropick.gui.workers import Worker
    from opentrons_api.ot2_api import RobotHeld

    _connect(app, window)
    session = window.session
    robot, run = session.robot, session.run_state
    shown = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: shown.append(
        box.text()) or 0)

    def job():
        # A job that does not listen to Stop: only the hold ends it.
        while True:
            robot.move_relative("x", 0.1)
            time.sleep(0.01)

    worker = Worker(job, what="moving")
    failures = []
    worker.failed.connect(failures.append)
    worker.start()
    window._stop()
    window._stop()
    assert shown == ["Robot held."]
    assert session.robot_held
    end = time.monotonic() + 5
    while (worker.running or session.robot_held) and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    assert failures and "Stop was pressed twice" in failures[0]
    assert not session.robot_held                  # let go once it stopped
    assert session.robot is robot and session.run_state is run
    robot.move_relative("x", 0.1)                  # moves again
    robot.hold.set()
    with pytest.raises(RobotHeld):
        robot.move_relative("x", 0.1)
    robot.hold.clear()


def test_closing_during_a_run_asks_and_stays_open_until_it_has_stopped(
        app, window, monkeypatch):
    from PySide6.QtGui import QCloseEvent
    from micropick.gui import shell
    _connect(app, window)
    monkeypatch.setattr(shell, "CLOSE_WAIT_S", 0.2)
    stops = []
    window.session.stop_requested.connect(lambda: stops.append(1))
    lease = window.session.robot_lease.claim("pipette calibration", run=True)
    robot = window.session.robot
    try:
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: NO)
        event = QCloseEvent()
        window.closeEvent(event)
        assert not event.isAccepted()
        assert window.session.robot is not None and stops == []
        # Yes: the run is told to stop, but does not in time - the pipette
        # calibration hears Stop only in its touch-up. Asked whether to close
        # anyway, No: the window stays, the robot session with it, and
        # nothing is sent into the run.
        answers = [YES, NO]
        monkeypatch.setattr(QMessageBox, "question",
                            lambda *a, **k: answers.pop(0))
        before = robot.calls.count(("retract_axis", "leftZ"))
        event = QCloseEvent()
        window.closeEvent(event)
        assert stops == [1]
        assert not event.isAccepted()
        assert window.session.robot is robot
        assert robot.calls.count(("retract_axis", "leftZ")) == before
        assert "still" in window.toast.text()
    finally:
        lease.release()
    # Stopped: now it closes, and parks the axis.
    window.closeEvent(QCloseEvent())
    assert window.session.robot is None
    assert robot.calls.count(("retract_axis", "leftZ")) == before + 1


def test_closing_after_a_short_job_parks_the_axis(app, window):
    from PySide6.QtGui import QCloseEvent
    _connect(app, window)
    robot = window.session.robot
    before = robot.calls.count(("retract_axis", "leftZ"))
    window.closeEvent(QCloseEvent())
    assert robot.calls.count(("retract_axis", "leftZ")) == before + 1


def test_a_second_close_while_the_first_waits_does_not_shut_down_twice(
        app, window):
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QCloseEvent
    _connect(app, window)
    robot = window.session.robot
    before = robot.calls.count(("retract_axis", "leftZ"))
    shutdowns = []
    real = window.session.shutdown
    window.session.shutdown = lambda: (shutdowns.append(1), real())
    lease = window.session.robot_lease.claim("Home")   # a short job
    second = []
    QTimer.singleShot(50, lambda: second.append(
        window.closeEvent(QCloseEvent())))
    QTimer.singleShot(150, lease.release)
    window.closeEvent(QCloseEvent())
    assert second                                      # it did come in
    assert shutdowns == [1]
    assert window.session.robot is None
    assert robot.calls.count(("retract_axis", "leftZ")) == before + 1


def test_close_is_offered_when_a_job_never_ends(app, window, monkeypatch):
    """A robot that does not answer holds its job for good (GUI-05): the
    window asks, and Close anyway closes with nothing sent to the robot
    and the process left."""
    from PySide6.QtGui import QCloseEvent
    from micropick.gui import shell
    _connect(app, window)
    monkeypatch.setattr(shell, "CLOSE_WAIT_S", 0.2)
    left = []
    monkeypatch.setattr(shell, "leave_process", lambda: left.append(1))
    asked = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: asked.append(a[2]) or YES)
    robot = window.session.robot
    before = robot.calls.count(("retract_axis", "leftZ"))
    # A job whose command the robot never answers: its lease stays held.
    lease = window.session.robot_lease.claim("moving the robot")
    try:
        event = QCloseEvent()
        window.closeEvent(event)
        assert event.isAccepted()
        assert asked and "does not answer" in asked[-1]
        assert window.session.robot is None
        assert robot.calls.count(("retract_axis", "leftZ")) == before
        end = time.monotonic() + 2
        while not left and time.monotonic() < end:
            app.processEvents()
        assert left == [1]
    finally:
        lease.release()


def test_close_waits_for_a_worker_without_a_lease(app, window, monkeypatch):
    """A model loading or a picture being written holds no lease: closing
    waits for it, so no QThread is left running at exit (GUI-07)."""
    import threading
    from PySide6.QtGui import QCloseEvent
    from micropick.gui import shell
    from micropick.gui.workers import Worker, any_running
    left = []
    monkeypatch.setattr(shell, "leave_process", lambda: left.append(1))
    done = threading.Event()
    threading.Timer(0.3, done.set).start()
    worker = Worker(lambda: done.wait(5), what="loading the model")
    worker.start()
    event = QCloseEvent()
    window.closeEvent(event)
    assert event.isAccepted()
    assert not any_running()
    app.processEvents()
    assert left == []


def test_a_worker_that_never_ends_leaves_the_process(app, window,
                                                     monkeypatch):
    import threading
    from PySide6.QtGui import QCloseEvent
    from micropick.gui import shell
    from micropick.gui.workers import Worker
    monkeypatch.setattr(shell, "CLOSE_WORKERS_MS", 200)
    left = []
    monkeypatch.setattr(shell, "leave_process", lambda: left.append(1))
    never = threading.Event()
    worker = Worker(lambda: never.wait(10), what="saving a picture")
    worker.start()
    try:
        window.closeEvent(QCloseEvent())
        end = time.monotonic() + 2
        while not left and time.monotonic() < end:
            app.processEvents()
        assert left == [1]
    finally:
        never.set()
        worker.wait(5000)
