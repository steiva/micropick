"""A plate's measured well center: measuring it, and what it adds to a well.

The robot's idea of a well comes from the labware definition and the slot;
the plate on the deck sits a fraction of a millimetre off it. So the tip is
taken to one well's top as the robot has it (`go_to_top`), the operator
jogs it onto the real center level with the rim, and the difference is the
plate's `config.schema.WellCenter`, saved per slot and plate type by
`Session.set_well_center`. Manual control's Well card and Liquid's Well
center step measure it the same way, with this module; every page that goes into that
plate's wells uses it, wherever it was measured.

No Qt: `go_to_top` blocks on the robot and runs in a worker; the rest is
arithmetic and runs anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot

from ..core.deck import slot_corner
from ..hardware.protocols import xyz
from .motion import Motion

__all__ = ["go_to_top", "Nominal", "Measurement", "xy", "deposit_offset",
           "plan_plate", "for_tip", "adjusted_to", "for_plan", "definition_depth", "measured_bottom",
           "plate_heights", "above_bottom", "well_xy", "in_a_well", "run_using",
           "TIP_RADIUS_MM", "AT_TOP", "FORGET_TIP", "in_use_tip"]

# What the pages say, the same on both: the tip is at the robot's well top,
# and a measurement is in hand.
AT_TOP = ("At the top of {well} as the robot has it: jog the tip onto the "
          "real center, level with the rim, then Set well center.")
FORGET_TIP = "Use the labware definition's well positions."

# The tip's end, outside: no definition has it (a rack's wells are as wide
# as the tip's top). A spot this close to a well's wall is not in the well.
TIP_RADIUS_MM = 0.5


def in_use_tip(run: str) -> str:
    """The tooltip of a control greyed out because `run` goes into the
    plate (`run_using`)."""
    return f"In use by the {run}."


@dataclass(frozen=True)
class Nominal:
    """Where the robot put the tip for `well`'s top center, on the plate of
    `load_name` in `slot`: what a measurement is taken against."""

    slot: str
    load_name: str
    well: str
    pose: tuple[float, float, float]


def go_to_top(motion: Motion, labware_id: str, well: str, *,
              log=None) -> tuple[float, float, float]:
    """The tip to the top center of `well` as the robot has it; returns the
    pose it reports there, which a measurement is taken against."""
    motion.to_well(labware_id, well, "top", (0.0, 0.0, 0.0), log=log)
    return xyz(motion.robot)


def adjusted_to(center, tip) -> bool:
    """Whether `center` can be used with `tip` (`config.schema.CenterTip`)
    as it should: measured with it, or both tips calibrated. `tip` None, no
    tip known to be on, is nothing to say about."""
    if tip is None:
        return True
    then = center.tip
    return then is not None and (then.is_tip_of(tip)
                                 or None not in (then.dx, tip.dx))


def for_tip(center, tip):
    """`center` as it is for `tip`, the tip on now. The offset is the
    nozzle's, and each tip sits on it askew its own way; the tip calibration
    measures how, so x and y are shifted by the difference between the two
    tips' (as `Profile.shake_pose`). The same tip shifts nothing, and neither
    does one with no calibration to go by (`adjusted_to`)."""
    if center is None or tip is None or not adjusted_to(center, tip):
        return center
    then = center.tip
    if then.is_tip_of(tip):
        return center
    x, y, z = center.offset
    return center.model_copy(update={"offset": (
        round(x + tip.dx - then.dx, 3), round(y + tip.dy - then.dy, 3), z)})


def xy(center) -> tuple[float, float]:
    """Where the well's center is, in x and y, from the robot's: the
    measured `WellCenter`'s, or (0, 0) - the labware definition's own - for
    a plate not measured. Never its z: a deposit keeps the robot's
    heights."""
    if center is None:
        return 0.0, 0.0
    return float(center.offset[0]), float(center.offset[1])


def deposit_offset(cfg, center_xy) -> tuple[float, float]:
    """The x and y offset of a deposit from the robot's well center: the
    picking settings' well offset (`cfg.well_offset_x`, `_y`) from the
    well's center as it is now, measured or the definition's (`xy`).
    `center_xy` None is the definition's."""
    cx, cy = (0.0, 0.0) if center_xy is None else center_xy
    return (float(cfg.well_offset_x) + float(cx),
            float(cfg.well_offset_y) + float(cy))


def plan_plate(routine, run_state) -> tuple[str, str] | None:
    """(slot, load name) of the plate a plate plan delivers to - the plan's
    slot, with the type the robot session holds there - or None."""
    if routine is None or run_state is None:
        return None
    slot = str(routine.destination.slot)
    entry = run_state.labware.get(slot)
    return None if entry is None else (slot, entry.load_name)


def for_plan(profile, routine, run_state, tip=None):
    """The measured well center of the plate a plate plan delivers to, for
    `tip` (`for_tip`), or None. Wherever it was measured; a picking run adds its x and y to every
    deposit (`deposit_offset`)."""
    plate = plan_plate(routine, run_state)
    if profile is None or plate is None:
        return None
    return for_tip(profile.deck.well_center(*plate), tip)


