# Settings

### Settings belong to the computer, not the profile

The robot's address and the output folders (Outputs, Logs, Images) are
`config.app_settings`: `settings.json` beside `profiles/`, edited in the
Settings sheet behind the gear at the end of the top bar.
`paths` applies the folders as overrides, so writers keep asking `paths`.
The address reaches the robot wrapper as `OpentronsAPI(host=...)`;
`--robot-host` overrides it for one start. Nothing hard-codes an address.
The lower camera's mode and crop for pickup clips are settings too
(default 2000x1500, crop 0.5); the Picking page reopens the camera in that
mode, and the pipette calibration reopens it in the profile's own.
The camera calibration sweep's parameters (marker side, dictionary, grid,
degree) are settings too (`AppSettings.sweep_*`); the Camera calibration
sheet does not repeat them.
So is where the models run (`AppSettings.inference_device`: Auto, CPU,
GPU). A `.pt` is run as its ONNX export beside it (`name.onnx`, made by
`python -m micropick.export_models`, checked against the `.pt`; the build
runs it) through ONNX Runtime - DirectML on Windows, so any GPU - and Auto
measures each device that works on the first load and takes the faster
(`core.vision.yolo`). `core.vision.onnx_yolo` gives ultralytics' own boxes:
change its letterbox or NMS only together with a parity check.
So is what finds the cuboids (`AppSettings.detector`: the trained model or
the classical detector), for Picking, a run and Manual pick alike. The session
puts it into the loaded profile's `PickingConfig.detector`; More settings
does not show it.
So are the tip calibration's (`AppSettings.tip_cal_*`: the mode, Auto or By
hand, tip type, frames, verify, manual adjustment, the start offset dx, dy, the height the tip is
measured at, refused at the start below a deck module's top).

Settings
keeps Save and Revert at its bottom right, outside the scrolling columns.

The Settings page's second column is the loaded profile's, saved into it at
once: the machine learning models, the calibration summary. Which
attached camera is the upper and which the lower is Robot setup's camera
sheets'.
