# Changelog

What changed in each version of micropick, newest first. The version is
in the window's title; a report (Log page, *Save report for help*) carries
it too.

Versions follow `MAJOR.MINOR.PATCH`: the first number changes when a
profile or a way of working has to change, the second for new features,
the third for fixes.

## Unreleased

- A second way to find cuboids: the classical detector, which needs no model and
  finds objects of any size. Settings, Cuboid detection chooses it for every task.
- The program no longer closes by itself when two pages open the same camera at
  once, which could happen just after the start.
- Manual pick's Run opens with no tip on, to move the head and detect cuboids.
  What uses the tip (Aspirate, Dispense, Tip to) is gray until one is on. A tip
  that is on still has to be calibrated first.
- A plate's measured well center follows the tip. It was found with one tip, and
  the next one sits differently on the pipette; its X and Y are now shifted by the
  difference between the two tip calibrations, in every task. Where one of the
  tips was not calibrated, and for plates measured before this version, the
  center is used as it was and the program says "not adjusted to this tip".
- Liquid handling: Top and Middle are measured from the plate's measured height.
  They went by the drawing, and only Bottom used the measurement.

## 1.3.0 - 2026-12-18

- Park says "Parked." on every page. On a page with Controls it said nothing,
  so after a home, with the head already near that corner, it could look as
  if it did not work.
- Auto pick's Run: Camera to dish center can be used as soon as the page is
  open. It could stay gray until Detect cuboids was pressed.
- **Groups** of wells, on Liquid handling's Plan and Auto pick's Plan: New group
  keeps the wells chosen under a name, in a list left of the plate that is the
  same on both. A click takes a group's wells, and a dot shows the steps that
  have them. A group can be renamed, given other wells or deleted. Groups are
  kept until the program closes and go with a plate moved on the Deck step.
- **Layout**, over the plate: groups from an Excel or CSV table in the shape of
  the plate, with the name of a group in each well used. A layout loaded again
  replaces its own groups, never those made or changed by hand. Save blank
  table… makes the empty table for the plate. A table of another size is
  refused.
- Liquid handling's Plan: a well that two steps take from, put into or mix is
  cut into the colors of those steps, and its tooltip names them.
- Liquid handling, one source into many wells: the tip is filled whole only
  while the wells still to do need that much. With two wells of 20 µl left it
  draws 40 µl, not 200, so a source filled with just enough does not run dry.
- Liquid handling, Try once: draws only what its one well needs, and raises
  the tip out of the well when it is done.
- Liquid handling: the well that is the trash is marked with the trash icon on
  the plate, on Plan and on Run.
- Liquid handling's Plan: deleting a step opens the one after it, not an
  empty page.
- Liquid handling's Plan: another plate can be chosen again after every well of
  the place was taken out, or after going from one plate to another and back.
- Liquid handling's Run: Blow out over the trash first is a switch. It is off by
  itself for a new tip and on for one that was used, or may have been.
- Liquid handling: after a blow out in a well of a measured plate the tip no
  longer moves aside and back.
- Liquid handling's Plan: Take speed and Put speed of a new step start at
  100 µl/s, and the height's fields are named Offset Z, Offset X and Offset Y.

## 1.2.1 - 2026-12-14

- Tip step, Go to the disc: the tip is raised and the camera goes over the
  disc at the travel height. Before, a calibration position saved with the
  tip down sent the tip down beside the disc before the crosshair was found.
  The tip now goes down only during the calibration, beside the crosshair.

## 1.2.0 - 2026-11-13

- Liquid handling's Plan, A point: a click on the picture moves the camera,
  Look at goes to a slot, and Controls are open over the picture. The points
  are Manual pick's Points card, beside the picture: a point's X, Y and Z are
  changed there, with Camera to, Tip to and Z from tip, and **Use point**
  puts the chosen one in the step. A step follows its point when the point
  is changed.
- The shake position's tip box step has Change: a tip box put on by
  mistake comes off the deck there, and its type and slot are chosen again
  without going to the Deck step.
