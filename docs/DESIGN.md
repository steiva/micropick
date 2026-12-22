# micropick design notes

Why the code is shaped the way it is. Written so that a new working session, or
a new person, can start from two pages instead of rediscovering the reasoning.

Companion to the README, which says what the project does. This says why.

---

## 1. Relationship to the old repository

`ot2-microtissue-manipulator` still works and is kept for reference. It is not
being migrated in place; this is a rewrite, and the two share no configuration.

The old repository's real problem was not its structure but its location: the
picking state machine, the cuboid detection, the floater check and the
recorders all lived in notebook cells. They could not be imported, tested,
reviewed or reused, and every fix existed in exactly one `.ipynb`.

Profiles are deliberately not convertible. The old calibration was an affine
transform with no distortion term, fitted from four points inside a 10 mm
square and then applied across the whole frame. Any automatic migration would
produce a plausible-looking `pixel_map` that was wrong, so `store.load_profile`
detects the old format by its keys (`tf_mtx`, `one_d_ratio`,
`size_conversion_ratio`) and refuses with an explanation.

---

## 2. Layering

```
paths            filesystem roots, nothing else
  |
config           schema (pydantic models) and store (disk I/O)
  |
core             maths and vision. No hardware, no cv2 windows, no I/O
  |
hardware         devices behind protocols, plus mocks
  |
workflows        orchestration: uses core and hardware together
  |
notebook / GUI   loops, windows, buttons, keyboard
```

One rule, enforced by discipline rather than tooling: **`core` never imports
`hardware`, and `hardware` never imports `core`.** Everything above depends on
both. The consequence worth protecting is that all of the maths and all of the
vision can be exercised with no robot attached, which is how most of the bugs
in this codebase were found.

The second rule is that **nothing below the notebook opens a window or reads a
key.** Long operations take `on_progress`, `on_frame` and a cancellation event.
They stay synchronous and blocking: a notebook calls them directly, a GUI runs
them in a thread. Making the core async would serve the GUI and hurt the
notebook, which is the interface actually in use.

Two modules stand outside that rule and always have. `workflows/jog` drives the
robot from a window's own key events, which is the point of it: keys read that
way need no elevated permissions and cannot reach the robot while another
application has focus. `viz/window` holds the one thing both it and the notebook
need — a window sized to the aspect of the frame in it. Neither is imported by
`core`, and both import `cv2` inside their functions, so the package still
loads where there is no display at all.

---

## 3. Calibration

### One sweep instead of a chessboard

Lens distortion and the camera-to-robot relationship are fitted together from a
single robot-driven sweep of a static ArUco marker. There are no camera
intrinsics, no `undistort` stage, and frames are used raw.

This is not a shortcut. The optics change often here — the focus ring gets
turned, the working distance changes with the dish — and every change
invalidates intrinsics fitted with a chessboard weeks earlier. A sweep takes a
few minutes, runs unattended, and produces exactly the mapping that is used.

### Geometry: the camera moves, the scene does not

The camera rides on the gantry, so there is no fixed pixel-to-deck mapping: the
same pixel means a different place depending on where the gantry is. What is
invariant is the offset from the gantry to whatever sits under a pixel:

```
deck_point = gantry_pose_at_capture + f(pixel)
```

`f` is normalised to zero at a reference pixel, so it describes optics alone.
The constant relating that reference pixel to the pipette tip is a separate
calibration and is added by the caller. Keeping the two apart means a new tip
changes one 2-vector and nothing else.

The gantry pose must be read next to the frame the pixel came from. The pose is
part of the conversion, not a correction applied afterwards.

### Degree 3 is the minimum

Radial distortion displaces a point by `x · k1 · r²`, which is **cubic** in
image coordinates. A quadratic polynomial therefore cannot represent it at all
and reduces exactly to an affine fit.

This was measured, not assumed. On the first real sweep, degrees 1 and 2 gave
identical numbers to four decimal places, and degree 3 improved held-out error
roughly twelve-fold. Degree 4 does not help and is worse at the extremes.

`fit_pixel_map` refuses degrees below 3 rather than silently producing a fit
that buys nothing.

The identical numbers at degrees 1 and 2 are also a useful diagnostic: if they
ever differ, something other than lens distortion is present in the data.

### Four corners, not one center

Every detected marker corner is its own fixed deck point. Fitting all four
jointly gives four times the data, and — more importantly — the corners reach
half a marker further toward the frame edges than the center can, which is
where distortion is strongest.

Each corner has an unknown deck position. Those enter the least-squares problem
as one free constant per track, so the fit stays linear.

Practical effect: with a 6.8 mm marker at ~26 µm/px, center-only tracking
covered about 85 % × 83 % of the frame; adding the corners took it to 94 % × 95 %.

### The sweep measures its own extent

Small probe moves give millimetres per pixel; the marker's own detected corners
give its size in pixels. From those two the largest excursion that keeps the
whole marker in frame follows directly. Nothing about the lens, the marker or
the resolution is hard-coded, so changing any of them needs no edits.

### Validation without a ruler

Three checks, all available on real data:

- **Residual** is the spread of a fixed deck point recovered from many
  different gantry poses. It needs no ground truth and includes the robot's
  repeatability, which is not separable from the map anyway.
- **Held-out error** uses leave-poses-out cross validation. Whole poses are
  held out, never individual corners: corners within one pose share a gantry
  reading and are correlated, so splitting inside a pose reports an optimistic
  score.
- **Recovered marker side** should match the printed size. The fit never uses
  it, so agreement is independent evidence. On the first real sweep this came
  out at 6.7723 mm against a nominal 6.8 mm, a 0.4 % disagreement consistent
  with print scaling — while degrees 1 and 2 gave 6.7127 mm, off by 1.3 %.

### Numbers from the first real sweep

25 poses, marker centers only, 2592×1944, field of view ≈ 68 × 51 mm:

| model | held-out mean / max |
|---|---|
| affine (the old method) | 213 / 946 µm |
| homography | 213 / 946 µm |
| degree 2 | 226 / 1047 µm |
| **degree 3** | **24.2 / 78.6 µm** |
| degree 4 | 24.5 / 92.9 µm |

Local scale varied from 25.97 µm/px at the center to 28.76 µm/px at the edge,
**10.8 %**. That is why `mm_per_px(u, v)` replaced the global
`one_d_ratio` and `size_conversion_ratio`: a single number misreports object
sizes near the dish edge by about that much.

### Pipette tip calibration

Upper camera locates the crosshair disc and the pixel map turns it into robot
coordinates. The gantry drives there using the current offset estimate, parked
a few millimetres to one side so the tip does not hide the crosshair. The lower
camera then measures the residual between tip and crosshair, using the known
20.25 mm radius to the four outer crosshairs for scale.

The offset is read from the **final pose**, not accumulated from commanded
moves, so the approach shift, the automatic correction and any manual nudge all
cancel without being tracked separately.

Two things worth knowing:

- The central crosshair is identified by pattern symmetry — the one whose four
  nearest neighbours sit at equal radii in opposing directions — not by
  proximity to the frame center. The old rule failed as soon as the disc was a
  few millimetres off center, and failed by silently returning an outer
  crosshair.
- The lower camera's orientation lives in the profile as a 2×2 matrix,
  defaulting to `[[0,1],[1,0]]`. Its determinant is **−1**: the camera is
  rotated ninety degrees *and* views from the opposite side, so the transform
  is a rotation combined with a mirror. A determinant of +1 there would mean
  the mirror had been forgotten. This is fixed by the module geometry and
  should never need editing; it is data rather than code because in the old
  version it was two lines with the variable names crossed over, where it was
  invisible.

