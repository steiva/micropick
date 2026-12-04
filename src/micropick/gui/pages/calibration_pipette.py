"""The Tip step (REDESIGN §6.2): put a tip on, then calibrate it.

The two cards are blocks another page or sheet embeds (`TipOnBlock`,
`TipCalibrationBlock`: each a `box` for the host's layout, run through the
host's jog panel and picture, `done` and `changed` to read where they
are); the page is the picture, the two blocks and its jog panel.

The picture on the left - the upper camera, the lower one while the
routine measures the tip - and on the right one column of two cards, read
top to bottom:

**The Tip card** (TIP.md §3.1) says the tip's state at a glance: a drawn tip,
filled while one is on, the title ("Tip A2 is on", "No tip on", "Tip state
unknown."), and under it the tip box ("<name> · slot 10"), a Select with more
than one. With no tip on the rack (TIP.md §2.3: a well taken here and not put
back a dashed ring, `Session.used_tips`; the one to take blue and ringed, the
first free one until another is clicked) and **Pick up A3**, fixed in width so
that "H12" does not move it. With one on the rack folds away behind Show rack /
Hide rack, taking no choice while shown, and Drop in trash and Drop in place
(the robot's `dropTipInPlace` where the pipette is, nothing moved) are shown.
No Put back: the robot's return to the rack did not work. With no tip box on
the deck, a warning and Back to Deck. Which tip is on is the robot's answer
(`Session.read_tip`), never a note of what was asked: no pick-up while a tip is
on, no drop while there is none, nothing while it could not be read. These go
through the page's jog panel (`JogPanel.run_job`), as every robot command from
a page with one.

**Calibrate the tip**, a path (`widgets.path_steps`, TIP.md §3.2) with a chip
saying Not done, In progress or Done. Dimmed, all its items later, until a tip
is on - the robot never moves while the disc is being placed:

- Camera over the disc: **Go to the disc**, the camera to the calibration
  position (the profile's `tip_calib`, set in Robot setup), the tip raised
  first and kept at the travel height, the position's Z not used: the tip
  goes down only once the crosshair is found.
- Disc in the picture: **Yes, calibrate**, the disc confirmed and at once
  the calibration.
- Find the tip: the automatic routine, about 30 s, a bar that only turns -
  what the routine is doing goes to the log, never on screen. Its result is
  saved as it ends; the item then reads Tip found, with Redo, which starts
  again at the disc: the routine finds the crosshair with the upper camera,
  so it cannot run alone.

Where the path is comes from the tip, the run's phase and
`tip_calibration_status` at each refresh (`_place`), never from a visit.
What stops a start is said in the item, a failure in a red banner under the
path. Liquid's Tip step has no calibration (`set_task`): it is done once a tip
is on. The footer's sentence is `PipetteCalibration.footer_line`.

The path's last item, optional (only with the manual adjustment on in
Settings; else the path ends on Tip found), is the fine-tune: **Adjust by
hand**, gray with "The tip is not over the crosshair." while it is not, as
after coming back to the step - leaving raises the tip, and Redo brings it
back. Adjusting is the lower camera and the pad open at `TOUCH_UP_STEP_MM`,
XY only. Left with a step not saved, the step asks Save / Discard
(`unsaved`). With no calibration since the program started (the tip
calibrated in an earlier start, same tip and robot session), the crosshair
is the pixel map's at the middle of the picture from the calibration
position. Its Save is gray until a step was taken, and stores the offset the
tip is at now (`method` "auto+manual") as a short job, not a run; Cancel
saves nothing and leaves the tip where it is. A step taken means nothing
once the tip is off the crosshair in XY; raised straight up, as leaving
does before Save / Discard is asked, it still holds.

**By hand** (Settings' tip calibration mode, #141), for a tip the model
does not find: Find the tip and the fine-tune are off the path, and the run
(`start_by_hand`) finds the crosshair, reads it with the lower camera and
leaves the tip at the crosshair plus the start offset. **Center the tip by
hand** follows: the lower camera live, Controls open from `HAND_STEP_MM`,
Save enabled at once (`save_by_hand`, `method` "manual"), Cancel saving
nothing, the path back on Camera over the disc. Until either, leaving asks
Save / Discard.

The picture is live, the camera the routine reads with: the upper one
while it reads, the lower one from its first frame. Each frame's boxes
(`viz.tip_views.view_items`) are drawn over it as the model gives them,
the gantry standing still, and wiped when it moves; a failed reading's stay
until the next start. The **Detections** chip turns them off.

Controls start folded on the page (TIP.md §3.3), the jog, Undo step and the
keys all there: the path's buttons move the robot. That is the page's rule, a
sheet hosting the blocks keeps its own pad.

**The calibration is one run.** Start claims the robot's lease as a run
(STOP and "Calibrating the tip" in the top bar) and one worker goes
through every step: it drives there, waits for Yes, calibrate, measures,
saves. The wait is an Event the GUI sets; Stop (Esc, STOP) during it ends
the run with nothing saved, and the path goes back to where the calibration
stands. After it the routine is a handful of moves
and a few seconds of detection, with no point to stop at; a second Stop
holds the robot.

How the routine measures - frames per reading, the check after the
correction, the manual adjustment, the tip type recorded, the start
offset with no offset in the profile - is set in Settings
(`AppSettings.tip_cal_*`). The cameras are the profile's upper and lower.

**The routine needs a tip on the pipette, and asks the robot.** Every tip
seats differently, which is why this is redone after each pick-up; a
calibration taken with no tip measures nothing and a stored offset from it
would send every pick to the wrong place. The step is done while the tip
it measured is on, in the robot session it was measured in
(`readiness.tip_calibration_status`).

**The fine-tune is the notebook's `jog_in_window`, in Qt**, with one
difference: its arrows follow the lower camera's picture, which is turned
and mirrored, through `TipTarget.axes` (`JogPanel` `view_axes`) - right on
the screen moves the tip right on the picture. So do the page's own
arrows whenever the picture is the lower camera's (the tip over the
crosshair with the fine-tune off in Settings). The offset is where the
tip is less the crosshair, as the routine reads it from its final pose.
"Over the crosshair" is the pose within `TUNE_RANGE_MM` of the crosshair
plus the saved offset, at Settings' height: the pose says it, whatever
moved the tip since.

**The routine ends with the tip over the crosshair**, so the fine-tune
can start at once; the next move across the deck raises it
(`Motion.tip_to`), and so does leaving the step (`Motion.raise_tip`
through the page's jog panel, unless the robot's lease is held or the
tip is already at the travel height). An aborted or failed run leaves the gantry where it
stopped, so what happened can be seen.

**The profile is written by the workflow**, which saves the offset and the
by-product homography together when given the profile.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from datetime import datetime, timezone

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QComboBox, QGraphicsOpacityEffect, QHBoxLayout,
                               QLabel, QProgressBar, QPushButton, QVBoxLayout,
                               QWidget)

from ... import paths
from ...config.labware import LabwareError, resolve_definition
from ...config.schema import PipetteOffset
from ...core.calibration.pixel_map import PixelMap
from ...hardware.protocols import xyz
from ...viz.tip_views import view_items
from ...workflows.calibrate_pipette import (HandStart,
                                            calibrate_pipette_offset,
                                            save_by_hand, start_by_hand)
from ...workflows.motion import READ_TOL_MM
from ..auto_camera import CameraOpener
from ..readiness import CALIBRATION_POSITION, tip_calibration_status
from ..session import Session
from ..theme import SPACING
from ..theme.factory import (card, choice_stack, heading, laid_out_at_once,
                             muted_label, primary_button, reserve,
                             scroll_column, secondary_button, select)
from ..tip_detector import STANDIN_NOTE, load_tip_detector
from ..widgets.banner import Banner
from ..widgets.camera_view import CameraView
from ..widgets.feed_row import FeedRow
from ..widgets.jog_panel import JogPanel, check_view_axes
from ..widgets.path_steps import PathItem, PathSteps, path_body
from ..widgets.plate_grid import PlateGrid, RackLegend
from ..widgets.tip_gauge import TipIcon
from ..widgets.toast import show_toast
from ..workers import Worker
from ..shown import when_shown

__all__ = ["PipetteCalibration", "POSITION_NAME", "RUN_HOLDER",
           "TipCalibrationBlock", "TipOnBlock", "TouchUpAborted"]

TITLE = "Tip"

log = logging.getLogger(__name__)

PANEL_WIDTH = 440

# The profile position the calibration starts at: Robot setup's
# calibration position. The notebook's name, kept: a profile taught from
# the notebook works here and the other way round.
POSITION_NAME = CALIBRATION_POSITION

# The jog step for the fine-tune, as the notebook sets it.
TOUCH_UP_STEP_MM = 0.05
# The tip is over the crosshair while this close to it, XY and Z: a
# fine-tune is a few steps of `TOUCH_UP_STEP_MM`.
TUNE_RANGE_MM = 1.0

# TIP.md §3.1.
PICK_UP_HEIGHT, DROP_HEIGHT = 40, 36

NO_RACK = "There is no tip box on the deck. Add it on the Deck step."
TIP_DROPPED = "Tip dropped. Calibration needs a new one."
CALIBRATED = "Tip calibrated."
NOTHING_SAVED = "Nothing was saved."
TIP_AWAY = "The tip is not over the crosshair."
STOPPED = f"Stopped. {NOTHING_SAVED}"
FIRST_A_TIP = "Put a tip on first."
# What the run shows while it goes on: a plain state, the routine's own
# lines are the log's.
MOVING_LINE = "Moving to the calibration position."
# How far the card fades with no tip on (TIP.md §3.2).
NO_TIP_OPACITY = 0.55
# The chip's words; its look is the style sheet's, by the same words.
NOT_DONE, IN_PROGRESS, DONE_CHIP = "Not done", "In progress", "Done"

# What the calibration run holds the robot for (`shell.RUNS`): a host
# with a pill of its own gives the block another name.
RUN_HOLDER = "pipette calibration"

# Where a run is: driving to the calibration position, waiting for Yes,
# calibrate, measuring.
MOVING, DISC, MEASURING = "moving", "disc", "measuring"

# The path's items, and its end.
GO, CHECK, FIND, FINE, END = "go", "check", "find", "fine", "end"
HAND = "hand"
# Centering by hand starts from the start offset, mm away: the pad's steps
# from here, not the fine-tune's 0.05.
HAND_STEP_MM = 0.5
NOT_CENTERED = "Tip calibration: the tip is not centered yet."
FINE_TITLE = "Adjust by hand · optional"


class TouchUpAborted(RuntimeError):
    """The operator stopped the calibration while it waited for them."""


class TipOnBlock(QObject):
    """The Tip card, for any page or sheet with a session and a
    jog panel: `box` goes into the host's layout.

    Its pick-up and drops go through the host's `jog`
    (`JogPanel.run_job`), as every robot command from a page with one.
    With `calibration`, nothing here changes the tip while that one runs.
    `done` is a tip on (the robot's answer); `changed` is emitted after
    every refresh, so a host re-reads it.
    """

    changed = Signal()

    def __init__(self, session: Session, jog: JogPanel, *,
                 calibration: TipCalibrationBlock | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.session = session
        self.jog = jog
        self.calibration = calibration
        # The well to take, by rack slot: the first free one until another
        # is clicked.
        self._chosen: dict[str, str] = {}
        # Show rack clicked, for the tip on now.
        self._rack_shown = False
        self.box = self._build(parent)
        session.robot_state_changed.connect(lambda _s: self.refresh())
        session.robot_busy_changed.connect(when_shown(self.box, self.refresh))
        session.labware_changed.connect(self.refresh)
        session.tip_changed.connect(lambda _t: self.refresh())
        if calibration is not None:
            calibration.changed.connect(self.refresh)
        self.refresh()

    def _build(self, parent) -> QWidget:
        box = card(parent)
        box.layout().addWidget(self._build_header(box))
        self.no_rack = Banner(NO_RACK, tone="warn", parent=box)
        self.back_to_deck = self.no_rack.add_action("Back to Deck")
        self.back_to_deck.clicked.connect(
            lambda: self.session.page_requested.emit("labware"))

        self.rack_view = QWidget(box)
        view = QVBoxLayout(self.rack_view)
        view.setContentsMargins(0, 0, 0, 0)
        self.rack_hint = muted_label("Click the tip to take.", box)
        view.addWidget(self.rack_hint)
        self.rack_grid = PlateGrid(mini=True, rack=True, parent=box)
        self.rack_grid.well_clicked.connect(self._choose_tip)
        view.addWidget(self.rack_grid)
        self.rack_legend = RackLegend(box)
        view.addWidget(self.rack_legend)
        reserve(self.rack_hint, self.rack_grid, self.rack_legend)
        # The robot's answers change these in the room of the tallest; only
        # a tip going on or off folds the rack, and moves the card under it.
        self.warning = QWidget(box)
        warning = QVBoxLayout(self.warning)
        warning.setContentsMargins(0, 0, 0, 0)
        warning.addWidget(self.no_rack)
        warning.addStretch(1)
        self.rack_stack = choice_stack(self.rack_view, self.warning, parent=box)
        box.layout().addWidget(self.rack_stack)

        self.picking = QWidget(box)
        picking = QHBoxLayout(self.picking)
        picking.setContentsMargins(0, 0, 0, 0)
        picking.addStretch(1)
        self.take_button = primary_button("Pick up", box)
        metrics = self.take_button.fontMetrics()
        self.take_button.setFixedSize(
            max(metrics.horizontalAdvance(f"Pick up {row}12")
                for row in "ABCDEFGH") + 6 * SPACING, PICK_UP_HEIGHT)
        self.take_button.clicked.connect(self._take)
        picking.addWidget(self.take_button)
        reserve(self.take_button)

        self.dropping = QWidget(box)
        dropping = QHBoxLayout(self.dropping)
        dropping.setContentsMargins(0, 0, 0, 0)
        self.drop_button = secondary_button("Drop in trash", box)
        self.drop_button.clicked.connect(self._drop_in_trash)
        self.drop_here_button = secondary_button("Drop in place", box)
        self.drop_here_button.clicked.connect(self._drop_in_place)
        for button in (self.drop_button, self.drop_here_button):
            button.setFixedHeight(DROP_HEIGHT)
            dropping.addWidget(button)
        dropping.addStretch(1)
        self.actions = choice_stack(self.picking, self.dropping, parent=box)
        box.layout().addWidget(self.actions)
        return box

    def _build_header(self, box: QWidget) -> QWidget:
        """The tip's state at a glance: the icon, the title, and under it
        the tip box, a Select once there is a choice."""
        header = QWidget(box)
        header.setObjectName("plain")
        row = QHBoxLayout(header)
        row.setContentsMargins(0, 0, 0, 0)
        self.icon = TipIcon(header)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        lines = QVBoxLayout()
        lines.setContentsMargins(0, 0, 0, 0)
        title = QHBoxLayout()
        self.tip_state = heading("", 2, header)
        title.addWidget(self.tip_state, 1)
        self.rack_fold = QPushButton("Show rack", header)
        self.rack_fold.setObjectName("pathLink")
        self.rack_fold.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rack_fold.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rack_fold.clicked.connect(self._toggle_rack)
        reserve(self.rack_fold)
        title.addWidget(self.rack_fold)
        lines.addLayout(title)
        self.rack_name = QLabel("", header)
        self.rack_name.setObjectName("tipBox")
        self.rack_name.setWordWrap(True)
        self.racks = select(header)
        # A long name is cut, the card keeps its width.
        self.racks.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.racks.setMinimumContentsLength(12)
        # The keys over this page are the gantry's.
        self.racks.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.racks.currentIndexChanged.connect(lambda _i: self.refresh())
        self.rack_line = choice_stack(self.rack_name, self.racks, parent=header)
        lines.addWidget(self.rack_line)
        row.addLayout(lines, 1)
        return header

    @property
    def done(self) -> bool:
        """A tip is on, by the robot's answer."""
        return self.session.tip.attached is True

    def _running(self) -> bool:
        return self.calibration is not None and self.calibration.running

    def _racks(self) -> list[tuple[str, object]]:
        """(slot, definition) of every tip box the robot session holds,
        by slot number."""
        state = self.session.run_state
        if self.session.robot is None or state is None:
            return []
        out = []
        for slot, entry in state.labware.items():
            try:
                definition = resolve_definition(entry.load_name)
            except LabwareError:
                continue
            if definition.is_tiprack:
                out.append((slot, definition))
        return sorted(out, key=lambda r: int(r[0]) if r[0].isdigit() else 99)

    def _rack(self) -> tuple[str, object] | None:
        slot = self.racks.currentData()
        return next((r for r in self._racks() if r[0] == slot), None)

    def _free_wells(self, slot: str, definition) -> list[str]:
        used = self.session.used_tips(slot)
        return [w for column in definition.ordering for w in column
                if w not in used]

    def _well_to_take(self) -> str | None:
        rack = self._rack()
        if rack is None:
            return None
        slot, definition = rack
        chosen = self._chosen.get(slot)
        free = self._free_wells(slot, definition)
        if chosen in free:
            return chosen
        return free[0] if free else None

    def _choose_tip(self, well: str) -> None:
        rack = self._rack()
        if rack is not None:
            self._chosen[rack[0]] = well
        self.refresh()

    def _take(self) -> None:
        rack, well = self._rack(), self._well_to_take()
        if rack is None or well is None or self._running():
            return
        slot, session = rack[0], self.session

        def job(_log):
            session.pick_up_tip(slot, well)

        self._tip_job(job, f"picking up a tip from slot {slot} {well}",
                      f"Tip {well} is on.")

    def _drop_in_trash(self) -> None:
        self._tip_job(lambda _log: self.session.drop_tip_in_trash(),
                      "dropping the tip in the trash", TIP_DROPPED)

    def _drop_in_place(self) -> None:
        self._tip_job(lambda _log: self.session.drop_tip_in_place(),
                      "dropping the tip in place", TIP_DROPPED, moves=False)

    def _tip_job(self, job, what: str, done: str, *,
                 moves: bool = True) -> None:
        if self._running():
            return

        def then(_result):
            show_toast(self.box, done)
            self.refresh()

        # A lease refused is said by the panel, its own job is not.
        if (not self.jog.run_job(job, what=what, then=then, moves=moves)
                and self.jog.busy):
            self.jog.refuse("Robot busy.")
        self.refresh()

    def _toggle_rack(self) -> None:
        self._rack_shown = not self._rack_shown
        self.refresh()

    def _fold_rack(self, folded: bool) -> None:
        if folded != self.rack_stack.isHidden():
            with laid_out_at_once(self.box):
                self.rack_stack.setVisible(not folded)

    def _title(self, connected: bool) -> str:
        tip = self.session.tip
        if not connected or tip.attached is None:
            return "Tip state unknown."
        if not tip.attached:
            return "No tip on"
        return f"Tip {tip.well} is on" if tip.returnable else "A tip is on"

    def refresh(self, *_args) -> None:
        session = self.session
        running = self._running()
        connected = session.robot is not None
        tip = session.tip
        racks = self._racks()
        current = self.racks.currentData()
        wanted = [(f"{d.display_name} · slot {slot}", slot)
                  for slot, d in racks]
        shown = [(self.racks.itemText(i), self.racks.itemData(i))
                 for i in range(self.racks.count())]
        if wanted != shown:
            self.racks.blockSignals(True)
            self.racks.clear()
            for text, slot in wanted:
                self.racks.addItem(text, slot)
            index = self.racks.findData(current)
            self.racks.setCurrentIndex(max(index, 0) if wanted else -1)
            self.racks.blockSignals(False)

        on = tip.attached is True
        have_rack = connected and bool(racks)
        self._rack_shown = self._rack_shown and on
        drawn = have_rack and (self._rack_shown or not on)
        missing = connected and not racks
        self.no_rack.setVisible(missing)
        self.rack_stack.setCurrentWidget(
            self.warning if missing else self.rack_view)
        self.actions.setCurrentWidget(self.dropping if on else self.picking)
        self.rack_fold.setVisible(on and have_rack)
        self.rack_fold.setText("Hide rack" if self._rack_shown else "Show rack")
        self.rack_hint.setVisible(have_rack and not on)
        self.rack_grid.setVisible(drawn)
        self.rack_legend.setVisible(drawn)
        self.rack_grid.read_only = on
        self.take_button.setVisible(have_rack and not on)
        self._fold_rack(on and not drawn)
        self.rack_name.setText(wanted[0][0] if len(wanted) == 1 else "")
        self.rack_line.setCurrentWidget(
            self.racks if len(wanted) > 1 else self.rack_name)
        rack = self._rack()
        if rack is not None:
            slot, definition = rack
            if self.rack_grid.wells != [w for c in definition.ordering
                                        for w in c]:
                self.rack_grid.set_ordering(definition.ordering)
            self.rack_grid.set_used(session.used_tips(slot))
        well = self._well_to_take()
        self.rack_grid.set_current(well)
        self.take_button.setText(f"Pick up {well}" if well else "Pick up")
        free = not session.robot_lease.busy and not running
        known = connected and free and tip.attached is not None
        self.take_button.setEnabled(known and not on and well is not None)

        self.tip_state.setText(self._title(connected))
        self.icon.set_on(on and connected)
        for button in (self.drop_button, self.drop_here_button):
            button.setVisible(on)
            button.setEnabled(known and on)
        self.changed.emit()


class TipCalibrationBlock(QObject):
    """The "Calibrate the tip" card and its run, for any page or sheet with
    a session, a jog panel and a picture: `box` goes into the host's layout.

    The run claims the robot's lease as `holder` (`run=True`: STOP, and the
    pill by `shell.RUNS[holder]`, whose page is asked `run_activity`). While
    it runs the host's `jog` is hidden - its keys given up, the touch-up's
    panel the only thing that moves the robot - and `view` shows the camera
    the run looks through. `done` is the tip on calibrated in this robot
    session (`readiness.tip_calibration_status`); `calibrated` is emitted
    when a run or the fine-tune has saved, `changed` after every refresh.
    The cameras are opened by `open_cameras`, which the host calls when it
    is shown.
    """

    # Emitted from the worker thread when the routine waits for the
    # operator at the disc. A signal, so that the slot runs on the GUI
    # thread whatever thread asked.
    disc_requested = Signal()
    # From the worker thread: a frame's boxes, (camera role, items), as the
    # model gives them; and the gantry about to move.
    frame_seen = Signal(object)
    moving_seen = Signal()
    changed = Signal()
    calibrated = Signal()

    def __init__(self, session: Session, jog: JogPanel, view: CameraView, *,
                 holder: str = RUN_HOLDER, parent: QWidget | None = None):
        super().__init__(parent)
        self.session = session
        self.jog = jog
        self.view = view
        self.holder = holder
        self._worker: Worker | None = None
        self._phase: str | None = None
        self._disc_seen = False
        self._gate = threading.Event()
        self._aborted = False
        # What the last start or run left to say, until the next one; a
        # failure apart, in its banner.
        self._outcome = ""
        self._failure = ""
        # Where the path was last put (`_place`).
        self._at: str | None = None
        # The crosshair the last calibration found, robot XY: what the
        # fine-tune measures from (else `_crosshair_xy`'s guess).
        self._crosshair: tuple[float, float] | None = None
        # Where the gantry is, by whichever panel read it last.
        self._pose: tuple[float, float, float] | None = None
        # Adjust by hand was clicked, and neither saved nor canceled yet.
        self._adjusting = False
        # A fine-tune step was taken since the tip was put on the crosshair.
        self._nudged = False
        # By hand: the run's result, until Save or Cancel, and what the
        # offset is recorded with (tip type, robot session, pick-up).
        self._hand: HandStart | None = None
        self._hand_record: tuple = ()
        # The last frame's boxes over the live picture, (camera role, items),
        # until the gantry moves; and the camera the routine reads with.
        self._boxes: tuple | None = None
        self._seeing: str | None = None
        self._marks_drawn: list = []
        self.opener = CameraOpener(session, self)
        self.box = self._build(parent)

        self.disc_requested.connect(self._at_disc)
        self.frame_seen.connect(self._show_frame)
        self.moving_seen.connect(self._wipe_boxes)
        self.detections_chip = view.add_chip("Detections")
        self.detections_chip.setChecked(True)
        self.detections_chip.setToolTip("What the calibration detected.")
        self.detections_chip.toggled.connect(lambda _on: self._show_marks())
        for panel in (self.jog, self.touch_jog):
            panel.pose_changed.connect(self._on_pose)
        self.touch_jog.moved.connect(self._on_nudge)
        for panel in (self.jog, self.touch_jog):
            panel.moved.connect(self._wipe_boxes)
        # One screen, one fold, whichever pad is over the picture.
        self.jog.pad.fold_changed.connect(self.touch_jog.pad.set_folded)
        self.touch_jog.pad.fold_changed.connect(self.jog.pad.set_folded)
        session.camera_opened.connect(lambda _l: self.refresh())
        session.camera_closed.connect(lambda _l: self.refresh())
        session.robot_state_changed.connect(lambda _s: self.refresh())
        session.robot_busy_changed.connect(when_shown(self.box, self.refresh))
        session.profile_changed.connect(lambda _p: self.refresh())
        session.settings_changed.connect(lambda _s: self.refresh())
        session.labware_changed.connect(self.refresh)
        # The window's Stop: a wait for the operator ends the run with
        # nothing saved. A second Stop halts the robot.
        session.stop_requested.connect(self._on_stop)
        session.tip_changed.connect(lambda _t: self.refresh())
        self.refresh()

    def _build(self, parent) -> QWidget:
        """The heading and chip, the path, the fine-tune, in one card: dimmed
        as one until a tip is on, hidden as one on Liquid's Tip step."""
        box = card(parent)
        column = box.layout()
        # A host whose own step card names it hides this row.
        self.heading = QWidget(box)
        self.heading.setObjectName("plain")
        head = QHBoxLayout(self.heading)
        head.setContentsMargins(0, 0, 0, 0)
        head.addWidget(heading("Calibrate the tip", 2), 1)
        self.chip = QLabel(NOT_DONE, self.heading)
        self.chip.setObjectName("pathChip")
        head.addWidget(self.chip)
        column.addWidget(self.heading)
        self.first_tip = muted_label(FIRST_A_TIP, box)
        column.addWidget(self.first_tip)

        self.go_button = primary_button("Go to the disc", box)
        self.go_button.clicked.connect(self._start)
        # What stops Go, or what the run is doing: said here, its line kept
        # so that the items under it stay.
        self.checks = muted_label("", box)
        self.checks.setWordWrap(True)
        reserve(self.checks)
        self.yes_button = primary_button("Yes, calibrate", box)
        self.yes_button.clicked.connect(self._yes_calibrate)
        self.spinner = QProgressBar(box)
        self.spinner.setRange(0, 0)                  # turning, no amount
        self.spinner.setTextVisible(False)
        self.spinner.setFixedHeight(6)
        self.path = PathSteps([
            PathItem(GO, "Camera over the disc", "Camera is over the disc",
                     path_body("Put the crosshair disc on the calibration module. "
                           "The camera then goes to it.",
                           self.go_button, self.checks)),
            PathItem(CHECK, "Disc in the picture", "Disc is in the picture",
                     path_body("Is the disc with the crosshair in the picture? If "
                           "not, put it on the calibration module now.",
                           self.yes_button)),
            PathItem(FIND, "Find the tip", "Tip found",
                     path_body("The robot finds the tip under the camera by "
                           "itself.", self.spinner), link_text="Redo"),
            PathItem(HAND, "Center the tip by hand", "Tip centered",
                     self._hand_body(box), link_text="Redo"),
            PathItem(FINE, FINE_TITLE, FINE_TITLE,
                     self._fine_body(box, parent)),
        ], box)
        self.path.link_clicked.connect(lambda _key: self._start())
        column.addWidget(self.path)
        # Shows nothing itself: its pad is over the picture.
        column.addWidget(self.touch_jog)

        self.failure = Banner("", tone="danger", parent=box)
        self.failure.hide()
        column.addWidget(self.failure)
        # What is left to say with the path at its end.
        self.end_note = muted_label("", box)
        self.end_note.setWordWrap(True)
        column.addWidget(self.end_note)

        self._dim = QGraphicsOpacityEffect(box)
        self._dim.setOpacity(NO_TIP_OPACITY)
        box.setGraphicsEffect(self._dim)
        return box

    def _fine_body(self, box: QWidget, host) -> QWidget:
        """The fine item's body: Adjust by hand offered, or adjusting."""
        self.adjust_button = primary_button("Adjust by hand", box)
        self.adjust_button.clicked.connect(self._adjust)
        self.tune_away = muted_label(TIP_AWAY, box)
        reserve(self.tune_away)
        self.offer_box = path_body("Optional. If the tip is not on the central "
                               "crosshair, move it there by hand.",
                               self.adjust_button, self.tune_away)

        self.tune_save_button = primary_button("Save", box)
        self.tune_save_button.clicked.connect(self._save_tune)
        self.tune_cancel_button = secondary_button("Cancel", box)
        self.tune_cancel_button.clicked.connect(self._cancel_tune)
        buttons = QWidget(box)
        buttons.setObjectName("plain")
        row = QHBoxLayout(buttons)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(SPACING)
        row.addWidget(self.tune_save_button)
        row.addWidget(self.tune_cancel_button)
        row.addStretch(1)
        # XY only: a Z step here pushes the tip into the disc. Its pad is
        # over the picture; the panel itself shows nothing.
        self.touch_jog = JogPanel(self.session, shortcut_host=host,
                                  xy_only=True, parent=box)
        self.touch_jog.show_position_on(self.view)
        self.touch_jog.hide()
        self.adjust_box = path_body("Move the tip onto the central crosshair with "
                                "Controls on the picture, then save.",
                                buttons)
        self.adjust_box.hide()

        body = QWidget(box)
        body.setObjectName("plain")
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.offer_box)
        column.addWidget(self.adjust_box)
        return body

    def _hand_body(self, box: QWidget) -> QWidget:
        """Center the tip by hand's body: Save and Cancel."""
        self.hand_save_button = primary_button("Save", box)
        self.hand_save_button.clicked.connect(self._save_hand)
        self.hand_cancel_button = secondary_button("Cancel", box)
        self.hand_cancel_button.clicked.connect(self._cancel_hand)
        buttons = QWidget(box)
        buttons.setObjectName("plain")
        row = QHBoxLayout(buttons)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(SPACING)
        row.addWidget(self.hand_save_button)
        row.addWidget(self.hand_cancel_button)
        row.addStretch(1)
        return path_body("Move the tip onto the central crosshair with "
                         "Controls on the picture, then save.", buttons)

    def _by_hand(self) -> bool:
        return self.session.settings.tip_cal_mode == "hand"

    @property
    def centering(self) -> bool:
        """By hand: the run left the tip to be centered, not saved yet."""
        return self._hand is not None

    @property
    def done(self) -> bool:
        """The tip on is calibrated, in this robot session."""
        return tip_calibration_status(self.session)[0]

    @property
    def running(self) -> bool:
        """A calibration run is under way, its waits included."""
        return self._phase is not None

    def _stored_position(self):
        profile = self.session.profile
        if profile is None:
            return None
        return profile.positions.get(POSITION_NAME)

    def _crosshair_xy(self) -> tuple[float, float] | None:
        """Where the crosshair is, robot XY: the last calibration's, else
        the middle of the picture from the calibration position through the
        pixel map - the camera is set over the disc there."""
        if self._crosshair is not None:
            return self._crosshair
        profile, stored = self.session.profile, self._stored_position()
        if profile is None or profile.pixel_map is None or stored is None:
            return None
        pmap = PixelMap(profile.pixel_map)
        x, y = pmap.to_robot(pmap.config.cu, pmap.config.cv, stored[:2])
        return float(x), float(y)

    def _start_offset(self) -> tuple[float, float]:
        """Where the routine first looks for the tip: the profile's offset,
        else the start offset in Settings."""
        profile = self.session.profile
        offset = profile.calibration.pipette_offset if profile else None
        if offset is not None:
            return offset.dx, offset.dy
        return tuple(self.session.settings.tip_cal_start_offset)

    def _readiness(self) -> list[str]:
        """What stops the routine from starting, as sentences. The step's
        own needs - the robot, the camera calibration, the calibration
        position - are the step banner's; these are what is left."""
        session, problems = self.session, []
        profile = session.profile
        if session.robot is None:
            problems.append("The robot is not connected.")
        if profile is None:
            problems.append("No profile loaded.")
        elif profile.pixel_map is None:
            problems.append("The camera is not calibrated.")
        if profile is not None and self._stored_position() is None:
            problems.append("The calibration position is not set.")
        if session.robot is not None and session.tip.attached is not True:
            problems.append(FIRST_A_TIP)
        over, under = self._over_camera(), self._under_camera()
        if over is None:
            problems.append("The upper camera is not open yet.")
        if under is None:
            problems.append("The lower camera is not open yet.")
        else:
            mode = self._calibration_mode(self.session.lower_camera_label)
            if mode is not None and tuple(under.resolution) != mode:
                problems.append(f"The lower camera is opening at {mode[0]}x"
                                f"{mode[1]}.")
        if over is not None and over is under:
            problems.append("The upper and lower camera are the same camera.")
        if self._start_offset() == (0.0, 0.0):
            problems.append("The start offset in Settings is not set.")
        elif profile is not None and self._stored_position() is not None:
            # About where the tip goes down: the disc is under the camera.
            x, y = self._stored_position()[:2]
            dx, dy = self._start_offset()
            why = session.motion.refused(
                (x + dx, y + dy, session.settings.tip_cal_height_mm))
            if why:
                problems.append(f"Not reachable: {why}.")
        return problems

    def _tip_type(self) -> str | None:
        """What the offset is recorded against: the tip type set in Settings,
        else the rack the tip came from, else the last offset's."""
        typed = self.session.settings.tip_cal_tip_type.strip()
        if typed:
            return typed
        tip, state = self.session.tip, self.session.run_state
        if tip.returnable and state is not None:
            entry = state.labware.get(tip.slot)
            if entry is not None:
                return entry.load_name
        profile = self.session.profile
        offset = profile.calibration.pipette_offset if profile else None
        return offset.tip_type if offset is not None else None

    def _start(self) -> None:
        if self._running():
            return
        problems = self._readiness()
        if problems:
            self._outcome = problems[0]
            self.refresh()
            return
        session = self.session
        settings = session.settings
        robot, profile = session.robot, session.profile
        motion = session.motion
        over, under = self._over_camera(), self._under_camera()
        target = profile.calibration.tip_target
        pmap = PixelMap.from_config(profile.pixel_map)
        stored = self._stored_position()
        current = self._start_offset()
        frames, verify = settings.tip_cal_frames, settings.tip_cal_verify
        height = settings.tip_cal_height_mm
        tip_type = self._tip_type()
        mock = session.mock
        device = settings.inference_device
        # Which tip is measured: the offset holds for it alone
        # (`readiness.tip_calibration_status`).
        robot_session = (session.run_state.run_id
                         if session.run_state is not None else None)
        tip_pickup = session.tip.pickup
        wait = self._wait
        by_hand = self._by_hand()
        on_frame, on_move = self._on_frame, self.moving_seen.emit

        def job(log):
            log("loading the tip detector")
            detector = load_tip_detector(profile, mock=mock, robot=robot,
                                         device=device)
            standin = bool(getattr(detector, "is_standin", False))
            if standin:
                log(STANDIN_NOTE)
            # The camera over the disc, the tip up at the travel height: its
            # stored Z is not used. The tip goes down only in the routine,
            # once the upper camera has found the crosshair, beside it.
            log(f"camera to {POSITION_NAME} "
                f"({stored[0]:.2f}, {stored[1]:.2f}), the tip up")
            motion.camera_to(stored[:2], log=log)
            wait(self.disc_requested, "waiting for you: check the disc, "
                 "then Yes, calibrate")
            time.sleep(0.5)
            # What the cameras saw, every detection drawn, for a person
            # to look at: Images\tip_calibration\<when>.
            images = (None if standin else
                      paths.images_dir() / "tip_calibration"
                      / datetime.now().strftime("%Y%m%d_%H%M%S"))
            log(f"starting from ({current[0]:+.3f}, {current[1]:+.3f}) mm, "
                f"{frames} frames per reading"
                + (f", tip {tip_type}" if tip_type else "")
                + (", by hand" if by_hand else ""))
            if by_hand:
                try:
                    start = start_by_hand(
                        robot, over, under, detector, pmap, target=target,
                        current_offset=current, height=height, frames=frames,
                        profile=profile, images_to=images,
                        on_frame=on_frame, on_move=on_move, log=log)
                finally:
                    session.refresh_lights()
                pose = tuple(float(v) for v in xyz(robot))
                return HAND, start, pose
            try:
                result = calibrate_pipette_offset(
                    robot, over, under, detector, pmap, target=target,
                    current_offset=current, height=height, frames=frames,
                    verify=verify,
                    tip_type=tip_type, profile=profile,
                    manual_touch_up=None, robot_session=robot_session,
                    tip_pickup=tip_pickup, images_to=images,
                    on_frame=on_frame, on_move=on_move, log=log)
            finally:
                # It switches the lights on when it finds them off.
                session.refresh_lights()
            # The tip is on the crosshair, offset by what was measured, and
            # left there for the fine-tune.
            pose = tuple(float(v) for v in xyz(robot))
            offset = result.offset
            crosshair = (pose[0] - offset.dx, pose[1] - offset.dy)
            return result, standin, crosshair, pose

        # The robot for the whole calibration, the wait included.
        lease = session.robot_lease.claim(self.holder, run=True)
        if lease is None:
            self._outcome = session.robot_lease.refusal
            self.refresh()
            return
        self._outcome = self._failure = ""
        self._adjusting = self._nudged = False
        self._hand = None
        self._hand_record = (tip_type, robot_session, tip_pickup)
        self._boxes = self._seeing = None
        self._disc_seen = False
        self._phase = MOVING
        worker = Worker(job, what="calibrating the pipette", lease=lease)
        self._worker = worker
        worker.message.connect(self._on_message)
        worker.finished.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        log.info("pipette calibration: started")
        worker.start()
        self.refresh()

    # A wait, from the worker's side: ask, then wait for the GUI.
    def _wait(self, signal, line: str) -> None:
        self._gate.clear()
        self._aborted = False
        worker = self._worker
        if worker is not None:
            # The activity line, and the log: the calibration is not
            # working now, it is waiting for the operator.
            worker._on_message(line)
        signal.emit()
        self._gate.wait()
        if self._aborted:
            raise TouchUpAborted("stopped while waiting for you")

    # ...and from the GUI's side.
    def _at_disc(self) -> None:
        self._phase = DISC
        self.refresh()

    def _disc_there(self) -> None:
        if self._phase == DISC:
            self._disc_seen = True
            self.refresh()

    def _calibrate(self) -> None:
        if self._phase == DISC and self._disc_seen:
            self._phase = MEASURING
            self._gate.set()
            self.refresh()

    def _yes_calibrate(self) -> None:
        """One click, the two calls in turn."""
        self._disc_there()
        self._calibrate()

    def _on_pose(self, pose) -> None:
        if pose is not None:
            self._pose = tuple(float(v) for v in pose)
            self.refresh()

    def _on_nudge(self) -> None:
        # Only a step of the fine-tune's own: the panel's other jobs (a
        # read, a move from elsewhere) are nothing to save.
        if self._adjusting and self._tuning():
            self._nudged = True
        self.refresh()

    def _in_line_with_crosshair(self) -> bool:
        """By the pose last read, the tip is within `TUNE_RANGE_MM` of the
        crosshair plus the saved offset in XY, at whatever height."""
        profile = self.session.profile
        offset = profile.calibration.pipette_offset if profile else None
        crosshair = self._crosshair_xy()
        if self._pose is None or offset is None or crosshair is None:
            return False
        x, y, _z = self._pose
        return math.hypot(x - crosshair[0] - offset.dx,
                          y - crosshair[1] - offset.dy) <= TUNE_RANGE_MM

    def _over_crosshair(self) -> bool:
        """The tip is over the crosshair, by the pose last read: in line with
        it, at the calibration's height."""
        if not self._in_line_with_crosshair():
            return False
        height = self.session.settings.tip_cal_height_mm
        return abs(self._pose[2] - height) <= TUNE_RANGE_MM

    def _tuning(self) -> bool:
        """The fine-tune can be done: calibrated, the fine-tune on in
        Settings, nothing running, the tip over the crosshair - at once
        after Calibrate, which leaves it there."""
        return (self.session.settings.tip_cal_touch_up and not self._by_hand()
                and not self.running and self.done and self._over_crosshair())

    def _adjust(self) -> None:
        """Adjust by hand: the fine-tune's pad up and open."""
        if self._tuning():
            self._adjusting = True
            self.touch_jog.pad.set_folded(False)
            self.refresh()

    def _cancel_tune(self) -> None:
        """Nothing saved; the tip stays where it is."""
        self._adjusting = self._nudged = False
        self.refresh()

    def _follow_tuning(self, tuning: bool) -> None:
        """A step not saved holds while the tip it moved is on, in line with
        the crosshair; adjusting holds while the fine-tune can go on, or such
        a step is left to answer for."""
        if not (self.done and self.session.settings.tip_cal_touch_up
                and self._in_line_with_crosshair()):
            self._nudged = False
        if not tuning and not self._nudged:
            self._adjusting = False

    def _save_tune(self) -> None:
        """The offset the tip is at now, read and saved: a short job."""
        profile = self.session.profile
        crosshair = self._crosshair_xy()
        if (profile is None or crosshair is None or not self._nudged
                or profile.calibration.pipette_offset is None):
            return
        robot = self.session.robot

        def saved(pose) -> str:
            old = profile.calibration.pipette_offset
            x, y, _z = (float(v) for v in pose)
            offset = old.model_copy(update={
                "dx": x - crosshair[0], "dy": y - crosshair[1],
                "method": "auto+manual",
                "measured_at": datetime.now(timezone.utc)})
            profile.set_pipette_offset(offset)
            profile.save_calibration(backup=False)
            log.info("pipette offset fine-tuned: dx %+.3f dy %+.3f mm",
                     offset.dx, offset.dy)
            self._adjusting = self._nudged = False
            self.session.profile_changed.emit(profile)
            show_toast(self.box, "Fine-tune saved.")
            self.refresh()
            self.calibrated.emit()
            return ""

        if not self.touch_jog.run_job(lambda _log: xyz(robot), moves=False,
                                      what="reading the tip's position",
                                      then=saved):
            self.touch_jog.refuse(self.session.robot_lease.refusal)
        self.refresh()

    def _save_hand(self) -> None:
        """By hand: the offset the tip is at now, read and saved."""
        start, profile = self._hand, self.session.profile
        if start is None or profile is None:
            return
        robot = self.session.robot
        tip_type, robot_session, tip_pickup = self._hand_record

        def saved(pose) -> str:
            if self._hand is not start:
                return ""
            offset = save_by_hand(start, pose, profile=profile,
                                  tip_type=tip_type,
                                  robot_session=robot_session,
                                  tip_pickup=tip_pickup, log=log.info)
            log.info("pipette offset centered by hand: dx %+.3f dy %+.3f mm",
                     offset.dx, offset.dy)
            self._hand = None
            self._pose = tuple(float(v) for v in pose)
            self.session.profile_changed.emit(profile)
            show_toast(self.box, CALIBRATED)
            self.refresh()
            self.calibrated.emit()
            return ""

        if not self.touch_jog.run_job(lambda _log: xyz(robot), moves=False,
                                      what="reading the tip's position",
                                      then=saved):
            self.touch_jog.refuse(self.session.robot_lease.refusal)
        self.refresh()

    def _cancel_hand(self) -> None:
        """By hand: nothing saved; the tip stays where it is."""
        if self._hand is None:
            return
        self._hand = None
        show_toast(self.box, STOPPED)
        self.refresh()

    # -- the readings on the picture ------------------------------------------

    def _on_frame(self, name: str, index: int, frame, dets) -> None:
        """The routine's hook, on the worker's thread: the frame's boxes."""
        role = "over" if name == "1_upper" else "under"
        self.frame_seen.emit((role, view_items(frame.shape, [dets],
                                               first=index)))

    def _show_frame(self, boxes) -> None:
        self._seeing = boxes[0]
        self._boxes = boxes
        self.refresh()

    def _wipe_boxes(self, *_args) -> None:
        """The gantry moves: the boxes are no longer where it is."""
        if self._boxes is not None:
            self._boxes = None
            self._show_marks()

    def _show_marks(self) -> None:
        """The last frame's boxes over its camera's live picture, or nothing
        with Detections off."""
        items: list = []
        if self.detections_chip.isChecked() and self._boxes is not None:
            role, boxes = self._boxes
            camera = (self._over_camera() if role == "over"
                      else self._under_camera())
            if camera is not None and self.view.camera is camera:
                items = boxes
        # By identity: the items hold arrays, and a repaint per refresh is
        # what this saves.
        if items is not self._marks_drawn and (items or self._marks_drawn):
            self._marks_drawn = items
            self.view.set_overlay_items(items)

    def _on_stop(self) -> None:
        if self._phase == DISC:
            self._abort()

    def _abort(self) -> None:
        self._aborted = True
        self._gate.set()
        self.refresh()

    def _on_message(self, text: str) -> None:
        log.info("pipette calibration: %s", text)

    def _on_finished(self, payload) -> None:
        self._worker = None
        self._phase = None
        if payload[0] == HAND:
            _hand, start, pose = payload
            self._hand = start
            self._crosshair = tuple(float(v) for v in start.target_xy)
            self._pose = pose
            self._outcome = ""
            # Its pad up and open, from steps the start offset's error needs.
            self.touch_jog.pad.set_folded(False)
            self.touch_jog.set_step(HAND_STEP_MM)
            log.info("pipette calibration: the tip is left to center by hand")
            self.refresh()
            return
        result, standin, crosshair, pose = payload
        offset: PipetteOffset = result.offset
        self._crosshair = crosshair
        self._pose = pose
        self._nudged = False
        self._outcome = STANDIN_NOTE if standin else ""
        log.info("pipette offset calibrated: dx %+.3f dy %+.3f mm (%s)",
                 offset.dx, offset.dy, offset.method)
        profile = self.session.profile
        if profile is not None:
            log.info("pipette calibration: saved to %s\n%s",
                     profile.path / "calibration.json", result)
            self.session.profile_changed.emit(profile)
        show_toast(self.box, CALIBRATED)
        self.refresh()
        self.calibrated.emit()

    def _on_failed(self, reason: str) -> None:
        self._worker = None
        self._phase = None
        error = getattr(self.sender(), "error", None)
        if isinstance(error, TouchUpAborted):
            log.info("pipette calibration stopped: %s", reason)
            show_toast(self.box, STOPPED)
        else:
            log.error("pipette calibration failed: %s", reason)
            self._failure = f"Calibration failed: {reason} {NOTHING_SAVED}"
        self.refresh()

    # -- display -------------------------------------------------------------

    def _running(self) -> bool:
        return self._worker is not None and self._worker.running

    def run_activity(self) -> str | None:
        """For the top bar's pill: "waiting" while the run waits for the
        operator at the disc."""
        return "waiting" if self._phase == DISC else None

    def refresh(self, *_args) -> None:
        self.session.run_activity_changed.emit()
        running = self.running
        if self._hand is not None and (self.session.tip.attached is not True
                                       or self.session.tip.pickup
                                       != self._hand_record[2]):
            self._hand = None                # the tip it was for is gone
        centering = self._hand is not None and not running
        tuning = self._tuning()
        self._follow_tuning(tuning)
        adjusting = self._adjusting and tuning
        # The host's jog panel only while nothing runs and the fine-tune's
        # pad is down: hidden, its keys are given up - one pad, one set.
        self.touch_jog.setVisible(adjusting or centering)
        self.jog.setVisible(not running and not adjusting and not centering)
        if centering:
            profile = self.session.profile
            self.touch_jog.set_view_axes(profile.calibration.tip_target.axes)
        if adjusting:
            profile = self.session.profile
            # The lower camera is turned and mirrored: through TipTarget.axes
            # the arrows move the tip the way they point on its picture.
            self.touch_jog.set_view_axes(profile.calibration.tip_target.axes)
            self.touch_jog.set_step(TOUCH_UP_STEP_MM)
        self._show(running, tuning, adjusting)
        # The camera the routine reads with while it measures, the boxes'
        # while they stand (a failed reading's included); else the upper
        # camera finds the disc and the lower one sees the tip.
        if self._boxes is not None:
            lower = self._boxes[0] == "under"
        elif self._phase == MEASURING:
            lower = self._seeing == "under"
        else:
            lower = (centering or not running and self.done
                     and self._over_crosshair())
        self.view.set_camera(self._under_camera() if lower
                             else self._over_camera())
        self._show_marks()
        # The host's pad follows the picture shown: over the lower camera's,
        # turned and mirrored, its arrows go through TipTarget.axes too, or
        # left on the screen moves the tip up on the picture.
        axes = (self.session.profile.calibration.tip_target.axes
                if lower and self.session.profile is not None else None)
        if check_view_axes(axes) != self.jog._view_axes:
            self.jog.set_view_axes(axes)
        self.changed.emit()

    def _place(self, on: bool, measured: bool) -> str | None:
        """Where the path is: an item, its end, or None with nothing to do
        yet. A run's phase first: Redo goes through the items again while
        the calibration before it still holds."""
        hand = self._by_hand()
        if self.running:
            return {MOVING: GO, DISC: CHECK,
                    MEASURING: HAND if hand else FIND}[self._phase]
        if self._hand is not None:
            return HAND
        if measured:
            return (FINE if self.session.settings.tip_cal_touch_up
                    and not hand else END)
        return GO if on else None

    def _show_path(self, place: str | None) -> None:
        if place == self._at:
            return
        self._at = place
        if place == END:
            self.path.set_all_done()
        elif place is None:
            self.path.set_all_later()
        else:
            self.path.set_current(place)

    def _show_chip(self, running: bool, measured: bool) -> None:
        text = (IN_PROGRESS if running else DONE_CHIP if measured
                else NOT_DONE)
        if self.chip.text() != text:
            self.chip.setText(text)
            self.chip.setProperty("state", text.lower().replace(" ", "-"))
            self.chip.style().unpolish(self.chip)
            self.chip.style().polish(self.chip)

    def _show(self, running: bool, tuning: bool, adjusting: bool) -> None:
        session = self.session
        on = session.tip.attached is True
        # Dimmed until a tip is on; never while its own run goes on.
        dimmed = not on and not running
        self.box.setEnabled(not dimmed)
        self._dim.setEnabled(dimmed)
        self.first_tip.setVisible(dimmed)
        measured = tip_calibration_status(session)[0]
        problems = [] if running else self._readiness()
        phase = self._phase
        place = self._place(on, measured)
        hand = self._by_hand()
        self.path.set_hidden(FIND, hand)
        self.path.set_hidden(HAND, not hand)
        self.path.set_hidden(FINE, hand or not session.settings.tip_cal_touch_up)
        self._show_path(place)
        self._show_chip(running, measured)

        free = not running and not session.robot_lease.busy
        self.go_button.setEnabled(free and not problems)
        self.yes_button.setEnabled(phase == DISC)
        for key in (FIND, HAND):
            redo = self.path.link(key)
            redo.setEnabled(free and not problems)
            redo.setToolTip(problems[0] if problems else "")
        centering = self._hand is not None and not running
        self.hand_save_button.setEnabled(
            centering and not self.touch_jog.busy
            and not session.robot_lease.busy)
        self.hand_cancel_button.setEnabled(centering)

        lines = [self._outcome] if self._outcome else []
        if problems and on:
            lines.append(problems[0])
        note = "\n".join(lines)
        self.checks.setText(MOVING_LINE if phase == MOVING else note)
        self.checks.setVisible(bool(self.checks.text()))
        self.end_note.setText(note if place in (FINE, END) else "")
        self.end_note.setVisible(bool(self.end_note.text()))
        self.failure.set_text(self._failure)
        self.failure.setVisible(bool(self._failure) and not dimmed)

        with laid_out_at_once(self.box):
            self.offer_box.setVisible(not self._adjusting)
            self.adjust_box.setVisible(self._adjusting)
        self.adjust_button.setEnabled(tuning and free)
        self.tune_away.setVisible(not tuning)
        self.tune_save_button.setEnabled(
            adjusting and self._nudged and not self.touch_jog.busy
            and not session.robot_lease.busy)
        self.tune_save_button.setToolTip("" if tuning else TIP_AWAY)

    # -- cameras -------------------------------------------------------------

    def _over_camera(self):
        label = self.session.upper_camera_label
        return self.session.camera(label) if label else None

    def _under_camera(self):
        label = self.session.lower_camera_label
        return self.session.camera(label) if label else None

    def open_cameras(self) -> None:
        """Both: the upper camera finds the disc and the lower one measures
        the tip, and the routine refuses to start without either. The lower
        one in the profile's mode, which is what the routine checks: the
        Picking page's clips may have left it in a faster one."""
        self.opener.ensure(self.session.upper_camera_label)
        lower = self.session.lower_camera_label
        self.opener.ensure(lower, self._calibration_mode(lower))
        self.refresh()

    def _calibration_mode(self, label: str | None):
        """The mode the routine measures the lower camera in: its profile
        default (`calibrate_pipette._expected_under_resolution`)."""
        profile = self.session.profile
        spec = profile.cameras.get(label) if profile and label else None
        return (tuple(int(v) for v in spec.default_resolution)
                if spec is not None else None)


