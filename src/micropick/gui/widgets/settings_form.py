"""Every picking setting, from the model rather than from a list of them.

`PickingConfig` has forty-odd fields and they change; a hand-written form
would be a second list of them, and the field this one forgot would be the
one an operator needed at two in the morning. So the form is built by
walking `model_fields`: the names, the order, the types and the defaults
all come from the schema, and a field added there appears here with no edit.

The words are `picking_fields`: a label, a unit, a tooltip and a group per
field, and for the few behind most failures the symptom that points at them,
shown in amber. Those are the operator's, which the schema's comments are
not. The walk still decides what is shown: a field the words do not cover
yet appears under Advanced by its code name, so the cost of forgetting one
is prose, never a setting. Main and Run are open; the technical groups fold
under Advanced, and the filter opens it when a match is inside.

Editing is refused by the model, not by the widgets
---------------------------------------------------
Nothing here validates. The values are collected and handed to
`PickingConfig(**values)`, and pydantic's error — an out-of-order window, a
bad literal — is shown as it comes. The widgets only have to be able to
express what the model accepts; being unable to express something invalid
is a bonus, never the check.
"""

from __future__ import annotations

import logging
import typing

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QScrollArea,
                               QVBoxLayout, QWidget)

from ...config.schema import PickingConfig
from ..theme import SPACING
from ..theme.factory import (Section, double_spin_box, heading, quiet_button,
                             spin_box)
from .overlays import SheetWindow
from .picking_fields import (ADVANCED_GROUPS, BIG_CHANGE, BOUNDS, FIELDS,
                             FLOATER_MODE,
                             MAIN, MISS_POLICY, POLARITY, RUN, STEPS)

__all__ = ["PickingSettingsSheet", "field_widget", "TROUBLE"]

# The settings behind most failed pickups and deposits. The status bar's
# amber, for the same reason: it has to read as "look here" in either theme.
TROUBLE = "#f0a030"
# Fields the schema has and `picking_fields` does not describe yet.
OTHER = "Other"
# Set elsewhere: the detector is the application's (`AppSettings.detector`).
ELSEWHERE = frozenset({"detector"})
LABEL_WIDTH = 230
LABELS = {"miss_policy": MISS_POLICY, "floater_mode": FLOATER_MODE,
          "classical_polarity": POLARITY}

log = logging.getLogger(__name__)

# Wide enough for a number and its units without the spin arrows eating it.
NUMBER_WIDTH = 120
# Spin boxes need bounds. These are not validation - the model does that -
# only what the widget can express; deliberately far wider than anything
# sensible so the model is what refuses a bad value.
INT_RANGE = (-1_000_000, 1_000_000)
FLOAT_RANGE = (-1e6, 1e6)
FLOAT_DECIMALS = 3


def _is_literal(annotation) -> tuple[bool, tuple]:
    if typing.get_origin(annotation) is typing.Literal:
        return True, typing.get_args(annotation)
    return False, ()


def _is_pair(annotation) -> tuple[bool, type | None]:
    """A tuple of two of the same number, as the windows are."""
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is tuple and len(args) == 2 and args[0] is args[1]:
        if args[0] in (int, float):
            return True, args[0]
    return False, None


def _is_window(name: str) -> bool:
    """Whether a pair of numbers is a range rather than a point. By name,
    which is the only thing the schema offers: the type of a window and the
    type of a center are the same tuple."""
    return name.endswith(("_window", "_threshold"))


def _range(kind: type, value, bounds) -> tuple:
    """The box's range: `bounds`, widened to take `value` - a stored value
    is never clamped by opening the sheet - else the model's own."""
    if bounds is None:
        return INT_RANGE if kind is int else FLOAT_RANGE
    lo, hi = min(bounds[0], value), max(bounds[1], value)
    return (int(lo), int(hi)) if kind is int else (float(lo), float(hi))


def _number(kind: type, value, bounds=None, step=None) -> QWidget:
    """`step` is what one press of an arrow adds (`picking_fields.STEPS`);
    Qt's own, 1, without one."""
    if kind is int:
        box = spin_box()
        box.setRange(*_range(kind, int(value), bounds))
        box.setValue(int(value))
        if step:
            box.setSingleStep(int(step))
    else:
        box = double_spin_box()
        box.setRange(*_range(kind, float(value), bounds))
        box.setDecimals(FLOAT_DECIMALS)
        box.setValue(float(value))
        if step:
            box.setSingleStep(float(step))
    box.setMinimumWidth(NUMBER_WIDTH)
    box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    return box


