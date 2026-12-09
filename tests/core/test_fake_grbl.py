"""Fake GRBL conversations over the in-memory transport."""

import threading

from freecad.cnc_control.core.transport import MemoryTransport
from freecad.cnc_control.testing.fake_grbl import DEFAULT_SETTINGS, FakeGrbl


def make_conversation():
    controller, client = MemoryTransport.pair()
    fake = FakeGrbl()
    stop = threading.Event()
    thread = threading.Thread(target=fake.serve, args=(controller, stop), daemon=True)
    thread.start()
    return fake, client, stop


def test_banner_and_motion_conversation():
    _fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        client.write_line("G0 X10")
        assert client.read_line() == "ok"
        client.write_line("G0 Y5")
        assert client.read_line() == "ok"
        client.write(b"?")
        status = client.read_line()
        assert status.startswith("<Run|MPos:10.000,5.000,0.000|WCO:0.000,0.000,0.000")
    finally:
        stop.set()


def test_empty_line_is_acknowledged():
    fake = FakeGrbl()

    assert fake.process(b"\n") == b"ok\r\n"


def test_set_machine_position_reports_an_intermediate_point():
    fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        fake.set_machine_position((1.25, 2.5, 0.0), state="Run")
        client.write(b"?")
        status = client.read_line()
        assert status.startswith("<Run|MPos:1.250,2.500,0.000|")
    finally:
        stop.set()


def test_feed_hold_and_resume():
    _fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        client.write_line("G1 X50 F100")
        assert client.read_line() == "ok"
        client.write(b"!")
        client.write(b"?")
        assert client.read_line().startswith("<Hold|")
        client.write(b"~")
        client.write(b"?")
        # Real GRBL resumes to Run (cycle start).
        assert client.read_line().startswith("<Run|")
    finally:
        stop.set()


def test_soft_reset_resends_banner():
    _fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        client.write(b"\x18")
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
    finally:
        stop.set()


def test_overrides_change_the_reported_percentages():
    fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        client.write(b"\x91\x96\x99")
        client.write(b"?")
        status = client.read_line()
        assert status.startswith("<Idle|")
        assert "Ov:110,50,100" in status
        assert fake._overrides == [110.0, 50.0, 100.0]
        client.write(b"\x90\x95\x99?")
        reset_status = client.read_line()
        assert "Ov:100,100,100" in reset_status
        assert fake._overrides == [100.0, 100.0, 100.0]
    finally:
        stop.set()


def test_soft_reset_counts_as_a_stop():
    fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        client.write(b"\x18")
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        assert fake.resets == 1
        assert fake.state == "Idle"
    finally:
        stop.set()


def test_settings_query():
    _fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        client.write_line("$$")
        lines = [client.read_line() for _ in range(len(DEFAULT_SETTINGS) + 1)]
        assert lines[0] == "$0=10"
        assert lines[-1] == "ok"
        assert len(lines) == len(DEFAULT_SETTINGS) + 1
    finally:
        stop.set()


def test_injected_alarm_stops_gcode_until_unlock():
    fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        fake.inject_alarm(1)
        client.write_line("G0 X1")
        assert client.read_line() == "ALARM:1"
        client.write_line("G0 X2")
        assert client.read_line() == "error:9"
        client.write_line("$X")
        assert client.read_line() == "ok"
        client.write_line("G0 X3")
        assert client.read_line() == "ok"
    finally:
        stop.set()


def test_injected_error():
    fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        fake.inject_error(33)
        client.write_line("G0 X999999")
        assert client.read_line() == "error:33"
        client.write_line("G0 X1")
        assert client.read_line() == "ok"
    finally:
        stop.set()


def test_check_mode():
    _fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        client.write_line("$C")
        assert client.read_line() == "ok"
        client.write_line("G0 X1000")
        assert client.read_line() == "ok"
        client.write(b"?")
        # Check mode reports Check state and does not move.
        assert client.read_line().startswith("<Check|")
    finally:
        stop.set()


def test_hash_reports_work_coordinate_offsets():
    _fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        client.write_line("$#")
        lines = []
        while True:
            line = client.read_line()
            lines.append(line)
            if line == "ok":
                break
        assert "[G54:0.000,0.000,0.000]" in lines
        assert "[G59:0.000,0.000,0.000]" in lines
        assert "[TLO:0.000]" in lines
    finally:
        stop.set()


def test_gcode_state_reports_active_wcs():
    _fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        client.write_line("G55")
        assert client.read_line() == "ok"
        client.write_line("$G")
        assert client.read_line() == "[GC:G0 G55 G17 G21 G90 G94 M0 M5 M9 T0 S0.0 F0.0]"
        assert client.read_line() == "ok"
    finally:
        stop.set()

def test_compact_wcs_word_updates_active_state():
    _fake, client, stop = make_conversation()
    try:
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        client.write_line("G90G55")
        assert client.read_line() == "ok"
        client.write_line("$G")
        assert client.read_line() == "[GC:G0 G55 G17 G21 G90 G94 M0 M5 M9 T0 S0.0 F0.0]"
        assert client.read_line() == "ok"
    finally:
        stop.set()
