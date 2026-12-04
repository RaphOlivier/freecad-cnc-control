"""Settings tab: overrides, GRBL $$, preferences shortcut (audit 3.3/3.4)."""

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


def build_settings_tab(panel, layout: QtWidgets.QVBoxLayout) -> None:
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

    settings_box = QtWidgets.QGroupBox(_text("GRBL settings ($$)"), panel)
    settings_layout = QtWidgets.QVBoxLayout(settings_box)
    panel.read_settings_button = QtWidgets.QPushButton(_text("Read settings"), panel)
    panel.read_settings_button.setObjectName("read_settings_button")
    panel.write_settings_button = QtWidgets.QPushButton(
        _text("Write selected"), panel
    )
    panel.write_settings_button.setObjectName("write_settings_button")
    settings_buttons = QtWidgets.QHBoxLayout()
    settings_buttons.addWidget(panel.read_settings_button)
    settings_buttons.addWidget(panel.write_settings_button)
    settings_layout.addLayout(settings_buttons)
    panel.settings_table = QtWidgets.QTableWidget(panel)
    panel.settings_table.setObjectName("settings_table")
    panel.settings_table.setColumnCount(2)
    panel.settings_table.setHorizontalHeaderLabels([_text("Code"), _text("Value")])
    panel.settings_table.setEditTriggers(QtWidgets.QAbstractItemView.DoubleClicked)
    settings_layout.addWidget(panel.settings_table)
    layout.addWidget(settings_box)

    panel.clean_gcode_checkbox = QtWidgets.QCheckBox(
        _text("Clean G-code before sending"), panel
    )
    panel.clean_gcode_checkbox.setObjectName("clean_gcode_checkbox")
    panel.clean_gcode_checkbox.setChecked(False)
    layout.addWidget(panel.clean_gcode_checkbox)

    panel.developer_mode_checkbox = QtWidgets.QCheckBox(
        _text("Developer mode (test controls)"), panel
    )
    panel.developer_mode_checkbox.setObjectName("developer_mode_checkbox")
    panel.developer_mode_checkbox.setChecked(panel._developer_mode)
    layout.addWidget(panel.developer_mode_checkbox)
    layout.addStretch(1)
