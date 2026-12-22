"""Robot setup's platform and position sheets (#12): what stands in each
slot, and the three stored positions - over the dish, shake, calibration -
set from a sheet and shown with a ✓ on their rows."""

import os
import time

import pytest

pytest.importorskip("PySide6", reason="the gui extra is not installed")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication                       # noqa: E402

from micropick.config.schema import PipetteOffset                # noqa: E402
from micropick.core.deck import (SLOT_PITCH_Y, nearest_slot,     # noqa: E402
                                 slot_center)
from micropick.gui.app import Options                            # noqa: E402
from micropick.gui.shell import MainWindow                       # noqa: E402
from micropick.gui.theme import COLORS                           # noqa: E402
from micropick.hardware.protocols import xyz                     # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("MICROPICK_ROOT", str(tmp_path))
    w = MainWindow(Options(mock=True))
    w.show()
    w.session.probe_robot()
    w.session.new_run()
    _wait(app, lambda: not w.session.robot_lease.busy)
    yield w
    w.hide()
    w.session.shutdown()
    w.deleteLater()


def _wait(app, condition, timeout_s=10.0):
    end = time.monotonic() + timeout_s
    while not condition() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert condition()


def _open(window, item):
    window.open_robot_setup()
    window.robot_setup_page.rows[item].clicked.emit()
    # Shown, a sheet's jog panel reads the pose under the robot's lease; a
    # slot clicked before that ends is refused, never queued.
    _wait(QApplication.instance(), lambda: _robot_free(window))


def _robot_free(window):
    """No job holds the robot, and every jog panel knows it: the lease is
    let go on the worker's thread, a panel's busy only once its finish is
    delivered here, and a job given to a busy panel is refused."""
    panels = [getattr(p, "jog", None) for p in (*window.pages.values(),
                                                 *window.sheets.values())]
    return not window.session.robot_lease.busy and not any(
        j is not None and j.busy for j in panels)


def _saved(app, window, name):
    """Done reads the pose from the robot first: wait for it to be saved."""
    _wait(app, lambda: name in window.session.profile.positions)


def _row(window, item):
    row = window.robot_setup_page.rows[item]
    return row.done, row.value.text()


# -- platforms -----------------------------------------------------------------

def _choose(sheet, slot, kind):
    sheet.tiles[slot].click()
    assert sheet.slot == slot
    sheet.kind.setCurrentText(kind)


