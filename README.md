# micropick

Control software for an Opentrons OT-2 that has been extended into a platform for
handling tumor microtissues (cuboids), fluids, and hydrogels.

A standard OT-2 cannot detect, pick, or sort tissue. A set of custom hardware
modules adds those capabilities: a gantry-mounted camera for workspace-wide
detection and localization, a back-illuminated picking platform with an actuated
dish-retaining ring, an automatic pipette calibration module, and a HEPA
filtration unit for sterile operation on the deck. This repository contains the
software that drives them, and the design files of the modules (`hardware/`).

## What it does

- Detects and localizes cuboids in a dish from the gantry camera
- Maps image coordinates to robot coordinates, including lens distortion
- Runs pick-and-place routines into well plates, with verification and retries
- Detects floating cuboids and excludes them from picking
- Logs experiment runs in a readable format

## The application

The operator runs the platform through a desktop application. Before an
experiment it guides the operator through placing labware on a map of the deck,
the XY calibration of the tip, and, when the camera setup has changed, the
calibration of the gantry camera. The operator then chooses one of three tasks:

- **Auto pick**: mark on a plate map how many cuboids each well receives; the
  program locates the cuboids in a camera image of the dish, shows their size
  distribution, and the robot distributes them into the marked wells.
- **Manual pick**: pick individual cuboids by clicking on them in the camera
  image, and move the robot with the keyboard.
- **Liquid**: assign steps such as aspiration and dispensing to groups of wells;
  the robot runs them in order.

Protocols beyond these tasks are written in Python with the same package; see
`notebooks/` (for example, `02_sort_cuboids.ipynb` sorts cuboids by a
fluorescence readout, `03_wash_cuboids.ipynb` washes them).

## Installation

### Windows installer

Download `micropick-<version>-win64-setup.exe` from the
[latest release](https://github.com/steiva/micropick/releases/latest) and run it.
The installer includes the detection models.

### From source

Requires Python 3.10 or newer. The robot interface is a git submodule, so clone
with `--recursive`:

```bash
git clone --recursive https://github.com/steiva/micropick.git
cd micropick
pip install -e ".[hardware,ml,gui]"
micropick-gui
```

On a machine without the robot attached, the hardware extras can be skipped.
For development, add `dev`.

The detection models are not tracked in git. Download the `.pt` files from the
[`models` release](https://github.com/steiva/micropick/releases/tag/models) and
place them in `ml_models/`.

## Layout

```
src/micropick/
  config/        profile schema and storage
  core/          calibration, vision, geometry (no hardware imports)
  hardware/      robot and camera interfaces, plus mocks for offline work
  workflows/     calibration and picking routines
  gui/           the desktop application
  viz/           overlay rendering
src/opentrons_api/  OT-2 HTTP API wrapper (submodule)
notebooks/       protocols written in Python
labware/         custom Opentrons labware definitions
hardware/        design files of the custom parts (STL, DWG) and bill of materials
packaging/       Windows installer build
tests/
docs/            design notes; docs/dev/ holds development notes and audit scripts
```

## Configuration

Each installation keeps its settings in a profile, a directory under `profiles/`
that the application creates on first run (calibration, picking parameters, and
a history of previous calibrations). Profiles carry a schema version and are
validated on load, so a mismatch fails immediately rather than surfacing later
as a positioning error.

## Acknowledgements

Developed in the Folch Lab at the University of Washington. Robot communication
uses [`opentrons-ot2-http-python-wrapper`](https://github.com/steiva/opentrons-ot2-http-python-wrapper).

## License

MIT (see `LICENSE`). This covers the software and the design files in `hardware/`.
