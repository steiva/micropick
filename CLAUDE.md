# micropick

Lab robot (Opentrons OT-2 gantry, pipette, upper and lower cameras) that
picks cuboid microtissues from a dish into a plate. Design notes are in
`docs/DESIGN.md`; bench checks for the GUI in `docs/dev/GUI_BENCH_CHECKS.md`.

## Running things

- Interpreter: conda env `lab` (`conda run -n lab python ...`); the bare
  `python` on PATH is the Windows Store stub.
- Tests: `conda run -n lab python -m pytest -q -n auto tests` (drop
  `-n auto` for one file). GUI tests wait through the fixtures `until`,
  `robot_free` and `read_pose`, never a loop of their own.
- GUI: `conda run -n lab python -m micropick.gui` (`--mock` for no hardware).
- `main` is the current program; `legacy` is 0.4.0. The version's one source
  is `src/micropick/_version.py`.

## Rules by area

The decisions already made are in `docs/dev/rules/`. Before you change an
area, read its file: it says what must stay as it is, and what was removed
and must not come back. When a decision changes, change it there; this file
keeps only what most tasks need.

| Before you touch | Read |
|---|---|
| Tests, a build or a release | `docs/dev/rules/running-and-releasing.md` |
| Anything that moves the robot: lease, `Motion`, Z heights, Park, Retract | `docs/dev/rules/robot-moves.md` |
| Stop, Lock, the operation checklist, errors | `docs/dev/rules/stop-and-checks.md` |
| A camera view, overlays, toasts, cards, columns, layout, popups | `docs/dev/rules/camera-view-and-layout.md` |
| The window, Home, tasks and steps, Deck, Robot setup and its sheets, how a run is shown | `docs/dev/rules/shell-and-setup.md` |
| The jog pad, keys, key bindings | `docs/dev/rules/jog-pad-and-keys.md` |
| Tip step, tip calibration, Dish bottom step | `docs/dev/rules/tip-and-dish-bottom.md` |
| Picking page, detection, a picking run | `docs/dev/rules/picking.md` |
| Manual pick, memo and saved points | `docs/dev/rules/manual-pick.md` |
| Liquid, plate layouts and well groups, Well center, plate measurements | `docs/dev/rules/liquid-and-well-center.md` |
| Text on screen, plate plans, templates, robot sessions | `docs/dev/rules/words-on-screen.md` |
| Settings, output folders, where the models run | `docs/dev/rules/settings.md` |

## Rules for most tasks

Robot:

- One job at a time has the robot: it claims the lease
  (`Session.robot_lease`) first. A claim while it is held is refused, never
  queued.
- From a page with a jog panel, robot commands go through
  `JogPanel.run_job`, never a worker of the page's own.
- A pose read is a robot command: never on the GUI thread.
- Every move across the deck goes through `Session.motion`
  (`workflows.motion.Motion`), never a travel of the page's own.
- A page that runs robot work listens to `Session.stop_requested`. Esc is
  Stop, window-wide: no page binds it.
- Never stop the robot session to stop a move: it loses the labware, the tip
  and the run's place.
- A new robot key is an action in `gui.keys`, never a hard-coded QShortcut.

Screen:

- Nothing shifts: only what the operator clicks moves other things, and only
  down its own column. What comes and goes by itself has its place kept
  (`theme.factory.reserve`, `choice_stack`).
- A message is a toast (`JogPanel.tell`, `MainWindow.say`; a refusal
  `refuse`), never on the picture or in a line of the page's own.
- Overlays on a picture are drawn by `CameraView` in widget pixels, never
  into the frame.
- During a picking run the view holds the frame the decision was made from.
- Text is one short, neutral sentence of what a control does or what state
  something is in: no reasoning, no judgement. Reasoning goes in docstrings.
- American spelling on screen and in the log; "center" everywhere, code
  included.
- Say "robot session" for the OT-2's HTTP run, "run" only for a picking or
  liquid run, "source dish" for the dish picked from, "drawing" for a labware
  definition.

Settings belong to the computer (`config.app_settings`), not the profile.
Nothing hard-codes the robot's address or an output folder (ask `paths`).

## Agent skills

### Issue tracker

Issues live in GitHub Issues for steiva/micropick (`gh` CLI). See `docs/dev/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/dev/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/dev/agents/domain.md`.