- The shake position follows the tip: saved with one tip, it is shifted by
  how differently the next tip sits on the pipette, as its tip calibration
  measures it, so a new tip comes down into the holder's hole and not
  beside it. A shake position saved before this version is compensated from
  the next tip calibration on; save it again to be sure.

## 1.1.0 - 2026-11-12

- micropick has its own icon: the window, the taskbar, the program file, the
  installer and the desktop shortcut.
- The tip calibration can be done by hand, for tips the model does not find
  (Settings, Tip calibration, Mode: By hand). The robot finds the crosshair,
  brings the tip near it and stops; you center the tip on the crosshair with
  Controls under the lower camera and Save.
- What the tip calibration's model detects is drawn over the live picture of
  the camera taking the frames, frame by frame, and wiped when the robot
  moves. The Detections chip turns it off.
- The camera calibration's marker is drawn as its outline only, without the
  caption saying which way up it lies.
- The tip calibration saves what its cameras saw into Images\tip_calibration\
  (a folder per calibration): each camera's last frame, and the same frame
  with every box the model found in every frame, the tip each frame kept and
  the tip measured from.
- The tip calibration is refused, with nothing saved, when the tip (or the
  crosshair) is found in different places from one frame to the next, or
  when its check finds the tip over 0.5 mm from the crosshair. Before, such
  a calibration was saved, and the tip went to a point far away.
- An error repeated in the log while the shake position's tip calibration
  ran from Robot setup is gone.
