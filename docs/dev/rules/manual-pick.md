# Manual pick

### With no tip on

Run opens with no tip on (`tasks._without_a_tip`), for the head and the
camera: the jog pad, Retract, a click on the picture, Camera to, Look at, Detect
cuboids and the points work. What sends the tip somewhere or moves liquid is
gray, "Put a tip on first.": Aspirate from any source, Aspirate as soon as I
click (a click then only moves the camera), Dispense, In place, every Tip to and
Tip to crosshair. A tip that is on but not calibrated still dims the page.

### Manual pick drives the robot from the picture

On Manual pick's Run step (`pages.manual`, MANUAL.md) a **single
left** click moves only the camera (#59), on a detected cuboid or not -
checked against the jog envelope (`Motion.refused`) and through
`JogPanel.run_job`; a click never lowers the tip. The Camera | Tip choice
is not shown (its code stays, `click_mode`, fixed to Camera, as Picking's
pickup clips switch); there is no Camera / Tip back to center (Picking
keeps Camera to dish center). A double click moves nothing. A **right** click (`CameraView.right_clicked`) marks a
**memo point** (`Session.memo_points`: tip XY and a Z or none, named with
the lowest free number M1, M2 ..., in memory until the program closes,
never in the profile), as does Point at crosshair
(the picture's center through the pixel map, as By clicking's aim,
no Z; gray without a pixel map, "Calibrate the camera first."). Under it
**Tip to crosshair** (#99) sends the tip to that spot at the travel height
(`Motion.to_spot`, through `JogPanel.run_job`) and leaves it there, no point
needed; gray without a tip or a pixel map or while the robot is busy,
checked against the jog envelope at the travel height. A point is
one kind - a place on the deck, no purpose stored (#66). One card, **Points**
(#96, #112), which never folds, is one list of rows of our own
(`widgets.point_list.PointList`, a fixed height, more rows scrolling; no
`QTableWidget`): the memo points then the **saved points**
(`Session.saved_points`: the profile's positions less
`tasks.SETUP_POSITIONS`, which are never listed or drawn as points, #61), a
thin line between the two kinds, a row being its star (`point_list.star_icon`:
filled in `warn`, an outline in gray, in the list and on the chips alike), name,
X, Y, Z ("travel" for no Z) and × (a memo point at once, a saved one asks
"Delete point <name>?"). ☆ asks a name, the point's own by default, and moves it into the profile
(`Session.save_memo_point`, #62, refused for a name in use or a setup
position's, `Session.point_name_refusal`; never gray: a point at the travel
height is stored at that height then, `Motion.travel_z` or else the jog
envelope's top); ★ asks "Remove <name> from saved points?", Keep primary, and
makes it a memo point with its name and Z (`Session.unkeep_position`, one
Undo step). The card is `widgets.points_card.PointsCard`, Liquid's Plan's too,
and only Manual takes a star off (`star_removable`). A double click edits X, Y, Z and a saved point's name
(`rename_saved_point`), in a box over the cell: Enter or leaving keeps it,
Esc puts it back and is no Stop. A click chooses a row (again: lets it go),
and the chosen row unfolds under the point **Camera to** (`Motion.camera_to`,
the point less the tip offset, its Z unused), **Tip to** (`Motion.to_spot`
to its Z, no higher than the travel height; gray while no tip is on, "Put
a tip on first.") and Z from tip, each checked against the jog envelope,
through `JogPanel.run_job`. A click chooses and unfolds at once; when that
folds a row above, the one clicked lifts and the pointer is on its actions, so
they take no click for two double click intervals, and a double click there is
the row's (the second press came down on Tip to). A click on the chosen row lets
it go after one interval: a double click keeps it. Under the list
Point at crosshair, Tip to crosshair and **New points get Z**, a Select of
Travel height, Z of the tip now and Last Z given (at start). **Undo** and **Redo** on the card's title row
(`theme.factory.tool_button`, as Liquid Plan's; no Ctrl+Z) go over the last 3
moves (`Session.undo_points`, `gui.point_history`: in memory, ended by loading
a profile). A move is any change of a point, wherever it was made, so Liquid's
right click is one too: added, deleted, X, Y or Z changed (Z from tip
included), renamed, starred or not; every change goes through `Session._points_moved`. A
move keeps every point as it was, and a saved point brought back is written to
the profile again, in its place. There is no Go to, no Click to move and no
Mark points; a double click only edits or renames, never moves. A point below
a deck module's top is flagged (`Session.memo_problem`, the jog
envelope's floors, `Motion.envelope`: the profile's modules over the deck
definition's slots, `core.deck`, in the robot's frame), red on the picture and in its Z. Both kinds drawn in cyan
on the "points" layer (`position_marks.memo_items`), a saved point with a
filled disc, the chosen one ringed; on Run the Points chip alone says whether
they are drawn, on at start (`CameraView.marks_default`) and never turned on by
a new point, which is chosen in the list. Both kinds are chips under "At a
point" too (`widgets.point_chips.PointChips`, a star and a name, three rows high,
more scrolling, only for choosing; the one flagged red as in the list). **In place** (#111, `ManualPage._in_place_card`, first of the
work column), always shown: Aspirate in place and Dispense in place, their
keys drawn as bound, A and D doing the same and nothing while a field has the
keyboard, with an amount and speed of their own (starting as Aspirate's fields,
then in the page's memory): where the tip is, no move and no lift whatever the
cards say. Dispense in place is gray while the tip is empty, and above what it
holds refused, "Only 5 µl in the tip.". A number on these cards is a
`theme.factory.number_field` under its `labeled` name and unit (#115, MANUAL.md
§2.7): no arrows, ↑/↓, the wheel only with the keyboard, which it takes by a click
only: the first the window finds would have it as the page opens. Aspirate (#115,
MANUAL.md §4.2) holds its settings in the open, no Change: From By clicking / At a
point / In a well, what that asks, Amount, Speed, the height (a point has its
own) and the lifting row, enabled once a source is chosen, the TipGauge its
answer. In a well is a `widgets.well_picker.WellPicker`: the mini deck, the
plate chosen on Well center first until one is clicked, the plate in real proportions, a
well chosen by a click, one always chosen while a plate is. By clicking (#60, By
hand before)
takes from under the camera's crosshair (the picture's center through
the pixel map, plus the measured tip offset); no spot is clicked: a
click moves the camera, with Snap to found cuboids onto a cuboid's
center (beside every cuboid, to the point). Its height is Z (with From tip, the
tip's Z now) | Above the bottom, the bottom that of the slot the spot is in
(#90, `ManualPage._slot_bottom`): a measured plate gives its measured bottom, the source dish's slot the dish bottom
when confirmed (`Session.is_confirmed("dish_bottom")`), anywhere else Above
is gray and Z is used; the default where there is one, the summary and the
field's tooltip naming it ("0.5 mm above the bottom of slot 5"). Over a plate in Above the bottom a
spot not in a well is refused, "The spot is not in a well.", nothing moved,
with Aspirate as soon as I click too (`well_center.in_a_well`: the
definition's outline at the measured center, less `TIP_RADIUS_MM`), and so
is a click aiming into a slot with no bottom; Z may be on a well's wall.
A target's Z (Tip to, At a point, By clicking's Z, Dispense's well height) more than 1 mm under the
bottom of its slot when measured, or 2 mm under a drawing's, is refused in a
red toast, nothing moved (#101, `manual.under_the_bottom`, its limits
constants; `ManualPage._heights_in`, what the height line reads, nothing
to check without one). It is on the move, not in `Session.memo_problem`,
and no part of the jog envelope: a jog step and Dish bottom's lowering go
down to a touch. Aspirate is enabled whenever a tip is on and the robot is
free: one job remembers the camera's pose, the tip to the spot at the
travel height (`Motion.tip_to`), down, aspirate, the camera back to that
pose; with Aspirate as soon as I click, a click aims and does it. In a well
the height is above the plate's measured bottom (rim less depth, reached as
the liquid engine reaches it, `Motion.to_measured_bottom`) and x and y are its
measured center once it is measured, else the drawing's. The
summary and the field's tooltip say which ("0.5 mm above the measured bottom").
Aspirate and Dispense each say how the tip leaves, on their own, in the page's
memory, on a row folded to its words, "After aspirating: lift right away"
(#102, #115, MANUAL.md §4.4, `manual._LiftRow`, `workflows.manual.retract`):
Right away (at the start), After a wait, Stay; Wait, s only with After a wait
(0.5-60 s, 5 at the start; "lift after 5 s"). The tip goes
straight up where it stands to the travel height (`Motion.rise`), and only
By clicking then brings the camera back; left down, the camera stays too. The
wait holds the lease, the buttons gray; Esc ends it, the tip down, "Stopped:
the tip stays down." in a toast. Lift slowly (#103, a Switch, off at the
start, hidden with Stay; "lift after 5 s, slowly"): after any wait
the tip goes straight up `motion.SLOW_RISE_MM` at `SLOW_RISE_MM_S` in one
force_direct move with `speed`, then up to the travel height; with less than
that way up it only goes there. Aspirate and Dispense are
`widgets.fold_card.ActionCard`s (#114, MANUAL.md §4.1, replacing #105): one open at
a time (`ManualPage.work_cards`, Aspirate at the start), either at any time, each
its number, title, a summary of the whole action cut to one line (the whole in
its tooltip) and its button in the header, working folded; open, its border is
its color. What the tip holds says only which button is primary: Aspirate while
it is empty, Dispense gray with "The tip is empty. Aspirate first." in warn-text,
then Dispense. A card opens by itself only where a job ends, never on
`in_tip_changed`: an Aspirate, by the button or a click, opens Dispense, a Dispense
that empties the tip opens Aspirate, and In place switches none. Finish by hand
opens Dispense. A card folding takes the keyboard off its fields, and the action
buttons take no focus: else it passes to the next field, and the robot's keys
with it. Dispense (MANUAL.md §4.3): In a well (a `WellPicker`, the plan's plate
first, any well choosable, the plan's wells in one color, no legend and nothing
of what a run filled, §10.10; from its well center, at a **well height**, #137:
Height Top | Middle | Bottom and a signed Offset, `core.liquid_plan.Height` said
by `height_words` under them and in the summary, "measured" with a measured
bottom; Bottom plus `picking.deposit_offset_z` at start, only read, then the
page's memory; a measured plate by its rim and depth, the numbers of
`well_center.plate_heights`, else the drawing; under the bottom refused as a
target's Z, above the travel height held there) / At a point, its Z said where
a well's height is, then, beside that sentence, **Tip to** (#138, "Tip to A7",
`ManualPage._to_target` as Dispense: the tip left there, nothing dispensed, no
lift, an empty tip too, gray with no tip on or the robot busy; with the tip
within `motion.SAME_SPOT_MM` of the target's X and Y, it and Dispense, a point's
Tip to and Tip to crosshair are one straight move, up or down, `Motion.to_spot`,
#139, and never Aspirate, whose plunger is made ready above the liquid, or a run),
then Part | All
(#99: Part chosen at start, its volume `picking.vol`), its own speed (#97, from
`picking.flow_rate` at start, in the page's memory) and the lifting row, its
button saying what it does ("Dispense into A7", "Dispense 10 µl"), gray and only
"Dispense" while the tip is empty. A job answers "Aspirated 10 µl.", "Dispensed
10 µl into A3." (at M1.), Look at "Camera moved to slot 4.", Detect cuboids "23
cuboids found.". What
is in the tip is the session's count (`Session.in_tip`,
`Session.aspirate`, `Session.dispense`: all or a part no larger than it;
another tip holds nothing). The last Z given is typed into a point or
Z from tip; no Z until one is given, so a first click never sends the tip
down. Over the
picture's top left is the `TipGauge` (`CameraView.add_top_left_widget`,
X, Y, Z under it), the tip's volume counted from the page's aspirates and
dispenses; the Past picks chip draws where it aspirated, the last bright
(`PositionMarks.set_picks`); Look at (a `MiniDeckDropdown`) sends the
camera over a slot. Run shows the upper camera only.

Under X, Y, Z on this page only, the one exception to nothing under them, is
the height line (#95, `ManualPage._heights_here`), for the slot the camera
is over (`camera_moves.camera_slot`: no pixel map or tip calibration needed),
following it: "Slot 8 · top 85.10 · bottom 67.77 · measured"
(`well_center.plate_heights`). Measured is a plate measured, what In a well and By clicking go by; any other
plate reads "drawing". A slot
with no plate has no line, its row kept (`set_height_line("")`) so what is
under it does not move. The source dish's slot says only "Slot 8 · bottom 66.00
· measured", once `dish_bottom` is confirmed; before a plate's drawing there,
as `_slot_bottom`. During a move the line stands; a message never goes there.
