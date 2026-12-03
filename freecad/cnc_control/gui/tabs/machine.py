"""Machine tab: connection, status, GRBL settings, developer mode."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"
_FAKE_GRBL_HOST = "127.0.0.1"
_FAKE_GRBL_PORT = 23232


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def build_machine_tab(panel, layout: QtWidgets.QVBoxLayout) -> None:
    connection = QtWidgets.QGroupBox(_text("Connection"), panel)
    form = QtWidgets.QFormLayout(connection)
    panel.transport_combo = QtWidgets.QComboBox(connection)
    panel.transport_combo.addItem(_text("Serial"), "serial")
    panel.transport_combo.addItem(_text("Socket"), "socket")
    panel.endpoint_label = QtWidgets.QLabel(connection)
    panel.endpoint_edit = QtWidgets.QLineEdit(connection)
    panel.endpoint_edit.setText(_FAKE_GRBL_HOST)
    panel.port_label = QtWidgets.QLabel(_text("Port"), connection)
    panel.port_spin = QtWidgets.QSpinBox(connection)
    panel.port_spin.setRange(1, 65535)
    panel.port_spin.setValue(_FAKE_GRBL_PORT)
    panel.baud_label = QtWidgets.QLabel(_text("Baud rate"), connection)
    panel.baud_spin = QtWidgets.QSpinBox(connection)
    panel.baud_spin.setRange(1200, 921600)
    panel.baud_spin.setValue(115200)
    panel.detected_label = QtWidgets.QLabel(_text("Detected"), connection)
    panel.detected_ports_combo = QtWidgets.QComboBox(connection)
    panel.detect_ports_button = QtWidgets.QPushButton(
        _text("Detect ports"), connection
    )
    buttons = QtWidgets.QHBoxLayout()
    panel.connect_button = QtWidgets.QPushButton(_text("Connect"), connection)
    panel.disconnect_button = QtWidgets.QPushButton(_text("Disconnect"), connection)
    panel.fake_grbl_button = None
    if panel._developer_mode:
        panel.fake_grbl_button = QtWidgets.QPushButton(
            _text("Connect fake GRBL"), connection
        )
        panel.fake_grbl_button.setObjectName("fake_grbl_button")
    buttons.addWidget(panel.connect_button)
    buttons.addWidget(panel.disconnect_button)
    buttons.addWidget(panel.detect_ports_button)
    if panel.fake_grbl_button is not None:
        buttons.addWidget(panel.fake_grbl_button)

    form.addRow(_text("Transport"), panel.transport_combo)
    form.addRow(panel.endpoint_label, panel.endpoint_edit)
    form.addRow(panel.port_label, panel.port_spin)
    form.addRow(panel.baud_label, panel.baud_spin)
    form.addRow(panel.detected_label, panel.detected_ports_combo)
    form.addRow(buttons)
    layout.addWidget(connection)

    status = QtWidgets.QGroupBox(_text("Machine status"), panel)
    status_layout = QtWidgets.QFormLayout(status)
    panel.state_value = QtWidgets.QLabel(_text("disconnected"), status)
    panel.machine_state_value = QtWidgets.QLabel("-", status)
    panel.mpos_value = QtWidgets.QLabel("-", status)
    panel.overrides_value = QtWidgets.QLabel("-", status)
    panel.version_value = QtWidgets.QLabel("-", status)
    for name, label in (
        ("state_value", _text("Link")),
        ("machine_state_value", _text("State")),
        ("mpos_value", _text("Machine position")),
        ("overrides_value", _text("Overrides")),
        ("version_value", _text("GRBL version")),
    ):
        widget = getattr(panel, name)
        widget.setObjectName(name)
        status_layout.addRow(label, widget)
    layout.addWidget(status)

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

    panel.developer_mode_checkbox = QtWidgets.QCheckBox(
        _text("Developer mode (test controls)"), panel
    )
    panel.developer_mode_checkbox.setObjectName("developer_mode_checkbox")
    panel.developer_mode_checkbox.setChecked(panel._developer_mode)
    layout.addWidget(panel.developer_mode_checkbox)
