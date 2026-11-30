"""Tests for the virtual fake GRBL out-of-band control channel."""

import threading
import time

from freecad.cnc_control.testing.fake_grbl import FakeGrbl
from freecad.cnc_control.testing.fake_grbl_control import (
    FakeGrblControlClient,
    FakeGrblControlServer,
    apply_command,
)


def test_ping_help_and_unknown_commands():
    assert apply_command(None, "PING") == ("PONG", False, None)
    reply, power_off, notification = apply_command(None, "HELP")
    assert "ESTOP" in reply
    assert "POWER_OFF" in reply
    assert (power_off, notification) == (False, None)
    assert apply_command(None, "NOPE")[0].startswith("ERROR unknown")


def test_commands_without_a_data_client_report_the_fact():
    for command in ("STATUS", "RESET", "ZERO", "ERROR 20"):
        reply, power_off, notification = apply_command(None, command)
        assert reply == "ERROR no active fake GRBL connection"
        assert (power_off, notification) == (False, None)


def test_status_reports_the_fake_controller_state():
    fake = FakeGrbl()

    reply, power_off, notification = apply_command(fake, "STATUS")

    assert reply.startswith("<Idle|MPos:0.000,0.000,0.000")
    assert (power_off, notification) == (False, None)


def test_reset_returns_a_banner_for_the_data_socket():
    fake = FakeGrbl()
    fake.inject_error(20)
    fake.inject_alarm(9)
    fake.set_machine_position((10.0, 5.0, 0.0), state="Run")

    reply, power_off, notification = apply_command(fake, "RESET")

    assert reply == "OK reset"
    assert notification == fake.banner
    assert power_off is False
    assert fake.state == "Idle"
    assert fake.resets == 1
    assert fake.process(b"G0 X1\n") == b"ok\r\n"  # queues were cleared


def test_estop_alarms_clears_buffers_and_stops_pacing():
    fake = FakeGrbl()
    fake.inject_error(20)
    fake.inject_alarm(9)
    fake.set_machine_position((10.0, 5.0, 0.0), state="Run")

    reply, power_off, notification = apply_command(fake, "ESTOP")

    assert reply == "OK estop"
    assert notification == b"ALARM:1\r\n"
    assert power_off is False
    assert fake.state == "Alarm"
    assert fake.pacing_stopped is True
    assert fake.process(b"G0 X1\n") == b"error:9\r\n"
    assert apply_command(fake, "RESET")[0] == "OK reset"
    assert fake.pacing_stopped is False


def test_zero_is_instant_and_does_not_home_or_move():
    fake = FakeGrbl()
    fake.set_machine_position((12.5, -3.0, 4.0), state="Run")
    fake.set_work_offset((1.0, 2.0, 3.0))

    reply, power_off, notification = apply_command(fake, "ZERO")

    assert reply.startswith("<Idle|MPos:0.000,0.000,0.000|WCO:0.000,0.000,0.000")
    assert (power_off, notification) == (False, None)
    assert fake.state == "Idle"
    assert fake.pacing_stopped is False


def test_error_and_alarm_codes_are_validated_and_queued():
    fake = FakeGrbl()

    assert apply_command(fake, "ERROR not-a-number")[0].startswith("ERROR code")
    assert apply_command(fake, "ALARM 0")[0].startswith("ERROR code")
    assert apply_command(fake, "ERROR 20")[0] == "OK error:20"
    assert fake.process(b"G0 X1\n") == b"error:20\r\n"
    assert apply_command(fake, "ALARM 9")[0] == "OK alarm:9"
    assert fake.process(b"G0 X1\n") == b"ALARM:9\r\n"
    assert fake.state == "Alarm"


def test_set_positions_accepts_commas_and_spaces():
    fake = FakeGrbl()

    for command, expected in (
        ("SET_MPOS 10.5, -2, 3", "<Idle|MPos:10.500,-2.000,3.000"),
        ("SET_WCO -1 2.25 3.5", "WCO:-1.000,2.250,3.500"),
    ):
        reply, power_off, notification = apply_command(fake, command)
        assert expected in reply
        assert (power_off, notification) == (False, None)

    assert apply_command(fake, "SET_MPOS 1,2")[0].startswith("ERROR expected")
    assert apply_command(fake, "SET_WCO nan,0,0")[0].startswith("ERROR expected")


def test_power_off_is_the_only_command_that_stops_the_server():
    assert apply_command(None, "POWER_OFF") == ("OK power off", True, None)


def test_control_server_and_client_exchange_one_command():
    server = FakeGrblControlServer("127.0.0.1", 0)
    client = FakeGrblControlClient("127.0.0.1", server.port)
    replies: list[str] = []

    def run_client() -> None:
        replies.append(client.send("PING"))

    thread = threading.Thread(target=run_client)
    thread.start()
    try:
        for _ in range(100):
            if replies or server.poll(FakeGrbl()):
                break
            time.sleep(0.01)
        thread.join(timeout=2)
    finally:
        server.close()

    assert replies == ["PONG"]
    assert thread.is_alive() is False


def test_control_server_power_off_replies_then_stops():
    server = FakeGrblControlServer("127.0.0.1", 0)
    client = FakeGrblControlClient("127.0.0.1", server.port)
    replies: list[str] = []
    powered_off: list[bool] = []

    def run_client() -> None:
        replies.append(client.send("POWER_OFF"))

    thread = threading.Thread(target=run_client)
    thread.start()
    try:
        for _ in range(100):
            if server.poll(None):
                powered_off.append(True)
                break
            time.sleep(0.01)
        thread.join(timeout=2)
    finally:
        server.close()

    assert replies == ["OK power off"]
    assert powered_off == [True]


def test_control_server_notifies_the_data_socket_on_estop():
    server = FakeGrblControlServer("127.0.0.1", 0)
    client = FakeGrblControlClient("127.0.0.1", server.port)
    fake = FakeGrbl()
    fake.set_machine_position((5.0, 0.0, 0.0), state="Run")
    replies: list[str] = []
    notifications: list[bytes] = []

    def run_client() -> None:
        replies.append(client.send("ESTOP"))

    thread = threading.Thread(target=run_client)
    thread.start()
    try:
        for _ in range(100):
            if replies or server.poll(fake, notifications.append):
                break
            time.sleep(0.01)
        thread.join(timeout=2)
    finally:
        server.close()

    assert replies == ["OK estop"]
    assert notifications == [b"ALARM:1\r\n"]
    assert fake.state == "Alarm"
