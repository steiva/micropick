# Picking

### Picking: detection is live, a run holds its decision frame

- On the Picking page, *Detect cuboids* draws its contours over the
  **live** feed. If the dish moves afterwards, the contours visibly stop
  matching, which is the cue to detect again. There is no "back to live".
- During a **run**, the view follows `PickView` from `workflows/picking`:
  live while the session waits for the operator, otherwise the **frame the
  decision was made from is held**, unchanged, with the overlays measured on
  it. Do not make the run view always-live — the overlays belong to that one
  frame, and drawing them over a newer one shows contours where nothing was
  measured.
- Start picking asks for confirmation ("Start picking?", the dish and
  plate in place, lids off, settings checked, the robot moving on Start;
  Start the default) and then gives the session its go-ahead at once.
  The panel's one Pause / Resume button, in Start's place during a run,
  unpauses, or leaves `needs_operator`; nothing else gives a go-ahead.

### The Picking step

The Picking step (`pages.picking`, REDESIGN §6.5): the dish picture with
"N cuboids found" and Camera to dish center over its top right (during a
run only while paused or waiting, under the run's lease lent to the jog
panel, the tip empty; else "Pause to move the camera"); beside it, with
no panel scroll, Detect cuboids and Shake the dish ("Lights go off
while detecting.": the lights off for its frame, back as they were
after), then two cards side by side, neither folding
(`FoldCard(fold=False)`) - Cuboid sizes (the histogram whose window is
dragged and saved like the settings' Save, the pickup line, More
settings - a sheet over the page, `PickingSettingsSheet`, "Detect
again." after a change - All measures: `widgets.cuboid_stats`) and
Plate · slot N (mini `PlateGrid`: the planned wells, Filled / Planned
once something is filled, the current well ringed during a run) - under
them Liquid in tip (`widgets.tip_liquid.TipLiquidBox`, a card folded to
its title and "20 µl in the tip" / "Tip empty"): the picking settings'
`tip_liquid_vol` (20 µl) at their flow rate, from the dish center
(`dish_bottom.dish_center`, `tip_liquid_above_bottom`, 1.5 mm, over the
dish bottom) or a well chosen on the mini deck and its mini `PlateGrid`
(its bottom as the robot has it, x and y at the measured well center),
then the tip raised: a cushion the run never dispenses, since it gives
back only `vol` per cuboid. Dispense gives all of it back there. Change
opens the volume and height with Save (Enter) and Cancel, nothing saved
before. During a run only while paused or waiting with the tip empty of
a cuboid, under the run's lease lent to the jog panel (`RunHold`), as
Camera to dish center - then the jog panel (its pad over the picture, folded). No Save pickup clips
switch: its code stays, never shown and off. At a run's end a large card over
the middle of the page: Picking done (Picking stopped after a stop or a
failure), "N cuboids in M wells", Choose plan (primary: Plan with the
same plan on screen, not in use, `Session.plan_chosen`, so Use this plan
makes it again with nothing filled) and Close; with wells of the plan
left short, "N wells were not filled" and Finish by hand instead of
Choose plan (`Session.task_requested`: Manual pick's Run, Dispense on In
a well and the first of them). While the plan is done Start picking is
not offered. The positions are Robot setup's.
The footer is the run's status: the page's `run_status` and
`footer_buttons`, read by the shell for any step page that has them -
READY / PICKING / PAUSED / WAITING FOR YOU / DONE / NOT READY and one
sentence (`PickingSession.status` while it runs) and Back; Start picking
is centered in the side panel under the cards, Pause / Resume (yellow
while held) + Stop run in its place during a run. The shell passes the
step's need down (`set_need`): Start waits for it. While a run's page
says "waiting" the window flashes in the taskbar (`QApplication.alert`,
`MainWindow._show_run`).
