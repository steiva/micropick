"""A plate layout on screen: the button that loads one, and its groups.

`LayoutButton` is the Layout button of the two pages that plan many wells,
Liquid's Plan and Auto pick's: Load from file…, Save blank table… (opened at
once, to be filled in), and where the page wants it Use "<file>", for the
layout already loaded for that plate on the other page. The layout is the
session's (`Session.plate_layout`), for the plate it was loaded on; `loaded`
says one was chosen. A file that does not fit is refused in a toast and
changes nothing.

`GroupList` is Liquid's: a row per group, its name, how many wells, and a dot
in the color of each step that has wells of it (a ring while only some are). A click is
the page's to apply (`clicked`), as a click on a row letter of the plate is;
`hovered` is for the plate to ring the group's wells.

`PlateWithGroups` holds both: the list lies in the room the plate leaves at
its left, so the plate stands where it stood, and only with too little room
there does the plate give way.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QMenu,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

from ...core.plate_layout import (LayoutError, PlateLayout, read_layout,
                                  write_blank)
from ..theme import SPACING
from ..theme.factory import caption, secondary_button
from .controls import CutLabel
from .plate_grid import HEADER, PlateGrid
from .toast import show_toast

__all__ = ["GroupList", "LayoutButton", "PlateWithGroups"]

log = logging.getLogger(__name__)

LIST_PX = 168
ROW_PX = 50
DOT_PX = 9
READS = "Tables (*.xlsx *.xlsm *.csv *.tsv *.txt)"


def counted(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


class LayoutButton(QPushButton):
    loaded = Signal(object)              # the PlateLayout

    def __init__(self, session, shown_plate, parent: QWidget | None = None, *,
                 reuse: bool = False):
        """`shown_plate()` is the plate on the page, (slot, ordering, type),
        or None. `reuse` offers the layout already loaded for it."""
        super().__init__("Layout", parent)
        self.setObjectName("secondary")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Choose wells from a table.")
        self.session = session
        self._shown_plate = shown_plate
        self._reuse = reuse
        menu = QMenu(self)
        self.use_action = menu.addAction("", self._use)
        self.load_action = menu.addAction("Load from file…", self._ask_file)
        self.blank_action = menu.addAction("Save blank table…",
                                           self._ask_blank)
        menu.aboutToShow.connect(self._show_use)
        self.setMenu(menu)

    def _held(self) -> PlateLayout | None:
        plate = self._shown_plate()
        return self.session.plate_layout(plate[0]) if plate else None

    def _show_use(self) -> None:
        layout = self._held() if self._reuse else None
        self.use_action.setVisible(layout is not None)
        if layout is not None:
            self.use_action.setText(f'Use "{layout.name}"')

    def _use(self) -> None:
        layout = self._held()
        if layout is not None:
            self._chosen(layout)

    def _chosen(self, layout: PlateLayout) -> None:
        self.loaded.emit(layout)
        show_toast(self, f"Layout loaded: {counted(len(layout.groups), 'group')}"
                         f", {counted(len(layout.wells), 'well')}.")

    def _ask_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load a layout", "", READS)
        if path:
            self.load(path)

    def load(self, path: str | Path) -> None:
        plate = self._shown_plate()
        if plate is None:
            return
        slot, ordering, _type = plate
        try:
            layout = read_layout(path, ordering)
        except LayoutError as exc:
            log.warning("layout %s refused: %s", path, exc)
            show_toast(self, str(exc), refusal=True)
            return
        log.info("layout %s loaded for slot %s", path, slot)
        self.session.set_plate_layout(slot, layout)
        self._chosen(layout)

    def _ask_blank(self) -> None:
        plate = self._shown_plate()
        if plate is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save a blank table", f"layout {plate[2]}.xlsx",
            "Excel (*.xlsx)")
        if path:
            self.save_blank(path)

    def save_blank(self, path: str | Path) -> None:
        plate = self._shown_plate()
        if plate is None:
            return
        try:
            write_blank(path, plate[1])
        except OSError as exc:
            log.warning("blank table %s not saved: %s", path, exc)
            show_toast(self, "The table was not saved. Is it open in another "
                             "program?", refusal=True)
            return
        show_toast(self, f"Saved: {Path(path).name}")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class _Dots(QWidget):
    """A dot per step, filled when it has all the group's wells."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.steps: list[tuple[str, bool]] = []

    def show_steps(self, steps: list[tuple[str, bool]]) -> None:
        self.steps = steps
        self.setFixedSize(len(steps) * (DOT_PX + 4), DOT_PX + 4)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for n, (color, whole) in enumerate(self.steps):
            painter.setPen(QPen(QColor(color), 2))
            painter.setBrush(QColor(color) if whole
                             else Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(n * (DOT_PX + 4) + DOT_PX / 2 + 2,
                                        DOT_PX / 2 + 2),
                                DOT_PX / 2 - 1, DOT_PX / 2 - 1)
        painter.end()