On a fresh installation the offset must be entered by hand first, measured with
a ruler. The routine drives to where it believes the target is before looking,
so an offset wrong by tens of millimetres puts the tip outside the lower
camera's view with nothing to recover from.

The offset and the upper-to-lower homography below are written to the profile by
the routine itself, together. They come out of the same measurement, and while
the homography was saved by a separate step it was easy to skip, which left a
profile holding a fresh offset beside a matrix from an older tip and an older
pose.

### Upper-to-lower homography

Both cameras see the same disc during the tip calibration, so the camera-to-camera
map is free. Its one job is to draw a box around the chosen cuboid on the
lower-camera clip: it holds only for the marker plane and only near the gantry
pose it was fitted at, so it is a viewing aid and never a way to position the
robot.

**Pixels belong to a camera mode.** The tip calibration runs the lower camera at
4000×3000 for precision; the clip records at 2000×1500. A matrix fitted in the
first and applied in the second puts every point at twice its coordinate, off the
frame, and the box simply never appeared — for a whole run of the machine,
without a word, because nothing recorded which mode the numbers meant. Both
resolutions are stored with the matrix now and it is rescaled to the modes in
use. That works because these two modes share a field of view; a mode that crops
the sensor instead scales the axes unequally, which is detected and refused.

**Correspondence comes from the known orientation.** The crosshairs are
identical, so the four outer ones are matched by angle about the disc center,
using the fact that the lower camera is turned ninety degrees from the upper one
without mirroring: measured as `atan2(dv, du)` with v downwards, that is
`θ_under = θ_over + 90`. The old code matched through `TipTarget.axes` — a
pixels-to-millimetres map carrying a mirror of its own — and trusted the
reprojection error to catch a bad match. It cannot: five points against eight
degrees of freedom fit almost anything, so a correspondence off by ninety
degrees produced a near-zero residual and a box on the wrong cuboid.

**Four points fit, the center checks.** Four points determine a homography
exactly, so their residual is zero whatever the correspondence and measures
nothing. The central crosshair is held out and reprojected; its error is the only
honest number. The matrix is also decomposed and its determinant and rotation
reported.

**What none of it can prove.** The disc is four-fold symmetric and the fifth
point sits at its center of symmetry, so no arithmetic on these five points can
reveal a wrong assumed rotation or a mirror: ask for the wrong rotation and the
matching pairs each crosshair with a different neighbour, the fit is exact again,
the held-out center still lands on the center, and the decomposition reports back
the rotation that was assumed. That is what symmetry means, not a threshold to be
tightened. The orientation is therefore a hardware fact in the profile
(`TipTarget.under_rotation_deg`), and what confirms it is the first clip: the box
is on the chosen cuboid or it is not. The checks catch everything else — a
mis-detected crosshair, a degenerate arrangement, a disc that moved between the
two views, and the wrong camera mode.

**Pose.** The upper camera rides on the gantry, so the map goes stale as the pose
moves away from where it was fitted. The distance is reported and warned about
past a millimetre, not refused: it used to return nothing at all past two
millimetres, which is the second way the box could vanish in silence, and the
poses involved (`tip_calib`, `observe`) are taught separately and rarely agree
to within that.

---

## 4. Robot

### Verified moves

The Opentrons wrapper only raises on an HTTP error. The robot answers `201` to
a command it then declines to execute, with the reason inside the body, so a
refused move is completely silent when `verbose=False`.

Every move therefore goes through `protocols.move_to`, `move_relative` or
`goto_xy`, which command, read the pose back, and raise `MoveFailed` if the
robot did not arrive.

This was not hypothetical. A real session lost seven probe cycles to a robot
that accepted every command and did not move.

### Relative XY travel

The camera sits at a fixed height, so a calibration sweep is pure XY motion.
`goto_xy` expresses that as per-axis relative moves and never names a Z.

Two reasons. First, with a long tip fitted the robot refuses
`moveToCoordinates` at the height the tip already sits at, while relative moves
at the same height work normally — supplying a Z the caller does not care about
is what triggers the refusal. Second, the step for each axis is computed from
the pose read back rather than from the plan, so a short move is absorbed by
the next one instead of shifting everything after it. Axes already in position
are skipped, which roughly halves the traffic on a raster.

### Backlash

Every pose is approached travelling in the same direction, so lost motion is
identical everywhere. Only an axis whose step would be negative takes a detour
below the target first.

Doing this unconditionally, as the first version did, meant a one-millimetre
detour on **both** axes at every pose. In a raster where one axis usually does
not move at all that was most of the motion, and it left the gantry ringing
when the picture was taken.

### Soft limits let the robot escape

A jog limit is judged by whether a move makes the excursion worse, not by
whether the target is inside the box. Outside the box, moving back toward it is
always allowed; moving further out never is.

The alternative — refusing any target outside the box — is correct while the
robot is inside and useless once it is not. After homing, or after a routine
parks the gantry, every direction is refused and the only way out is to disable
the guard.

Clamping to the boundary lands microscopically outside through floating-point
subtraction, so `Limits` carries a `tol` of 1e-6. Without it the axis reports
itself out of bounds and refuses the next step in that direction.

---

## 5. Camera

### One thread, not one process

A 2592×1944 frame is 15.1 MB. The old design moved every frame through a
lock-protected shared array, costing about **7.7 ms per frame** in pure memcpy
— roughly a quarter of a core at 30 fps, and 1.36 GB/s of memory bandwidth. A
thread hands the frame over by reference in 0.13 µs.

The usual argument for a process is the GIL, but `cv2.VideoCapture.read`
releases it while blocking, so a thread does not hold up the notebook either.
Process isolation from a hung driver is real but is paid for continuously and
collected about once a month.

### Frames carry a timestamp

`read()` returns the most recent frame, which may predate whatever the caller
just did. `read_after(t)` returns the first frame pulled from the driver after
`t`, which is what any measurement following a move must use.

The stamp is taken *before* `cap.read()`, so the guarantee is "pulled from the
driver no earlier than t". That is not the same as the exposure time; a driver
that queues frames can still return one exposed slightly earlier, hence the
`skip` parameter.

### Settling is measured, not waited out

`MarkerTracker.measure` keeps grabbing until several consecutive readings of
the marker agree within a threshold, rather than sampling a fixed number of
frames after a guessed pause.

A gantry settles in a time that depends on the move, the load and the day. The
fixed-pause version skipped 46 of 49 poses on the bench because 0.15 s was not
enough; measuring stillness directly is both faster on short moves and reliable
on long ones, and removes the one tuning parameter that decided whether the
whole sweep succeeded.

### Consumers subscribe, they do not poll

A recorder attaches to the camera's single grab loop and is pushed frames. Two
loops calling `read()` on one device compete and each sees part of the stream.

The two recorder classes in the old notebook differed only in a per-frame
transform (crop and greyscale, versus greyscale) and an overlay (an ROI box,
versus none). Both are now callables passed to one class. The buffer is always
bounded: the unbounded variant filled memory in under a minute at 5 MB per
greyscale frame.

### Fail loudly

If the device reports a different resolution than requested, the camera raises
instead of resizing. A silent scale change invalidates the pixel map with no
other symptom.

Camera controls are set and then read back, because UVC drivers accept a `set`
and ignore it. `ControlReport` says which ones actually took effect. The
auto-exposure candidate list deliberately excludes `0`: many drivers report `0`
for a property they do not support, which would make the read-back check pass
on a control that was silently ignored.

