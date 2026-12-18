"""A plate's groups on screen, and the button that loads them from a table.

`GroupList` is the groups of the plate shown (`Session.well_groups`), left of
it on the two pages that plan many wells, Liquid's Plan and Auto pick's: the
same list on both, however a group was made. It is there while it is empty too
("No groups yet."). A row is a group: its name and how many wells in the
middle, at the right its ⋯ menu and a dot in the color of each step that has
wells of it (a ring while only some are). A click is a click on a row letter of
the plate (`PlateGrid.choose`, Ctrl or Shift adding on Auto pick), and the
mouse over it rings its wells on the plate.

**New group** takes the wells chosen on the plate; its name is asked in a row of
the list, "Group 1" in it. Enter or leaving the field keeps it, Esc does not
and is no Stop there. The ⋯ menu has Rename, Replace with selected wells and
Delete, which asks nothing.

`LayoutButton` is the Layout button over the plate: Load from file… puts the
groups of a table in the list and chooses none, Save blank table… opens the
table at once, to be filled in. A file that does not fit is refused in a toast
and changes nothing.

`PlateWithGroups` holds both: the list lies in the room the plate leaves at
its left, so the plate stands where it stood, and only with too little room
there does the plate give way.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import (QEvent, QPointF, QRectF, QSize, Qt, QTimer, QUrl,
                            Signal)
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QFileDialog, QLabel, QLineEdit,
                               QMenu, QPushButton, QScrollArea, QToolButton,
                               QVBoxLayout, QWidget)

from ...core.plate_layout import LayoutError, read_layout, write_blank
from ...core.well_groups import GroupError, WellGroup
from ..theme import SPACING
from ..theme.factory import caption, muted_label, secondary_button
from .controls import CutLabel
from .plate_grid import HEADER, PlateGrid
from .toast import show_toast

__all__ = ["GroupList", "LayoutButton", "PlateWithGroups"]

log = logging.getLogger(__name__)

LIST_PX = 168
ROW_PX = 50
ROW_GAP_PX = 4
SIDE_PX = 28           # of a row, each side of its text: the ⋯ is there
DOTS_PX = 40           # the most the dots take: more of them lie closer
DOT_PX = 9
READS = "Tables (*.xlsx *.xlsm *.csv *.tsv *.txt)"


def counted(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


class LayoutButton(QPushButton):
    def __init__(self, session, shown_plate, parent: QWidget | None = None):
        """`shown_plate()` is the plate on the page, (slot, ordering, type),
        or None."""
        super().__init__("Layout", parent)
        self.setObjectName("secondary")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Load groups of wells from a table.")
        self.session = session
        self._shown_plate = shown_plate
        menu = QMenu(self)
        self.load_action = menu.addAction("Load from file…", self._ask_file)
        self.blank_action = menu.addAction("Save blank table…",
                                           self._ask_blank)
        self.setMenu(menu)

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
        numbered = self.session.load_plate_layout(slot, layout)
        said = (f"Layout loaded: {counted(len(layout.groups), 'group')}, "
                f"{counted(len(layout.wells), 'well')}.")
        if numbered:
            said += " Name in use, loaded as: " + ", ".join(numbered) + "."
        show_toast(self, said)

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
        self.step_px = DOT_PX + 4

    def show_steps(self, steps: list[tuple[str, bool]]) -> None:
        self.steps = steps
        self.step_px = min(DOT_PX + 4, DOTS_PX / max(1, len(steps)))
        self.setFixedSize(round(len(steps) * self.step_px) + 4, DOT_PX + 4)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for n, (color, whole) in enumerate(self.steps):
            painter.setPen(QPen(QColor(color), 2))
            painter.setBrush(QColor(color) if whole
                             else Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(n * self.step_px + DOT_PX / 2 + 2,
                                        DOT_PX / 2 + 2),
                                DOT_PX / 2 - 1, DOT_PX / 2 - 1)
        painter.end()


class _GroupRow(QPushButton):
    hovered = Signal(bool)

    def __init__(self, group: WellGroup, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("groupRow")
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedHeight(ROW_PX)
        self.setToolTip(group.name)
        column = QVBoxLayout(self)
        column.setContentsMargins(SIDE_PX, 5, SIDE_PX, 5)
        column.setSpacing(0)
        self.title = CutLabel(self)
        self.title.set_full(group.name)
        self.title.setToolTip("")
        self.count = QLabel(counted(len(group.wells), "well"), self)
        self.count.setObjectName("groupCount")
        for label in (self.title, self.count):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            column.addWidget(label)
        # At the right by hand, not in the layout: the text stays centered.
        self.dots = _Dots(self)
        self.more = QToolButton(self)
        self.more.setObjectName("stepMore")
        self.more.setText("⋯")
        self.more.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self)
        self.rename_action = menu.addAction("Rename")
        self.replace_action = menu.addAction("Replace with selected wells")
        self.delete_action = menu.addAction("Delete")
        self.more.setMenu(menu)

    def show_steps(self, steps: list[tuple[str, bool]]) -> None:
        self.dots.show_steps(steps)
        self._place()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place()

    def _place(self) -> None:
        size = self.more.sizeHint()
        self.more.setGeometry(self.width() - size.width() - 4, 3,
                              size.width(), size.height())
        self.dots.move(self.width() - self.dots.width() - 6,
                       self.height() - self.dots.height() - 5)

    def nextCheckState(self) -> None:
        """Checked is what the plate shows, never the click."""

    def event(self, event) -> bool:
        if event.type() in (QEvent.Type.Enter, QEvent.Type.Leave):
            self.hovered.emit(event.type() == QEvent.Type.Enter)
        return super().event(event)


class GroupList(QWidget):
    def __init__(self, session, plate: PlateGrid, shown_plate,
                 parent: QWidget | None = None):
        """The groups of the plate drawn on `plate`; `shown_plate` as for
        `LayoutButton`."""
        super().__init__(parent)
        self.session = session
        self.plate = plate
        self._shown_plate = shown_plate
        self.rows: dict[str, _GroupRow] = {}
        # What the rows are of: (slot, type, groups).
        self._shown: tuple | None = None
        # What the name typed is for: (slot, the group renamed or None, the
        # wells of a new one).
        self._naming: tuple | None = None
        self._refused = False            # a name was, just now: see `_ask_again`
        self.setFixedWidth(LIST_PX)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SPACING // 2)
        column.addWidget(caption("Groups", self))
        self.none_yet = muted_label("No groups yet.", self)
        column.addWidget(self.none_yet)
        self.area = QScrollArea(self)
        self.area.setObjectName("column")
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget(self.area)
        self.column = QVBoxLayout(inner)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(ROW_GAP_PX)
        self.name_field = QLineEdit(inner)
        self.name_field.setFixedHeight(ROW_PX)
        self.name_field.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name_field.installEventFilter(self)
        self.name_field.hide()
        self.column.addStretch(1)
        self.area.setWidget(inner)
        # All the room its rows need (`_fit`), then New group under them.
        column.addWidget(self.area, 1000)
        self.new_button = secondary_button("New group", self)
        self.new_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.new_button.clicked.connect(self._new)
        column.addWidget(self.new_button)
        column.addStretch(1)
        self._fit()

    # -- what is shown -------------------------------------------------------

    def refresh(self, steps: list[tuple[str, set[str]]]) -> None:
        """The plate's groups, those chosen whole, and for each the steps,
        (color, its wells on this plate), that have wells of it."""
        plate = self._shown_plate()
        if plate is None:
            return
        slot, _ordering, load_name = plate
        groups = self.session.well_groups(slot)
        if self._shown != (slot, load_name, groups):
            self._close_name(keep=False)
            self._shown = (slot, load_name, groups)
            self._build(groups)
        selection = self.plate.selection
        self.new_button.setEnabled(bool(selection))
        for group in groups:
            wells, row = set(group.wells), self.rows[group.name]
            row.setChecked(wells <= selection)
            row.replace_action.setEnabled(bool(selection))
            row.show_steps([(color, wells <= used)
                            for color, used in steps if wells & used])

    def _build(self, groups: list[WellGroup]) -> None:
        self.plate.set_ringed(())
        for row in self.rows.values():
            self.column.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = {}
        for n, group in enumerate(groups):
            row = _GroupRow(group, self.column.parentWidget())
            row.clicked.connect(
                lambda _c=False, wells=group.wells: self._choose(wells))
            row.hovered.connect(
                lambda over, wells=group.wells:
                self.plate.set_ringed(wells if over else ()))
            for action, done in ((row.rename_action, self._rename),
                                 (row.replace_action, self._replace),
                                 (row.delete_action, self._delete)):
                action.triggered.connect(
                    lambda _c=False, done=done, name=group.name: done(name))
            self.column.insertWidget(n, row)
            row.show()
            self.rows[group.name] = row
        self._fit()

    def _fit(self) -> None:
        count = (sum(not row.isHidden() for row in self.rows.values())
                 + (self._naming is not None))
        self.none_yet.setVisible(not count)
        self.area.setVisible(bool(count))
        self.area.setMaximumHeight(count * (ROW_PX + ROW_GAP_PX))

    # -- what is done --------------------------------------------------------

    def _choose(self, wells: tuple[str, ...]) -> None:
        self.plate.choose(wells, add=bool(
            QApplication.keyboardModifiers()
            & (Qt.KeyboardModifier.ControlModifier
               | Qt.KeyboardModifier.ShiftModifier)))

    def _chosen(self) -> list[str]:
        """The wells chosen, in the plate's order."""
        selection = self.plate.selection
        return [well for well in self.plate.wells if well in selection]

    def _replace(self, name: str) -> None:
        try:
            self.session.set_well_group(self._shown[0], name, self._chosen())
        except GroupError as exc:
            show_toast(self, str(exc), refusal=True)

    def _delete(self, name: str) -> None:
        self.session.delete_well_group(self._shown[0], name)

    def _new(self) -> None:
        self._close_name(keep=True)
        slot, wells = self._shown[0], self._chosen()
        if wells:
            self._ask_name((slot, None, wells), len(self.rows),
                           self.session.free_group_name(slot))

    def _rename(self, name: str) -> None:
        self._close_name(keep=True)
        if name not in self.rows:
            return
        self.rows[name].hide()
        self.plate.set_ringed(())
        self._ask_name((self._shown[0], name, None),
                       list(self.rows).index(name), name)

    def _ask_name(self, naming: tuple, at: int, name: str) -> None:
        """The name's field, in the place of the row it is for."""
        self._naming = naming
        self.column.insertWidget(at, self.name_field)
        self.name_field.setText(name)
        self.name_field.show()
        self._fit()
        self.name_field.setFocus()
        self.name_field.selectAll()
        QTimer.singleShot(0, self.name_field, lambda: (
            self.area.ensureWidgetVisible(self.name_field)))

    def _close_name(self, *, keep: bool, stay: bool = False) -> None:
        """The field gone, its name kept or not. `stay`: a name refused
        leaves it open."""
        if self._naming is None:
            return
        naming = slot, name, wells = self._naming
        self._naming = None              # what follows may come back here
        if keep:
            text = self.name_field.text()
            try:
                if name is None:
                    self.session.add_well_group(slot, text, wells)
                else:
                    self.session.rename_well_group(slot, name, text)
            except GroupError as exc:
                show_toast(self, str(exc), refusal=True)
                if stay:
                    self._naming = naming
                    self._refused = True
                    QTimer.singleShot(0, self._ask_again)
                    return
        if self.name_field.hasFocus():
            self.setFocus()              # else Qt gives it to the next field
        self.name_field.hide()
        self.column.removeWidget(self.name_field)
        if name in self.rows:
            self.rows[name].show()
        self._fit()

    def _ask_again(self) -> None:
        """The keyboard back in the field after a name refused: the page's
        jog panel takes it off a field at Enter, and that is not leaving it."""
        self._refused = False
        if self._naming is not None:
            self.name_field.setFocus()
            self.name_field.selectAll()

    def eventFilter(self, watched, event) -> bool:
        if watched is not self.name_field or self._naming is None:
            return super().eventFilter(watched, event)
        kind = event.type()
        if kind == QEvent.Type.ShortcutOverride:
            # Esc is the window's Stop everywhere but in an open field.
            if event.key() == Qt.Key.Key_Escape:
                event.accept()
                return True
        elif kind == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self._close_name(keep=False)
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._close_name(keep=True, stay=True)
                return True
        elif (kind == QEvent.Type.FocusOut and not self._refused
              and event.reason() not in (
                  Qt.FocusReason.PopupFocusReason,
                  Qt.FocusReason.ActiveWindowFocusReason)):
            self._close_name(keep=True)
        return super().eventFilter(watched, event)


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
