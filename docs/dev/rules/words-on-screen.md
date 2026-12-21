# Words on screen

### Words on screen

UI strings only; code names stay. The OT-2's HTTP run is a **robot session**
(carried on with by itself; "Home and connect" starts a new one).
There is no Connect: the connection monitor (`gui.robot_monitor`) looks
at the robot every few seconds from the start, carries on with a session
it can (that moves nothing), and leaves a robot with none on "Robot needs
to home" until the operator confirms Home and connect - a hand may be in
the robot. While the robot does not answer, Home says "Connecting to the
robot…" ("This can take a few minutes after it is switched on.": it is
slow to boot, not lost), and "Homing…" while it homes. The dish the
cuboids are picked from is the **source dish** on screen, never "dish
with cuboids". What a plate not measured uses, the labware definition, is its
**drawing** on screen. A changed run id is the robot restarted: labware, the tip and
what was confirmed are forgotten (`Session.robot_seen`). A session is shown by the name it was
given when created here (`config.robot_sessions`, default date, time and
profile), else by when the robot started it - never by its id. "run" on
screen means a picking or liquid run. The pipette
is set up under the hood and never mentioned ("pipette loaded" reads as "a
tip is on"). A `Routine` is a **plate plan**, "Plan" on screen (Auto
pick's Plan step, `pages.routine`: the plate from the MiniDeckDropdown,
the wells planned on the PlateGrid (`planning=True`: a click plans a
well and selects it, a click on a planned one selects it, Ctrl or Shift
adds to the selection or takes out of it, never out of the plan; only
Remove, Delete or Backspace takes the selected wells out of the plan),
the Cuboids field setting only the selected wells
("mixed" when they differ, every planned well drawn with its count),
Fill order as two tiles; done while the plan made by Use this plan is
the session's, which locks the page and turns the button into Edit plan:
that lets the session's plan go, so Plan is not done until Use this plan
again). A **template** is a named plan file (`config.templates`):
`Outputs/templates/plate-plans/` (the old `plate_plan_presets` moved there
when first listed), every one listed; a click asks on the mini deck slot
chooser which plate of its type it goes on, even when only one fits, and
with none says "Put a <type> on the deck." with Go to Deck. Save as
template makes a new file under a name not in use, Save changes to
template writes over the open one, no "are you sure". The run's own file (`Outputs/routines`) is never shown. Stored
poses are set with **Save position** (the shake position's too); a position
sheet's way back is **Go to saved position**, the Tip step's **Go to the
disc**, the Picking page's **Camera to dish center**.

### Words on screen: short and neutral

An explanation on screen is one short sentence of what a control does or
what state something is in: no judgement ("worth it"), no reasoning, no
directions to another page when the button beside it goes there. Status
lines read "Robot busy.", "No profile loaded.", "Not set.". The reasoning
belongs in docstrings.

Words on screen are spelled American: center, color, gray, analyze,
neighbor, millimeter, labeled, canceled. Only the strings shown (and the
log's), except for "center": that is spelled American everywhere - code
names, docstrings, comments and saved keys (`WellCenter`, `well_centers`
in deck.json). A file written by 0.4.0 or earlier has "centre" keys
(`well_centres`, `centre_error_px`); they are still read
(`AliasChoices`) and written back spelled "center".
