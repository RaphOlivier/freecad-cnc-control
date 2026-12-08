"""Connection tab/panel."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"
_FAKE_GRBL_HOST = "127.0.0.1"
_FAKE_GRBL_PORT = 23232


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def build_connection_tab(panel, layout: QtWidgets.QVBoxLayout) -> None:
    connection = QtWidgets.QGroupBox(_text("Connection"), panel)
    panel.connection_group = connection
    form = QtWidgets.QGridLayout(connection)
    form.setHorizontalSpacing(6)
    form.setVerticalSpacing(4)
    panel.transport_combo = QtWidgets.QComboBox(connection)
    panel.transport_combo.addItem(_text("Serial"), "serial")
    panel.transport_combo.addItem(_text("Socket"), "socket")
    panel.endpoint_label = QtWidgets.QLabel(_text("Port"), connection)
    panel.endpoint_edit = QtWidgets.QLineEdit(connection)
    panel.endpoint_edit.setText(_FAKE_GRBL_HOST)
    panel.endpoint_edit.setMaximumWidth(180)
    panel.port_label = QtWidgets.QLabel(_text("Socket port"), connection)
    panel.port_spin = QtWidgets.QSpinBox(connection)
    panel.port_spin.setRange(1, 65535)
    panel.port_spin.setValue(_FAKE_GRBL_PORT)
    panel.port_spin.setMaximumWidth(90)
    panel.baud_label = QtWidgets.QLabel(_text("Baud"), connection)
    panel.baud_spin = QtWidgets.QSpinBox(connection)
    panel.baud_spin.setRange(1200, 921600)
    panel.baud_spin.setValue(115200)
    panel.baud_spin.setMaximumWidth(100)
    panel.detected_label = QtWidgets.QLabel(_text("Detected"), connection)
    panel.detected_ports_combo = QtWidgets.QComboBox(connection)
    panel.detect_ports_button = QtWidgets.QPushButton(_text("Detect ports"), connection)
    panel.connect_button = QtWidgets.QPushButton(_text("Connect"), connection)
    panel.disconnect_button = QtWidgets.QPushButton(_text("Disconnect"), connection)
    panel.fake_grbl_button = None
    if panel._developer_mode:
        panel.fake_grbl_button = QtWidgets.QPushButton(_text("Connect fake GRBL (socket)"), connection)
        panel.fake_grbl_button.setObjectName("fake_grbl_button")
    form.addWidget(QtWidgets.QLabel(_text("Transport")), 0, 0)
    form.addWidget(panel.transport_combo, 0, 1)
    form.addWidget(panel.endpoint_label, 0, 2)
    form.addWidget(panel.endpoint_edit, 0, 3)
    form.addWidget(panel.baud_label, 1, 0)
    form.addWidget(panel.baud_spin, 1, 1)
    form.addWidget(panel.port_label, 1, 2)
    form.addWidget(panel.port_spin, 1, 3)
    form.addWidget(panel.detected_label, 2, 0)
    form.addWidget(panel.detected_ports_combo, 2, 1, 1, 2)
    form.addWidget(panel.detect_ports_button, 2, 3)
    brow = QtWidgets.QHBoxLayout()
    brow.addWidget(panel.connect_button)
    brow.addWidget(panel.disconnect_button)
    if panel.fake_grbl_button is not None:
        brow.addWidget(panel.fake_grbl_button)
    brow.addStretch(1)
    form.addLayout(brow, 3, 0, 1, 4)
    layout.addWidget(connection)

    status = QtWidgets.QGroupBox(_text("Status"), panel)
    grid = QtWidgets.QGridLayout(status)
    grid.setHorizontalSpacing(8)
    grid.setVerticalSpacing(2)
    panel.state_value = QtWidgets.QLabel(_text("disconnected"), status)
    panel.machine_state_value = QtWidgets.QLabel("-", status)
    panel.mpos_value = QtWidgets.QLabel("-", status)
    panel.wpos_value = QtWidgets.QLabel("-", status)
    panel.wco_value = QtWidgets.QLabel("-", status)
    panel.pins_value = QtWidgets.QLabel("-", status)
    panel.overrides_value = QtWidgets.QLabel("-", status)
    panel.version_value = QtWidgets.QLabel("-", status)
    fields = [
        (_text("Link"), panel.state_value, "state_value"),
        (_text("Machine state"), panel.machine_state_value, "machine_state_value"),
        (_text("MPos (mm)"), panel.mpos_value, "mpos_value"),
        (_text("WPos (mm)"), panel.wpos_value, "wpos_value"),
        (_text("WCO (mm)"), panel.wco_value, "wco_value"),
        (_text("Pins / accessories"), panel.pins_value, "pins_value"),
        (_text("Overrides F/R/S"), panel.overrides_value, "overrides_value"),
        (_text("GRBL version"), panel.version_value, "version_value"),
    ]
    for i, (label, widget, name) in enumerate(fields):
        widget.setObjectName(name)
        r, c = divmod(i, 2)
        grid.addWidget(QtWidgets.QLabel(label), r, c * 2)
        grid.addWidget(widget, r, c * 2 + 1)
    layout.addWidget(status)
    layout.addStretch(1)