class _Row:
    """One field: its widget, and how to read a value back out of it.

    `labels` names a literal's choices for the screen, the value itself
    staying what is stored; `unit` goes after a number, `step` is its
    arrows'.
    """

    def __init__(self, name: str, annotation, value, *,
                 labels: dict | None = None, unit: str = "", bounds=None,
                 step=None):
        self.name = name
        self.widget: QWidget
        self._read = None
        self._write = None
        self._changed = []

        literal, choices = _is_literal(annotation)
        pair, kind = _is_pair(annotation)

        if annotation is bool:
            box = QCheckBox()
            box.setChecked(bool(value))
            self.widget, self._read = box, box.isChecked
            self._write = lambda v: box.setChecked(bool(v))
            self._changed = [box.toggled]
        elif literal:
            box = QComboBox()
            for choice in choices:
                box.addItem(str((labels or {}).get(choice, choice)), choice)
            box.setCurrentIndex(max(0, box.findData(value)))
            self.widget, self._read = box, box.currentData
            self._write = lambda v: box.setCurrentIndex(max(0, box.findData(v)))
            self._changed = [box.currentIndexChanged]
        elif pair:
            low, high = (_number(kind, value[0], bounds, step),
                         _number(kind, value[1], bounds, step))
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(SPACING)
            row.addWidget(low)
            # A window reads as "250 to 500" and a point does not: comparing
            # the two numbers of circle_center is not a thing anyone does.
            row.addWidget(QLabel("to" if _is_window(name) else ","))
            row.addWidget(high)
            row.addStretch(1)
            self.widget = holder
            self._read = lambda: (low.value(), high.value())
            self._write = lambda v: (low.setValue(v[0]), high.setValue(v[1]))
            self._changed = [low.valueChanged, high.valueChanged]
        elif annotation in (int, float):
            box = _number(annotation, value, bounds, step)
            if unit:
                box.setSuffix(f" {unit}")
            self.widget, self._read = box, box.value
            self._write = box.setValue
            self._changed = [box.valueChanged]
        elif annotation is str:
            text = QLineEdit(str(value))
            self.widget, self._read = text, text.text
            self._write = lambda v: text.setText(str(v))
            self._changed = [text.editingFinished]
        else:
            # Anything the form cannot express is shown and left alone, so a
            # field added to the schema is visible here even before this
            # module learns its type.
            text = QLineEdit(str(value))
            text.setReadOnly(True)
            text.setToolTip("Read-only here; edit picking.json.")
            self.widget, self._read = text, None

    @property
    def editable(self) -> bool:
        return self._read is not None

    def value(self):
        return self._read()

    def on_change(self, callback) -> None:
        """Call `callback()` whenever the operator changes the value."""
        for signal in self._changed:
            signal.connect(lambda *_: callback())

    def set_value(self, value) -> None:
        """Put a value into the widget that is already in the form.

        Not a new widget: `QFormLayout.setWidget` into a cell that already
        holds one leaves the old one parented and painted, which is a
        second copy of half the form floating over the first.
        """
        if self._write is not None:
            self._write(value)


def field_widget(name: str, annotation, value, *, labels: dict | None = None,
                 unit: str = "") -> _Row:
    """One row, for a test or a caller that wants a single field."""
    return _Row(name, annotation, value, labels=labels, unit=unit)


# Narrow and long: one setting per row, read down (#52's sheet was the
# whole window wide, its rows across the screen).
SHEET_WIDTH = 680


