"""A liquid handling program: groups of wells, and the steps each well gets.

The Liquid handling page builds one of these and `workflows.liquid` runs it.
No Qt, no robot: a program is data, saved as JSON beside the routines, and a
notebook can build or read one as easily as the page does.

Groups, steps, locations
------------------------
A **group** is a set of wells of one plate on the deck - chosen on the plate
map, drawn in one colour - and a list of **steps**. The run takes the groups
in order and, for every well of a group, does all of that group's steps
before moving to the next well. So "aspirate here, dispense into the waste"
written once is done for twelve wells.

Every step that touches liquid or moves says **where** itself, in a
`Location`, and goes there first: each well of the group in turn
(`this_well`), one fixed well of any labware on the deck (`well`, the same
for every well of the group - a reservoir, a waste), a position saved in the
profile (`point`), or the same place as the step before (`here`: no move,
nothing saved - wherever the step before left the tip). Putting the place on
the step rather than in a separate "move" before it means a chain reads as
what it does - "Aspirate 50 µl @ each well, bottom +1 mm" - and a step moved
up or down the list takes its place with it. `MoveTo` exists for the moves
that are only moves.

The names on screen are the operator's, not the code's: "this well" read as
a well somebody had chosen, when it is every well of the group, one after
another.

A group and a well location remember the load name of the labware they were
made on as well as its slot, so a plate swapped for another kind is refused
rather than driven into (`workflows.liquid.problems`).

What the tip holds
------------------
The run counts what is in the tip. An aspirate from a source - one fixed
well or a saved point - is an **auto refill** (`Aspirate.refill`, on unless
switched off; `refills`): it is skipped while the tip holds enough for the
dispenses that follow it, and otherwise tops the tip up to its volume rather
than adding the whole volume to what is left (`aspirate_volume`). So "Refill
to 200 µl from the reservoir, dispense 50 µl into each well" fills four
wells per trip, and goes back to the reservoir only when the tip runs short.
It draws no more than the wells still to do take (`still_needed`): with two of
them left it fills to 100 µl, not 200, since a source filled with just enough
has no more to give and the tip would draw air.
From each well of the group, or the same place as before, an aspirate takes
its volume every time whatever the switch says: that is taking liquid out
of every well - washing - where skipping one would leave a well unwashed.
Programs saved before the switch existed read it as on.

The other way round, a dispense can be an **auto empty**
(`Dispense.auto_empty`): it empties the tip - everything in it, then a blow
out - but only when the tip could not take the next aspirate of the chain,
and always on the group's last well, so the tip ends the group empty
(`empties_now`). So "aspirate 100 µl from each well, auto empty into the
waste" goes to the waste every second well with a 200 µl tip, as notebook 03
did, instead of after every well.

The program says how much a tip holds (`Program.tip_ul`), and nothing may
put more in it: the run refuses such an aspirate, and `problems` finds it on
paper first.

The trash
---------
A run started from its first well begins by blowing the tip out over the
program's trash (`Program.trash`: one fixed well - a trash or a reservoir -
or a saved point), so whatever an earlier run, a tried step or a hand left
in it goes there and not into the first well. Carrying on after a stop
does not: the tip may hold what the chain drew on purpose. A run needs a
trash; a step tried on its own does not.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Annotated, Literal, Union

from pydantic import (BaseModel, ConfigDict, Field, ValidationError,
                      model_validator)

__all__ = ["LEVELS", "MEASURED_BOTTOM", "LEVEL_NAMES", "KINDS", "ACTIONS", "Location", "Aspirate", "Dispense",
           "MoveTo", "Mix", "BlowOut", "Wait", "Pause", "Step", "Group",
           "Program", "ProgramError", "ordered_wells", "describe",
           "describe_location", "new_step", "GROUP_COLOURS",
           "needed_after", "still_needed", "aspirate_volume", "refills",
           "empties_now",
           "TIP_UL", "write_atomic"]

# The robot's own well origins; the same as workflows.motion.WELL_LEVELS,
# restated because core does not import workflows.
LEVELS = ("top", "center", "bottom")

# One more, of this application's: the plate's measured rim less the well
# depth set for it (`config.schema.WellCenter`). The robot's "bottom" is the
# labware definition's, which is the catalogue part and not always the plate
# on the deck; a Z offset from the measured bottom is as good as an absolute
# Z, for the plate that was measured.
MEASURED_BOTTOM = "measured_bottom"

# The levels with the words the page shows for each.
LEVEL_NAMES = {"top": "top", "center": "center", "bottom": "bottom",
               MEASURED_BOTTOM: "bottom (measured)"}

# Where a step goes, with the words the page shows for each.
KINDS = {"this_well": "each well of the group", "well": "one fixed well",
         "point": "a saved point", "here": "same place as the step before"}

# Colours handed to new groups in turn: distinct on the dark plate map, and
# none of them the map's white selection ring.
GROUP_COLOURS = ("#5e9eeb", "#e8a33d", "#5cc18a", "#d65f8a", "#a58cf0",
                 "#4fc4c9", "#d8d05a", "#e06b4f")

PROGRAM_VERSION = 1

# What a tip holds unless the program says otherwise: the 200 µl tips this
# bench uses on its p300.
TIP_UL = 200.0

# Volumes are compared with this much slack: 0.1 + 0.2 is not 0.3.
VOLUME_TOL = 1e-6


class ProgramError(ValueError):
    """A program file could not be read or written."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


