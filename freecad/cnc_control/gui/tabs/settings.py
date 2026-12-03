"""Settings/Log tab: log, diagnostics, manual console."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtCore, QtWidgets
from freecad.cnc_control.gui.log_list import LogList as _LogList

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def build_settings_tab(panel, layout: QtWidgets.QVBoxLayout) -> None:
    log_actions = QtWidgets.QHBoxLayout()
    log_actions.addWidget(QtWidgets.QLabel(_text("Log"), panel))
    panel.copy_selected_log_button = QtWidgets.QPushButton(
        _text("Copy selected lines"), panel
    )
    panel.copy_selected_log_button.setObjectName("copy_selected_log_button")
    panel.copy_selected_log_button.setToolTip(
        _text("Copy the selected log lines; use Ctrl or Shift for several")
    )
    panel.copy_all_log_button = QtWidgets.QPushButton(_text("Copy all"), panel)
    panel.copy_all_log_button.setObjectName("copy_all_log_button")
    panel.copy_all_log_button.setToolTip(_text("Copy the whole log"))
    panel.export_diagnostics_button = QtWidgets.QPushButton(
        _text("Export diagnostics"), panel
    )
    panel.export_diagnostics_button.setObjectName("export_diagnostics_button")
    log_actions.addWidget(panel.copy_selected_log_button)
    panel.log_filter = QtWidgets.QComboBox(panel)
    panel.log_filter.setObjectName("log_filter")
    panel.log_filter.addItem(_text("All"), "all")
    panel.log_filter.addItem(_text("Errors"), "errors")
    panel.log_filter.addItem(_text("Sent/Received"), "traffic")
    panel.log_filter.currentIndexChanged.connect(panel._apply_log_filter)
    log_actions.addWidget(panel.log_filter)
    log_actions.addWidget(panel.copy_all_log_button)
    log_actions.addWidget(panel.export_diagnostics_button)
    log_actions.addStretch(1)
    layout.addLayout(log_actions)
    panel._log_entries: list[tuple[str, str]] = []  # (kind, text)
    panel.log_list = _LogList(panel)
    panel.log_list.setObjectName("log_list")
    panel.log_list.setMinimumHeight(200)
    panel.log_list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
    panel.log_list.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
    layout.addWidget(panel.log_list)

    console_row = QtWidgets.QHBoxLayout()
    panel.console_input = QtWidgets.QLineEdit(panel)
    panel.console_input.setObjectName("console_input")
    panel.console_input.setPlaceholderText(_text("Manual G-code command"))
    panel.console_send_button = QtWidgets.QPushButton(_text("Send"), panel)
    panel.console_send_button.setObjectName("console_send_button")
    console_row.addWidget(panel.console_input)
    console_row.addWidget(panel.console_send_button)
    layout.addLayout(console_row)