**Known unresolved:** on the bench, the 20MP U3 camera accepts neither
`CAP_PROP_AUTO_EXPOSURE` nor `CAP_PROP_EXPOSURE` through the default backend,
and not through DirectShow either (tried: the read-back is -1 whatever is
set). Auto-exposure hunting when the gantry moves from a bright area to a
dark one is the symptom to watch for.

The backend does matter for the Arducam's focus, and `CameraSpec.backend`
exists for it. Through Media Foundation, OpenCV's default on Windows, a
`set` of the focus reaches the lens - DirectShow reads back the value it
set - but a `get` answers 1 whatever the lens is doing, so the read-back
check reports the control rejected, and the focus slider on the feed, which
exists only for a camera whose focus verified, never appears. Through
DirectShow the same device reads back what was set, at the same 14 fps at
4000×3000; the bench profile names `"backend": "dshow"` for that camera and
nothing else changes. Not a global switch: the upper camera is left on the
default, where it was measured.

### The crop is a view, not a frame

Most of the lower camera's field is empty: the disc and the dish sit in the
middle. `CameraSpec.crop` says what fraction of it is worth looking at — 0.5 for
that camera, a centered square of half the width, the same crop the old code used.

It applies where a person looks and nowhere else: the clip recorder, the jog
window, a preview. `read()` keeps handing out whole sensor frames, so detection,
the pixel map and the homography are all fitted on what the sensor actually
produced. The old version cropped inside the grab loop, which meant every
coordinate downstream was in a frame whose origin was 500 px from the sensor's,
and the two conventions were told apart only by remembering.

Because of that split there is exactly one place where the crop meets geometry:
a point computed in sensor pixels and drawn on a cropped frame is shifted by the
crop origin, which `center_crop_box` returns without needing a frame in hand.

**The origin and the crop come from one call, because they were two and they
disagreed.** `center_crop_box` answers with the centered *square* whatever it is
asked, so at a crop of 1.0 it returns an origin of (250, 0) for a 2000×1500
frame — the offset of a square that nobody cut. The session subtracted that
origin from every ROI point while attaching the cropping transform only when the
crop was not 1.0, and the profile, as written, asked for no crop at all. So every
box was drawn 250 px — an eighth of the width — to the left of its cuboid, on a
clip recorded whole. Measured on the bench recordings: the boxes sat 251 px
(12.0 mm) from where the tip came down, the same distance in every clip, with no
rotation and no growth toward the edges, while the matrix's own held-out error
was 3 px. A pure translation is a shift of origin, never a bad matrix, and that
is what it turned out to be. `_clip_view` now returns the origin, the recorded
size and the transform together, so a crop of 1.0 says "whole frame" once
instead of being guarded for separately at each end. After the fix the same
recordings put the box 15 px (0.7 mm) from the tip, every box on the tip.

---

## 6. Configuration

A profile is one physical installation. Files inside it are split by **what
writes them**, not by topic, so re-running a calibration cannot clobber
hand-edited picking parameters:

```
profiles/<name>/
    profile.json       metadata and schema version, read first
    cameras.json       device names, resolutions, controls
    calibration.json   pixel map and pipette offset
    picking.json       picking parameters
    positions.json     taught deck landmarks
    history/           timestamped copies of previous calibrations
```

Decisions worth keeping:

- **Version on the profile, checked first.** An unknown `schema_version` is an
  error, not something to guess at.
- **`extra="forbid"` on every model.** A typo in a key used to be ignored
  silently, and the parameter then ran at its default. For a pickup height that
  is a crash, discovered later and blamed on the algorithm.
- **Atomic writes.** Content goes to a temporary file and is renamed over the
  target. A half-written calibration would otherwise be loaded on the next run
  and quietly misdirect the robot.
- **Calibrations are archived before being overwritten.** A sweep costs minutes
  of robot time; if today's is worse than yesterday's there should be something
  to go back to.
- **Device indices are never stored.** They move between reboots and USB ports;
  device names do not. The index is resolved at open time.
- **Camera controls live in the profile and are re-applied on every open.** That
  is what keeps a pixel map valid across restarts, since the map is only correct
  for the focus it was fitted at.
- **Derived values are not stored.** `pickup_height` is a property computed from
  `dish_bottom + pickup_offset`. As a dataclass field its default was evaluated
  once at class definition and never tracked `dish_bottom` again.

---

## 7. Routine and destinations

`Routine` holds the plan, the progress and the ordering. It writes to disk after
every recorded attempt, so a run interrupted to adjust a parameter resumes where
it stopped even across a kernel restart — previously progress lived only in the
object.

`record(delivered=, missed=)` counts objects rather than attempts. The old
boolean could not describe a batch that ended with some of both.

`least_filled` recomputes the order on every call from actual progress. The old
`spread_out` sorted by the *planned* count, producing a fixed order that spread
nothing.

### Destinations are built from a definition, not a size

A plate `Destination` comes from a resolved labware definition
(`config.labware`): the well names are its `wells` and the fill order is its
`ordering`. There is no plate-size input, so there is nothing to disagree with
what is loaded. The old code took a number, looked its shape up in a preset
table and generated well names itself; declaring 384 with a 96 loaded then
worked until the first well past the real plate and failed mid-routine. The
preset table, the base-26 label generation and the 1536 format are gone; a plate
this rig cannot describe with a definition is not a plate it runs.

Orderings come from the definition too: `by_column` is the file's own order,
`by_row` its transpose. Nothing parses `int(well[1:])` (which broke on
multi-character rows) or leans on sort stability. The planning grid and the
progress table take their row and column labels from the ordering, so the table
is shaped like the real plate, custom plates included.

### Changing the plate between runs

Labware in a slot can change between runs but never during one, and the two ways
it changes need different handling:

- **A different format** (96 → 384). The operator tells the robot with
  `move_labware` that the slot is now empty and loads the new plate; the run
  state changes. `loaded_labware` reads that state, and a routine's
  `check_labware` refuses when the slot holds a different definition, or is
  empty. This is machine-checkable and enforced automatically before the first
  move.

- **The same format, a new plate.** The operator just swaps the plate; no
  command is issued, and this is **indistinguishable in software** from carrying
  on with the same plate. It is the dangerous case: a routine restored from disk
  would refill a fresh plate from the middle.

The decision: a routine has its own identity — an operator-set `name` (required
for a plate) plus a generated `run_id` and `created_at`, stored in the progress
file — and **resuming is a deliberate act**. `Routine.load` marks a file that
carries progress as needing confirmation; a session refuses to start it until
the operator, having seen `summary()` (name, run, how many wells are already
filled, the next well, the plate), calls `confirm_resume()`. A genuinely new
plate means a **new routine** (new file, new `run_id`), which the summary makes
obvious.

Two weaker options were rejected. Auto-resuming whenever the definition matches
is exactly the refill-a-new-plate bug. Trusting the run's `labware_id` does not
help either: it changes when labware is reloaded or moved but not when a plate is
physically swapped, so it is neither necessary nor sufficient. Splitting the
problem — enforce the part a machine can check (slot and definition), make the
part it cannot (this physical plate) a conscious confirmation gated on a visible
summary — is the honest division. `check_labware` says so in its docstring: it
verifies the definition in the slot, not the identity of the plate, and is not a
guarantee.

---

## 8. Testing

There is no test suite in the repository yet; everything so far was verified
with throwaway scripts. **This is the largest outstanding gap.**

What the mocks make possible, and what should become the suite:

- `MockRobot` reports the pose it reached with a small error, never the pose
  commanded. A mock that echoed the command would hide the difference until it
  appeared on the bench as an occasional bad calibration point. It can also
  simulate backlash and the silent refusal at the homed height.
- `MarkerScene` renders a real ArUco marker through a known perspective and a
  known radial distortion, so `cv2.aruco` runs on real pixels and the fitted map
  can be compared against the optics that produced the frames.
