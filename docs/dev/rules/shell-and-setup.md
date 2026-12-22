# The shell and Robot setup

### The shell: Home, tasks as steps (REDESIGN §4)

There are no tabs, no status bar, no floating next step and no Profile
page (removed in redesign phase 2; do not bring them back). The window is
`widgets.top_bar.TopBar` (breadcrumb `Home › <task>`, Light, Lock, Park, Retract, STOP
and the StatusPill while a run has the robot, Settings) over
one stack: Home (`pages.home`: the robot, the Robot setup, three task
tiles) and the existing pages, reused as the content of a **task**'s
**steps** (`gui.tasks`; `shell.STEP_PAGES` maps step to page). While a
step is shown, `StepBar` is over it and `Footer` (Back, Next; on Manual
pick's Run Back and Finish, which goes Home, no status line) under it.
A step's done mark and first unmet need come from `tasks.step_state` each
time, never from a visit; a step whose need is not met is dimmed
(`overlays.DimCover`) and disabled - so its keys do nothing - under one
banner naming that need with a button there. A task opens on its first
step not done. Next is enabled when the step is done or optional, and
only moves on: nothing is confirmed by it. A value is saved by a Save of
its own (Enter in its field); a page left with one typed and not saved
says so in `unsaved()` and is asked about over the page shown next, Save
/ Discard (`MainWindow._ask_unsaved`, `save_unsaved`, `discard_unsaved`),
as the platforms sheet asks. What the robot does and measures itself
(Calibrate, Save dish bottom, Use this plan) is saved at once and said. Deck is done while the robot
is connected, something is on the deck and there is no deck problem; a
move by drag goes through `Session.move_labware`, which loads again so a
platform's height attaches. Auto pick is Deck → Tip → Dish bottom → Plan
→ Well center → Run (no Tip liquid step: it is Picking's card), and a task opens
on its first step not done that is not optional. Manual pick is Deck →
Tip → Well center → Dish bottom → Run, the same steps whatever is chosen (#131,
`tasks.steps(task)`): Well center and Dish bottom are optional there
(`tasks.optional`), Dish bottom still dimmed under its banner without the position
over the dish, Next working, and Run needs only the Deck, and a tip that is on
calibrated ("Calibrate the tip first."). With no tip on Run opens all the same, to
move the head and detect cuboids, and Next passes the Tip step
(`tasks._without_a_tip`); the task still opens on Tip then. An optional
step's number has a dashed ring in the StepBar until it is done, the current step's
too, in the room the chip has (#129, `tasks.MARKED_OPTIONAL`, a list of its own:
Manual's Run can be passed and has no ring). Finish by hand opens Run. The last step of every
task is titled Run on screen (#65: Auto's `picking`, the Picking page;
Manual's `work`, `pages.manual`; Liquid's `run`); the run statuses and Start
picking keep their words. Plan needs a plate on the deck (a "plate" need, "Put a plate
on the deck first." with Go to Deck), not the Deck step. The Deck step
is `pages.labware`: the tiles of `widgets.deck_tiles` in the deck's
proportions, a × per filled tile and Clear all (no Put something else),
a drag carrying only the labware's framed name; the calibration module's
slot takes no labware, like the trash (`Session.refuses_labware`); the
picker's tabs Frequent · All · Plates · Tips, a search inside the tab
shown; kind and facts from `gui.labware_kinds`. The Platforms sheet
shows the same tiles (`DeckTiles(show_labware=False)`). Robot setup (`pages.robot_setup`, from Home's
Setup card; the one page with a title, REDESIGN §5) is one page of rows - the cameras, camera calibration,
platforms, the three positions in the order they can be set - calibration,
shake, over the dish (each `≈ slot n · X Y Z`, never its stored
name) - whose set/not set is `tasks.SETUP`, the same that a step's needs
and Home's "N steps left" read; Done at its bottom right goes to Home. A row, or a Robot setup item needed by a
step, opens its page as `Home › Robot setup › <item>` or `Home › <task> ›
<item>` (`shell.SETUP_PAGES`), each in its own sheet. The
cameras have theirs (`pages.camera_sheet.CameraSheet`, over the screen,
the breadcrumb gaining the item): the live picture of the device chosen
in the Select, which follows the choice before anything is saved
(`Session.preview_camera`: the profile's camera on that device, opened
as the pages open it and left open; any other device opened on its own,
so none is opened twice). Done saves (`Session.choose_camera`: the other
role's device swapped in, a camera added to a profile without one), gray
while the robot is busy; Cancel and × save nothing. The camera
calibration has its sheet too (`pages.calibration_camera.
CameraCalibrationSheet`), the steps confirmed one after another: place
the marker (It is in place; drawn as its outline alone, nothing saying which way
up it lies); its slot on the mini deck slot chooser
(`widgets.slot_chooser.SlotChooser`: all 12 slots, the `mini_deck.Tile`s of
every mini deck with what stands there (`labware_kinds.deck_tiles`), nothing
preselected, grayed while the robot is busy; a click moves the camera there at once,
through `JogPanel.run_job`: the slot's center less the measured tip
offset, else Settings' start dx, dy, and marks the slot once moved - the
one way a Robot setup sheet chooses a slot); center it with the arrows - a click
on the picture centers only through a pixel map there is, else it moves
nothing - MARKER FOUND / NO MARKER IN VIEW on the picture, It is
centered once within two of its sides of the middle; Start calibration,
the sweep a run (its lease `run=True`: STOP, the pill, which reopens the
sheet), "Don't touch the robot."; Stop goes back to centering. Good and
Acceptable are saved at once ("Camera calibrated and saved.", Done
closes the sheet), Redo waits ("Not accurate enough: the marker was off
center.", Redo calibration secondary, Save anyway quiet). × closes
it and a sweep carries on. The platforms have theirs
(`pages.platforms_sheet.PlatformsSheet`): the 3×4 deck, a slot clicked,
"What stands in this slot?" (the profile's module types or Nothing; a
tile's × is Nothing for its slot), its height, New type and Delete type - all a draft until Save changes
(`Session.set_module_types`, `Session.set_deck_modules`), gray while
nothing differs from what is saved, then "Saved: slot 9 · Calibration
module"; Done and × only close (no Cancel), and with unsaved changes ask
Save / Discard first - so does going elsewhere (a crumb, Home, a task),
asked over what is shown next (`PlatformsSheet.discard`). The three positions share
one (`pages.position_sheet.PositionSheet`, `open_for(item)`): the upper
camera with the pad, a click moves the camera through the pixel map
(`gui.camera_moves`, also the camera calibration's), and the position's
numbered step cards (`position_sheet.STEPS`, built by kind through
`PositionSheet.builders`), each button gray until the step before is
confirmed: the crosshair disc / the source dish placed (It is there),
which slot (the mini deck `widgets.slot_chooser`, a click moves the
camera there), centered (It is centered), then Save position - the only
thing that stores the robot's pose under the stored name (`tip_calib`,
`shake`, `observe`; no new pose) and says "Saved: slot N · X Y Z" (the
slot clicked; else "≈ slot N", the nearest). Done
and × only close (no Cancel), storing nothing. A saved position shows
its line on top with Go to saved position (`Motion.tip_to`, no higher
than the travel height), which marks the steps before Save done and
the nearest slot on the mini deck. The
shake position carries its prerequisites as steps: a tip box (a type
from the drop-down, Settings' tip calibration type first; a mini deck
click loads it there through `Session.load_labware`, as the Deck step
does; once on, Change takes every tip box off for the choice
again), put a tip on and calibrate the tip (the Tip step's
`TipOnBlock` and `TipCalibrationBlock`, made once and kept, the run's
holder `SHAKE_HOLDER` in `shell.RUNS`, its way back `shell.RUN_ITEMS`),
the source dish in its holder, the holder's slot, a click on the hole
(the tip over it at the travel height through the pixel map and the
measured offset, `camera_moves.move_tip_to_pixel`), lower it with the pad
(It is in the hole), Save position; the tip stays on. The pose is the nozzle's, so it
is saved with that tip's calibration (`Calibration.shake_tip`) and every move there
takes `Profile.shake_pose`, shifted by the tip calibrated now (the same tip
measured again shifts nothing). Those first three
are done by fact (`Built.done`): with a calibrated tip on the sheet opens
on the fourth. While a Robot setup sheet is open the page
under it is disabled, so its keys are the sheet's. Reset setup asks (Keep setup primary),
then `Session.reset_setup` zips the profile folder beside it, dated, and
clears the cameras, the pixel map, the deck modules and those three
positions; the deck, the picking settings, the tip calibration and saved
points stay. The last profile is loaded at start
(`Session.load_last_profile`, `default` made if none); profiles are never
chosen on screen. Settings is a sheet (`pages.settings.SettingsSheet`)
over whatever is shown, the breadcrumb gaining "Settings": General (Save,
Revert; closing it discards what was not saved), Advanced and the Log
(Save report, no Clear; over the lock: only Advanced is the robot's). Advanced's
Start new robot session, Home and Disconnect robot session claim the
robot's lease; Home (`Session.home`) asks first, since the tip calibration
is then to do again (`Session.homed_at`: the Tip step not done); Disconnect lets the session go (`Session.release_run`) and the
monitor leaves it alone until Continue robot session (Home or Advanced)
or a new session.

A run is seen from every screen (`MainWindow._show_run`): the pill says
what it does (`shell.RUNS`, by the lease's holder; "Paused" and "Waiting
for you" from its page's `run_activity`, re-read on
`Session.run_activity_changed`), and a click on it goes back to the task
and step the run was started from. Home's tiles are dimmed under "The
robot is busy. Go back to <task> to stop or finish it." A new run names
its holder in `RUNS` and gives its page a `run_activity`.

A camera's focus is tuned only in Robot setup's camera sheet: while the
chosen camera opens, a spinner and "Opening camera…" over the picture
("No camera is attached." only when none is); from its first frame, for
a device that took a focus - the profile's or one only previewed - the
focus row under the picture (slider, typed number, Default (960)), tried
on the device live. Done saves it (`Session.save_camera_focus`); × saves
nothing and puts back the open camera's focus. No Focus button, no
window of its own, and `CameraView` has no focus tools.
