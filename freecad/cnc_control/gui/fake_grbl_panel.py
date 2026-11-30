"""Optional FreeCAD dock for the virtual fake GRBL control channel.

The dock is deliberately separate from :mod:`freecad.cnc_control.gui.panel`:
it talks only to the local out-of-band control socket of the emulator and
never to a real transport. It lets the operator simulate physical actions
(E-stop, instant zeroing, injected responses, power loss) without mixing test
controls into the production machine panel.
"""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets
from freecad.cnc_control.gui.icons import set_button_icon
from freecad.cnc_control.testing.fake_grbl_control import (
    DEFAULT_CONTROL_PORT,
    FakeGrblControlClient,
)

_CONTEXT = "FakeGrblControl"
_DEFAULT_DATA_PORT = 23232


def _text(source: str) -> str:
    """Translate a user-facing string."""
    return translate(_CONTEXT, source)


class FakeGrblControlPanel(QtWidgets.QWidget):
    """Qt panel that sends one-shot commands to the fake GRBL control port."""

    def __init__(self, parent=None, client_factory=None, clipboard=None,
                 host: str = "127.0.0.1", data_port: int = _DEFAULT_DATA_PORT,
                 control_port: int = DEFAULT_CONTROL_PORT) -> None:
        super().__init__(parent)
        self._client_factory = client_factory or FakeGrblControlClient
        self._clipboard = clipboard or QtWidgets.QApplication.clipboard()
        self._powered_off = False
        self._build_ui(host, data_port, control_port)
        self._apply_icons()
        self._connect_signals()
        self._update_command()

    # --- UI construction --------------------------------------------------

    def _build_ui(self, host: str, data_port: int, control_port: int) -> None:
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QtWidgets.QScrollArea(self)
        scroll.setObjectName("fake_grbl_scroll_area")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        outer.addWidget(scroll)

        content = QtWidgets.QWidget(scroll)
        scroll.setWidget(content)
        layout = QtWidgets.QVBoxLayout(content)
        layout.setContentsMargins(4, 4, 4, 4)

        warning = QtWidgets.QLabel(
            _text("Virtual test tool only — never connect a real machine."), content
        )
        warning.setObjectName("fake_grbl_warning")
        layout.addWidget(warning)

        launch = QtWidgets.QGroupBox(_text("Start in a terminal"), content)
        launch_layout = QtWidgets.QVBoxLayout(launch)
        self.command_edit = QtWidgets.QLineEdit(launch)
        self.command_edit.setObjectName("fake_grbl_command_edit")
        self.command_edit.setReadOnly(True)
        self.copy_command_button = QtWidgets.QPushButton(
            _text("Copy command"), launch
        )
        self.copy_command_button.setObjectName("fake_grbl_copy_command_button")
        launch_layout.addWidget(self.command_edit)
        launch_layout.addWidget(self.copy_command_button)
        layout.addWidget(launch)

        connection = QtWidgets.QGroupBox(_text("Control socket"), content)
        form = QtWidgets.QFormLayout(connection)
        self.host_edit = QtWidgets.QLineEdit(connection)
        self.host_edit.setObjectName("fake_grbl_host_edit")
        self.host_edit.setText(host)
        self.data_port_spin = QtWidgets.QSpinBox(connection)
        self.data_port_spin.setObjectName("fake_grbl_data_port")
        self.data_port_spin.setRange(1, 65535)
        self.data_port_spin.setValue(data_port)
        self.control_port_spin = QtWidgets.QSpinBox(connection)
        self.control_port_spin.setObjectName("fake_grbl_control_port")
        self.control_port_spin.setRange(1, 65535)
        self.control_port_spin.setValue(control_port)
        form.addRow(_text("Host"), self.host_edit)
        form.addRow(_text("Data port"), self.data_port_spin)
        form.addRow(_text("Control port"), self.control_port_spin)
        self.last_reply_value = QtWidgets.QLabel(_text("Last reply: -"), connection)
        self.last_reply_value.setObjectName("fake_grbl_last_reply")
        form.addRow(self.last_reply_value)
        layout.addWidget(connection)

        actions = QtWidgets.QGroupBox(_text("Simulate operator actions"), content)
        action_layout = QtWidgets.QGridLayout(actions)
        self.status_button = QtWidgets.QPushButton(_text("Status"), actions)
        self.status_button.setObjectName("fake_grbl_status_button")
        self.reset_button = QtWidgets.QPushButton(_text("Reset"), actions)
        self.reset_button.setObjectName("fake_grbl_reset_button")
        self.estop_button = QtWidgets.QPushButton(_text("Emergency stop"), actions)
        self.estop_button.setObjectName("fake_grbl_estop_button")
        self.zero_button = QtWidgets.QPushButton(_text("Zero now"), actions)
        self.zero_button.setObjectName("fake_grbl_zero_button")
        self.power_button = QtWidgets.QPushButton(
            _text("Power off / link loss"), actions
        )
        self.power_button.setObjectName("fake_grbl_power_button")
        for row, button in enumerate(
            (self.status_button, self.reset_button, self.estop_button,
             self.zero_button, self.power_button)
        ):
            action_layout.addWidget(button, row, 0, 1, 2)
        layout.addWidget(actions)

        inject = QtWidgets.QGroupBox(_text("Inject a controller response"), content)
        inject_layout = QtWidgets.QFormLayout(inject)
        self.error_spin = QtWidgets.QSpinBox(inject)
        self.error_spin.setObjectName("fake_grbl_error_code")
        self.error_spin.setRange(1, 999)
        self.error_spin.setValue(20)
        self.inject_error_button = QtWidgets.QPushButton(
            _text("Inject error"), inject
        )
        self.inject_error_button.setObjectName("fake_grbl_inject_error_button")
        self.alarm_spin = QtWidgets.QSpinBox(inject)
        self.alarm_spin.setObjectName("fake_grbl_alarm_code")
        self.alarm_spin.setRange(1, 999)
        self.alarm_spin.setValue(1)
        self.inject_alarm_button = QtWidgets.QPushButton(
            _text("Inject alarm"), inject
        )
        self.inject_alarm_button.setObjectName("fake_grbl_inject_alarm_button")
        inject_layout.addRow(_text("Error code"), self.error_spin)
        inject_layout.addWidget(self.inject_error_button)
        inject_layout.addRow(_text("Alarm code"), self.alarm_spin)
        inject_layout.addWidget(self.inject_alarm_button)
        layout.addWidget(inject)

        position = QtWidgets.QGroupBox(_text("Set reported position"), content)
        position_layout = QtWidgets.QFormLayout(position)
        self.mpos_edit = QtWidgets.QLineEdit(position)
        self.mpos_edit.setObjectName("fake_grbl_mpos_edit")
        self.mpos_edit.setText("0, 0, 0")
        self.set_mpos_button = QtWidgets.QPushButton(_text("Set MPos"), position)
        self.set_mpos_button.setObjectName("fake_grbl_set_mpos_button")
        self.wco_edit = QtWidgets.QLineEdit(position)
        self.wco_edit.setObjectName("fake_grbl_wco_edit")
        self.wco_edit.setText("0, 0, 0")
        self.set_wco_button = QtWidgets.QPushButton(_text("Set WCO"), position)
        self.set_wco_button.setObjectName("fake_grbl_set_wco_button")
        position_layout.addRow(_text("Machine position"), self.mpos_edit)
        position_layout.addWidget(self.set_mpos_button)
        position_layout.addRow(_text("Work offset"), self.wco_edit)
        position_layout.addWidget(self.set_wco_button)
        layout.addWidget(position)

        layout.addWidget(QtWidgets.QLabel(_text("Control log"), content))
        self.control_log = QtWidgets.QListWidget(content)
        self.control_log.setObjectName("fake_grbl_control_log")
        self.control_log.setMaximumHeight(120)
        layout.addWidget(self.control_log)

        self._action_buttons = (
            self.status_button,
            self.reset_button,
            self.estop_button,
            self.zero_button,
            self.power_button,
            self.inject_error_button,
            self.inject_alarm_button,
            self.set_mpos_button,
            self.set_wco_button,
        )
        self.setMinimumSize(240, 180)

    def _apply_icons(self) -> None:
        """Use the existing icon set; simulator buttons stay clearly labelled."""
        icons = {
            self.copy_command_button: ("load_file", "Copy the terminal command"),
            self.status_button: ("detect_ports", "Ask the fake GRBL for its status"),
            self.reset_button: ("reset", "Soft-reset the fake GRBL buffers"),
            self.estop_button: ("jog_cancel", "Simulate a physical emergency stop"),
            self.zero_button: ("reset", "Zero MPos and WCO without any movement"),
            self.power_button: ("disconnect", "Stop the fake GRBL and drop the data link"),
            self.inject_error_button: ("detect_ports", "Queue one error response"),
            self.inject_alarm_button: ("jog_cancel", "Queue one alarm response"),
            self.set_mpos_button: ("fake_grbl", "Set the reported machine position"),
            self.set_wco_button: ("fake_grbl", "Set the reported work offset"),
        }
        for button, (name, tip) in icons.items():
            set_button_icon(button, name)
            button.setToolTip(_text(tip))

    def _connect_signals(self) -> None:
        self.copy_command_button.clicked.connect(self.copy_command)
        self.host_edit.textChanged.connect(self._update_command)
        self.data_port_spin.valueChanged.connect(self._update_command)
        self.control_port_spin.valueChanged.connect(self._update_command)
        self.status_button.clicked.connect(lambda: self._send("STATUS"))
        self.reset_button.clicked.connect(lambda: self._send("RESET"))
        self.estop_button.clicked.connect(lambda: self._send("ESTOP"))
        self.zero_button.clicked.connect(lambda: self._send("ZERO"))
        self.power_button.clicked.connect(lambda: self._send("POWER_OFF"))
        self.inject_error_button.clicked.connect(
            lambda: self._send(f"ERROR {self.error_spin.value()}")
        )
        self.inject_alarm_button.clicked.connect(
            lambda: self._send(f"ALARM {self.alarm_spin.value()}")
        )
        self.set_mpos_button.clicked.connect(
            lambda: self._send(f"SET_MPOS {self.mpos_edit.text()}")
        )
        self.set_wco_button.clicked.connect(
            lambda: self._send(f"SET_WCO {self.wco_edit.text()}")
        )

    # --- Actions ----------------------------------------------------------

    @property
    def launch_command(self) -> str:
        """Exact terminal command for starting the fake controller."""
        return (
            "python tools/fake_grbl_socket.py "
            f"--host {self.host_edit.text()} "
            f"--port {self.data_port_spin.value()} "
            f"--control-port {self.control_port_spin.value()} "
            "--feed-clock --delay 0.01"
        )

    def _update_command(self) -> None:
        self.command_edit.setText(self.launch_command)

    def copy_command(self) -> None:
        """Copy the launch command without starting any process."""
        self._clipboard.setText(self.launch_command)

    def _append_log(self, line: str) -> None:
        self.control_log.addItem(line)

    def _send(self, command: str) -> str:
        """Send one control command and log the reply."""
        if self._powered_off:
            return ""
        self._append_log(_text("> {command}").format(command=command))
        try:
            client = self._client_factory(
                self.host_edit.text(), self.control_port_spin.value()
            )
            reply = client.send(command)
        except OSError as exc:
            reply = _text("Control error: {error}").format(error=exc)
            self._append_log(reply)
            self.last_reply_value.setText(reply)
            return reply
        self._append_log(reply)
        self.last_reply_value.setText(
            _text("Last reply: {reply}").format(reply=reply)
        )
        if command == "POWER_OFF" and reply.upper().startswith("OK"):
            self._powered_off = True
            for button in self._action_buttons:
                button.setEnabled(False)
        return reply