- The first real sweep should be saved to `tests/fixtures/` and become a
  regression test: any change to the fitting maths must still reproduce roughly
  24 µm held-out error on that data.
- The whole picking state machine runs headless. It needs no YOLO: the detector
  is only ever called through `vision.detect_boxes`, so anything with a
  `predict()` returning boxes and confidences will do, and a synthetic dish whose
  objects are removed on a pickup and left in place on a miss drives every
  branch — empty pickup, partial miss, shake, operator hand-back — in
  milliseconds. That is how the transitions above were checked.

Bugs these caught before they reached hardware: a `pickup_height` that
serialised but would not load back; `read()` returning `False` for the first
milliseconds after a camera opened; a clamped axis trapping itself through
floating-point error; a `mm_per_px` that returned only its x component.

---

## 9. Hardware quirks

Things that cost time to discover.

- **The robot refuses absolute moves at the height a long tip already sits at**
  (≈118 mm in the current setup) while accepting relative moves. It answers
  success either way. Use `goto_xy` for XY travel.
- **`move_to_coordinates`, `move_relative` and `get_position` all require both
  a run and a loaded pipette.** Nothing that moves the robot works before
  `create_run()` and `load_pipette()`.
- **`get_position` returns `(coordinates, response)`**, hence the `[0]`
  everywhere. Read it by key, not by `.values()`: the unpacking order depends on
  how the wrapper happens to build its dictionary, and a future reordering would
  silently swap axes.
- **Custom labware must be uploaded into every run**, after each `create_run`.
- **Marker size limits the sweep.** A marker's center cannot approach a frame
  edge closer than half its extent. An 11 mm marker at 26 µm/px covers 418 px
  and costs about 6 % of frame coverage against a 6.8 mm one.

---

## 10. State of the code

Written and exercised on mocks; both calibrations have run on the bench.

| module | what it does |
|---|---|
| `paths` | filesystem roots, created on demand for outputs only |
| `config/schema` | profile models with validation |
| `config/store` | atomic profile I/O, legacy rejection, history |
| `core/calibration/pixel_map` | fitting and applying the map |
| `core/routine` | destinations, plans, progress, persistence |
| `hardware/protocols` | `Camera` and `Robot`, verified move helpers |
| `hardware/devices` | camera enumeration, lookup by name |
| `hardware/camera` | background capture, recorder, manager |
| `hardware/labware` | custom definitions, upload, load |
| `hardware/mock` | robot, camera, and a synthetic ArUco scene |
| `core/vision/cuboids` | detection, per-box Otsu, shape filters, rejection labels |
| `core/vision/classical` | the detector without a model: every object of any size, and the occupancy mask (chosen by `AppSettings.detector`) |
| `core/vision/bubbles` | separating a bubble from a solid on two optical features |
| `core/vision/floaters` | centroid motion against a measured noise floor |
| `workflows/calibrate_camera` | probe, plan, sweep, fit |
| `workflows/calibrate_pipette` | tip offset against the crosshair disc |
| `workflows/jog` | manual control, two input backends |
| `workflows/picking` | the pick-and-place state machine, one step at a time |
| `workflows/liquid` | running a liquid handling program, step by step |
| `workflows/liquid_plan` | running a liquid plan through that engine |
| `viz/overlays` | drawing for the picking window, frame in, frame out |
| `viz/window` | one window, sized to the aspect of the frame it shows |
| `notebooks/01_robot_session.ipynb` | the whole session in one place |

---

## 11. The picking session

Written (`workflows/picking.py`), with the vision it uses (`core/vision/`), the
drawing (`viz/overlays.py`) and the notebook wrapper that supplies the loop, the
keyboard and the window. What the port fixed in the old FSM — two sources of
truth for the current well, a global `routine`, an endless
`ANALYZE → AUTO_SHAKE → CAPTURE` cycle, hard-coded shake coordinates, a silent
batch cap, YOLO running in a tight loop while idle — is listed in the module
docstring, next to the code that fixes it.

**The session has no loop of its own.** `step()` performs one transition and
returns an event; the caller holds the loop, the pause, the stop and the window.
Pause and stop arrive as `threading.Event` and are checked between individual
robot moves, not only between states, so a pause during a five-cuboid pickup
takes effect at once.

Four rules were added after the first bench runs, all of them for the same
reason: the machine was doing work that the situation did not call for.

**The volume dispensed and the trip to the well both follow the count actually
held.** A partial miss keeps the successful cuboids and returns only the missed
volume, so the concentration per well stays constant (`miss_policy`,
`keep_successful` / `return_all`). The case that caught us on the bench is the
total miss: with nothing in the tip the session still drove to the plate and
dispensed 0 µl, because the transfer was decided from the count aimed at. It is
now decided from `held`, and `max_empty_pickups` empty pickups in a row hand back
to the operator — the same class of endless loop as the shake retries.

**A run begins idle and stays there until told to start.** `start()`, or
`resume()` under the name the operator already knows, is the only way out of
IDLE; the state blocks inside `step()` rather than returning an event per poll,
so a caller looping on `step()` does not spin. Which key means "go" stays in the
notebook: the session only knows whether it has been told.

**`NEEDS_OPERATOR` is idle with a different reason for waiting**, so it is the
same state in everything that shows: it retracts, returns to the observation
pose, shows a live picture and blocks on the same go-ahead. It used to return an
event per call instead, which spun the caller and, because it never reached
`_gate`, meant a stop raised there was never seen — the run could only be ended
by first resuming it. Neither waiting state assigns the next state from
`resume()`: the transition happens inside `step()` like every other one, so a key
pressed on the display thread cannot move the session while the worker is
mid-state.

**`DETECT_FLOATERS` is the head of the cycle**, not a stage after the frame is
taken. What floats is measured first and the decision frame is taken after,
rather than seconds before. `core/vision/floaters.py` runs there: one detection
pass, then `floater_window_s` of frames reduced to three numbers per object per
frame, scored against the profile's baseline. The schedule is a moment in time,
not a count of cycles — a cycle lasts however long the last transfer took, while
a floater covers `minimum_distance` in a measured 15 s — and anything that stirs
the dish clears the stamp, so a shake or the operator's hands make the next
measurement due immediately. `floater_mode` chooses whether the answer is only
recorded (`observe`, which is how the threshold earns trust on a real dish) or
also kept out of the candidates (`enforce`); a missing baseline or pixel map is
refused when the session is constructed, rather than after the gantry has parked.

A measurement that cannot be believed yields no exclusion at all, in either
mode. It is the absence of information and not an instruction to discard
everything: flagging the whole dish empties the candidate table, exhausts the
shake retries and hangs the run, while a floater let through costs one empty
pickup that `verify_pickup` already catches. For the same reason the frames of a
clip interrupted by a pause are thrown away rather than scored short, and the
zones of the previous reading are dropped rather than carried past the horizon
they were sized for. Objects that could not be measured at all are held out of
the candidates without being counted as floaters.

**The display mode is a property of the state, not of the window, and the
picture travels with the event.** Every `PickEvent` carries a `PickView`: either
"read the camera", in the three states where the operator is watching the dish
itself (`IDLE`, `NEEDS_OPERATOR` and the floater measurement, where the movement
is the whole point), or the frame a decision was made from together with the overlays
measured on *that* frame. A live stream during travel shows motion and says
nothing, so in the other states it does not run at all.

Handing the picture over rather than announcing a mode is what makes the held
frame possible. A caller that reads the camera itself and draws the session's
tables on top cannot hold anything: it necessarily draws contours over a newer
picture than the one they were measured on, which is what the first bench runs
showed. The rule for the caller is now one branch — show what you were given,
touch the camera only when told to.

