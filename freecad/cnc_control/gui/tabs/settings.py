"""Settings panel: overrides, GRBL $$, preferences."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"
_OVERRIDE_GROUPS = (
    ("Feed", ("feed_set_100", "feed_increase_10", "feed_decrease_10", "feed_increase_1", "feed_decrease_1")),
    ("Rapid", ("rapid_set_100", "rapid_set_50", "rapid_set_25")),
    ("Spindle", ("spindle_set_100", "spindle_increase_10", "spindle_decrease_10", "spindle_increase_1", "spindle_decrease_1", "spindle_stop")),
)


def _override_label(command: str) -> str:
    if command == "spindle_stop":
        return "Stop"
    action = command.split("_", 1)[1]
    if action.startswith("set_"):
        return f"{action.removeprefix('set_')}%"
    step = action.rsplit("_", 1)[1]
    return f"{'+' if 'increase' in action else '-'}{step}%"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def build_settings_tab(panel, layout: QtWidgets.QVBoxLayout) -> None:
    overrides = QtWidgets.QGroupBox(_text("Overrides"), panel)
    grid = QtWidgets.QGridLayout(overrides)
    grid.setHorizontalSpacing(4)
    grid.setVerticalSpacing(4)
    panel.override_buttons = {}
    for row, (group, commands) in enumerate(_OVERRIDE_GROUPS):
        grid.addWidget(QtWidgets.QLabel(_text(group), overrides), row, 0)
        for col, command in enumerate(commands, start=1):
            b = QtWidgets.QPushButton(_override_label(command), overrides)
            b.setObjectName(f"override_{command}")
            b.setMaximumHeight(26)
            b.setToolTip(command)
            panel.override_buttons[command] = b
            grid.addWidget(b, row, col)
    layout.addWidget(overrides)

    settings_box = QtWidgets.QGroupBox(_text("GRBL settings ($$)"), panel)
    sl = QtWidgets.QVBoxLayout(settings_box)
    row = QtWidgets.QHBoxLayout()
    panel.read_settings_button = QtWidgets.QPushButton(_text("Read settings ($$)"), panel)
    panel.read_settings_button.setObjectName("read_settings_button")
    panel.write_settings_button = QtWidgets.QPushButton(_text("Write selected ($x=value)"), panel)
    panel.write_settings_button.setObjectName("write_settings_button")
    row.addWidget(panel.read_settings_button)
    row.addWidget(panel.write_settings_button)
    row.addStretch(1)
    sl.addLayout(row)
    panel.settings_table = QtWidgets.QTableWidget(panel)
    panel.settings_table.setObjectName("settings_table")
    panel.settings_table.setColumnCount(2)
    panel.settings_table.setHorizontalHeaderLabels([_text("Code"), _text("Value")])
    panel.settings_table.setEditTriggers(QtWidgets.QAbstractItemView.DoubleClicked)
    panel.settings_table.setMaximumHeight(220)
    sl.addWidget(panel.settings_table)
    layout.addWidget(settings_box)

    prefs = QtWidgets.QGroupBox(_text("Options"), panel)
    pl = QtWidgets.QVBoxLayout(prefs)
    panel.clean_gcode_checkbox = QtWidgets.QCheckBox(_text("Clean G-code before sending"), panel)
    panel.clean_gcode_checkbox.setObjectName("clean_gcode_checkbox")
    panel.clean_gcode_checkbox.setChecked(False)
    panel.developer_mode_checkbox = QtWidgets.QCheckBox(_text("Developer mode (test controls)"), panel)
    panel.developer_mode_checkbox.setObjectName("developer_mode_checkbox")
    panel.developer_mode_checkbox.setChecked(panel._developer_mode)
    pl.addWidget(panel.clean_gcode_checkbox)
    pl.addWidget(panel.developer_mode_checkbox)
    layout.addWidget(prefs)
    layout.addStretch(1)
