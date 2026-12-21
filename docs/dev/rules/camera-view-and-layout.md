# Camera view and layout

### Camera view chrome

Over the picture is only what is used there (REDESIGN §3, MANUAL.md §2.2), in
one overlay style (`theme.overlay_box`, `overlay_button`, #109), what the feeds
have in common in the same places. The status plate at the top left: Manual's TipGauge
(`add_top_left_widget`), the robot's X, Y and Z one per line (fixed font), the
step (`CameraView.set_step_line`), dividers between; nothing under it but
Manual pick Run's height line (`set_height_line`), its row kept. At the top
right the chips (Crosshair, Points, Manual's Past picks, the Tip step's
Detections, Sizes where there is a histogram) and the picture button, left of them the page's buttons (`add_top_widget`, which
restyles them), then the page's lines (`set_status`: found counts, the marker
seen, what holds while it is true). One quiet mouse row bottom-left
(`CameraView.set_mouse_help`, "gesture what it does" per item). No native
checkbox and no axes on a picture. Never the camera name, slot (but in that
height line), resolution, crop, zoom, fps or "TIP EMPTY". All drawn by
`CameraView` in widget pixels, never into the frame and never as a separate
panel.

A message is never on the picture or a line of a page's own under X Y Z:
it is the toast (`widgets.toast`; `JogPanel.tell`, `MainWindow.say`,
`show_toast`), at the window's bottom left on every screen, over the
Footer and a run's status, moving nothing and taking no click. An answer
is green for 3 s; a refusal (`JogPanel.refuse`, `MainWindow.refuse`,
`refusal=True`) red for 6 s. A new one replaces the one showing. A refusal
is a sentence in the operator's words ("Not reachable: Z 50 is below the
platform in slot 8.", `motion.refusal`), no REFUSED, no pose. The
StatusPill carries no message.
A press on a widget floating over the picture (the jog pad's card, the
TipGauge, a page's button) is that widget's, even beside its buttons, and a
press on what is painted there (the plate, the page's lines, the mouse row,
the histogram: `CameraView._chrome`) is nobody's: never a click on the picture. A page whose click moves the robot names
it with `CameraView.set_click_to_move`; without a pixel map that line is
"Use the arrows to move the camera." and no click is sent.

A camera view and its side panel sit in a `widgets.feed_row.FeedRow`: the
picture is 4:3 (the upper camera's) whatever it shows, another shape
letterboxed in it with black bars, so a switch of cameras resizes
nothing, and the box gives way before the panel, still 4:3. The panel's content
keeps its designed width (one 440 px column; two 400 px columns on Manual pick)
and is centered in the rest, its cards never stretched (TIP.md §2.1). Picking
keeps the old rule, the panel taking the rest within 1-2x its designed width
(`side_grows`), until it is redesigned; Liquid's Plan and the camera sheet
have no `FeedRow` and stay as they are for now. Pages carry no title;
the TopBar's breadcrumb is the title.

Manual pick's Run (#113, MANUAL.md §1) is the picture, then
`widgets.work_columns.WorkColumns`: from a window of about 1600 px two columns of
400 px, the work (In place, Aspirate, Dispense, the Retract card pinned under them)
and Points at the full height, its list filling it; under that one column of 420
px, Points a card after Dispense, folded by default (`FoldCard.set_folds`). The widths are fixed, the picture takes
the rest (`FeedRow`, `width_in`), so a card's width never follows what it shows,
long text wraps or is cut, and no card is under 380 px. A row of buttons in these
cards has to fit a column, or goes one under the other. Look at and Detect cuboids
are a row over the chips (`CameraView.add_top_row_widget`), the Past picks chip
among them (`add_chip`) and the page's lines under them, "23 cuboids found · 9 in
size", on Manual only. Sizes are the picture's Sizes chip and, read-only, a popover
from the size window on Snap's row (`manual._SizesPopover`). The page has no status
of its own: what holds is such a line, an answer a toast.

### Nothing shifts

The frame never moves (#106): the camera view (`FeedRow`), the width of a card
and of a column (`WorkColumns`). Only what the operator clicks moves others, and
only down the column it is in: a Section, Change, a lifting row, Keys, a Save as
template's name row, and a choice showing other controls, which is as tall as what
it shows, no room kept for a choice not made (From, Where and the height fields on
Manual pick's Run, Liquid in tip's From). Show and hide those inside
`theme.factory.laid_out_at_once`, so nothing is painted at the old height (a
`FoldCard` does so itself). Two things a job's end moves: Aspirate and Dispense
folding and opening (#114) move what is under them, and so does the Tip card's rack
folding away when a tip goes on (#121).

A status line or a warning moves nothing: a message is the toast, and what comes
and goes by itself has its place kept, `theme.factory.reserve` for a line or a
field, and `choice_stack` for what the robot or a run changes, one page at a time in the
room of the tallest (the Tip card's rack or warning, its Pick up or drop
buttons, a liquid run's banners): a card must not leave from under the operator's hand. A test says it
with `stands_still` (`tests/gui/conftest.py`), and for a choice that the frame
and the card's own top stay (`tests/gui/test_nothing_shifts.py`).

### Popups and sections that fold

A popup a button opens is closed by that button (`controls.closed_by`, or
`setMenu`): `offscreen` replays no press, so only `windows` shows it reopening.

A section that folds (`theme.factory.Section`;
`flat` inside a card, Points' Memo and Saved)
has an arrow as tall as a capital letter (`fold_arrow`), and
folding lays its scroll column out at once (`_ScrollColumn.fit_now`), so
the cards around it do not flicker.