class PickingSettingsSheet(SheetWindow):
    """The whole of `PickingConfig`, editable, as a sheet over `host` (#52):
    the settings a run is tuned with first, the technical ones folded under
    Advanced (`picking_fields`). Save (the sheet's Done) checks the values
    and lists the changes before it closes, emitting `saved(config)`;
    Cancel and × close with nothing kept."""

    saved = Signal(object)

    def __init__(self, host: QWidget, config: PickingConfig, *,
                 profile_name: str = "",
                 previous: tuple[str, PickingConfig] | None = None):
        super().__init__(host, "Picking settings",
                         done_text=(f"Save to {profile_name}" if profile_name
                                    else "Save"), width=SHEET_WIDTH)
        self._config = config
        self._rows: dict[str, _Row] = {}
        self._labels: dict[str, QLabel] = {}
        self.result_config: PickingConfig | None = None

        self.filter = QLineEdit(self.body_widget)
        self.filter.setPlaceholderText("filter…")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)

        forms = self._forms(config)
        host_widget = QWidget()
        column = QVBoxLayout(host_widget)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SPACING)
        for title in (MAIN, RUN):
            section = Section(title, parent=host_widget)
            section.body.layout().addLayout(forms.pop(title))
            column.addWidget(section)
        self.advanced = Section("Advanced", collapsed=True,
                                parent=host_widget)
        for title in (*ADVANCED_GROUPS, OTHER):
            form = forms.pop(title, None)
            if form is None:
                continue
            self.advanced.body.layout().addWidget(heading(title, 3))
            self.advanced.body.layout().addLayout(form)
        column.addWidget(self.advanced)
        column.addStretch(1)

        area = QScrollArea(self.body_widget)
        area.setWidgetResizable(True)
        # Down only: the labels wrap to the width there is.
        area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(host_widget)

        legend = QLabel(
            f"Picking settings (picking.json). "
            f"<span style='color:{TROUBLE}'><b>Amber</b></span>: settings "
            f"most often behind failed pickups and deposits.")
        legend.setWordWrap(True)

        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.hide()

        # Beside Cancel and Save, on the left of the sheet's button row.
        defaults = quiet_button("Restore defaults", self.frame)
        defaults.clicked.connect(self._restore_defaults)
        self.button_row.insertWidget(0, defaults)
        # The settings as they were before the last save (`Profile.
        # previous_picking`): a typo saved over a working value is one
        # click from undone, and still only in the form until Save.
        self._previous = previous
        self.previous_button = quiet_button("Previous settings", self.frame)
        self.previous_button.setEnabled(previous is not None)
        self.previous_button.setToolTip(
            f"Load the previous settings ({_when(previous)}) into the form."
            if previous is not None else "No previous settings.")
        self.previous_button.clicked.connect(self._restore_previous)
        self.button_row.insertWidget(1, self.previous_button)

        self.body.setSpacing(SPACING)
        self.body.addWidget(legend)
        self.body.addWidget(self.filter)
        self.body.addWidget(area, 1)
        self.body.addWidget(self.message)

    def _forms(self, config: PickingConfig) -> dict[str, QFormLayout]:
        """A form per group, every field of the schema in one of them: the
        described ones in `FIELDS`' order, the rest under OTHER. Those set
        ELSEWHERE are left out, and `config` keeps their values."""
        fields = {n: f for n, f in type(config).model_fields.items()
                  if n not in ELSEWHERE}
        order = [n for n in FIELDS if n in fields] + [
            n for n in fields if n not in FIELDS]
        forms: dict[str, QFormLayout] = {}
        for name in order:
            spec = FIELDS.get(name)
            group = spec.group if spec else OTHER
            form = forms.get(group)
            if form is None:
                form = forms[group] = QFormLayout()
                form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
                form.setFieldGrowthPolicy(
                    QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
            field = fields[name]
            row = _Row(name, field.annotation, getattr(config, name),
                       labels=LABELS.get(name), unit=spec.unit if spec else "",
                       bounds=BOUNDS.get(name), step=STEPS.get(name))
            label = QLabel(spec.label if spec else name)
            # Wrapped and capped, so a long name takes two lines rather
            # than pushing the number off the sheet.
            label.setWordWrap(True)
            label.setFixedWidth(LABEL_WIDTH)
            if spec and spec.trouble:
                label.setText(f"<span style='color:{TROUBLE}'><b>"
                              f"{spec.label}</b></span>")
            tip = self._hint(name, field, spec)
            label.setToolTip(tip)
            row.widget.setToolTip(tip)
            form.addRow(label, row.widget)
            self._rows[name] = row
            self._labels[name] = label
        return forms

    @staticmethod
    def _hint(name: str, field, spec) -> str:
        """Rich text: what the setting does, the symptom that points at it,
        and its code name and default for whoever reads picking.json."""
        default = field.default
        if isinstance(default, tuple):
            default = " to ".join(f"{v:g}" if isinstance(v, float) else str(v)
                                  for v in default)
        if spec is None:
            return (f"<b>{name}</b><br>Not described yet: see the comment "
                    f"beside it in config/schema.py.<br><i>default {default}"
                    f"</i>")
        parts = [f"<b>{spec.label}</b>", spec.tip]
        if spec.trouble:
            parts.append(f"<span style='color:{TROUBLE}'><b>If something "
                         f"fails:</b></span> {spec.trouble}")
        parts.append(f"<i>{name} in picking.json, default {default}"
                     f"{' ' + spec.unit if spec.unit else ''}</i>")
        # Wrapped, not one line across the screen: a <p> with a width.
        return "<p style='white-space:normal; width:360px'>" + \
            "<br><br>".join(parts) + "</p>"

    def _apply_filter(self, text: str) -> None:
        """Rows whose screen name or code name hold the text. Advanced opens
        while a filter is typed, so a match folded inside it is seen."""
        wanted = text.strip().lower()
        for name, row in self._rows.items():
            spec = FIELDS.get(name)
            words = f"{name} {spec.label if spec else ''}".lower()
            shown = not wanted or wanted in words
            self._labels[name].setVisible(shown)
            row.widget.setVisible(shown)
        if wanted:
            self.advanced.set_collapsed(False)

    def _restore_previous(self) -> None:
        if self._previous is None:
            return
        _when_text, config = self._previous
        for name, row in self._rows.items():
            row.set_value(getattr(config, name))
        self.message.setText(f"Previous settings ({_when(self._previous)}) "
                             f"loaded. Save to apply.")
        self.message.show()

    def changes(self) -> list[tuple[str, object, object]]:
        """(field, saved value, value in the form) for each field edited."""
        out = []
        for name, value in self.values().items():
            before = getattr(self._config, name)
            if isinstance(before, tuple):
                same = tuple(before) == tuple(value)
            elif isinstance(before, float):
                same = abs(before - float(value)) < 1e-9
            else:
                same = before == value
            if not same:
                out.append((name, before, value))
        return out

    def _confirm(self, changes) -> bool:
        """The edits, old to new, before they are saved."""
        lines = []
        for name, before, after in changes:
            spec = FIELDS.get(name)
            label = spec.label if spec else name
            unit = f" {spec.unit}" if spec and spec.unit else ""
            text = (f"{label}: {_shown(name, before)} → "
                    f"{_shown(name, after)}{unit}")
            big = BIG_CHANGE.get(name)
            if big is not None and abs(float(after) - float(before)) > big:
                text += (f" — a change of more than {big:g}{unit}: check it "
                         f"is not a typing slip")
            if spec and spec.trouble:
                text = f"<span style='color:{TROUBLE}'><b>{text}</b></span>"
            lines.append(text)
        box = QMessageBox(self)
        box.setWindowTitle("Save picking settings")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(f"Save {len(changes)} change"
                    f"{'s' if len(changes) != 1 else ''}?<br><br>"
                    + "<br>".join(lines))
        save = box.addButton("Save", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return box.clickedButton() is save

    def _restore_defaults(self) -> None:
        """The model's own defaults, not this sheet's idea of them."""
        fresh = PickingConfig()
        for name, row in self._rows.items():
            row.set_value(getattr(fresh, name))

    def values(self) -> dict:
        return {name: row.value() for name, row in self._rows.items()
                if row.editable}

    def config(self) -> PickingConfig:
        """The edited config, or a pydantic error to show the operator."""
        values = dict(self._config.model_dump())
        values.update(self.values())
        return PickingConfig(**values)

    def _done(self) -> None:
        """Save: closed only once the model takes the values and the
        changes are confirmed."""
        try:
            self.result_config = self.config()
        except Exception as exc:                     # noqa: BLE001
            # The model's own words: an out-of-order window says which one.
            self.message.setText(str(exc))
            self.message.show()
            return
        changes = self.changes()
        if changes and not self._confirm(changes):
            return
        super()._done()
        self.saved.emit(self.result_config)


def _when(previous) -> str:
    """An archive stamp (UTC, YYYYmmdd_HHMMSS) as local "YYYY-MM-DD HH:MM"."""
    if previous is None:
        return ""
    from datetime import datetime, timezone
    try:
        when = datetime.strptime(previous[0], "%Y%m%d_%H%M%S").replace(
            tzinfo=timezone.utc).astimezone()
    except ValueError:
        return previous[0]
    return when.strftime("%Y-%m-%d %H:%M")


def _shown(name: str, value) -> str:
    """A value as the form shows it: a choice by its words, a window as
    "a to b", a number without trailing zeros."""
    labels = LABELS.get(name)
    if labels and value in labels:
        return labels[value]
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, (tuple, list)):
        return " to ".join(_shown(name, v) for v in value)
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)
