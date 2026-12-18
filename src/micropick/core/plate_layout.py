"""A plate layout: which wells belong to which group, read from a table.

The file (`.xlsx`, `.csv`, `.tsv`, `.txt`) is a table in the shape of the
plate: the column numbers in its first row, the row letters in its first
column, the name of a group in each well used, nothing in the others. The
whole plate has to be there and no more: a 96-well layout would else lie in
the corner of a 384-well plate without a word. Of a workbook it is the first
sheet. The table ends at the first empty header, so notes apart from it, under
it or beside it, are not read.

Names that differ only in case or spaces are one group, as first written. A
number is a name like any other. Merged cells all have what is written in
them.

A file is read whole or refused with one sentence (`LayoutError`), nothing
taken of it. No Qt and no robot here. `write_blank` makes the empty table of a
plate to fill in.
"""

from __future__ import annotations

import csv
import io
import locale
import re
from dataclasses import dataclass
from pathlib import Path

from .routine import grid_labels

__all__ = ["LayoutError", "PlateLayout", "read_layout", "write_blank"]

WORKBOOKS = (".xlsx", ".xlsm")
DELIMITERS = ",;\t"


class LayoutError(ValueError):
    """The file is not a layout of this plate: one sentence for the screen."""


@dataclass(frozen=True)
class PlateLayout:
    name: str                                # the file's
    groups: dict[str, tuple[str, ...]]       # by name, Group 2 before 10

    @property
    def wells(self) -> list[str]:
        return [well for wells in self.groups.values() for well in wells]


def read_layout(path: str | Path, ordering: list[list[str]]) -> PlateLayout:
    """The layout in the file, for the plate with `ordering` (a list of
    columns, top to bottom)."""
    path = Path(path)
    try:
        rows = (_workbook(path) if path.suffix.lower() in WORKBOOKS
                else _text(path))
    except PermissionError as exc:
        raise LayoutError("The file is open in another program. Close it "
                          "there and load it again.") from exc
    except OSError as exc:
        raise LayoutError("The file cannot be read.") from exc
    return PlateLayout(path.name, _groups(_trimmed(rows), ordering))


# -- the file ----------------------------------------------------------------

def _word(value) -> str:
    """A cell as text: 3.0 is "3", spaces are single."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split())


def _workbook(path: Path) -> list[list[str]]:
    from zipfile import BadZipFile

    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        book = load_workbook(path, data_only=True)
        sheet = book.worksheets[0]
        formulas = load_workbook(path).worksheets[0]
    except (BadZipFile, InvalidFileException, KeyError, ValueError,
            IndexError) as exc:
        raise LayoutError("This file is not an Excel workbook.") from exc
    # A workbook a program wrote has its formulas without their results.
    results = [sheet[cell.coordinate].value for row in formulas.iter_rows()
               for cell in row if cell.data_type == "f"]
    if results and all(value is None for value in results):
        raise LayoutError("The formulas in the file have no results. Open it "
                          "in Excel, save it and load it again.")
    rows = [[_word(value) for value in row]
            for row in sheet.iter_rows(values_only=True)]
    for area in sheet.merged_cells.ranges:
        word = _word(sheet.cell(area.min_row, area.min_col).value)
        for r in range(area.min_row - 1, min(area.max_row, len(rows))):
            for c in range(area.min_col - 1, min(area.max_col, len(rows[r]))):
                rows[r][c] = word
    return rows


def _text(path: Path) -> list[list[str]]:
    """A text table. Excel writes `;` where the comma is the decimal mark,
    and its Unicode text is UTF-16 with tabs."""
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode(locale.getpreferredencoding(False),
                               errors="replace")
    first = next((line for line in text.splitlines()
                  if line.strip(DELIMITERS + " ")), "")
    delimiter = max(DELIMITERS, key=first.count)
    try:
        return [[_word(cell) for cell in row]
                for row in csv.reader(io.StringIO(text, newline=""),
                                      delimiter=delimiter)]
    except csv.Error as exc:
        raise LayoutError("This file is not a table.") from exc


# -- the table ---------------------------------------------------------------

def _trimmed(rows: list[list[str]]) -> list[list[str]]:
    """Without the empty rows over the table and the empty columns before
    it, every row as long as the longest."""
    while rows and not any(rows[0]):
        rows = rows[1:]
    width = max((len(row) for row in rows), default=0)
    rows = [row + [""] * (width - len(row)) for row in rows]
    while rows and rows[0] and not any(row[0] for row in rows):
        rows = [row[1:] for row in rows]
    return rows


def _until_empty(words) -> list[str]:
    out = []
    for word in words:
        if not word:
            break
        out.append(word)
    return out


def _groups(rows: list[list[str]],
            ordering: list[list[str]]) -> dict[str, tuple[str, ...]]:
    letters, numbers = ([str(label) for label in labels]
                        for labels in grid_labels(ordering))
    across = _until_empty(rows[0][1:]) if rows else []
    down = _until_empty(row[0] for row in rows[1:])
    if not across or not down:
        raise LayoutError(_headers(letters, numbers))
    if (len(down), len(across)) != (len(letters), len(numbers)):
        raise LayoutError(f"The file is {len(down)} × {len(across)}, the "
                          f"plate is {len(letters)} × {len(numbers)}.")
    if ([word.casefold() for word in down] != [w.casefold() for w in letters]
            or [word.casefold() for word in across]
            != [w.casefold() for w in numbers]):
        raise LayoutError(_headers(letters, numbers))

    names: dict[str, str] = {}
    groups: dict[str, list[str]] = {}
    for r, letter in enumerate(letters):
        for c, number in enumerate(numbers):
            word = rows[r + 1][c + 1]
            if not word:
                continue
            if r >= len(ordering[c]):
                raise LayoutError(f"The plate has no well {letter}{number}.")
            name = names.setdefault(word.casefold(), word)
            groups.setdefault(name, []).append(ordering[c][r])
    if not groups:
        raise LayoutError("No wells are filled in in the file.")
    return {name: tuple(groups[name]) for name in sorted(groups, key=_by_name)}


def _by_name(name: str) -> list[tuple[int, int, str]]:
    """Numbers in a name by their value."""
    return [(0, int(part), "") if part.isdecimal() else (1, 0, part.casefold())
            for part in re.split(r"(\d+)", name) if part]


def _headers(letters: list[str], numbers: list[str]) -> str:
    return (f"The table needs {numbers[0]}–{numbers[-1]} in its first row and "
            f"{letters[0]}–{letters[-1]} in its first column.")


# -- the empty table ---------------------------------------------------------

def write_blank(path: str | Path, ordering: list[list[str]]) -> None:
    """The plate's table with nothing filled in, as a workbook."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    letters, numbers = grid_labels(ordering)
    book = Workbook()
    sheet = book.active
    sheet.title = "Layout"
    sheet.append([None, *numbers])
    for letter in letters:
        sheet.append([letter])
    line = Side(style="thin", color="BFBFBF")
    for row in sheet.iter_rows(min_row=1, max_row=len(letters) + 1,
                               min_col=1, max_col=len(numbers) + 1):
        for cell in row:
            cell.alignment = Alignment(horizontal="center")
            cell.border = Border(left=line, right=line, top=line, bottom=line)
            if cell.row == 1 or cell.column == 1:
                cell.font = Font(bold=True)
                cell.fill = PatternFill("solid", fgColor="E7E6E6")
    for column in range(2, len(numbers) + 2):
        sheet.column_dimensions[get_column_letter(column)].width = 11
    sheet.freeze_panes = "B2"
    book.save(path)
