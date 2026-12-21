# Jog pad and keys

Every jog panel's face is the `widgets.jog_pad.JogPad`, **Controls** on
screen (#110; XY arrows, Z Up / Down, the step carousel of
`jog.DEFAULT_STEPS`, the one list of step sizes): 340 px wide wherever it
is, it floats over the picture's bottom-right
(`CameraView.add_corner_widget`) while its panel is shown, folds to its
header there - the title is the fold toggle, its arrow before it, apart
from Undo step and Keys, which stay (`JogPad.set_folded`, the keys still
bound). The fold is the screen's for as long as the program runs: a page
is built once and keeps its pad, so no state of its own and no other
page's follows; Picking and the Tip step start folded, the others open (a sheet
hosting the Tip blocks keeps its own pad), and the Tip step's
two pads share one (`fold_changed`). It only says what was pressed - the panel moves as before (lease, envelope,
`run_job`), the pad grayed with the reason while the robot is not free.
While the pad is on screen, folded or not, its step is the status plate's
last line, "STEP · 1 mm" in `step_ink` (#99, #109: accent-hover, warn and red
as `step_color`), from `JogPad.step_changed`; a `jog_pad.StepChip` where there
is no picture (Well center). The step changes on the pad and by its keys.
Dish bottom's cards carry their own steps, so none there. On Liquid's Plan
the pad floats over the picture open, as everywhere.
Undo step is on the pad. A jog panel has no Move or Positions section
(removed, #27; do not bring them back): saved points are drawn on the
picture's "points" layer (`show_position_on`), Robot setup's positions
never (#61), each set on its own sheet. There is no keys box: the pad's Keys toggle (H) puts
the keys as bound on its buttons, under the icon, and lists the step keys,
the panel's other keys and the page's own (`add_help`) under it, folded or
not. A key added to a page
belongs in that list too; what the mouse does goes in the picture's mouse
row. A text or number field with the keyboard keeps the keys it uses
(never taken from it: the robot would move while a digit is corrected);
the pad then says so (`jog_panel.TYPING_HELP`), and Enter in the field or
a click on the picture or the page gives them back. A panel's keys are
on while its pad is on screen, wherever the page put it (Well center
hides the panel and shows its pad in its own column), and off while the
pad is hidden, so no page out of sight takes a key (#57).

A key line on the pad, like an item of the mouse row, is "keys   what it
does", split at its first three spaces.

The keys that move the robot (and Manual pick's aspirate, dispense) are
`gui.keys` actions with today's keys as defaults, rebound on the Settings
page's Keys card (`AppSettings.keys`, only the changed ones stored). The
jog panel and Manual pick's Run bind from it, rebind on save, and the pad
names the keys as bound. A new robot key is an action there, never a
hard-coded QShortcut.
