"""Console/log panel."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtCore, QtWidgets
from freecad.cnc_control.gui.log_list import LogList as _LogList

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def build_console_tab(panel, layout: QtWidgets.QVBoxLayout) -> None:
    actions = QtWidgets.QHBoxLayout()
    actions.setSpacing(4)
    panel.log_filter = QtWidgets.QComboBox(panel)
    panel.log_filter.setObjectName("log_filter")
    panel.log_filter.addItem(_text("All"), "all")
    panel.log_filter.addItem(_text("Errors"), "errors")
    panel.log_filter.addItem(_text("Sent/Received"), "traffic")
    panel.copy_selected_log_button = QtWidgets.QPushButton(_text("Copy selected"), panel)
    panel.copy_selected_log_button.setObjectName("copy_selected_log_button")
    panel.copy_all_log_button = QtWidgets.QPushButton(_text("Copy all"), panel)
    panel.copy_all_log_button.setObjectName("copy_all_log_button")
    panel.export_diagnostics_button = QtWidgets.QPushButton(_text("Export diagnostics"), panel)
    panel.export_diagnostics_button.setObjectName("export_diagnostics_button")
    actions.addWidget(QtWidgets.QLabel(_text("Filter"), panel))
    actions.addWidget(panel.log_filter)
    actions.addWidget(panel.copy_selected_log_button)
    actions.addWidget(panel.copy_all_log_button)
    actions.addWidget(panel.export_diagnostics_button)
    actions.addStretch(1)
    layout.addLayout(actions)

    panel._log_entries = []
    panel.log_list = _LogList(panel)
    panel.log_list.setObjectName("log_list")
    panel.log_list.setMinimumHeight(160)
    panel.log_list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
    panel.log_list.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
    layout.addWidget(panel.log_list, 1)

    row = QtWidgets.QHBoxLayout()
    panel.console_input = QtWidgets.QLineEdit(panel)
    panel.console_input.setObjectName("console_input")
    panel.console_input.setPlaceholderText(_text("Console command (G-code / $ / ?)"))
    panel.console_send_button = QtWidgets.QPushButton(_text("Send"), panel)
    panel.console_send_button.setObjectName("console_send_button")
    row.addWidget(panel.console_input, 1)
    row.addWidget(panel.console_send_button)
    layout.addLayout(row)
