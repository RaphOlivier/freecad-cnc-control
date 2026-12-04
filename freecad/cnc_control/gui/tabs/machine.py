"""Machine tab: connection, jog, work zero, status (audit 3.3)."""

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
    connection.setCheckable(True)
    connection.setChecked(True)
    panel.connection_group = connection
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

    work_zero = QtWidgets.QGroupBox(_text("Work zero"), panel)
    wz_layout = QtWidgets.QHBoxLayout(work_zero)
    panel.zero_x_button = QtWidgets.QPushButton(_text("Zero X"), work_zero)
    panel.zero_y_button = QtWidgets.QPushButton(_text("Zero Y"), work_zero)
    panel.zero_z_button = QtWidgets.QPushButton(_text("Zero Z"), work_zero)
    panel.zero_all_button = QtWidgets.QPushButton(_text("Zero all"), work_zero)
    panel.goto_zero_button = QtWidgets.QPushButton(_text("Go to XY zero"), work_zero)
    panel.goto_zero_button.setToolTip(_text("User-initiated move: G90 G0 X0 Y0"))
    for btn in (
        panel.zero_x_button, panel.zero_y_button,
        panel.zero_z_button, panel.zero_all_button, panel.goto_zero_button,
    ):
        wz_layout.addWidget(btn)
    layout.addWidget(work_zero)