Three states hand over a picture: `CAPTURE_FRAME`, the bare frame it just took,
with the previous cycle's tables dropped so nothing stale is drawn on it;
`ANALYZE_FRAME`, the same frame with the detections and a white box on the batch
chosen, after the choice so it is in the picture; and `VERIFY_PICKUP`, the new
frame with the circle inside which a surviving detection means the cuboid never
left. The radius is `verify_radius_px`, the same number `_count_misses` compares
against, so what is drawn is what is decided. Everywhere else the last of those
stays up, unchanged, until the next one replaces it.

**The observation pose and the rail light belong to the session.** Both are
preparation for photographing the dish rather than steps an operator takes, so a
GUI would otherwise have to repeat what the notebook does today, and a light left
on puts highlights on the meniscus and shifts every threshold the detector was
tuned at. The pose comes from `profile.where("observe")` like every other deck
landmark, and it is needed on the way out of `NEEDS_OPERATOR` as much as at the
start — two copies of that move would be two things to keep in step. The light
goes out once the run is certain to happen, after the preflight, and `close()`
puts back the state that was found. A caller that leaves the window while the run
continues does not call `close()`, and should not: the light belongs to the run,
not to the window.

### Bubbles, and why rejection is never silent

Pipetting leaves air bubbles in the dish, YOLO boxes one as readily as a
microtissue, and no shape window can help: a bubble is round, convex and
symmetric, so it passes `circularity`, `solidity` and `radial_cv`. The separation
is optical instead, on two features read off the contour Otsu already produces —
a dark core against a bright rim, and a caustic. `core/vision/bubbles.py` has the
physics.

**The features are measured on every detection, whether or not filtering is on.**
The thresholds come from four bubble and four cuboid crops, and on `spec_ratio`
the gap is 13%: cuboids reach 1.41 against a threshold of 1.60. Eight samples do
not fix a threshold, and the only way to replace them with numbers from this
microscope is to accumulate features across real runs — for the objects that were
kept as well as the ones that were dropped. Measuring only when the filter is
enabled would guarantee that data never appears. `mask_median` is recorded
alongside the two ratios because `spec_ratio` is a peak over a median and so moves
with exposure; without it a drift in the illumination is silent.

**A rejected object keeps its reason instead of disappearing.** The three tables
used to be a chain of filtered copies, so an object that dropped out was merely
absent, and absent for one of six reasons. Now every detection is labelled once
and `pickable` and `isolated` are selections on that label. This is not tidiness:
with 13% of margin, "there were no bubbles" and "the filter ate every cuboid" are
both plausible, and they have to look different. They look different in three
places — the reason on the row, magenta on the frame, and the counts on every
event that follows a measurement, including the two exits that shake or hand back,
which are how a frame the filter emptied actually leaves.

**One reason per row, four tests per row.** The reasons are ordered and a row
takes the first that applies, so they partition the detections and the counts add
up; `boxes` is reported next to `detected` because contouring and the ROI drop
objects before the table exists, and a frame where that happened to everything
must not read as a frame the filter emptied. `bubble` is ordered before `floater`
because a bubble drifts, so ordering floater first would label almost every bubble
a floater and drive the bubble count to zero exactly when bubbles are the problem.
The four underlying tests are kept as separate columns anyway: one object can fail
several at once, so any single label undercounts something, and with the booleans
present the order is a presentation choice that can change later without
invalidating anything already recorded.

**The filter ships enabled, and the doubt falls towards keeping the object.**
`require_both` means a cuboid has to breach both features to be discarded, which
is what makes the thin margin survivable; an unmeasurable object is never called a
bubble, because the failure that costs a well is discarding a microtissue, not
aspirating a bubble that was missed. If a real run shows the filter eating
cuboids, `bubble_filter_enabled = False` stops the rejection while the features
keep accumulating.

---

## 12. The GUI layer

A PySide6 application under `src/micropick/gui/`, growing toward everything
`notebooks/01_robot_session.ipynb` does today. It is the **same outer layer as
the notebook**, not a new tier: it uses `config`, `core`, `hardware`,
`workflows` and `viz`, and it adds windows, buttons and keys on top of them.

Five rules, all of them there to keep that true.

**Nothing below `gui` imports `gui`.** The dependency runs one way, so the
package still installs, imports and tests with PySide6 absent. `gui` is an
optional extra (`pip install -e ".[gui]"`) and deliberately does not pull in
`ml`: driving the robot by hand should not require a training stack.

**Only `gui/session.py` and `gui/workers/` touch `openapi.*`.** Pages reach the
robot through the session and through workers. That is what makes `--mock` a
single branch in one module rather than a condition repeated on every page —
and `--mock` is not a debug switch but the mode the application is developed
in, so everything the GUI does has to work in it.

**No `cv2.imshow`, `cv2.namedWindow` or `cv2.waitKey` under `gui`.** OpenCV is
an array library here; the window and the keys are Qt's. This is the third
input backend after `jog_in_window` and `jog_with_hotkeys`, and it shares the
controller with them rather than the loop.

**Widgets are touched from the GUI thread only.** Workers emit signals; they do
not reach into a page. Cancellation stays a `threading.Event`, never a Qt
primitive, because the workflows below take one already and must not learn
about Qt to be driven from here.

**A blocking call goes to a worker.** `move_relative` blocks on HTTP, and in
the GUI thread that is a freeze on every jog step. `gui/workers/base.py` is one
class that runs any blocking callable on a `QThread`, translating the
`on_progress(i, total)` and `log=` callbacks the workflows already take into
signals. Those signatures are not adapted to Qt; the worker fits them.

### Picking: measure the dish before committing the robot to it

The page used to be a file dialog and a detector. What it is now is the
four things that have to be true before a run is worth starting, and all of
them are the run's own: the camera over the dish, the pose it is looked at
from, the settings the run reads, and one frame put through the detector
with the answer laid out.

**The histogram is about `cuboid_size_threshold`.** That window decides what
a run will pick, and it is two numbers in a file; on a real dish it is also
the difference between a run that fills a plate and one that finds nothing,
and nothing on screen said which. The plot is every detection's diameter
with the window drawn over it and the count inside it in words - "31 of 48
are inside 250-500 µm, 14 smaller, 3 bigger" - so an operator who sees the
population sitting to the left of the window knows what to change and by
how much before the gantry moves. Bars inside the window are a second
series rather than a recolouring: a bar is inside or it is not, and the eye
should not have to compare a shade with the band behind it.

**The settings form is generated from `PickingConfig`.** Forty-odd fields
that change; a hand-written form would be a second list of them and the
field it forgot would be the one wanted at two in the morning. The names,
the order, the types and the defaults come from `model_fields`, nothing is
validated in the widgets, and the values are handed back to the model so
that pydantic's own words are what an out-of-order window produces. The
cost is the prose: the schema explains itself in comments, and a comment is
not data, so a row carries its type and default in a tooltip and a filter
box is what makes forty rows usable.

**The dish pose is `dish` in the profile**, beside `tip_calib`, taught and
driven to the same way - the gantry has to be somewhere particular for the
dish to be in frame, and that is an installation's fact rather than a run's.

### The camera a page needs opens itself

`MainWindow._start` still reaches for no hardware: an application that opens
devices because it was launched does it at the wrong moment eventually. But
arriving at a page whose whole content is one camera's picture *is* the
request to see it, and making the operator go back to the Profile page for
it is a step with no decision in it. `gui.auto_camera.CameraOpener` holds
the policy in one place: once per label, never two at a time, never again
after a failure until something forgets it - without that last rule, a page
with an unplugged camera is a multi-second blocking open every time it is
looked at. Which camera is "the upper one" is `ProfileMeta.camera_label`,
the only non-guess available, since the map and the detector are that
camera's; the lower one is the other of the two.

