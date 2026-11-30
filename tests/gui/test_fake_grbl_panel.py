"""Headless tests for the separate Fake GRBL control dock."""

from freecad.cnc_control.freecad_adapter.qt import QtWidgets
from freecad.cnc_control.gui.fake_grbl_panel import FakeGrblControlPanel
from freecad.cnc_control.gui.icons import icon_path


class FakeClient:
    """Record commands without opening a socket."""

    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self.commands: list[str] = []
        self.reply = "OK"

    def send(self, command: str) -> str:
        self.commands.append(command)
        if command == "STATUS":
            return "<Idle|MPos:0.000,0.000,0.000|WCO:0.000,0.000,0.000>"
        return self.reply


class FailingClient:
    """Stand in for an emulator that is not running."""

    def send(self, command: str) -> str:
        raise ConnectionRefusedError("no control server")


class FakeClipboard:
    """Capture copied launch commands."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    def setText(self, text: str) -> None:
        self.texts.append(text)


def make_panel(qapp, replies=None):
    clipboard = FakeClipboard()
    client = FakeClient("127.0.0.1", 23233)
    if replies is not None:
        client.reply = replies
    clients = [client]

    def factory(host: str, port: int):
        client.host = host
        client.port = port
        return client

    panel = FakeGrblControlPanel(
        client_factory=factory, clipboard=clipboard, control_port=23233
    )
    return panel, clients, clipboard


def test_fake_panel_shows_a_copyable_terminal_command(qapp):
    panel, _clients, clipboard = make_panel(qapp)

    assert panel.findChild(QtWidgets.QScrollArea, "fake_grbl_scroll_area") is not None
    assert "--port 23232" in panel.command_edit.text()
    assert "--control-port 23233" in panel.command_edit.text()
    assert panel.command_edit.isReadOnly() is True

    panel.data_port_spin.setValue(24000)
    panel.control_port_spin.setValue(24001)
    panel.copy_command_button.click()

    assert "--port 24000" in clipboard.texts[0]
    assert "--control-port 24001" in clipboard.texts[0]
    assert clipboard.texts[0] == panel.command_edit.text()


def test_fake_panel_sends_simulated_operator_actions(qapp):
    panel, clients, _clipboard = make_panel(qapp)

    panel.status_button.click()
    panel.reset_button.click()
    panel.estop_button.click()
    panel.zero_button.click()

    assert clients[0].commands == ["STATUS", "RESET", "ESTOP", "ZERO"]
    assert clients[0].host == "127.0.0.1"
    assert clients[0].port == 23233
    assert any(
        "<Idle|MPos" in panel.control_log.item(i).text()
        for i in range(panel.control_log.count())
    )
    assert panel.control_log.count() >= 8


def test_fake_panel_injects_codes_and_sets_reported_positions(qapp):
    panel, clients, _clipboard = make_panel(qapp)
    panel.error_spin.setValue(20)
    panel.alarm_spin.setValue(9)
    panel.mpos_edit.setText("10, -2.5, 3")
    panel.wco_edit.setText("1 2 3")

    panel.inject_error_button.click()
    panel.inject_alarm_button.click()
    panel.set_mpos_button.click()
    panel.set_wco_button.click()

    assert clients[0].commands == [
        "ERROR 20",
        "ALARM 9",
        "SET_MPOS 10, -2.5, 3",
        "SET_WCO 1 2 3",
    ]


def test_power_off_disables_the_control_actions(qapp):
    panel, clients, _clipboard = make_panel(qapp, replies="OK power off")

    panel.power_button.click()

    assert clients[0].commands == ["POWER_OFF"]
    assert all(button.isEnabled() is False for button in panel._action_buttons)
    panel.estop_button.click()
    assert clients[0].commands == ["POWER_OFF"]


def test_control_errors_are_logged_without_a_traceback(qapp):
    panel = FakeGrblControlPanel(
        client_factory=lambda _host, _port: FailingClient(),
        clipboard=FakeClipboard(),
    )

    panel.status_button.click()

    assert "Control error" in panel.last_reply_value.text()
    assert "no control server" in panel.control_log.item(1).text()


def test_fake_panel_buttons_use_registered_icons(qapp):
    panel, _clients, _clipboard = make_panel(qapp)

    for button in (*panel._action_buttons, panel.copy_command_button):
        name = button.property("cncIcon")
        assert name
        assert icon_path(name).is_file()
