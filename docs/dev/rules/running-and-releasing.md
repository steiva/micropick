# Running, testing and releasing

## Running things

- Interpreter: conda env `lab` (`conda run -n lab python ...`); the bare
  `python` on PATH is the Windows Store stub.
- Tests: `conda run -n lab python -m pytest -q -n auto tests` (whole suite,
  in parallel through pytest-xdist; drop `-n auto` for one file). The mock
  robot moves at once in the tests (`tests/conftest.py`): a test that needs
  a move to take time passes `speed_mm_s`. A shown page or sheet (and a
  tip change) has its jog panel read the pose, and a busy panel refuses a
  job, never queues it: a test waits for the lease and the panels to be
  free before a click that moves the robot, and for what a job shows, not
  only for the lease (let go on the worker's thread, before the panel
  knows). It waits through the GUI conftest's fixtures, never a loop of
  its own: `until(condition, what=...)` (fails the test naming `what`,
  and runs no events once the condition holds), `robot_free(session or
  window, *panels)` (no lease held, no panel's `job_pending`) and
  `read_pose(panel)`. A panel's job is over when `job_pending` is False
  (`busy` is the same: a panel stays busy until its job's end reaches the
  page, GUI-06).
  A hung test is ended after 5 minutes, its stacks dumped after 2
  (`pyproject.toml`, pytest-timeout). A test that needs the program's theme takes `themed`
  (`tests/gui/conftest.py`), never `apply_theme` on the app: it stays for
  every later test, and a MainWindow then builds in 1.1 s, not 0.25 s.
  On `offscreen` a `QDrag` returns at once: a real drag is tested on
  `minimal`, in a process of its own (`tests/gui/step_list_drags.py`).
- GUI: `micropick-gui.bat` (a desktop shortcut points to it) or `conda run -n lab python -m micropick.gui` (`--mock` for no hardware).
- `lab` has an unrelated package named `tests` installed, so
  `python -m tests.…` resolves to it, not to this repository's `tests/`.
- Windows build: `conda run -n lab python packaging/build.py` (PyInstaller,
  one folder, into `dist/`, zipped, then an Inno Setup installer
  `dist/micropick-<version>-win64-setup.exe` from `packaging/micropick.iss`;
  needs Inno Setup 6, else `--no-installer`). Refuses a dirty tree unless
  `--allow-dirty`. The installer's AppId is fixed: it is what makes a new
  installer update the installed program. A built app keeps its data in `Documents\micropick`
  (or `MICROPICK_ROOT`), not beside the exe (`paths.root`).


## Versions

One source: `src/micropick/_version.py` (pyproject reads it). A release:
bump it, add a CHANGELOG.md entry, commit, tag `v<version>`, push the tag:
`.github/workflows/release.yml` builds on Windows and publishes the
installer and zip as that tag's GitHub Release (the models' `.pt` come from
the release tagged `models`). `main` is the current program; `legacy` is
0.4.0, before the redesign. The window title, the log and a report show the version
and, in a build, its commit.
