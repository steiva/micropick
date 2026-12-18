"""The groups of a plate, made by hand and loaded from a layout."""

import pytest

from micropick.core.plate_layout import PlateLayout
from micropick.core.well_groups import GroupError, WellGroups


def _layout(**groups):
    return PlateLayout("layout.csv", groups)


def _names(groups):
    return [group.name for group in groups]


def test_a_layout_replaces_the_last_ones_groups_and_no_other():
    groups = WellGroups()
    groups.add("Mine", ["A1"])
    assert groups.load(_layout(Drug=("B1",), Control=("B2",))) == []
    assert _names(groups) == ["Drug", "Control", "Mine"]
    groups.rename("Drug", "Drug A")
    assert groups.load(_layout(Drug=("C1",))) == []
    assert _names(groups) == ["Drug", "Drug A", "Mine"]


def test_a_layouts_name_in_use_gets_a_number():
    groups = WellGroups()
    groups.add("control", ["A1"])
    layout = PlateLayout("x", {"Control": ("B1",), "Control (2)": ("B2",)})
    for _again in range(2):
        assert groups.load(layout) == ["Control (3)"]
        assert _names(groups) == ["Control (3)", "Control (2)", "control"]


def test_a_group_given_other_wells_is_not_the_layouts_any_more():
    groups = WellGroups()
    groups.load(_layout(Drug=("B1", "B2")))
    groups.set_wells("Drug", ["B2", "B1"])          # the same wells
    assert next(iter(groups)).from_file
    groups.set_wells("Drug", ["B3"])
    assert not next(iter(groups)).from_file


def test_names_are_one_each():
    groups = WellGroups()
    assert groups.free_name() == "Group 1"
    groups.add(" group  1 ", ["A1"])
    assert _names(groups) == ["group 1"] and groups.free_name() == "Group 2"
    for name, said in (("GROUP 1", "in use"), ("  ", "Type a name")):
        with pytest.raises(GroupError, match=said):
            groups.add(name, ["A1"])
    groups.rename("group 1", "Group 1")             # only its case
    assert _names(groups) == ["Group 1"]