### Planning a plate: selecting and planning are two acts

The plate map used to have one gesture. A click toggled a well into the plan
with whatever the spin box held, so "these twelve wells, three objects each"
was not something an operator could say: it was twelve clicks with the box on
3, and changing one's mind about the count meant doing it again. A 384 or a
1536 made that arithmetic obvious.

So the mouse now changes the **selection** and nothing else - a click
replaces it, Ctrl adds, Shift removes, a dragged box takes what its marquee
encloses, and a row letter or a column number takes the whole line with the
same three modifiers - and the count is applied to whatever is selected. One
rule, `PlateView._apply`, for clicks, boxes and headers, so the three cannot
drift apart.

The spin box does **not** follow the selection. It was made to, and that was
wrong twice over: the count is already written inside each planned well, so
the box has nothing to report, and a box that reset itself to the well just
clicked made a value impossible to apply to a second group. It holds the
value being applied and keeps it.

The drawing carries three things at once because the operator asks three
questions of one picture: a faint outline is unplanned, an accent outline is
planned with its count inside, the fill is how much has arrived, and over
all of them a white ring is the selection - white being a decision rather
than a class of thing, as in `viz.overlays`.

The labels come from `core.routine.grid_labels`, the parser the planning
table already uses. The view parses no well names: `int(well[1:])` is how the
old code found a column and it broke on the first plate with a two-letter
row.

### The destination is a plate the robot already has

It used to be any definition in `labware/`, with a slot typed in beside it,
so a routine could name a plate that was not on the deck in a slot that held
a tip rack, and nothing found out until the first well move. The list is the
run's own labware, filtered by the definition's `displayCategory`: a tip
rack, the trash and an adapter are not destinations, a reservoir and a tube
rack are. Beside it is the same `DeckView` the Robot & Deck page draws, because
"which one is the destination" is a question about the deck and is answered
by pointing at it. The deck shows the profile's modules with the meaning
they have on the other page - a raised floor - and nothing else, since one
mark with two meanings is a picture that needs a legend.

Routine comes before Picking in the navigation for the same reason the plan
comes before the run.

### Saved positions are the profile's, and only the profile's

There were two. `JogController.saved` is an in-memory dict with generated
names, emptied on every disconnect, and it was what the jog panel's list
showed; `profile.positions` is on disk, named by the operator, and is what
`tip_calib` lives in and what everything else reads. The visible list was
the useless one, and beside it sat a "Remember in profile" button writing
to the other.

The panel now shows `profile.positions`, with each pose's coordinates
beside its name, and saving, renaming and deleting all write there. A pose
taught by the pipette calibration, or by the notebook, appears in the list
and can be driven to - which is the point of having named it. Deleting asks
first, because a name is what other pages drive to and a missing one stops
them.

Undo moved to the Move section and is called "Undo step". Under a list of
saved poses, a button marked "Undo" reads as undoing the saving; it
reverses the last jog step, and next to the D-pad that is what it looks
like. (Later, #27: the Move and Positions sections are gone altogether;
Undo step is on the pad itself.)

### Sections fold, and each page says which

Four pages hold a jog panel and none of them needs all of it. Centering a
marker is the D-pad; the tip calibration normally drives to a stored pose
and never jogs; the check page wants the stored poses above everything.
`theme.factory.Section` is a card whose body folds behind its title, and
`JogPanel(collapsed=(...))` names the sections a page wants folded to begin
with - refusing a name that is not one, since that is a typo rather than a
new section. A folded body is hidden, not empty, so it costs no height on a
short screen.

### A wrapped paragraph in a side panel

`theme.factory.scroll_column` and `theme.factory.card` share one bug
between them, and it is worth naming because it eats exactly the text that
matters. A word-wrapped `QLabel` answers `minimumSizeHint` with about one
line: wrapping means it can be any height, so its *minimum* is small. A
`QScrollArea` with `widgetResizable` sizes its widget to the viewport
unless the minimum says otherwise, so the labels are given one line each
and the rest is clipped - with no scrollbar, because as far as the scroll
area is concerned everything fits.

Three parts fix it. `card()` enables `heightForWidth` on the card's size
policy, which Qt does not infer from the layout, so the column above it
asks how tall the card needs to be at this width. `_ScrollColumn` keeps the
inner widget's minimum height at what its layout answers, remeasuring on a
zero-timer after any layout change - deferred because a label's new text
reaches its own geometry before it reaches the layouts above it, and asked
in the handler the column answers with the height the old text needed.

And the third, which the first two did not cover: a `QVBoxLayout` with room
to spare hands each item its **size hint**, and a wrapped label's size hint
is a line or two at a width of the layout's own choosing rather than the
height its text takes at the width it got. The column was tall enough and
the card inside it still short by a line. So the same refit gives every
wrapped label a *minimum* height equal to its own text at its own current
width - a minimum being the one thing a box layout will not take back -
and recomputes it from the current width, so a narrower window does not
leave it tall.

### Theme

`gui/theme/` is the only module that knows what the application looks like.
`qdarktheme` supplies the base stylesheet and follows the operating system's
light/dark setting, with `micropick.qss` layered on through `additional_qss` —
not by concatenating stylesheets, since "auto" re-applies the base on every OS
theme change and would drop one set separately.

**`micropick.qss` holds no colours.** The first attempt used `palette(...)`
roles on the reasoning that a literal would be right in one mode and unreadable
in the other. It is unreadable anyway, and rendering both themes is what showed
it: `setup_theme` installs `load_palette(..., for_stylesheet=True)`, a
placeholder palette whose `Window` and `Base` are the same grey in both themes,
because everything qdarktheme actually shows is a literal inside its generated
stylesheet. `palette(base)` therefore resolves against numbers that mean
nothing and paints a dark card on a light background. Its own template
placeholders are no use either — `additional_qss` is appended after the
template is expanded.

What works is to describe our widgets in terms qdarktheme already colours and
keep our file to geometry: `primary_button` opts into `QPushButton:default`,
which carries the accent and its hover, pressed and disabled variants (and is
Qt's own convention for the accented button, so the look and the Enter key
agree); a card is a `Panel`-shaped `QFrame`, the shape qdarktheme gives a
raised surface to. Nothing then has to be kept in step with the theme, because
nothing of ours knows what colour it is.

Pages build themselves from `theme/factory.py` rather than constructing
`QPushButton` directly. The point is not what the wrappers do but where they
are: restyling means editing one module, and so does the next discovery of this
kind.

### The deck is told, not remembered

`gui/pages/labware.py` is where the run learns what is on the deck: a slot is
clicked, a definition is chosen, and the session issues `load_labware` — or
`move_labware('offDeck')` for what was there. The catalogue is the two places
`config.labware` already reads, the custom files in `labware/` (uploaded into
the run before loading; the upload is idempotent, so it is repeated here rather
than trusted to have happened at connect) and the stock definitions from
`opentrons-shared-data`, which the robot holds already.

The page keeps no record of what it asked for. After every load or unload the
session re-reads the run (`refresh_run_state`) and the deck is drawn from
that, because the run state is the only thing `move_to_well` will act on and a
page that remembered its own version would be the one place the two could
disagree. It is the same rule `Routine.check_labware` follows from the other
side. Loading into an occupied slot empties it first, in one job and with both
steps logged: the robot refuses to load over labware it believes is there, and
an operator asking for a plate in slot 5 has already decided what is in slot 5.

