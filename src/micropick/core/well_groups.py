"""The groups of one plate: wells under a name, to be chosen together.

A group is made from wells chosen on the plate or comes with a layout
(`core.plate_layout`), and is the same thing either way. A well can be in
several. A group is only a way to choose wells: a plan keeps the wells and
never the group, so a change here changes no plan.

Loading a layout puts its groups in place of those of the one loaded before. A
group made by hand stays, and so does a layout's once it was renamed or given
other wells (`from_file` is then off). Where such a group has the name of a
group in the file, the file's gets a number: "Control (2)".

Names that differ only in case or spaces are the same name, as in a layout. The
layout's groups come first, in its order, then the others as they were made. No
Qt and no robot here.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace

from .plate_layout import PlateLayout

__all__ = ["GroupError", "WellGroup", "WellGroups"]


class GroupError(ValueError):
    """Why a group cannot be so: one sentence for the screen."""


@dataclass(frozen=True)
class WellGroup:
    name: str
    wells: tuple[str, ...]
    from_file: bool = False


def _same(name: str) -> str:
    return " ".join(name.split()).casefold()


class WellGroups:
    def __init__(self) -> None:
        self._groups: list[WellGroup] = []

    def __iter__(self):
        return iter(self._groups)

    def _index(self, name: str) -> int:
        return next(i for i, group in enumerate(self._groups)
                    if group.name == name)

    def free_name(self) -> str:
        """`Group 1`, with the lowest number not in use."""
        taken = {_same(group.name) for group in self._groups}
        number = 1
        while f"group {number}" in taken:
            number += 1
        return f"Group {number}"

    def _checked(self, name: str, but: str | None = None) -> str:
        name = " ".join(name.split())
        if not name:
            raise GroupError("Type a name for the group.")
        if any(_same(group.name) == _same(name) for group in self._groups
               if group.name != but):
            raise GroupError(f'The name "{name}" is in use.')
        return name

    def add(self, name: str, wells: Iterable[str]) -> None:
        wells = tuple(wells)
        if not wells:
            raise GroupError("Choose wells first.")
        self._groups.append(WellGroup(self._checked(name), wells))

    def rename(self, name: str, new_name: str) -> None:
        new_name = self._checked(new_name, but=name)
        if new_name != name:
            self._change(name, name=new_name)

    def set_wells(self, name: str, wells: Iterable[str]) -> None:
        wells = tuple(wells)
        if not wells:
            raise GroupError("Choose wells first.")
        if set(wells) != set(self._groups[self._index(name)].wells):
            self._change(name, wells=wells)

    def _change(self, group_name: str, **change) -> None:
        index = self._index(group_name)
        self._groups[index] = replace(self._groups[index], from_file=False,
                                      **change)
        # What is no longer the layout's goes after what is.
        self._groups.sort(key=lambda group: not group.from_file)

    def delete(self, name: str) -> None:
        del self._groups[self._index(name)]

    def load(self, layout: PlateLayout) -> list[str]:
        """The layout's groups in place of the last one's. Returns the names
        that had to get a number, as they are now."""
        kept = [group for group in self._groups if not group.from_file]
        taken = {_same(group.name) for group in kept}
        used = taken | {_same(name) for name in layout.groups}
        loaded, numbered = [], []
        for name, wells in layout.groups.items():
            if _same(name) in taken:
                number = 2
                while _same(f"{name} ({number})") in used:
                    number += 1
                name = f"{name} ({number})"
                used.add(_same(name))
                numbered.append(name)
            loaded.append(WellGroup(name, tuple(wells), from_file=True))
        self._groups = loaded + kept
        return numbered
