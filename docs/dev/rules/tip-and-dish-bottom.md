# Tip step and Dish bottom step

## Tip

The Tip step
(`pages.calibration_pipette`, TIP.md) is one column of two cards. The Tip card,
the same on the shake position's sheet, says the state at a glance: a drawn tip
(`TipIcon`, filled while one is on), the title ("Tip A2 is on", "No tip on", "Tip
state unknown."), under it the tip box and its slot, a Select with more than one
and plain text with one. With no tip on the rack (`PlateGrid(rack=True)`: the SBS
footprint in a dark box, round tips, each in the rack, used, a dashed ring,
`Session.used_tips`, or next, blue; a click makes a tip next; `RackLegend`
under it), Pick up A3 of a fixed width; with one on the rack folds away behind
Show rack / Hide rack, taking no choice while shown, and Drop in trash and Drop in
place (`dropTipInPlace`, nothing moved; no Put back: it did not work); no tip box,
a warning with Back to Deck.
Calibrate the tip is a `widgets.path_steps.PathSteps` path with a chip (Not done,
In progress, Done), dimmed with "Put a tip on first." until a tip is on, where it
stands read at each refresh from the tip, the run's phase and
`tip_calibration_status`, never from a visit: Camera over the disc (Go to the disc,
the camera to the calibration position), Disc in the picture (Yes, calibrate: the
disc confirmed, then at once the calibration), Find the tip (a bar that only
turns, the routine's lines only in the log; its result saved as it ends, the tip
left over the crosshair) - one run from Go to its end (lease `run=True`, STOP, the
pill). Two clicks once a tip is on. Stop at the disc ends it with nothing saved,
"Stopped. Nothing was saved.", the path back on Camera over the disc, or at its end
while an earlier calibration holds; during Find the tip the routine has no point
to stop at. What stops a start is said in the current item, a failure in a red
banner. The footer's sentence is the page's `footer_line` ("Tip calibrated."
green). Done, Find the tip reads Tip found with the link Redo, which goes back
through the disc (no Check button); then, with the manual adjustment on in
Settings, the path's last item, Adjust by hand · optional: **Adjust by hand**,
gray with "The tip is not over the crosshair." while it is not (leaving raises
the tip, Redo brings it back), opens Controls, the lower camera and the XY pad at
0.05 mm. Save gray until a step, a short job, not a run; Cancel saves nothing and
leaves the tip where it is; left with a step not saved, Save / Discard is asked.
By hand (`tip_cal_mode` "hand", #141; verify and the adjustment gray in Settings,
"Only for Auto."), for a tip the model does not find: Find the tip and Adjust by
hand are off the path. The run (`calibrate_pipette.start_by_hand`) finds the
crosshair with the upper camera, the tip aside reads it with the lower one (not
found: no homography, nothing else), and ends with the tip at the crosshair plus
the start offset; **Center the tip by hand** follows, outside the run: the lower
camera live, Controls open from 0.5 mm (`HAND_STEP_MM`), Save at once
(`save_by_hand`, `method` "manual"), Cancel saving nothing ("Stopped. Nothing was
saved."), the path back on the disc; left before either, Save / Discard is asked.
In either mode the picture stays live, the camera the routine reads with (the
upper one while it reads, the lower one from its first frame); each frame's boxes
(`viz.tip_views.view_items`, from the routine's `on_frame`) are drawn over it as
the model gives them and wiped when the gantry moves (`on_move`, a jog step), a
failed reading's kept until the next start. No frame is held, nothing else drawn.
The **Detections** chip (`CameraView.add_chip`), on at the start, takes them off.
A step counts while the tip is in line with the crosshair: raised straight up it
can still be saved, moved elsewhere it is dropped, its pose no offset. Controls
start folded on the step, the path's buttons moving the robot, and are gone
during a run. While the picture is the lower camera's, the page's own pad goes
through `TipTarget.axes` too (`JogPanel.set_view_axes`), so an arrow
moves the tip its way on that turned, mirrored picture. Leaving the
step raises a tip below the travel height (`Motion.raise_tip` through
the page's `JogPanel.run_job`), never while the robot's lease is held.
Liquid's Tip step shows no calibration (`set_task`). Its
cameras are the profile's upper and lower ones.

## Dish bottom

The Dish bottom step (`pages.dish_bottom`, REDESIGN §6.4) has no camera:
a big Z readout (read when shown and again whenever the robot is let
go: a raise begun as Tip was left ends after it is shown, #56) over
three cards side by side, Coarse, Finer, Finest
(`dish_bottom.STAGES`, 1, 0.5, 0.1 mm, no numbers), each with Up and
Down and its own step carousel (`jog_pad.StepCarousel`), active only
while it is the one lowering, through a jog panel that is never shown
(its keys on itself, so they never fire); the page's own keys from the
key actions (Z up / down, the lowering card's step sizes, H) while
lowering, no XY; Keys puts them on Up, Down and the step arrows as
keycaps (`jog_pad.KeycapButton`, the pad's look) and lists them, as
bound (#58). Move the tip (over the dish center) is
the first card's first button; It touches raises the tip by that card's
step and the next card lowers; the last card's is Save dish bottom (a
change over 3 mm asked first; the tip raised after); then "Dish bottom:
Z 66.42 mm" with Redo (back to Move the tip, the value kept until a new
one is saved). On the right "Last time: Z 66.40 mm · 3 days ago" with
Use it while it was ever measured, and "Over the dish · slot 9" with
Change (Robot setup's sheet over the task). A camera position's slot
(over the dish, calibration) is the camera's, the tip's pose plus the
measured offset, else Settings' start (`camera_moves.pose_slot`); the
shake position's is the tip's. Saved over the dish in another slot, the
shake position is forgotten (`Session.remember`): Picking's Shake the
dish is then Set shake position.
Done when measured (`Session.set_dish_bottom`) or Use it
(`Session.use_last_dish_bottom`) in this robot session, never by Next.