**Deck modules are a fact in the profile, not a command to remember.** The
picking platform and the calibration module raise the labware in slots 5, 8
and 9 by 64.2 mm, and the robot's deck model has the slot floor where it
always was; a well move planned without that is a tip driven into the
module. The notebook told the wrapper once per session -
`add_slot_offsets([5, 8, 9], (0, 0, 64.2))` - and the wrapper attaches a
labware offset to each labware loaded *afterwards*. That word is the whole
hazard: the cell forgotten, or run after the plate was loaded, or a run
carried on from a session that never ran it, all look fine until the first
well move. So `deck.json` names the modules (`DeckModule`: slots, offset,
name), `Session.register_deck_modules` puts them on the wrapper at every
connect before anything can be loaded, and the Robot & Deck page edits them.

The check runs the other way too, because registering is only half. The
run reports the offset on every labware it holds (`LoadedLabware.offset`,
from the run's `labwareOffsets`), and `Session.deck_problems` compares that
with the profile: labware in a module slot with no offset, or another one,
is a `DeckProblem`. It is drawn in the hazard amber on the deck, named in
the Deck modules card with the one button that fixes it - load it again, so
the offset attaches - and shown in the status bar on every page until it is
gone. Loading through the page cannot produce one; a notebook or an adopted
run can, and that is the case this exists for.

Tips live on the same page, because a tip comes from a rack in a slot. Pick
up, drop in place, drop in the trash, return to the rack: four session
methods, each wrapper call checked with `require_ok`, since a tip command
the robot declines is answered 201 like one it performed.

**The tip is the robot's answer, never this application's note.** A tip is
the first reason the robot crashes into something: it adds fifty-odd
millimetres to the pipette, and a move planned without it drives that length
into whatever is below. The case that does it is an operator who believes
the robot knows about a tip it does not, or the reverse — a tip picked up
from a notebook, a drop that was declined and not noticed. So the session
does not remember what it asked for. `Session.read_tip` asks the robot,
after connect and after every tip command, and the answer is a `Tip` with
three states, of which the third is not the second: no tip, a tip on, and
*could not tell*. An OT-2 has no tip sensor and `/instruments` reports
none; the run's command log is the robot's own record, and
`hardware.tips.tip_state` walks it backwards to the last tip command that
succeeded, whoever issued it. Everything gates on that record both ways —
no pick-up over a tip, no drop without one, nothing at all while it is
unknown — and the status bar shows it on every page, in the one colour the
shell owns.

The trash needed a decision, and the first one was wrong. Robot software
from 7.1 on does not put the OT-2's fixed trash into a run created over
HTTP, and it cannot be loaded into one either: slot 12 "is not provided by
the deck configuration". The trash is an *addressable area*, `fixedTrash`,
and a tip goes into it with `moveToAddressableAreaForDropTip` and then
`dropTipInPlace`. `ot2_api` has no method for the first, so
`hardware.tips.drop_tip_in_trash` posts it. The lights are on the same bar,
because a picking run leaves them off and the next thing an operator wants
is to see the deck; and the pipette tip calibration switches them on itself
before the upper camera looks, since a crosshair in the dark is not found.

### Step 1 of the camera calibration shows what the detector sees

Putting the marker under the camera is done by eye, and the one thing the
eye cannot check is the one that matters. A marker lying face down, or
printed through the back of the paper, reaches the camera **mirrored**, and
a mirrored marker is in no ArUco dictionary at all - it is not "harder to
detect", it is absent. On screen that is indistinguishable from bad
lighting, a wrong dictionary, or a marker just out of frame, and the sweep
only says so at its first pose, minutes later, as "marker not detected at
the starting pose".

So while step 1 is on screen the frame the view is already showing is
passed to `gui.marker_watch` about three times a second, in a `Worker`, and
what it finds is drawn over the picture by `viz.markers` - the outline it
was detected by, the marker's own top edge, its first corner, its id and
which way up it is. The overlay is `overlays.Item` primitives like every
other, so the QPainter renderer draws them and a notebook could draw the
same list with cv2.

Two decisions inside it. **Every dictionary is tried, not only the chosen
one**, because a marker found under another one is a fact worth a sentence
and a button rather than a silence that looks like every other silence; the
extra three detections cost 50 ms and only when the first finds nothing.
And **not detected is reported as loudly as detected**: the card names the
mirrored case first, since it is the one an operator cannot otherwise
diagnose, and the other possibilities after it. Drawing nothing is the
answer, and the answer needs words.

### The calibration check is the notebook's `click_to_go`

Two calibrations can each be internally excellent and jointly wrong: the map
is fitted against its own held-out poses, the offset against its own
crosshair, and neither knows about a focus ring that moved between them or a
tip that is not the tip the offset was measured with. The check on both
together lives on Manual control (`pages/manual.py`; it was a third
Calibration tab until the page could move the robot from the picture
anyway) - the operator detects the crosshairs, clicks one, and the pipette
goes there.

It keeps the notebook's three pieces. The click **snaps to the nearest
detection** within 60 px rather than using the cursor's pixel, because
hitting a pixel with a mouse is not a thing and the detector's box center is
sub-pixel. The target is `pixel_to_robot` as the notebook defines it,
`pmap.to_robot(u, v, gantry)` plus the profile's offset, with the pose read
next to the frame rather than after it. And after the move the **same
crosshair is found again from the new pose** and its deck coordinate
recomputed: it should be the same point, and the difference is the map
disagreeing with itself across the field, accumulated as a mean and a
maximum in micrometres. That last one is the reason the notebook cell
exists - the field is measured against itself, with no ruler and no second
instrument.

One thing is not the notebook's. Clicking a picture moves the gantry, so it
does not until "Click to move" is switched on, and it is off again every
time the tab is opened; with it off a click reports the coordinates and
nothing moves, which is the notebook's `move=False`. The Z is the
notebook's 67 mm, on screen and editable, because it is the number that
decides whether the tip clears the calibration module. Nothing here writes
to the profile: a check that recorded its own disagreement would be a
calibration, and if it reads badly the answer is to calibrate again.

### The pipette offset is the notebook's section 4, with the operator in the loop

`gui/pages/calibration.py` is two tabs, camera and pipette, in the order they
have to happen in: the offset is measured through the pixel map the sweep
produces. `calibration_pipette.py` drives `workflows.calibrate_pipette` with
nothing changed in it, and the four steps are the notebook's cells: teach or
confirm the disc position, name the starting offset, run, read.

Three decisions. **The disc position is the profile's `tip_calib`**, the
notebook's name, so a profile taught from either works in the other; with
none stored the page is the jog panel and a Remember button, with one it is
"go there" and "re-teach from here", and the run drives there itself first
as the notebook does. **The routine needs a tip and asks the robot** —
`Session.tip`, the command-log record — and is refused on anything but "a
tip is on", because an offset measured with no tip sends every pick to the
wrong place and looks like a number. **The manual touch-up is
`jog_in_window` with Qt in the loop**: the workflow calls `manual_touch_up`
from its thread and reads the final pose when it returns, so the callback
emits a signal, the GUI shows the lower camera and a 0.05 mm jog panel, and
Accept releases a `threading.Event`; Abort releases it with a flag that
becomes an exception before anything is saved. The profile is written by
the workflow on that return — Accept is the operator looking at the tip on
the crosshair, which is the act the camera tab's Save button is — and
skipping the touch-up saves the automatic result, as `manual_touch_up=None`
does in the notebook.

In `--mock` there is no disc and no model, so `gui/tip_detector.py` has a
stand-in that fabricates the two views from the gantry pose with a fixed
error built in. The routine's arithmetic runs unchanged on it and the saved
offset is the starting one plus that error plus any nudge, which the result
screen says in so many words; a stand-in that produced a plausible number
without saying so would be the worst thing on the page.

### Manual control is a third backend, not a third layout

`gui/pages/manual.py` drives the same `JogController` as `jog_in_window` and
`jog_with_hotkeys`, and takes its keys from `jog.LAYOUT` and its on-screen help
from `jog.help_lines`. `LAYOUT` exists because those two had drifted and the
help described WASD for axes the operator drove with the arrows; a third
arrangement invented here would be that drift again with an extra window in it.
So Z is on PgUp and PgDn, as everywhere else, and there is no WASD.

The mapping from a layout key to a Qt key is a table checked against `LAYOUT`
at import, and a key with no entry is an error rather than a skipped binding —
otherwise the generated help lists a key, and a labelled button offers it, and
neither does anything. The one entry with no counterpart here is `enter`, which
ends the cv2 window's loop; this page has no loop, so it is named in `UNBOUND`
with that reason and filtered out of the help rather than quietly dropped.

Two consequences of PgUp and PgDn being an axis: the control panel is not a
`QScrollArea`, which would take those keys for scrolling before the shortcut
saw them, and the saved-positions list is `NoFocus` for the same reason — as
are the page tabs in the window's shell, which otherwise took the keys for
their own and changed the page where a step was meant. The
shortcuts are `WindowShortcut`, active while the panel is on screen and
whatever has focus, and disabled with the panel when its page is hidden so
the two panels never compete for a key. That is still one window and not the
whole desktop — the argument for `jog_in_window` over the global hotkeys,
kept.

Every step goes through a worker, because `move_relative` blocks on HTTP.
`JogController` already refuses a second move while one is in flight, which is
what stops a held arrow queueing moves that keep running after the key is
released; the page disables its controls to show that, and neither repeats the
guard nor works around it.

### Liquid handling: a program built from blocks

This is the engine, and it still runs. The screens over it are now a plan of
steps that compile to these programs: see `docs/redesign/LIQUID.md`.

`gui/pages/liquid.py` started as notebook 03, cuboid washing, on one page. A
second procedure would have been a second page of its own buttons, so the
tab was begun again as a general tool, and washing will come back as a
program written with it. The tab sits on the right beside Manual control:
moving liquid is done when it is needed, not as a stage of the session.

**A program is groups, a group is wells and steps** (`core/liquid.py`). The
wells are chosen on the plate map of labware the run holds, and a group is
drawn in its colour. The run takes the groups in order and gives each well
of a group all of that group's steps before the next well, so a chain
written once is done for a row. A well is in one group of its plate at
most: adding it to one takes it out of another, because two chains on one
well in an order nobody wrote down is a mistake, not a feature.

**Every step says where it happens.** A `Location` is each well of the
group in turn, one fixed well of any labware on the deck (the same for every
well of the group: a reservoir, a waste), a saved point, or the same place
as the step before; with a level in the well and an offset. On screen they
are named for what they do - "this well" read as one chosen well. Putting
the place on the step instead of in a Move before it makes a chain read as
what it does and keeps a step's place with it when it is moved up or down
the list. In a well a step is the robot's well-based command, which takes
the tip there along the robot's own path, with no retract before it; the
tip is raised only when the robot did not put it where it is. Saved points
go through `Motion.tip_to`, so the travel rules of manual control hold there.

**What the tip holds is counted, and the program says how much it takes.**
An aspirate from a source (one fixed well, a saved point) is an auto
refill: skipped while the tip holds enough for the dispenses after it,
else a top-up to its volume, or to what the group's wells still to do take
when that is less: a source filled with just enough has no more to give. From each well of the group it always takes
its volume - skipping one would leave a well unwashed. A dispense can be an
auto empty: everything and a blow out, only when the tip could not take the
next aspirate, and after the group's last well. Nothing may overfill the
tip; the run refuses it before moving and the paper run says so first.

**Washing is a program, not a page.** Notebook 03's procedure is written
with these blocks: the wells with cuboids as a group, paused after the first
well to look; an aspirate at each well, from the bottom with a shift aside
of the cuboid, slow, with the slow lift (small rises with a wait, an
aspirate option); an auto empty into a waste well. What it needed that a
program did not have was the plate's real well center: measured once from
the Wells card (Go to well top, jog onto the real center and rim, Set well
center) and kept in deck.json per slot and plate type (`WellCenter`), its
x and y are added to every well command on that plate, so a step's sideways
offset is from the real center - the notebook's center offset, with the
shift aside of the cuboid left to the step, as the notebook kept them
apart. Top is the measured rim and middle half the plate's depth under it,
as Manual pick's Dispense has them. The robot's own bottom stays the
definition's: a rough wash from it, whatever it is, is still one choice. The
other is a level of its own, the measured bottom: the measured rim less the
well depth set beside it (the definition's depth to start, the operator's
to correct, as the notebook asked for it), so a Z offset from it is as good
as an absolute Z for that plate. It is reached as the notebook did, not by a
well command: the robot refuses a well command whose point is below the
definition's bottom, which a measured bottom often is. So: over the
measured rim with `move_to_well`, the plunger prepared there, straight down
with `move_to_coordinates`, and the liquid commands in place; and out of it
with `move_to_well` to the top +5 mm, not a retract, so the robot finds the
next well by its own path.

**A group and a well location remember the labware's load name**, not only
the slot, and a slot now holding something else is a problem the page
lists, not a plate driven into. The program is also played through on
paper before a run: a dispense of more than the tip holds at that moment is
a program written wrong.

**Saved points are the profile's positions.** The same list as the jog
panel's Positions, so a point is saved where every other pose is, and can be
renamed or driven to from there. A "points" box on every picture with a jog
panel draws them: a saved pose is a pipette pose, the deck point under it is
the pose less the pipette offset, and the pixel it is at is the pixel map
inverted (`PixelMap.to_pixel`, Newton from the reference pixel). The marks
are taken off while a job moves the gantry, since they would be drawn for
where it was.

**The run goes through the jog panel's queue**, and Pause and Stop are
events checked between commands. What the tip holds and how far the run got
- the finished wells, and the next step of a well stopped halfway - live in
a `LiquidState` the page keeps, so Continue carries on from the step after
the last one done and never repeats a chain from its first aspirate. The
tip is raised however a run ends, and the first `here` afterwards goes back
to where it was first. Changing the groups or their wells forgets the
progress; changing a step's numbers does not.

**A blow out prepares the plunger.** The robot refuses an aspirate in place
straight after a blow out. In a well the blow out is the well-based command
and the washing notebook's shake (10 µl in and out, well-based), the plunger
prepared in place between them: the shake would do it itself, but over the
center of the drawing, a step aside from the measured one. Elsewhere it is a
blow out in place. Prepared is the engine's `prepareToAspirate`, which the wrapper has no method for and is
posted directly (`hardware.protocols.prepare_to_aspirate`).

The program is saved as it is edited into `outputs/liquid/current.json`
and comes back on the next start; Save as and Open keep named copies.

---

## 13. Conventions

Commits follow Conventional Commits: `feat`, `fix`, `refactor`, `docs`, `test`,
`chore`; imperative mood; first line under 50 characters; blank line before the
body; the body says why, since the diff says what.

`labware/` and `ml_models/` hold inputs and are deliberately **not** created
automatically — a missing one is a real problem, and an empty folder that looks
correct is worse than an error. `profiles/example/` is tracked; real profiles
are not.

Comments explain decisions and constraints, not mechanics. If a line needs a
comment saying what it does, it usually needs rewriting instead.
