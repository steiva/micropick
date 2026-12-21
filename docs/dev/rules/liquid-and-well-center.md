# Liquid and Well center

### Liquid is a plan of steps

Liquid's Plan step (`pages.liquid_plan`, LIQUID.md §3) builds a
`core.liquid_plan.LiquidPlan`: an ordered list of plan steps of six kinds, from
Add a step - Move liquid from → to, Mix, Blow out, Move the tip, Wait, Wait
for me - each a card read as a sentence, its id and color its own, its number
its place in the list. One card is open at a time, its rows the sections
(`sections`: Take from before Put into, then Amount and Extras); the left area
is what the section asks (the plate, the camera, or the fields of Amount,
Extras, How, Wait and Wait for me, `widgets.plan_forms`, in the middle of the
room under the title; the card has only rows and buttons), with no card open
the whole plan in each step's color. A Blow out made by Add a step has no place
yet (A well, nothing chosen; "Choose the place."), its stored default staying
Trash for the plans saved before. The place choice is on the title's row, centered in the left area,
moved right only to clear the title. After a change of section no field has the
focus (`LiquidPlanPage._leave_the_fields`): one clicked keeps it while typed in. A card moves by its handle
(`widgets.step_list`: never `QListWidget` with item widgets), Alt+↑ / ↓ or
its ⋯ menu; the widget only says `moveRequested`, the page applies
`move_step` as one undo entry and calls `set_steps`. A plate is drawn in its
real proportions (the SBS footprint, `PlateGrid`), the wells of other steps
dim. A step's place is wells, a saved point, a **spot** (coordinates kept in
the plan: By hand's Use this spot, or a memo point used there, one with no Z
at the travel height, so a plan never depends on what is in memory) or the
trash. The points are `Session.saved_points` and the memo points, in Manual
pick's Points card (`PointsCard`, open: beside the picture from `WIDE_PX`, the
picture at the left and 4:3, else under it): Camera to, Tip to, Z from tip, a
Z typed, Point at crosshair, Tip to crosshair, New points get Z, a right click
adding a memo point and the star keeping it, as on Manual pick's Run. A row
chosen changes no step: its blue **Use point** puts it in the step, and the
point the step uses is marked in the step's color. A spot follows its memo
point while it is still where the step took it (moved, its Z changed: the
step's spot too, said in a toast, no plan undo; a new point under that name
moves nothing). A single left click on the picture moves the camera (#59),
Look at over a slot (`camera_moves.move_over_slot`), and the pad is open over
the picture. Put into has no By hand: a point is the way. A jog panel still
saves nothing (no Space, #62; `jog_panel.UNBOUND`).

The plan is handed to the session as it is edited
(`Session.set_liquid_plan`): nothing confirms it. The step is done while
`Session.liquid_plan_problems` is empty, and until then Next is gray beside one
sentence (`next_reason`). The trash is set once per plan (`LiquidPlan.trash`, a
`Location`: a well of any labware or a saved point, so a memo point chosen
there is named and saved first; Use for future plans keeps it in the profile,
`Session.default_trash`). A run needs it; editing never does, nor does Try once
unless the step goes there. Try once (`run_plan(only=, first_pair=True)`, through
`JogPanel.run_job`) does the open step's first well, drawing for that well
alone, and then raises the tip to the travel height (a stop leaves it where it is):
a short job, not a run. Templates are as Auto Plan's
(`Outputs/templates/liquid-plans/`); a program from before plans is listed gray
("Made with an older version"), never opened or converted, and stays readable
by the engine and notebooks. The plan is saved as it is edited into
`outputs/liquid/current.json`; the next start keeps only its trash and what a
tip holds.

A **layout** (`core.plate_layout`: xlsx through openpyxl, or csv) is a table in the
plate's exact shape, headers included, a group's name in each well; another size is
refused, never laid in a corner. Its groups join the plate's **groups**
(`core.well_groups`, `Session.well_groups`), made by hand too (New group: the wells
chosen) and the same on Liquid's Plan and Auto pick's, by slot and plate type, in
memory until the program closes, moved with the plate. A well can be in several; a
plan keeps wells, never groups. Loading a layout
(`widgets.plate_layout.LayoutButton`) chooses nothing and replaces only the last
layout's groups: one renamed or given other wells is by hand from then on, and a
name in use gives the file's a number. `GroupList`, in the room left of the plate
(`PlateWithGroups`, the plate not moved where there is room), is there while empty
too, hidden where one well is asked: in Liquid a click toggles a group's wells as a
row letter does, on Auto pick's Plan it plans and selects them as a box does. In
Liquid a well where two or more steps do the same (take, put or mix) is cut into
their colors (`PlateGrid.set_overlaps`, its tooltip naming them), on Plan only, and
stops nothing. The trash's well has the trash icon on the Plan's and Run's plates
(`PlateGrid.set_trash`). A step deleted opens the one in its place.

Each step but Wait and Wait for me compiles to a `core.liquid.Program`
(`compile_step`), and `workflows.liquid_plan.run_plan` runs them through the
engine (`workflows.liquid.run`), whose rules stay as they were: refill (to the
full tip, or to what the step's wells still to do take when that is less), auto empty, the measured bottom, slow rise, pause / stop / resume. Its one addition
is `Group.empty_after`. A step with no wells rides on a stand-in plate that
never reaches the screen. Start blows the tip out over the trash before the
first step, only with nothing done (`PlanState.fresh`; Continue does not), while
Run's switch Blow out over the trash first is on: by itself off for a tip that
never drew anything (`Session.tip_use`, "The tip is new."; every run and draw
calls `Session.mark_tip_used`), on for a used or unknown one, switched by hand
for one run. Without it the plunger is only made ready. After a blow out in a
well the plunger is prepared in place, before the shake, else the robot steps
aside to the drawing's center. Washing is a two-step plan (measured bottom, an aside shift,
Lift slowly, auto empty, pause after the first well), not a page of its own.

Run (`pages.liquid`, LIQUID.md §6) runs that plan through a jog panel never
shown (`JogPanel.run_job`, lease `run=True`: STOP, the pill "Liquid · step 2 of
3"), held from Start to its end, the banner after a step included. No camera:
the step in hand from → to with its counter and bar, Taking from and Putting
into each a plate of the same size or a place's name. How to run is One step
at a time (after each step Finish here, Repeat step N, Go to step N+1;
`StepChoice`) or All steps in a row. The footer is as Picking's (`run_status`,
`footer_buttons`, `set_need`: READY / RUNNING / PAUSED / WAITING FOR YOU / DONE
/ NOT READY, the sentence in the plan's words, never the engine's
`LiquidState.status`): Back to plan and Start step 1 (Start for all in a row),
during a run Pause / Continue and Stop run, the plan locked; after a stop
Continue step 2 from well 8, Start the step over and Start from step 1. A run
to its end makes the step done (`confirm("liquid_run")`).

A plate's measured well
center (`WellCenter`) is one per slot and plate type, set on the Well
center step, one page in every task (`pages.well_center`, REDESIGN §6.7; #128;
`set_task` only tells it which plate to open on): the jog pad under the tip's
X Y Z, with its Keys, and beside them one intro line, a `MiniDeckDropdown` with every
plate on the deck lit and nothing else (`tasks.well_center_plates`), each tile
saying Measured or Not measured, one line for the selected plate ("Measured
today", "Not measured: using the drawing"), then Last time; last, so that nothing
stands under what folds, one card, no title, no chip, none with no plate, its
`PathSteps` path (#127): Tip to
a well (the plate's map, `WellPicker(plate_choice=False)`, the plate being the
selector's, Move the tip; done "Tip is over A1", the measurement's well, with Redo,
the one link and the way to another well: the map back, the measurement
forgotten, nothing moved), Center the tip (It is centered), Lower to the top of
the well (It is level), Well depth (from the drawing, Save, never done). A plate
opens on the first item, or on Center the tip while its measurement is in hand. The
column keeps the room the map leaves as it folds (`map_room`): the operator may
have scrolled down to Move the tip. A click on the selector chooses the plate
(`Session.chosen_plate`: for the robot session, gone when that plate is moved or
taken off, as its labware id tells; no need of any step). The page opens on it,
else in Auto pick on the plan's plate (`workflows.well_center.plan_plate`, the one
a deposit reads), else on the first on the deck; Save goes on to the next plate,
shown, not chosen. Manual pick's In a well opens on the chosen plate too, a click
there choosing another.

The step is optional in every task (`tasks.optional`: Next always enabled, the
task never opens on it; #130, #132), a plan no need of it, and done while there
are plates on the deck and every one is measured (`Session.well_center_status`),
measurements of earlier days included, so a new plate takes the mark away. A plate
not measured uses its drawing, a plate measured its measurement, in every task,
with nothing to confirm and nothing to skip (#133): no robot session has to see a
plate measured, and a plate moved since is left to the refusal under the bottom and
the height line. A liquid plan going to a measured bottom on a plate not measured
is that plan's problem to say. Manual pick's Run has no Well center card. A picking
deposit adds its x and y, Manual pick's wells and Liquid handling's steps all of it.
It is the plate's, wherever it
was measured, and every page reads it the same way:
`workflows.well_center` holds the measurement both pages take
(`Measurement`, `go_to_top`), the deposit's offset (`deposit_offset`) and
the plate plan's plate's center (`for_plan`). While a run goes into a plate
(its lease's `plates`), that plate's center is neither forgotten nor its
depth changed (`well_center.run_using`).
A measurement is the nozzle's, so it keeps its tip (`WellCenter.tip`, a `CenterTip`:
the pick-up, the robot session and its calibration, filled in when that tip is
calibrated later, `Profile.set_pipette_offset`), and every move asks
`Session.well_center` (a picking run `for_plan(..., tip)`), never
`DeckConfig.well_center`: x and y shifted by the difference to the tip calibrated
now (`well_center.for_tip`), the same tip shifting nothing. With either tip not
calibrated, or a record from before, it is used as it is and said: "Measured 3 days
ago · not adjusted to this tip" on Well center, and a banner on Liquid's Plan whose
Use anyway holds for that tip.
In Liquid, Top is the measured rim and Middle half the plate's depth under it
(`liquid._well_target`), under the drawing's bottom reached as the measured bottom
(`liquid_plan._at`).
A measurement belongs to the height of the module in its slot when taken
(`WellCenter.module_height_mm`, 0 for none; a record from before has none
and is accepted): on another height `DeckConfig.well_center`, the one place
`Session.well_center` too asks, does not give it, so the plate reads "Not measured: using the
drawing" in every task and nothing uses it. A measured plate shows "Last time:
Z 66.40 mm · 3 days ago" (`well_center.measured_bottom`: the drawing's well top on
the module, the measured rim, less the depth), as information, in every task.