def write_atomic(path: str | Path, text: str) -> None:
    """`text` into `path` whole, or the file as it was."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class Location(_Model):
    """Where a step happens. See the module docstring."""

    kind: Literal["this_well", "well", "point", "here"] = "this_well"
    slot: str | None = None
    load_name: str | None = None
    well: str | None = None
    point: str | None = None
    level: Literal["top", "center", "bottom", "measured_bottom"] = "top"
    offset: Annotated[list[float], Field(min_length=3, max_length=3)] = \
        Field(default_factory=lambda: [0.0, 0.0, 0.0])

    def key(self, this_well: str | None) -> tuple | None:
        """What makes two locations the same place for one well of a group;
        None for `here`, which is wherever the tip is."""
        if self.kind == "here":
            return None
        if self.kind == "point":
            return ("point", self.point, tuple(self.offset))
        well = this_well if self.kind == "this_well" else self.well
        slot = None if self.kind == "this_well" else self.slot
        return (self.kind, slot, well, self.level, tuple(self.offset))


def _flow():
    return Field(default=50.0, gt=0)


class Aspirate(_Model):
    """`refill`: skipped while the tip holds enough for the dispenses that
    follow, else the tip is topped up to `volume_ul`, or to what the wells
    still to do take when that is less. See "What the tip holds".

    `slow_rise`: after drawing the tip goes up slowly, one move with a speed
    (`Motion.rise_slowly`), so the liquid leaving with the tip does not pull
    a cuboid along. A program from before it has `lift_steps`, `lift_step_mm`
    and `lift_pause_s`: any `lift_steps` is a slow rise."""

    action: Literal["aspirate"] = "aspirate"
    volume_ul: float = Field(default=50.0, gt=0)
    flow_rate: float = _flow()
    location: Location = Field(default_factory=Location)
    refill: bool = True
    slow_rise: bool = False

    @model_validator(mode="before")
    @classmethod
    def _older_lift(cls, data):
        if not isinstance(data, dict) or "lift_steps" not in data:
            return data
        data = {key: value for key, value in data.items()
                if key not in ("lift_step_mm", "lift_pause_s")}
        data["slow_rise"] = bool(data.pop("lift_steps"))
        return data


class Dispense(_Model):
    """`volume_ul` None dispenses whatever the tip holds. `auto_empty`:
    everything and a blow out, only when the tip is full (see "What the tip
    holds"); the volume is then not used."""

    action: Literal["dispense"] = "dispense"
    volume_ul: float | None = Field(default=None, gt=0)
    flow_rate: float = _flow()
    location: Location = Field(default_factory=Location)
    auto_empty: bool = False


class MoveTo(_Model):
    action: Literal["move_to"] = "move_to"
    location: Location = Field(default_factory=Location)


class Mix(_Model):
    action: Literal["mix"] = "mix"
    cycles: int = Field(default=3, ge=1)
    volume_ul: float = Field(default=50.0, gt=0)
    flow_rate: float = _flow()
    location: Location = Field(default_factory=Location)


class BlowOut(_Model):
    action: Literal["blow_out"] = "blow_out"
    flow_rate: float = _flow()
    location: Location = Field(default_factory=lambda: Location(kind="here"))


class Wait(_Model):
    action: Literal["wait"] = "wait"
    seconds: float = Field(default=5.0, ge=0)


class Pause(_Model):
    """Hold the run until the operator presses Continue."""

    action: Literal["pause"] = "pause"
    message: str = "Check the well, then continue."


Step = Annotated[Union[Aspirate, Dispense, MoveTo, Mix, BlowOut, Wait, Pause],
                 Field(discriminator="action")]

# (action, class, name on screen), in the order the page offers them.
ACTIONS = (("aspirate", Aspirate, "Aspirate"), ("dispense", Dispense, "Dispense"),
           ("move_to", MoveTo, "Move to"), ("mix", Mix, "Mix"),
           ("blow_out", BlowOut, "Blow out"), ("wait", Wait, "Wait"),
           ("pause", Pause, "Pause for the operator"))


def new_step(action: str):
    """A step of `action` with its usual values."""
    for name, cls, _title in ACTIONS:
        if name == action:
            return cls()
    raise ValueError(f"no step {action!r}; have "
                     f"{', '.join(a for a, _c, _t in ACTIONS)}")


class Group(_Model):
    """`pause_after_first`: hold the run once the group's first well is
    done, for the operator to look at it - in washing, whether the cuboid
    is still there - before the rest.

    `empty_after`: after the group's last well, what is left in the tip is
    dispensed over the program's trash and blown out. Before the well is
    counted done, so a stop during it is resumed; with an empty tip it makes
    no trip. An auto empty cannot do this: in a refill chain it would empty
    after every well."""

    name: str
    color: str = GROUP_COLOURS[0]
    slot: str
    load_name: str
    wells: list[str] = Field(default_factory=list)
    order: Literal["by_row", "by_column"] = "by_row"
    steps: list[Step] = Field(default_factory=list)
    pause_after_first: bool = False
    empty_after: bool = False


class Program(_Model):
    version: int = PROGRAM_VERSION
    name: str = ""
    # The most the tip holds, in µl.
    tip_ul: float = Field(default=TIP_UL, gt=0)
    # Where the tip is blown out before a run from the first well: a well
    # or a saved point. See "The trash".
    trash: Location | None = None
    groups: list[Group] = Field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.groups

    def next_colour(self) -> str:
        used = {g.color for g in self.groups}
        for colour in GROUP_COLOURS:
            if colour not in used:
                return colour
        return GROUP_COLOURS[len(self.groups) % len(GROUP_COLOURS)]

    def save(self, path: str | Path) -> None:
        """Atomic, as every file this application writes: a crash mid-write
        leaves the previous program, not half of this one."""
        write_atomic(path, self.model_dump_json(indent=2) + "\n")

    @classmethod
    def load(cls, path: str | Path) -> "Program":
        path = Path(path)
        try:
            return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except json.JSONDecodeError as exc:
            raise ProgramError(f"{path} is not valid JSON: {exc}") from exc
        except ValidationError as exc:
            raise ProgramError(f"{path} is not a liquid handling program:\n"
                               f"{exc}") from exc


def ordered_wells(group: Group, ordering: list[list[str]]) -> list[str]:
    """The group's wells in its order, from the plate's ordering (a list of
    columns, top to bottom). No well name is parsed: a 1536 has two-letter
    rows. Wells the ordering does not have are left out; `problems` says so."""
    wanted = set(group.wells)
    if group.order == "by_column":
        order = [w for column in ordering for w in column]
    else:
        rows = max((len(c) for c in ordering), default=0)
        order = [column[r] for r in range(rows) for column in ordering
                 if r < len(column)]
    return [w for w in order if w in wanted]


def needed_after(steps: list, index: int) -> float | None:
    """What the dispenses after step `index` take from the tip before the
    next aspirate or blow out: the steps after it, then - for the next well
    of the group - the ones before it. None when one of them dispenses
    everything, or none dispenses at all: then no amount is enough."""
    total, dispensed = 0.0, False
    for step in steps[index + 1:] + steps[:index]:
        if step.action in ("aspirate", "blow_out"):
            break
        if step.action == "dispense":
            if step.volume_ul is None:
                return None
            total += step.volume_ul
            dispensed = True
    return total if dispensed else None


def refills(step) -> bool:
    """Whether `step` is an auto refill: an aspirate with the switch on,
    from a source - one fixed well or a saved point."""
    return (step.action == "aspirate" and bool(step.refill)
            and step.location.kind in ("well", "point"))


def still_needed(steps: list, index: int, wells_left: int) -> float | None:
    """What the dispenses from step `index` to the end of the group take,
    with `wells_left` wells to do, the one in hand included. None when one of
    them dispenses everything, or none dispenses at all: then there is no
    such amount."""
    total, dispensed = 0.0, False
    for i, step in enumerate(steps):
        if step.action == "dispense":
            if step.volume_ul is None or step.auto_empty:
                return None
            # One before the aspirate is done already in the well in hand.
            total += step.volume_ul * (wells_left - (i < index))
            dispensed = True
    return total if dispensed else None


def aspirate_volume(step, steps: list, index: int, in_tip: float,
                    wells_left: int) -> float:
    """How much the aspirate `step`, at `index` of `steps`, takes with
    `in_tip` µl already in the tip and `wells_left` wells of the group to do,
    the one in hand included: its volume, or for a refill nothing while the
    tip holds enough and else what tops it up to its volume, or to what those
    wells take when that is less."""
    if not refills(step):
        return step.volume_ul
    need = needed_after(steps, index)
    if need is not None and in_tip >= need - VOLUME_TOL:
        return 0.0
    left = still_needed(steps, index, wells_left)
    fill = step.volume_ul if left is None else min(step.volume_ul, left)
    return max(0.0, fill - in_tip)


def empties_now(steps: list, index: int, in_tip: float, tip_ul: float,
                last_well: bool) -> bool:
    """Whether the auto empty at `index` of `steps` empties the tip now: when
    the next aspirate of the chain - after it in this well, else from the
    top for the next well - would not fit with `in_tip` µl in the tip, when
    there is none, or when the next one would be in a well after the group's
    last."""
    after = steps[index + 1:]
    for n, step in enumerate(after + steps[:index]):
        if step.action == "aspirate":
            if n >= len(after) and last_well:
                return True
            return in_tip + step.volume_ul > tip_ul + VOLUME_TOL
    return True


def _mm(value: float) -> str:
    return f"{value:+g} mm"


def describe_location(location: Location, slot=None) -> str:
    """`slot`: the group's, said for each well of it - the same plate in
    two slots is told apart by nothing else."""
    if location.kind == "here":
        return "same place as the step before"
    x, y, z = location.offset
    shift = "".join(f", {axis} {_mm(v)}" for axis, v in (("x", x), ("y", y))
                    if v)
    if location.kind == "point":
        return f"point {location.point or '?'}" + (f" {_mm(z)}" if z else "") \
            + shift
    where = ((f"each well of slot {slot}" if slot is not None
              else "each well") if location.kind == "this_well" else
             f"slot {location.slot or '?'} {location.well or '?'}")
    return f"{where}, {LEVEL_NAMES[location.level]} {_mm(z)}{shift}"


def describe(step, slot=None) -> str:
    """One line for the list of steps; `slot` is the group's."""
    action = step.action
    if action == "aspirate":
        text = (f"Refill to {step.volume_ul:g} µl when short"
                if refills(step) else f"Aspirate {step.volume_ul:g} µl")
        text += f" at {step.flow_rate:g} µl/s"
        if step.slow_rise:
            text += ", retract slowly"
    elif action == "dispense" and step.auto_empty:
        text = f"Empty the tip when full at {step.flow_rate:g} µl/s"
    elif action == "dispense":
        amount = "all" if step.volume_ul is None else f"{step.volume_ul:g} µl"
        text = f"Dispense {amount} at {step.flow_rate:g} µl/s"
    elif action == "move_to":
        text = "Move to"
    elif action == "mix":
        text = (f"Mix {step.cycles}× {step.volume_ul:g} µl at "
                f"{step.flow_rate:g} µl/s")
    elif action == "blow_out":
        text = f"Blow out at {step.flow_rate:g} µl/s"
    elif action == "wait":
        return f"Wait {step.seconds:g} s"
    elif action == "pause":
        return f"Pause: {step.message}"
    else:                                    # the union rules this out
        raise ValueError(f"unknown step {action!r}")
    return f"{text} @ {describe_location(step.location, slot)}"
