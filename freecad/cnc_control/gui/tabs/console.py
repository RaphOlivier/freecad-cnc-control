"""Console tab: overrides, jog, manual command entry."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"

_OVERRIDE_GROUPS = (
    ("Feed", ("feed_set_100", "feed_increase_10", "feed_decrease_10",
              "feed_increase_1", "feed_decrease_1")),
    ("Rapid", ("rapid_set_100", "rapid_set_50", "rapid_set_25")),
    ("Spindle", ("spindle_set_100", "spindle_increase_10", "spindle_decrease_10",
                 "spindle_increase_1", "spindle_decrease_1")),
)


def _override_label(command: str) -> str:
    action = command.split("_", 1)[1]
    if action.startswith("set_"):
        return f"{action.removeprefix('set_')}%"
    step = action.rsplit("_", 1)[1]
    return f"{'+' if 'increase' in action else '-'}{step}%"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def build_console_tab(panel, layout: QtWidgets.QVBoxLayout) -> None:
    overrides = QtWidgets.QGroupBox(_text("Overrides"), panel)
    override_grid = QtWidgets.QGridLayout(overrides)
    panel.override_buttons: dict[str, QtWidgets.QPushButton] = {}
    for row, (group, commands) in enumerate(_OVERRIDE_GROUPS):
        override_grid.addWidget(QtWidgets.QLabel(_text(group), overrides), row, 0)
        for column, command in enumerate(commands, start=1):
            button = QtWidgets.QPushButton(_override_label(command), overrides)
            button.setObjectName(f"override_{command}")
            panel.override_buttons[command] = button
            override_grid.addWidget(button, row, column)
    layout.addWidget(overrides)

    jog = QtWidgets.QGroupBox(_text("Jog"), panel)
    jog_form = QtWidgets.QFormLayout(jog)
    panel.step_spin = QtWidgets.QDoubleSpinBox(jog)
    panel.step_spin.setRange(0.01, 100.0)
    panel.step_spin.setValue(1.0)
    panel.feed_spin = QtWidgets.QDoubleSpinBox(jog)
    panel.feed_spin.setRange(1.0, 5000.0)
    panel.feed_spin.setValue(100.0)
    step_buttons = QtWidgets.QHBoxLayout()
    for value in (0.01, 0.1, 1.0, 10.0, 100.0):
        button = QtWidgets.QPushButton(f"{value:g}", jog)
        button.setCheckable(True)
        button.clicked.connect(
            lambda _checked=False, v=value: panel.step_spin.setValue(v)
        )
        step_buttons.addWidget(button)
    jog_form.addRow(_text("Step (mm)"), panel.step_spin)
    jog_form.addRow(step_buttons)
    jog_form.addRow(_text("Feed (mm/min)"), panel.feed_spin)
    grid = QtWidgets.QGridLayout()
    grid.setSpacing(4)
    panel.jog_buttons: dict[tuple[str, int], QtWidgets.QPushButton] = {}
    pad = [
        (None, ("Y", 1), ("Z", 1)),
        (("X", -1), None, ("X", 1)),
        (None, ("Y", -1), ("Z", -1)),
    ]
    for r, row in enumerate(pad):
        for c, item in enumerate(row):
            if item is None:
                continue
            axis, sign = item
            label = f"{axis}{'+' if sign > 0 else '-'}"
            button = QtWidgets.QPushButton(label, jog)
            button.setObjectName(f"jog_{axis}_{'minus' if sign < 0 else 'plus'}")
            button.setMinimumSize(44, 44)
            panel.jog_buttons[(axis, sign)] = button
            grid.addWidget(button, r, c)
    jog_form.addRow(grid)
    layout.addWidget(jog)
