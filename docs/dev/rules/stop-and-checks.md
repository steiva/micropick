# Stop, Lock and checks

### For biologists: stop, guard, say what to do

- **Stop** is Esc, window-wide, and the top bar's STOP while a run has
  the robot; no page binds Esc itself (two shortcuts on one key cancel out). First press:
  `Session.stop_requested`, every page stops at its next safe point, and a
  short job (a `JogPanel.run_job` that is not a run) ends after the command
  in progress, the tip where it is (`Session.stop_event`,
  `Session.stoppable`: the wrapper refuses that thread's next command,
  `JobStopped`, "Stopped: the tip stays where it is."). Second
  press within 10 s while work runs: `Session.hold_robot` - the API
  wrapper refuses every command that moves (`RobotHeld`), the one in
  progress finishes, the robot session, labware and tip are kept; it is
  released once no job using the robot runs. Never stop the robot session
  for this: the server's only immediate stop ends the session, and with it
  the labware, the tip and the run's place.
- **Lock** in the top bar (`Session.set_locked`): until Unlock, the API
  wrapper refuses every command that moves (the same hold as the second
  Stop; letting go of one keeps the other) and every lease claim is
  refused, saying `RobotLease.refusal` ("Robot locked."). The lights still
  switch; Park is grayed. The page is under `overlays.LockOverlay` and
  disabled. Refused, and Lock grayed, while a run has the robot.
- A page that runs robot work listens to `stop_requested`.
- What has to be done before a picking run is the **Operation checklist**
  (`gui.readiness.STEPS`, shown with `widgets.checklist`): fixed steps in
  the order of the work, each an instruction with a capital ("Load a
  profile", never "no profile loaded") whose words never change - only
  its mark (done / to do / note / blocked, dimmed while a step it needs is
  not done). What is particular to now goes in the tooltip. A button goes
  to the page where it is done (`Session.page_requested`). It has no page
  of its own any more (the task steps and their banners lead); the
  Picking footer says NOT READY with the step's need, else the first of
  the list or of the page's own set-up (detector, upper camera, clips
  camera - all opened by themselves). Anything to do or blocked
  blocks Start; optional
  steps never do. "Calibrate the tip" is done only while the tip it
  measured is on, in the robot session it was measured in
  (`readiness.tip_calibration_status`).
- Picking settings have bounds (`picking_fields.BOUNDS`), Save lists the
  changes old -> new, and the previous picking.json is archived.
- Errors on screen are sentences (`workers.describe_error`); the log is
  also written to a file per day, and Save report zips it with the profile.