def definition_depth(definition, well: str) -> float | None:
    """The labware definition's depth of `well`: what a plate's well depth
    starts from at its first measurement, not what it is."""
    try:
        return float(definition.data["wells"][well]["depth"])
    except (KeyError, TypeError, ValueError):
        return None


def measured_bottom(center, definition, module_height: float) -> float:
    """The Z of the plate's measured bottom in the robot's frame, with no
    robot to ask."""
    return plate_heights(center, definition, module_height)[1]


def plate_heights(center, definition,
                  module_height: float) -> tuple[float, float]:
    """(top, bottom) of the plate's wells in the robot's frame, with no
    robot to ask: the drawing's top of the well measured on (the first, for
    a record with none), on the module, plus the measured rim's offset, and
    that less the plate's depth, else the drawing's. `center` None is the
    drawing's alone, at its first well."""
    wells = definition.data["wells"]
    first = wells[definition.ordering[0][0]]
    well = first if center is None else wells.get(center.well) or first
    corner = definition.data["cornerOffsetFromSlot"]["z"]
    top = float(module_height) + corner + well["z"] + well["depth"]
    if center is None:
        return top, top - well["depth"]
    rim = top + float(center.offset[2])
    depth = well["depth"] if center.depth_mm is None else center.depth_mm
    return rim, rim - depth


def above_bottom(height, depth: float) -> float:
    """How far over a well's bottom a well height (`core.liquid_plan.Height`)
    is, in a well `depth` deep."""
    level = {"top": depth, "middle": depth / 2, "bottom": 0.0}[height.ref]
    return level + height.offset_mm


def _origin(definition, slot, center_xy, labware_offset) -> tuple[float, float]:
    """What a well's x and y in the definition are from, in the robot's
    frame."""
    corner = definition.data["cornerOffsetFromSlot"]
    slot_x, slot_y = slot_corner(slot)
    return (slot_x + corner["x"] + labware_offset[0] + center_xy[0],
            slot_y + corner["y"] + labware_offset[1] + center_xy[1])


def well_xy(definition, well: str, slot, center_xy, *,
            labware_offset=(0.0, 0.0, 0.0)) -> tuple[float, float]:
    """`well`'s x and y in the robot's frame, with no robot to ask, moved by
    `center_xy` and the labware offset the robot applies, as `in_a_well`."""
    x, y = _origin(definition, slot, center_xy, labware_offset)
    drawn = definition.data["wells"][well]
    return x + drawn["x"], y + drawn["y"]


def in_a_well(definition, slot, center_xy, spot, *,
              labware_offset=(0.0, 0.0, 0.0),
              tip_radius: float = TIP_RADIUS_MM) -> bool:
    """Whether a tip going down at `spot` (x, y in the robot's frame) is
    inside a well of the plate in `slot`: within a well's outline from the
    definition, moved by `center_xy` (the measured center) and the labware
    offset the robot applies, less the tip's radius."""
    origin_x, origin_y = _origin(definition, slot, center_xy, labware_offset)
    return any(_inside(well, spot[0] - origin_x - well["x"],
                       spot[1] - origin_y - well["y"], tip_radius)
               for well in definition.data["wells"].values())


def _inside(well, dx: float, dy: float, tip_radius: float) -> bool:
    """Whether (dx, dy) from `well`'s center leaves the tip inside it."""
    if well["shape"] == "circular":
        return hypot(dx, dy) <= well["diameter"] / 2 - tip_radius
    return (abs(dx) <= well["xDimension"] / 2 - tip_radius
            and abs(dy) <= well["yDimension"] / 2 - tip_radius)


def run_using(lease, slot, load_name: str) -> str | None:
    """The run going into this plate now, by name, or None. Its measured
    center is not forgotten or changed under it: the run read it at Start,
    and the profile and the run in progress must not disagree."""
    if lease is None or not lease.uses_plate(slot, load_name):
        return None
    return lease.holder


class Measurement:
    """One measurement in hand, on one page: from the robot's well top
    (`started`, with the pose `go_to_top` returned) to the pose the tip was
    jogged to (`offset`). Kept on the GUI thread; it belongs to the plate it
    was started on and is shown only while that plate is the one chosen."""

    def __init__(self):
        self._nominal: Nominal | None = None

    def started(self, slot, load_name: str, well: str, pose) -> None:
        self._nominal = Nominal(str(slot), load_name, well,
                                tuple(float(v) for v in pose))

    def for_plate(self, slot, load_name: str) -> Nominal | None:
        """The measurement in hand, if it was started on this plate."""
        nominal = self._nominal
        if nominal is None or (nominal.slot, nominal.load_name) != (
                str(slot), load_name):
            return None
        return nominal

    def offset(self, pose) -> list[float]:
        """What to save as the plate's well center: `pose` less the robot's
        well top. Raises with no measurement in hand."""
        if self._nominal is None:
            raise ValueError("no measurement in hand: Go to well top first")
        return [float(p) - float(a) for p, a in zip(pose, self._nominal.pose)]

    def forget(self) -> None:
        """Saved, or the robot changed: measuring again starts from Go to
        well top. Labware moved elsewhere on the deck leaves it: a plate of
        the same type put back in its slot keeps it (`for_plate`)."""
        self._nominal = None