def _to_calibration(name: str) -> property:
    """A page attribute that is the calibration block's, read and set."""
    return property(lambda page: getattr(page.calibration, name),
                    lambda page, value: setattr(page.calibration, name, value))


class PipetteCalibration(QWidget):
    """The Tip step: the picture, the two blocks and the page's jog panel."""

    def __init__(self, session: Session, parent: QWidget | None = None):
        super().__init__(parent)
        self.session = session
        self._task: str | None = None

        self.view = CameraView(self)
        self.jog = JogPanel(self.session, shortcut_host=self,
                            parent=self)
        self.jog.show_position_on(self.view)
        self.calibration = TipCalibrationBlock(session, self.jog, self.view,
                                               parent=self)
        # The path's buttons move the robot here. Both pads: they share it.
        self.jog.pad.set_folded(True)
        self.tip = TipOnBlock(session, self.jog, calibration=self.calibration,
                              parent=self)
        # One column: the steps read top to bottom.
        panel = QWidget(self)
        column = QVBoxLayout(panel)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SPACING)
        for widget in (self.tip.box, self.calibration.box, self.jog):
            column.addWidget(widget)
        column.addStretch(1)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(SPACING * 2, SPACING * 2, SPACING * 2,
                                  SPACING * 2)
        layout.setSpacing(SPACING)
        layout.addWidget(FeedRow(self.view, scroll_column(panel, PANEL_WIDTH)),
                         1)
        self.calibration.changed.connect(self._show_task)

        # The blocks' widgets, by the names the page has always had.
        self.opener = self.calibration.opener
        self.calibration_box = self.calibration.box
        for name in ("no_rack", "back_to_deck", "racks", "rack_hint",
                     "rack_grid", "take_button", "tip_state", "drop_button",
                     "drop_here_button"):
            setattr(self, name, getattr(self.tip, name))
        for name in ("path", "chip", "go_button", "yes_button", "spinner",
                     "checks", "adjust_button", "tune_away", "touch_jog",
                     "tune_save_button", "tune_cancel_button",
                     "hand_save_button", "hand_cancel_button",
                     "detections_chip"):
            setattr(self, name, getattr(self.calibration, name))
        self._refresh()

    _worker = _to_calibration("_worker")
    _crosshair = _to_calibration("_crosshair")
    _readiness = _to_calibration("_readiness")

    def set_task(self, task: str | None) -> None:
        """The task the step is shown in: Liquid's has no calibration."""
        self._task = task
        self._refresh()

    def _show_task(self) -> None:
        self.calibration.box.setVisible(self._task != "liquid")

    def run_activity(self) -> str | None:
        return self.calibration.run_activity()

    def footer_line(self) -> tuple[str, bool]:
        """The footer's sentence, and whether it is a result (TIP.md §3.4)."""
        on = self.session.tip.attached is True
        if self._task == "liquid":
            return ("", False) if on else ("Put a tip on.", False)
        if self.calibration.done:
            return CALIBRATED, True
        return ("Calibrate the tip to go on." if on
                else "Put a tip on, then calibrate it."), False

    # -- a value typed and not saved (`MainWindow._ask_unsaved`) -------------

    def unsaved(self) -> str:
        if self.calibration.centering:
            return NOT_CENTERED
        return ("Tip calibration: the fine-tune is not saved."
                if self.calibration._nudged else "")

    def save_unsaved(self) -> None:
        if self.calibration.centering:
            self.calibration._save_hand()
        else:
            self.calibration._save_tune()

    def discard_unsaved(self) -> None:
        if self.calibration.centering:
            self.calibration._cancel_hand()
        else:
            self.calibration._cancel_tune()

    def _refresh(self, *_args) -> None:
        self.calibration.refresh()

    def _abort(self) -> None:
        self.calibration._abort()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.calibration.open_cameras()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        # A minimized window is not the step left.
        if not event.spontaneous():
            self._raise_tip()

    def _raise_tip(self) -> None:
        """Leaving the step: the tip, left low over the crosshair or the
        disc, up to the travel height, so that the next page's first move
        does not start down there. Nothing while the robot's lease is held
        (a run) or the tip is known to be at the travel height already; with
        the window closing the robot is let go first, so nothing then
        either."""
        session = self.session
        if session.robot is None or session.robot_lease.busy:
            return
        motion = session.motion
        travel, pose = motion.travel_z, self.calibration._pose
        if (travel is not None and pose is not None
                and pose[2] >= travel - READ_TOL_MM):
            return

        def job(log):
            motion.raise_tip(log=log)

        self.jog.run_job(job, what="raising the tip")