- A camera whose profile names no capture backend is opened through
  DirectShow on Windows, whose list gives its number. With OpenCV 5 the
  upper camera could open another camera and be refused ("asked for
  2592x1944, device gave 2000x1500").
- Going back to an older version keeps this computer's settings. A setting
  written by a newer version is left out and a value that cannot be used
  takes its default, the rest kept; before, the whole of settings.json was
  set aside and every setting (the robot's address, the folders, the keys)
  was its default. From this version on, an installer of an earlier
  version can be run over a later one to go back.

## 1.0.1 - 2026-11-09

- The installed program did not start: the build had left out the robot
  wrapper and the stock labware. The build now checks itself before it is
  published.

## 1.0.0 - 2026-11-09

The redesign: a Home screen with the robot, Robot setup and three tasks (Auto
pick, Manual pick, Liquid handling), each a row of steps. The cameras, the
camera calibration, the platforms and the three positions are set in Robot
setup.

- Manual pick: with the tip already over the target, Dispense and Tip to go
  straight up or down to the height, with no trip to the travel height.
- Manual pick: Tip to in the Dispense card takes the tip to the chosen well or
  point and leaves it there, dispensing nothing.
- Manual pick: Dispense into a well has a height, Top, Middle or Bottom with a
  signed Offset, said in words. It starts at the bottom plus the deposit offset.
- Manual pick: a Retract card at the foot of the work column, in the same place
  whatever folds. R retracts by default on every screen; rebind or clear it in
  Settings.
- Settings: Tip calibration has a Height, the Z the tip goes to over the disc to
  be measured (67.1 mm at the start). Below the platform's top the calibration
  does not start and says why.
- Tip: the fine-tune is now the path's last item, Adjust by hand, with Save and
  Cancel; it no longer comes up by itself. Controls start folded on the step, the
  keys still bound. A step not saved is dropped once the tip is moved elsewhere,
  where it used to be saved as a wrong offset.
- Tip: the card says the tip's state at a glance, a drawn tip and "Tip A2 is on"
  or "No tip on", the tip box under it. Take tip is now Pick up. With a tip on the
  rack folds away behind Show rack, and the Calibrate card moves up with it.
- Nothing shifts: the camera picture and the width of the cards never move, and
  a status line or a warning no longer moves what is around it. What you click
  can move what is under it in its column: a section, or a choice showing other
  controls. A card is as tall as what it shows: Aspirate and Dispense keep no
  empty room for another choice, and Manual pick's Run scrolls on a full HD window
  only with At a point. The Deck and Plan steps say a refusal in a toast.
- Liquid: Lift out slowly is now Retract slowly, the same movement as Manual
  pick's: 2 mm at 0.5 mm/s in one move, not four small rises. Saved plans and
  older programs load and run with it.
- Manual pick: Aspirate, Dispense and Points are always open, and Dispense
  is gray while the tip is empty: no card opens by itself.
- Manual pick: Aspirate and Dispense each say how the tip leaves: Retract
  automatically, Don't retract, Retract after delay. In a well, At a point
  and Dispense now rise by default. Retract slowly takes the tip out of the
  liquid at 0.5 mm/s for the first 2 mm.
- Manual pick: Aspirate has a Here, and Here says its key in both cards. A
  and D do what the button does with Here chosen, the retract choice
  included.
- One Well center page in every task: choose any plate on the mini deck,
  measure the plates you want, and a plate not measured uses its drawing. The
  step is optional everywhere, and no plan is needed first. A stored measurement
  is used by itself, with nothing to confirm, so a plate moved since it was
  measured has to be measured again.
- Manual pick's steps are always Deck, Tip, Well center, Dish bottom, Run. Well
  center and Dish bottom are optional there, and Run needs only the Deck and the
  Tip. The plate chosen on Well center opens In a well.
- An optional step's number has a dashed ring until the step is done.
- Manual pick: Aspirate and Dispense In a well go to a height above the
  plate's measured bottom once it is measured, else
  above the drawing's, and the settings line says which.
- Manual pick: By hand's Above the bottom follows the slot under the
  crosshair, a measured plate's bottom or the source dish's, and the
  settings line names the slot. Anywhere else only Z is offered. Over a
  plate, a spot not in a well is refused and nothing moves.
- A new window (the redesign, `docs/redesign/REDESIGN.md`). The tabs, the
  status bar, the floating next step and the Profile page are gone. The
  app opens on Home: the robot (it connects by itself; no Connect), the
  Robot setup and three tasks - Auto pick, Manual pick, Liquid - each a
  fixed row of steps (Deck, Tip, Plan, Dish bottom, Picking; Work; Well
  center, Plan, Run) with Back and Next under them. A step is done
  because what it sets up holds now, never because it was visited; a step
  that cannot be done yet is dimmed under one line naming what it needs,
  with a button there.
- A top bar on every screen: where you are (`Home › Auto pick`), Light,
  Lock, Park, Settings, and while a run has the robot a pill saying what
  it does and a red STOP. A click on the pill goes back to the run.
- Robot setup is one page: the cameras, camera calibration, platforms and
  the three positions, each set in a sheet of its own. Profiles are no
  longer chosen: the last one is loaded, and Reset setup clears the setup
  after asking (the old one is zipped beside it).
- A camera's focus is set in the camera's own window, from Focus in
  Robot setup's camera sheet.
- The picking run's footer says READY / PICKING / PAUSED / WAITING FOR
  YOU / DONE / NOT READY and one sentence; while it waits for you the
  window flashes in the taskbar. Wells a run left empty can be finished
  by hand on Manual pick's Work.
- Manual pick's Work: a click moves the camera or the tip, a right click
  marks a point; Aspirate and Dispense say what they will do.
- Liquid: a plan is now a numbered list of steps, each read as from → to:
  Move liquid, Mix, Blow out, Move the tip, Wait and Wait for me. It asks
  where the liquid comes from, then where it goes, then the amount, picked on
  a plate drawn in its real proportions or on the live camera. Steps are
  reordered by dragging their cards, with Undo and Redo. The trash is set
  once per plan, and a missing one says so. There is nothing to confirm: Next
  is gray with one sentence until the plan can run. Try once does a step's
  first well and leaves the tip there.
- Liquid's Run shows the step in hand from → to, both plates with each well's
  progress and how many wells are done. One step at a time asks after each
  step whether to go on, repeat it or finish; All steps in a row does not.
  After a stop, Continue goes on from the next well.
- Liquid: a plate's well center is measured on its own step.
- Liquid programs saved before plans are listed gray as "Made with an older
  version" and do not open on the Plan step; make them again as a plan.
  Notebooks can still read them. A wash is a two-step plan.
- The same plate choice, jog pad, fold cards and templates on every page,
  and side panels that do not scroll.
- A picking run that finds no cuboids now shakes the dish as many times as
  "Shakes before asking" says, and says how many it did: with 3 it shook
  twice and said "after 3 shakes".
- The tip is no longer retracted before a move when it is already at the
  travel height: the jog panel's Go to, Tip calibration's Go to saved
  position, the Picking page's moves (picking position, shake position,
  dish center) and the picking run (a travel from the observation pose)
  now go straight there, as Manual control did. From below the travel
  height, the dish say, the tip still goes up first.
- One job at a time on the robot, across all pages. While a picking,
  liquid or calibration run goes on - paused or waiting for you included -
  nothing else moves the robot: the jog keys and moving buttons of every
  page, Robot & Deck's labware and tip buttons, Home and the tip button
  are greyed out, and their tooltip says what has the robot. Before, a
  jog on Manual control or a tip pick-up on Robot & Deck could go into a
  run's moves. Disconnect and Start new robot session wait for the robot
  too, and closing the window during a run asks first, then stays open
  until the run has stopped.
- A plate's measured well center can no longer be forgotten, nor its well
  depth changed, while a run goes into that plate: Forget well center and
  the depth are greyed out until the run ends, the run named in the
  tooltip. They no longer wait for other robot work, which they do not
  use.
- Profiles: deck.json now saves the measured well centers as
  `well_centers` and calibration.json the homography's held-out error as
  `center_error_px`. Profiles from 0.4.0 load as they are (the old
  "centre" keys are read) and are written with the new keys at the next
  save, so a profile saved by this version does not load in 0.4.0.
- Internal: Manual control and Liquid handling measure the well center
  with the same module (`workflows.well_center`), which the picking run's
  deposits use too.
- Internal: every move across the deck goes through one module
  (`workflows.motion`), which keeps the travel height and the top of Z
  for every page and run.
- A plate's measurement belongs to the height of the module in its slot:
  on another height the plate reads "Not measured: using the drawing" in
  every task and its measurement is not used. A deck.json written before still
  loads, its measurements accepted. The Well center step shows a measured
  plate's last bottom.

## 0.4.0 - 2026-10-19

Memo points and the well center on Manual control, a trash and a deck map
for liquid runs, a second Stop that keeps the robot session, and the
models on the GPU. Profiles from 0.3.0 load as they are.

- Manual control: Go to well goes to the plate's measured well center
  (it used the labware definition's before), and the Well card measures
  it - Go to well top, jog, Set well center - the same measurement as
  Liquid handling's.
- Manual control: memo points. With Mark points ticked, a click on the
  picture marks a point (M1, M2 ...) kept until the program closes and
  listed in the Memo points card, where its X, Y and Z are edited; the
  tip goes there with Go to. A point below the top of a deck module is
  shown in red with the reason. Moving from the picture is now a double
  click.
- A second press of Stop holds the robot instead of ending the robot
  session: the command in progress finishes, nothing else moves, and the
  labware and the tip are kept.
- Liquid handling: Start first blows the tip out over the program's trash
  (a well or a saved point); a Deck card shows where the run goes; the
  plate map is larger and opens in its own window. A new start keeps only
  the trash, not the last day's groups.
- Picking: the size histogram is a card over the picture; drag the size
  window on it to change and save it.
- The machine learning models run on the GPU when there is one (Settings >
  Inference: Auto, CPU, GPU), and faster on the CPU too.
- Faster runs: a full dish's contours are no longer repainted every
  100 ms, pickup clips are written while recorded (they held gigabytes of
  memory), and a paused run no longer makes the window crawl.
- A camera can be closed from its window; unticking Save pickup clips
  closes the lower camera.
- Fixes: a jog step right after Retract moves; a move from the retracted
  height is no longer refused for its Z; a number field that has the
  keyboard says so, and Enter gives the keys back to the robot; Detect
  cuboids on a frame with none; the plate map's row and column labels.
- American spelling throughout the interface (center, color, analyze).

## 0.3.0 - 2026-10-12

Picking as numbered steps with a cuboid statistics window, keys set in
Settings, and a Z jog limit that follows the tip. Profiles from 0.2.0 load
as they are; a tip calibration made before this version shows as to do
until it is made again.

- Calibrate the tip counts as done only while the tip it measured is on,
  in the robot session it was measured in: a new tip, no tip or a
  restarted robot means calibrating again.
- The Z jog limit is the height the tip reaches on Retract, never above
  (above it the pipette stops answering until homed): 200.6 mm with no
  tip, less the tip's length as the robot reports it (wide bore 200 µl:
  159.4 for jog steps). The position shown is read again when the tip
  changes and when a page is opened.
- Keys for moving the robot, and Manual control's aspirate and dispense,
  can be changed on the Settings page (Keys); the defaults are as before.
- Picking is numbered steps leading to Start: the Operation checklist
  left on other pages, the picking position, the shake position, the dish
  bottom, analysis, Start picking; Move and Positions at the end. The
  lower camera for pickup clips opens by itself while the box is ticked.
- The Sizes card is replaced by a window opened from the chart button on
  the size histogram over the picture: counts, rejections by reason, a
  histogram per measure (diameter, circularity, aspect ratio, solidity,
  radial CV, nearest neighbour, confidence, distance from the dish center)
  against its picking setting, and a table of medians and ranges.
- The next-step hint sits at the top center and can be dragged anywhere.
- Fold arrows are smaller, and opening a section no longer makes the
  other cards flicker.
- Shorter, plainer texts throughout the interface.

## 0.2.0 - 2026-10-08

A reworked interface: an Operation checklist that says what to do next,
both calibrations as numbered steps, the cameras and the models chosen in
Settings, and the tip handled from the status bar. Profiles from 0.1.0 load
as they are.

- A question mark in the status bar brings the next-step hint back after
  its cross closed it, on any page.
- Camera calibration is numbered steps too: place the calibration marker
  on the picking plane (ticks itself when the camera sees it), center it
  under the crosshair (ticks itself; says how far off it is), sweep, save
  the result. The camera chooser and the long marker description are gone
  (the description is the line's tooltip).
- A hint over the top right of the pages: the next step of the Operation
  checklist, with a link to where it is done. The cross hides it until the
  next step.
- Settings: Save and Revert are always in view, at the bottom right.
- Tip button: its panel no longer lights up under the mouse, a second click
  on the button closes it, and Pick up is no longer greyed while the page
  merely watches a camera.
- Tip calibration is a list of numbered steps, each with a mark: place
  the calibration disc on the module, set the disc position (Set position,
  Go to saved position, the jog panel right under it), put a tip on,
  calibrate, and - while the robot waits - nudge the tip onto the
  crosshair. The camera choosers are gone (the cameras are chosen in
  Settings); tip type, frames, verification and the manual adjustment
  moved to a "Tip calibration" card in Settings.
- The keys box on the camera pictures has a "Keyboard shortcuts" title,
  and the keys are in blue.
- Status bar: the tip is a button. It opens a small panel over it to drop
  the tip in place or in the trash, or pick up a new one from a rack's
  well (the next well of the rack is offered after each pick-up). Text in
  the status bar no longer lights up under the mouse; only buttons do.
- Camera calibration: the sweep parameters (marker side, dictionary, grid,
  degree) moved to Settings, where they are saved; the Sweep card says
  which ones it uses, with a link there.
- Profile page: Robot and Load profile, side by side and centered. The
  chooser shows each profile's folder after its name; a green check says
  which profile is loaded.
- Robot: Connect carries on with the robot's session, or starts a new one
  (after asking: the robot homes) when there is none to carry on with.
  Then two buttons only: "Disconnect robot session" and "Start new robot
  session".
- Profile page: the Operation checklist - the steps before a picking run,
  numbered, in the order of the work. The steps never change their words,
  only their marks; a step that waits for an earlier one is greyed, and
  hovering shows details. The Picking page keeps its own steps (detector,
  camera, clips) under "Complete the Operation checklist"; Start is blocked
  as before.
- Calibration is two tabs: Tip calibration among the steps, Camera
  calibration on the right with the tools used when needed (Liquid
  handling, Manual control, Log), whose titles are in the accent colour.
- The Settings gear is at the end of the tab row, larger; Stop is at the
  right-hand end of the status bar.
- Operation checklist: Connect the robot first, then Load a profile; the
  tip goes on before the calibrations, and the plate plan comes straight
  after them. Every step links to its page, done or not.
- Robot & Deck: the Slot card is first, with one "Load into slot N" for
  labware and deck modules alike, and what the slot holds listed a line
  each with its own Remove. "Labware definitions" and "Deck modules" are
  one card, modules under a rule and folded once the profile has them.
- Settings: a profile started empty can be given its cameras - choosing a
  camera for a role that has none adds it with the bench's settings.
- Settings: a second column for the loaded profile - which attached camera
  is the upper (overview) and which the lower (underview) one, with the
  attached cameras and their modes listed; the machine learning models; the
  calibration summary. All saved in the profile at once.
- Camera window (the camera buttons in the status bar, which now show and
  hide it): focus slider, a focus typed as a number, "default (960)" and
  "save to profile"; a "focus" box hides them. The pages no longer carry
  the focus slider.

- A Windows installer (`micropick-<version>-win64-setup.exe`): installs for
  the current user without an administrator, adds a Start menu and desktop
  shortcut and an uninstaller; a newer installer updates in place. Profiles,
  settings and logs stay in Documents\micropick.
- Picking: Shake the dish works while a run is paused or waits for you;
  the run does it itself, and with cuboids in the tip only once they are
  delivered.
- Picking (experimental, on by default): a cuboid a pickup missed is tried
  once more straight away, 0.3 mm over the dish bottom at 100 µl/s; missed
  again it is marked stuck (orange on the picture) and left alone until the
  dish is shaken. Settings: Run, "Retry a missed cuboid".
- Picking: deposits use the well center measured on the Liquid handling
  page for that plate (x and y, added to the well offset).
- Picking settings: the arrows step by what each number is (0.1 mm for
  heights and offsets, and so on).
- Picking: the dish bottom's two buttons are one above the other, so their
  names fit.

## 0.1.0 - 2026-10-02

The first versioned release, and the first Windows build.

**Picking**
- Analyse the dish over the live picture, with a size histogram and the
  size window it is judged by.
- A checklist before a run: every condition marked done, to do or worth a
  look, with a button to the page where it is done.
- Dish bottom (Z) calibration on the Picking page: tip over the dish
  center, jog down until it touches, Set dish bottom here.
- Shake the dish on demand.
- On a partial miss the caught cuboids go to the well first and the
  missed ones' volume back to the dish after.
- Optional pickup clips from the lower camera, in their own camera mode
  (Settings).

**Liquid handling**
- Programs of steps over groups of wells: aspirate, dispense, mix, blow
  out, moves, waits and pauses; refill and auto empty; a measured well
  bottom; slow lift.
- Leaving a well straight up; the plunger reset after a blow out done at
  the top of the well.

**Robot and deck**
- Robot sessions are named (date, time and profile) instead of shown by id;
  the robot's clock is set from the computer's at connect.
- A deck module's offset is attached at every load and checked.

**Safety**
- A red Stop on every page (and Esc): first press stops at the next safe
  point, a second stops the robot at once and says what to do next.
- Manual control cannot drive the tip into a deck module.
- Picking settings in plain words, with sensible ranges, the risky ones in
  amber, a list of changes to confirm, and the previous settings one click
  away.

**Help when something goes wrong**
- The log is kept in a file per day; *Save report for help* zips it with
  the profile and settings.
- Errors say what to do; a robot that does not answer says what to check.
- An activity line in the status bar while anything slow runs.
- `micropick.exe --self-test` checks an installation without a robot:
  the detector models, labware and video, result in the log file.
