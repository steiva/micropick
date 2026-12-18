"""A plate layout read from a table: the plate's shape, or one sentence."""

import pytest
from openpyxl import Workbook

from micropick.core.plate_layout import (LayoutError, read_layout,
                                         write_blank)

ORDERING = [["A1", "B1"], ["A2", "B2"], ["A3", "B3"]]


def _csv(tmp_path, text, encoding="utf-8"):
    path = tmp_path / "layout.csv"
    path.write_bytes(text.encode(encoding))
    return path


def _book(tmp_path, rows, merge=None):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    if merge:
        book.active.merge_cells(merge)
    path = tmp_path / "layout.xlsx"
    book.save(path)
    return path


@pytest.mark.parametrize("mark", [",", ";", "\t"])
def test_groups_are_read_row_by_row(tmp_path, mark):
    text = "x,1,2,3\r\nA,Drug, control ,\r\nB,DRUG,,Drug\r\n"
    layout = read_layout(_csv(tmp_path, text.replace(",", mark)), ORDERING)
    assert layout.groups == {"Drug": ("A1", "B1", "B3"), "control": ("A2",)}


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16"])
def test_excels_own_encodings_are_read(tmp_path, encoding):
    text = "\t1\t2\t3\nA\tПрепарат\t\t\nB\t\t\t\n"
    layout = read_layout(_csv(tmp_path, text, encoding), ORDERING)
    assert layout.groups == {"Препарат": ("A1",)}


def test_a_workbook_with_numbers_and_notes_apart(tmp_path):
    path = _book(tmp_path, [[], [None, 1, 2, 3, None, "a note"],
                            ["A", 3.0, None, None], ["B", None, 3, None],
                            [], ["Drug 3 is the new one"]])
    assert read_layout(path, ORDERING).groups == {"3": ("A1", "B2")}


def test_merged_cells_are_all_the_group(tmp_path):
    path = _book(tmp_path, [[None, 1, 2, 3], ["A", "x"], ["B", None, None, "y"]],
                 merge="B2:C3")
    assert read_layout(path, ORDERING).groups == {
        "x": ("A1", "A2", "B1", "B2"), "y": ("B3",)}


@pytest.mark.parametrize("text, said", [
    (",1,2\nA,x,\nB,,\n", "The file is 2 × 2, the plate is 2 × 3."),
    (",1,2,3\nA,x,,\nC,,,\n", "1–3 in its first row and A–B"),
    ("x,y,z\n,,\n", "1–3 in its first row and A–B"),
    (",1,2,3\nA,,,\nB,,,\n", "No wells are filled in"),
    ("", "1–3 in its first row"),
])
def test_what_does_not_fit_is_one_sentence(tmp_path, text, said):
    with pytest.raises(LayoutError, match=said):
        read_layout(_csv(tmp_path, text), ORDERING)


def test_formulas_without_results_are_not_empty_wells(tmp_path):
    path = _book(tmp_path, [[None, 1, 2, 3], ["A", '="x"'], ["B", "y"]])
    with pytest.raises(LayoutError, match="no results"):
        read_layout(path, ORDERING)


def test_groups_are_in_the_order_of_their_names(tmp_path):
    text = ",1,2,3\nA,Group 10,Group 2,Control\nB,,,\n"
    assert list(read_layout(_csv(tmp_path, text), ORDERING).groups) == [
        "Control", "Group 2", "Group 10"]


def test_not_a_workbook(tmp_path):
    path = tmp_path / "layout.xlsx"
    path.write_text("hello")
    with pytest.raises(LayoutError, match="not an Excel workbook"):
        read_layout(path, ORDERING)


def test_a_blank_table_filled_in_is_read(tmp_path):
    from openpyxl import load_workbook
    path = tmp_path / "blank.xlsx"
    write_blank(path, ORDERING)
    with pytest.raises(LayoutError, match="No wells"):
        read_layout(path, ORDERING)
    book = load_workbook(path)
    book.active["D3"] = "x"
    book.save(path)
    assert read_layout(path, ORDERING).groups == {"x": ("B3",)}