class _GroupRow(QPushButton):
    hovered = Signal(str)                # its name, "" as the mouse leaves

    def __init__(self, name: str, count: int, parent: QWidget):
        super().__init__(parent)
        self.name = name
        self.setObjectName("groupRow")
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedHeight(ROW_PX)
        column = QVBoxLayout(self)
        column.setContentsMargins(10, 5, 10, 5)
        column.setSpacing(0)
        title = CutLabel(self)
        title.set_full(name)
        title.setToolTip("")
        self.setToolTip(name)
        line = QHBoxLayout()
        wells = QLabel(counted(count, "well"), self)
        wells.setObjectName("groupCount")
        self.dots = _Dots(self)
        line.addWidget(wells)
        line.addStretch(1)
        line.addWidget(self.dots)
        column.addWidget(title)
        column.addLayout(line)
        for label in (title, wells):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def nextCheckState(self) -> None:
        """Checked is what the plate shows, never the click."""

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.Enter:
            self.hovered.emit(self.name)
        elif event.type() == QEvent.Type.Leave:
            self.hovered.emit("")
        return super().event(event)


class GroupList(QWidget):
    clicked = Signal(object)             # the wells of the group clicked
    hovered = Signal(object)             # the wells under the mouse, or ()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.layout_shown: PlateLayout | None = None
        self.rows: dict[str, _GroupRow] = {}
        self.setFixedWidth(LIST_PX)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SPACING // 2)
        column.addWidget(caption("Layout", self))
        self.file_name = CutLabel(self)
        self.file_name.setObjectName("groupCount")
        column.addWidget(self.file_name)
        area = QScrollArea(self)
        area.setObjectName("column")
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget(area)
        self.column = QVBoxLayout(inner)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(4)
        self.column.addStretch(1)
        area.setWidget(inner)
        column.addWidget(area, 1)

    def show_layout(self, layout: PlateLayout) -> None:
        if layout is self.layout_shown:
            return
        self.layout_shown = layout
        self.file_name.set_full(layout.name)
        for row in self.rows.values():
            self.column.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = {}
        for n, (name, wells) in enumerate(layout.groups.items()):
            row = _GroupRow(name, len(wells), self.column.parentWidget())
            row.clicked.connect(
                lambda _c=False, wells=wells: self.clicked.emit(wells))
            row.hovered.connect(lambda name: self.hovered.emit(
                self.layout_shown.groups.get(name, ())))
            self.column.insertWidget(n, row)
            self.rows[name] = row

    def show_state(self, selection: set[str],
                   steps: list[tuple[str, set[str]]]) -> None:
        """The groups chosen whole, and for each the steps, (color, its wells
        on this plate), that have wells of it."""
        for name, row in self.rows.items():
            wells = set(self.layout_shown.groups[name])
            row.setChecked(wells <= selection)
            row.dots.show_steps([(color, wells <= used)
                                 for color, used in steps if wells & used])


class PlateWithGroups(QWidget):
    def __init__(self, plate: PlateGrid, groups: GroupList,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.plate, self.groups = plate, groups
        plate.setParent(self)
        groups.setParent(self)
        groups.hide()

    def set_groups_shown(self, shown: bool) -> None:
        if self.groups.isHidden() == shown:
            self.groups.setVisible(shown)
            self._lay_out()

    def sizeHint(self) -> QSize:
        return self.plate.sizeHint()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._lay_out()

    def _lay_out(self) -> None:
        self.plate.setGeometry(self.rect())
        if self.groups.isHidden():
            return
        room = QRectF(self.plate.plate_rect()).left() - HEADER
        if room < LIST_PX + SPACING:
            left = LIST_PX + SPACING
            self.plate.setGeometry(left, 0, max(0, self.width() - left),
                                   self.height())
        self.groups.setGeometry(0, 0, LIST_PX, self.height())
        self.groups.raise_()