def test_the_platforms_row_opens_the_deck(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    assert sheet.isVisible()
    assert window.top.path == ["Robot setup", "Platforms"]
    assert sorted(sheet.tiles) == list(range(1, 13))
    # Slot 12 is the fixed trash: nothing stands in it.
    assert not sheet.tiles[12].isEnabled()
    assert [sheet.kind.itemText(i) for i in range(sheet.kind.count())] == [
        "Picking platform", "Calibration module", "Nothing"]
    # Done and × only close: there is no Cancel.
    assert sheet.cancel_button.isHidden()
    assert sheet.done_button.text() == "Done"


def test_save_changes_saves_what_stands_in_the_slots(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    assert not sheet.save_button.isEnabled()
    for slot, kind in ((5, "Picking platform"), (8, "Picking platform"),
                       (9, "Calibration module")):
        _choose(sheet, slot, kind)
    assert "Calibration module" in sheet.tiles[9].text()
    assert sheet.save_button.isEnabled()
    sheet.save_button.click()
    # Saved at once; the sheet stays open and says so.
    assert sheet.isVisible()
    assert not sheet.save_button.isEnabled()
    assert sheet.saved_note.text() == (
        "Saved: slot 5 · Picking platform, slot 8 · Picking platform, "
        "slot 9 · Calibration module")
    deck = window.session.profile.deck
    assert {s: deck.module_for(s).name for s in (5, 8, 9)} == {
        5: "Picking platform", 8: "Picking platform", 9: "Calibration module"}
    assert deck.module_for(9).height_mm == deck.module_type(
        "Calibration module").height_mm
    assert _row(window, "platforms") == (
        True, "Picking platform in 5 and 8 · Calibration module in 9")
    # A clean draft closes without a question.
    sheet.done_button.click()
    assert sheet.question is None
    assert not sheet.isVisible()
    assert window.top.path == ["Robot setup"]


def test_a_change_back_to_what_is_saved_is_no_change(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    _choose(sheet, 5, "Picking platform")
    assert sheet.save_button.isEnabled()
    sheet.kind.setCurrentText("Nothing")
    assert not sheet.save_button.isEnabled()


def test_nothing_takes_a_platform_away(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    _choose(sheet, 5, "Picking platform")
    sheet.save_button.click()
    sheet.kind.setCurrentText("Nothing")
    sheet.save_button.click()
    assert sheet.saved_note.text() == "Saved: slot 5 · Nothing"
    assert window.session.profile.deck.modules == []
    assert _row(window, "platforms") == (False, "Not set.")


def test_a_tiles_cross_takes_its_platform_away(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    # Only a tile with a platform has its ×.
    assert sheet.tiles[5].close_button.isHidden()
    _choose(sheet, 5, "Picking platform")
    sheet.save_button.click()
    _choose(sheet, 2, "Nothing")
    assert not sheet.tiles[5].close_button.isHidden()
    sheet.tiles[5].close_button.click()
    # As Nothing chosen for it: the slot chosen, a draft until Save.
    assert sheet.slot == 5
    assert sheet.kind.currentText() == "Nothing"
    assert sheet.tiles[5].close_button.isHidden()
    assert "Picking platform" not in sheet.tiles[5].text()
    assert window.session.profile.deck.modules != []
    sheet.save_button.click()
    assert sheet.saved_note.text() == "Saved: slot 5 · Nothing"
    assert window.session.profile.deck.modules == []


def test_closing_with_changes_asks_and_discard_drops_them(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    _choose(sheet, 5, "Picking platform")
    sheet.close_button.click()
    # Asked, still open, nothing saved.
    assert sheet.question is not None and sheet.question.isVisible()
    assert sheet.isVisible()
    assert sheet.question.safe.text() == "Save"
    assert sheet.question.destructive.text() == "Discard"
    sheet.question.destructive.click()
    assert not sheet.isVisible()
    assert window.top.path == ["Robot setup"]
    assert window.session.profile.deck.modules == []
    # Opened again: the draft is what is saved.
    _open(window, "platforms")
    sheet.tiles[5].click()
    assert sheet.kind.currentText() == "Nothing"
    assert not sheet.save_button.isEnabled()


def test_closing_with_changes_asks_and_save_saves_them(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    _choose(sheet, 9, "Calibration module")
    sheet.done_button.click()
    assert sheet.isVisible()
    sheet.question.safe.click()
    assert not sheet.isVisible()
    assert window.session.profile.deck.module_for(9).name == (
        "Calibration module")
    assert _row(window, "platforms")[0]


def test_going_elsewhere_with_changes_asks_and_save_saves_them(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    _choose(sheet, 9, "Calibration module")
    window.open_home()
    # Gone home, and asked over it: nothing dropped silently.
    assert not sheet.isVisible()
    assert sheet.question is not None and sheet.question.isVisible()
    sheet.question.safe.click()
    assert sheet.question is None
    assert window.session.profile.deck.module_for(9).name == (
        "Calibration module")


def test_going_elsewhere_with_changes_asks_and_discard_drops_them(
        app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    _choose(sheet, 9, "Calibration module")
    window.open_task("manual")
    assert sheet.question is not None and sheet.question.isVisible()
    sheet.question.destructive.click()
    assert sheet.question is None
    assert window.session.profile.deck.modules == []
    assert not sheet.isVisible()


def test_going_elsewhere_without_changes_asks_nothing(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    window.open_home()
    assert sheet.question is None and not sheet.isVisible()


def test_a_slots_height_is_changed_and_saved(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    _choose(sheet, 5, "Picking platform")
    assert sheet.height.value() == pytest.approx(64.2)    # the type's own
    sheet.height.setValue(63.9)
    sheet.save_button.click()
    deck = window.session.profile.deck
    assert deck.module_for(5).height_mm == pytest.approx(63.9)
    # The type keeps its usual height.
    assert deck.module_type("Picking platform").height_mm == pytest.approx(64.2)
    sheet.height.setValue(64.0)
    assert sheet.save_button.isEnabled()


def test_a_new_type_is_offered_and_saved(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    sheet.new_name.setText("Tall platform")
    sheet.new_height.setValue(80.0)
    sheet.add_type()
    assert sheet.save_button.isEnabled()
    _choose(sheet, 4, "Tall platform")
    assert sheet.height.value() == pytest.approx(80.0)
    sheet.save_button.click()
    deck = window.session.profile.deck
    assert deck.module_type("Tall platform").height_mm == pytest.approx(80.0)
    assert deck.module_for(4).name == "Tall platform"


def test_a_type_of_that_name_is_not_added_twice(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    sheet.new_name.setText("picking platform")
    sheet.add_type()
    names = [sheet.kind.itemText(i) for i in range(sheet.kind.count())]
    assert names == ["Picking platform", "Calibration module", "Nothing"]
    assert sheet.type_note.text() == "There is a type of that name."
    assert not sheet.save_button.isEnabled()


def test_delete_type_keeps_what_stands(app, window):
    _open(window, "platforms")
    sheet = window.platforms_sheet
    _choose(sheet, 9, "Calibration module")
    sheet.save_button.click()
    sheet.delete_type()
    # Still standing in slot 9, under its own name.
    assert sheet.kind.currentText() == "Calibration module"
    sheet.save_button.click()
    assert sheet.saved_note.text() == "Saved: platform types"
    deck = window.session.profile.deck
    assert deck.module_type("Calibration module") is None
    assert deck.module_for(9).name == "Calibration module"


# -- the positions: numbered steps, Save position (#33) ------------------------

def _steps(sheet):
    """Each card's heading and mark, in order."""
    return [(card.heading.text(), card.state)
            for card in sheet.cards.values()]


def _calibration_module(window, slot=9):
    from micropick.config.schema import DeckModule
    window.session.set_deck_modules(
        [DeckModule(slots=[slot], offset=[0, 0, 64], name="Calibration module")])


def _over_slot(app, window, slot):
    """The camera over `slot`'s center: the tip there less the offset."""
    sheet = window.position_sheet
    dx, dy = window.session.settings.tip_cal_start_offset
    cx, cy = slot_center(slot)
    _wait(app, lambda: sheet.jog.pose is not None
          and sheet.jog.pose[:2] == pytest.approx((cx - dx, cy - dy),
                                                  abs=0.01))
    _wait(app, lambda: sheet.slots.marked == slot)


def test_the_calibration_position_is_steps_one_after_another(app, window):
    _calibration_module(window)
    _open(window, "calibration_position")
    sheet = window.position_sheet
    assert window.top.path == ["Robot setup", "Calibration position"]
    assert [title for title, _ in _steps(sheet)] == [
        "1. Place the crosshair disc", "2. Which slot is it in?",
        "3. Center the crosshair", "4. Save position"]
    assert [mark for _, mark in _steps(sheet)] == [
        "todo", "blocked", "blocked", "blocked"]
    assert sheet.buttons["place"].text() == "It is there"
    # Each step waits for the one before it.
    assert not sheet.slots.isEnabled()
    assert not sheet.buttons["center"].isEnabled()
    assert not sheet.save_button.isEnabled()
    sheet.buttons["place"].click()
    _wait(app, lambda: sheet.slots.isEnabled())
    assert not sheet.buttons["center"].isEnabled()
    sheet.slots.button(9).click()
    _over_slot(app, window, 9)
    _wait(app, lambda: sheet.buttons["center"].isEnabled())
    assert not sheet.save_button.isEnabled()
    sheet.buttons["center"].click()
    _wait(app, lambda: sheet.save_button.isEnabled())
    assert "tip_calib" not in window.session.profile.positions
    x, y, z = xyz(window.session.robot)
    sheet.save_button.click()
    _saved(app, window, "tip_calib")
    assert window.session.profile.positions["tip_calib"] == pytest.approx(
        (x, y, z), abs=0.01)
    # Saved, said, and the sheet stays open.
    assert sheet.isVisible()
    assert sheet.saved_note.text() == (
        f"Saved: slot 9 · X {x:.1f} Y {y:.1f} Z {z:.1f}")
    assert [mark for _, mark in _steps(sheet)] == ["ok"] * 4
    assert set(window.session.profile.positions) == {"tip_calib"}
    sheet.done_button.click()
    assert not sheet.isVisible()
    assert _row(window, "calibration_position")[0]
    assert window.top.path == ["Robot setup"]


def test_the_dish_position_is_the_source_dish_on_its_platform(app, window):
    _open(window, "dish_position")
    sheet = window.position_sheet
    assert window.top.path == ["Robot setup", "Position over the dish"]
    assert [title for title, _ in _steps(sheet)] == [
        "1. Place the source dish", "2. Which slot is it in?",
        "3. Center the dish rim around the crosshair", "4. Save position"]
    # Nothing chosen for the operator.
    assert sheet.slots.marked is None
    sheet.buttons["place"].click()
    sheet.slots.button(8).click()
    _over_slot(app, window, 8)
    _wait(app, lambda: sheet.buttons["center"].isEnabled())
    sheet.buttons["center"].click()
    _wait(app, lambda: sheet.save_button.isEnabled())
    where = xyz(window.session.robot)
    sheet.save_button.click()
    _saved(app, window, "observe")
    assert window.session.profile.positions["observe"] == pytest.approx(
        where, abs=0.01)
    assert sheet.saved_note.text().startswith("Saved: slot 8 · X ")
    done, value = _row(window, "dish_position")
    assert done and value.startswith("≈ slot ")


def _camera_one_slot_back(session):
    """A tip calibration that puts the camera one slot behind the tip."""
    session.profile.calibration.pipette_offset = PipetteOffset(
        dx=0.0, dy=SLOT_PITCH_Y)


def test_a_camera_position_is_in_the_slot_the_camera_is_over(app, window):
    session = window.session
    _camera_one_slot_back(session)
    tx, ty = slot_center(6)
    # The robot's pose is the tip's; the camera over the dish is over 9.
    session.remember("observe", (tx, ty, 100.0))
    session.remember("shake", (tx, ty, 100.0))
    window.open_robot_setup()
    assert _row(window, "dish_position")[1].startswith("≈ slot 9 · ")
    # The shake position is the tip's own: in the hole, slot 6.
    assert _row(window, "shake_position")[1].startswith("≈ slot 6 · ")
    window.robot_setup_page.rows["dish_position"].clicked.emit()
    sheet = window.position_sheet
    assert sheet.saved_line.text().startswith("Saved: ≈ slot 9 · ")


def test_the_dish_moved_to_another_slot_forgets_the_shake_position(
        app, window):
    session = window.session
    _camera_one_slot_back(session)
    tx, ty = slot_center(6)
    session.remember("observe", (tx, ty, 100.0))
    session.remember("shake", (tx, ty, 50.0))
    # Moved a little in the same slot: the shake position is kept.
    session.remember("observe", (tx + 5.0, ty, 100.0))
    assert "shake" in session.profile.positions
    # In another slot: it is forgotten, to be set again.
    tx, ty = slot_center(5)
    session.remember("observe", (tx, ty, 100.0))
    assert "shake" not in session.profile.positions


def test_done_and_close_only_close(app, window):
    """No Cancel; Done and × store nothing, and a saved pose stays."""
    _open(window, "dish_position")
    sheet = window.position_sheet
    assert sheet.cancel_button.isHidden()
    assert sheet.done_button.isEnabled()
    _wait(app, lambda: sheet.jog.pose is not None)
    sheet.done_button.click()
    assert not sheet.isVisible()
    assert "observe" not in window.session.profile.positions
    assert _row(window, "dish_position") == (False, "Not set.")

    window.session.remember("observe", (200.0, 150.0, 110.0))
    _open(window, "dish_position")
    sheet.buttons["place"].click()
    sheet.slots.button(5).click()
    _over_slot(app, window, 5)
    sheet.close_button.click()
    assert not sheet.isVisible()
    assert window.session.profile.positions["observe"] == pytest.approx(
        (200.0, 150.0, 110.0))
    assert window.top.path == ["Robot setup"]


def test_a_saved_position_is_on_top_and_go_to_marks_the_steps(app, window):
    session = window.session
    motion = session.motion
    motion.raise_tip()
    top = motion.travel_z
    x, y, _z = xyz(session.robot)
    # Taught after a retract: higher than the robot can be sent to.
    session.remember("tip_calib", (x + 10.0, y, top + 1.0))
    _open(window, "calibration_position")
    sheet = window.position_sheet
    assert not sheet.saved_line.isHidden()
    # No slot was chosen for it: the slot is the nearest, a guess.
    assert sheet.saved_line.text().startswith("Saved: ≈ slot ")
    assert not sheet.goto_button.isHidden()
    assert not sheet.save_button.isEnabled()
    _wait(app, lambda: sheet.goto_button.isEnabled())
    sheet.goto_button.click()
    _wait(app, lambda: sheet.jog.pose is not None
          and sheet.jog.pose[0] == pytest.approx(x + 10.0, abs=0.01))
    assert xyz(session.robot)[2] <= top + 1e-6
    # The slot and the centering are done: saving again is one click.
    _wait(app, lambda: sheet.save_button.isEnabled())
    assert [mark for _, mark in _steps(sheet)] == [
        "ok", "ok", "ok", "todo"]
    # The slot it is over is marked on the deck, as the nearest one.
    dx, dy = window.session.settings.tip_cal_start_offset
    slot = nearest_slot(x + 10.0 + dx, y + dy)
    assert sheet.slots.marked == slot
    sheet.save_button.click()
    _wait(app, lambda: sheet.saved_note.text().startswith("Saved:"))
    assert sheet.saved_note.text().startswith(f"Saved: ≈ slot {slot} · X ")


def test_a_position_not_saved_has_no_line_on_top(app, window):
    _open(window, "dish_position")
    sheet = window.position_sheet
    assert sheet.saved_line.isHidden()
    assert sheet.goto_button.isHidden()


def test_before_camera_calibration_a_click_on_the_picture_moves_nothing(
        app, window):
    """No pixel map yet: the mouse row has no click line, says to use the
    arrows, and the camera calibration sheet's row says the same."""
    assert window.session.profile.pixel_map is None
    _open(window, "dish_position")
    help_ = window.position_sheet.view.mouse_help
    assert "Use the arrows to move the camera." in help_
    assert not any(line.startswith("Click") for line in help_)
    window.position_sheet.close_button.click()
    view = window.calibration_sheet.view
    assert "Use the arrows to move the camera." in view.mouse_help
    assert not any(line.startswith("Click") for line in view.mouse_help)


# -- shake: its tip box, tip and tip calibration inside (#34) ------------------

RACK = "opentrons_96_tiprack_300ul"


def _racks(window):
    state = window.session.run_state
    return {slot: entry.load_name for slot, entry in state.labware.items()
            if "tiprack" in entry.load_name}


def test_the_shake_position_carries_its_prerequisites(app, window):
    _open(window, "shake_position")
    sheet = window.position_sheet
    assert window.top.path == ["Robot setup", "Shake position"]
    # Controls fold on the Tip page only: here the pad lowers the tip.
    assert not sheet.jog.pad.folded
    assert window.tip_calibration_page.jog.pad.folded
    assert [title for title, _ in _steps(sheet)] == [
        "1. Put a tip box on the deck", "2. Put a tip on",
        "3. Calibrate the tip", "4. Put the source dish in its holder",
        "5. Which slot is the holder in?",
        "6. Click the hole on the picture",
        "7. Lower the tip into the hole", "8. Save position"]
    assert [mark for _, mark in _steps(sheet)] == [
        "todo"] + ["blocked"] * 7
    assert not sheet.save_button.isEnabled()


def test_a_slot_click_loads_the_tip_box_type_chosen(app, window):
    window.session.settings = window.session.settings.model_copy(
        update={"tip_cal_tip_type": RACK})
    _open(window, "shake_position")
    sheet = window.position_sheet
    assert _racks(window) == {}
    # The Settings' tip calibration type, chosen at first.
    assert sheet.tipbox_type.currentData() == RACK
    assert sheet.tipbox_slots.marked is None
    sheet.tipbox_slots.button(10).click()
    _wait(app, lambda: _racks(window) == {"10": RACK})
    _wait(app, lambda: sheet.cards["tipbox"].state == "ok")
    assert sheet.tipbox_line.text() == "Tip box in slot 10."
    assert sheet.cards["tip"].state == "todo"


def test_a_tip_box_on_the_deck_is_done_at_once(app, window):
    from micropick.config.labware import resolve_definition
    window.session.load_labware(resolve_definition(RACK), 7)
    _open(window, "shake_position")
    sheet = window.position_sheet
    assert sheet.cards["tipbox"].state == "ok"
    assert sheet.tipbox_line.text() == "Tip box in slot 7."
    assert sheet.tipbox_slots.isHidden()


def test_change_takes_a_wrong_tip_box_off_to_choose_again(app, window):
    from micropick.config.labware import resolve_definition
    window.session.load_labware(resolve_definition(RACK), 7)
    _open(window, "shake_position")
    sheet = window.position_sheet
    assert not sheet.tipbox_change.isHidden()
    sheet.tipbox_change.click()
    _wait(app, lambda: _racks(window) == {})
    _wait(app, lambda: sheet.cards["tipbox"].state == "todo")
    assert sheet.tipbox_change.isHidden()
    assert not sheet.tipbox_slots.isHidden()
    _wait(app, lambda: _robot_free(window) and sheet.tipbox_slots.isEnabled())
    other = "eppendorf_96_tiprack_10ul_eptips"
    sheet.tipbox_type.setCurrentIndex(sheet.tipbox_type.findData(other))
    sheet.tipbox_slots.button(10).click()
    _wait(app, lambda: _racks(window) == {"10": other})
    _wait(app, lambda: sheet.cards["tipbox"].state == "ok")


W, H = 2592, 1944


@pytest.fixture
def calibrates(window, monkeypatch):
    """A toy pixel map, a calibration position, and the tip calibration's
    routine replaced by one that saves an offset for the tip on."""
    from types import SimpleNamespace
    from micropick.config.schema import PipetteOffset
    from micropick.config.schema import PixelMap as PixelMapConfig
    from micropick.gui.pages import calibration_pipette as tip_page
    session = window.session
    s, k = W / 2, 0.026
    session.profile.calibration.pixel_map = PixelMapConfig(
        degree=1, cu=W / 2, cv=H / 2, s=s,
        coef=[[0.0, k * s], [k * s, 0.0]], zero=[0.0, 0.0],
        ref=[W / 2, H / 2], bounds=[100.0, 100.0, W - 100.0, H - 100.0],
        image_size=[W, H], sweep_z=0.0)
    session.remember("tip_calib", (150.0, 150.0, 80.0))

    def calibrate(robot, over, under, detector, pmap, *, profile,
                  robot_session, tip_pickup, **_kw):
        offset = PipetteOffset(dx=1.5, dy=-2.5, robot_session=robot_session,
                               tip_pickup=tip_pickup)
        profile.calibration.pipette_offset = offset
        return SimpleNamespace(offset=offset)

    monkeypatch.setattr(tip_page, "calibrate_pipette_offset", calibrate)
    monkeypatch.setattr(tip_page, "load_tip_detector",
                        lambda *a, **k: object())


def _calibrated_tip_on(app, window, monkeypatch):
    """Through the shake sheet's first three steps."""
    sheet = window.position_sheet
    sheet.tipbox_type.setCurrentIndex(sheet.tipbox_type.findData(RACK))
    sheet.tipbox_slots.button(10).click()
    _wait(app, lambda: sheet.cards["tip"].state == "todo")
    sheet.tip_on.take_button.click()
    _wait(app, lambda: window.session.tip.attached is True
          and not window.session.robot_lease.busy)
    _wait(app, lambda: sheet.cards["calibrate"].state == "todo")
    calibration = sheet.tip_calibration
    monkeypatch.setattr(calibration, "_readiness", lambda: [])
    calibration.refresh()
    calibration.go_button.click()
    lease = window.session.robot_lease
    # A run of its own, with the pill.
    assert lease.holding_run and lease.holder == "shake tip calibration"
    # Started from Robot setup with no task open: Home's tiles name it
    # (a KeyError on every refresh before, the sheet having no title).
    window._show_run()
    assert window.home.run_note.text() == (
        "The robot is busy. Go back to Robot setup to stop or finish it.")
    _wait(app, lambda: calibration.yes_button.isEnabled())
    assert calibration.path.current == "check"
    assert sheet.run_activity() == "waiting"
    calibration.yes_button.click()
    _wait(app, lambda: not lease.busy)
    _wait(app, lambda: sheet.cards["holder"].state == "todo")


def test_the_shake_position_from_a_tip_box_to_save(app, window, calibrates,
                                                   monkeypatch):
    session = window.session
    _open(window, "shake_position")
    sheet = window.position_sheet
    _calibrated_tip_on(app, window, monkeypatch)
    assert [mark for _, mark in _steps(sheet)][:4] == [
        "ok", "ok", "ok", "todo"]
    sheet.buttons["holder"].click()
    sheet.slots.button(4).click()
    _wait(app, lambda: sheet.slots.marked == 4)
    _wait(app, lambda: sheet.cards["hole"].state == "todo")
    assert "Click   move the tip there" in sheet.view.mouse_help
    # The middle of the picture is where the camera is: the tip goes
    # there, the tip offset (1.5, -2.5) away, at the travel height.
    x, y, _z = xyz(session.robot)
    sheet.view.clicked.emit(W / 2, H / 2)
    _wait(app, lambda: sheet.cards["hole"].state == "ok")
    tx, ty, tz = xyz(session.robot)
    assert (tx, ty) == pytest.approx((x + 1.5, y - 2.5), abs=0.05)
    assert tz == pytest.approx(session.motion.travel_z, abs=0.01)
    assert sheet.note.label.text() == (
        "The camera can't see this. Watch the robot itself.")
    assert not sheet.save_button.isEnabled()
    sheet.buttons["lower"].click()
    _wait(app, lambda: sheet.save_button.isEnabled())
    where = xyz(session.robot)
    sheet.save_button.click()
    _saved(app, window, "shake")
    assert session.profile.positions["shake"] == pytest.approx(where,
                                                              abs=0.01)
    assert sheet.saved_note.text().startswith("Saved: slot 4 · X ")
    assert session.tip.attached is True          # the tip stays on
    assert _row(window, "shake_position")[0]


def test_the_shake_sheet_shows_the_tip_card(
        app, window, calibrates, monkeypatch):
    _open(window, "shake_position")
    sheet = window.position_sheet
    _calibrated_tip_on(app, window, monkeypatch)
    tip = sheet.tip_on
    assert tip.tip_state.isVisibleTo(sheet)
    assert tip.tip_state.text() == "Tip A1 is on"
    assert tip.icon.on
    assert tip.rack_stack.isHidden()
    tip.rack_fold.click()
    assert tip.rack_fold.text() == "Hide rack"
    assert tip.rack_grid.isVisibleTo(sheet)


def test_a_calibrated_tip_on_makes_the_first_three_steps_done(
        app, window, calibrates, monkeypatch):
    _open(window, "shake_position")
    sheet = window.position_sheet
    _calibrated_tip_on(app, window, monkeypatch)
    sheet.done_button.click()
    _open(window, "shake_position")
    assert [mark for _, mark in _steps(sheet)][:5] == [
        "ok", "ok", "ok", "todo", "blocked"]
    assert sheet.buttons["holder"].isEnabled()
    # Dropped, the tip is to put on again.
    sheet.tip_on.drop_button.click()
    _wait(app, lambda: sheet.cards["tip"].state == "todo")
    assert sheet.cards["calibrate"].state == "blocked"


@pytest.mark.parametrize("task", ["auto", "manual"])
def test_the_tip_steps_footer_follows_the_calibration(
        app, window, calibrates, monkeypatch, task):
    from micropick.config.labware import resolve_definition
    session, footer = window.session, window.footer
    session.load_labware(resolve_definition(RACK), 10)
    window.open_task_step(task, "tip")
    page = window.tip_calibration_page
    _wait(app, lambda: _robot_free(window))
    assert footer.sentence.text() == "Put a tip on, then calibrate it."
    # Manual pick goes on with no tip on; one that is on is calibrated.
    assert footer.next.isEnabled() == (task == "manual")
    page.take_button.click()
    _wait(app, lambda: footer.sentence.text() == "Calibrate the tip to go on."
          and _robot_free(window))
    assert not footer.next.isEnabled()
    monkeypatch.setattr(page.calibration, "_readiness", lambda: [])
    page.calibration.refresh()
    page.go_button.click()
    _wait(app, lambda: page.yes_button.isEnabled())
    page.yes_button.click()
    _wait(app, lambda: footer.sentence.text() == "Tip calibrated.")
    assert footer.next.isEnabled()
    assert COLORS["ok"] in footer.sentence.styleSheet()
    _wait(app, lambda: _robot_free(window))
    # Dropped: not calibrated, and the green goes.
    page.drop_button.click()
    _wait(app, lambda: footer.sentence.text()
          == "Put a tip on, then calibrate it.")
    assert footer.next.isEnabled() == (task == "manual")
    assert footer.sentence.styleSheet() == ""


def test_liquids_tip_step_asks_only_for_a_tip(app, window):
    from micropick.config.labware import resolve_definition
    session, footer = window.session, window.footer
    session.load_labware(resolve_definition(RACK), 10)
    window.open_task_step("liquid", "tip")
    page = window.tip_calibration_page
    _wait(app, lambda: _robot_free(window))
    assert footer.sentence.text() == "Put a tip on."
    assert not footer.next.isEnabled()
    page.take_button.click()
    _wait(app, lambda: footer.next.isEnabled())
    assert footer.sentence.isHidden()
