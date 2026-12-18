# Hardware

Design files for the custom modules that extend the OT-2. All modules except the
HEPA filtration unit fit standard deck slots of the OT-2.

## 3D printing (`3D_Printing/`, STL)

| File | Part |
|---|---|
| `CameraHolder.stl` | Camera holder |
| `TipRackHolder.stl` | Tip rack holder |
| `WellPlateHolder-Base.stl`, `WellPlateHolder-Top.stl` | Well plate holder |
| `HEPA_FilterCornerBracket_PRINT8.stl` | Corner bracket of the HEPA unit (print 8) |
| `PickingModule/` | Picking platform: base, top (`Top`, `Top2`), dish holder, camera holder, mirror holder, lock (print 4) |

## Laser cutting (`LaserCutting/`, DWG)

| File | Material |
|---|---|
| `PickingModuleParts_1.5mm.dwg` | 1.5 mm acrylic |
| `CalibrationDisks_2.5mm.dwg` | 2.5 mm acrylic |
| `CalibrationMarker_0.6mm_BLACK+WHITE.dwg` | 0.6 mm black and white acrylic |
| `OpentronsOT2_HEPA_Filter_parts_5mm.dwg` | 5 mm acrylic |

## Bill of materials

`BOM.xlsx` lists the parts to purchase, with specifications and suggested suppliers.
It was prepared for an installation in Europe, so sources and prices are in EUR.

## License

MIT, like the rest of the repository (see `../LICENSE`).
