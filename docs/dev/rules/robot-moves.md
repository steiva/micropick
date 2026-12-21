# Moving the robot

One job at a time moves the robot or changes its robot session, across
every page: it claims the robot's lease first (`Session.robot_lease`,
`hardware.robot_lease`) and its `Worker(lease=)` gives it back as it ends.
A claim while it is held is refused ("Robot busy."), never queued. Reads
(the pose, the tip record, the lights state) and the lights switch take
none. A run - picking, liquid, the camera sweep, the pipette calibration -
holds it from Start to its end, pauses and needs operator included; Picking
lends it to its jog panel while paused or waiting (`JogPanel.lend`).
While anything holds it, every jog panel and every button that would move
the robot is greyed out, the holder named in the tooltip. Home and connect
(a new robot session) is refused while it is held; closing the window during
a run asks and stops it, and the window closes (and parks Z) only once the
robot is free - else it stays open and says the run is still stopping.

Robot commands from a page with a jog panel go through
`JogPanel.run_job` (which claims the lease), never a worker of the page's
own, so they cannot overlap a key press. A pose read is a robot command:
never one on the GUI thread (the window and its picture wait on it, #36)
- a click takes `JogPanel.pose` - and a job ending in a `Motion` move
returns `jog.Reached` with the pose that move read back, so the panel
does not read it again. Every move across the deck goes through the session's
`workflows.motion.Motion` (`Session.motion`): pages, the jog panel, the
pipette calibration, the liquid run and the picking run alike, never a
travel of their own. Moves across the deck are one force_direct
move_to_coordinates at 1 mm under the Z measured after a retract
(`Motion.raise_tip`, `travel_z`): with a long tip the robot does nothing
for a moveToCoordinates at the retracted height itself. The measured top is
one per robot connection, shared by every caller and dropped when the tip
or the robot changes. A retract is only made when the tip is below that
travel height (or the top is not measured yet), everywhere, the picking
run included. A stored pose (`tip_calib`, `observe`, `shake`, the jog
panel's Go to, and the picking run's own moves to them) is reached no
higher than that travel height (`Motion.reachable`): taught after a
retract, it is out of bounds for the robot.

The robot reports Z at the tip's end with a tip on and at the nozzle
without one. There are two tops, kept apart in `workflows.motion`: the
measured one above, and the jog envelope's, computed. The jog envelope's
Z top is the retracted height, a hard ceiling (above it the pipette stops
answering until homed): the bare nozzle's 200.6 mm
(`motion.Z_NOZZLE_TOP_MM`, measured on the bench) less
the tip's length (`Tip.length`: the robot's own `pickUpTip` result; else
the rack's whole `tipLength`, which errs low; else 100 mm), less 0.5 mm
for jog steps. A step taken above that top (after a retract or a home)
is one straight move that also comes down to it
(`JogController._from_the_top`): a relative step there keeps a height the
robot refuses. Never an overlap computed here: the robot's differs from
the installed pipette definition's. A jog panel reads the pose again when
the tip changes and when it is shown.

Park in the top bar (the head to the back right at the travel height,
`Motion.park`: a retract only if the tip is below it, then one move; never
a home, which would lose the tip calibration) is reachable from every
screen, without asking: it is refused while the robot's lease is
held, and goes through the shown page's `JogPanel.run_job` when that page
has one, else claims the lease for a worker of its own. Retract beside it
(#108, `MainWindow._retract`) takes the tip straight up to the travel height
(`Motion.rise`, staying where it is above it), by the same path and refusals,
"Retracting…" while it runs, nothing asked; its key (`retract` in `gui.keys`)
is R, window-wide, rebound in Settings or cleared there (`Action.clearable`), and a field with the keyboard
keeps it. Manual pick's Retract card (#136, `foot` of `WorkColumns`: under the
work column, outside its scroll, in both layouts) asks for this same Retract
(`Session.retract_requested`), gray when it is (`Session.not_free`), R drawn on
its button as bound. There is no Machine card: Home is in Settings, Advanced.
"The robot is busy" (`MainWindow._robot_busy`) is the robot's lease being
held, nothing else: a camera opening, a look for the marker or a picture
saved take no lease and busy nothing.
