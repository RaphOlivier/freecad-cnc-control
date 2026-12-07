"""Regression tests for the 2026-11-30 audit findings (streamer, link loss,
travel check, work-offset switch, long lines)."""

import socket
import threading
import time

import pytest

from freecad.cnc_control.core.gcode import analyze, sanitize_line
from freecad.cnc_control.core.preflight import MachineLimits, check_job, validate_job_lines
from freecad.cnc_control.core.streamer import CharacterCountingStreamer
from freecad.cnc_control.core.transport import (
    MemoryTransport,
    SerialTransport,
    SocketTransport,
    TransportError,
)
from freecad.cnc_control.core.worker import Worker

ZERO = (0.0, 0.0, 0.0)
BANNER = b"Grbl 1.1h ['$' for help]\r\n"


def _serve(grbl, received, first_reply=None, cut_after=None):
    """Tiny GRBL: answers ok to every line (blank ones too), records them."""
    count = 0
    buffer = b""
    while True:
        data = grbl.read()
        if data is None:
            return
        buffer += data
        while b"?" in buffer:  # real-time status query: never a G-code line
            buffer = buffer.replace(b"?", b"", 1)
            grbl.write(b"<Idle|MPos:0.000,0.000,0.000|WCO:0.000,0.000,0.000>\n")
        while b"\n" in buffer:
            raw, _, buffer = buffer.partition(b"\n")
            line = raw.strip()
            if line == b"$$":
                grbl.write(b"$130=300\n$131=300\n$132=100\nok\n")
                continue
            if line == b"$G":
                grbl.write(b"[GC:G0 G54 G17 G21 G90 G94 M0 M5 M9 T0 S0.0 F0.0]\nok\n")
                continue
            if line == b"$#":
                grbl.write(
                    b"[G54:0.000,0.000,0.000]\n[G55:0.000,0.000,0.000]\n"
                    b"[G56:0.000,0.000,0.000]\n[G57:0.000,0.000,0.000]\n"
                    b"[G58:0.000,0.000,0.000]\n[G59:0.000,0.000,0.000]\n"
                    b"[G28:0.000,0.000,0.000]\n[G30:0.000,0.000,0.000]\n"
                    b"[G92:0.000,0.000,0.000]\n[TLO:0.000]\n[PRB:0.000,0.000,0.000:0]\nok\n"
                )
                continue
            count += 1
            received.append(line.decode())
            if cut_after is not None and count > cut_after:
                grbl.close()
                return
            reply = first_reply if (first_reply and count == 1) else b"ok\n"
            grbl.write(reply)


def _run_streamer(lines, clean: bool = False, **serve_kwargs):
    host, grbl = MemoryTransport.pair()
    received: list[str] = []
    threading.Thread(
        target=_serve, args=(grbl, received), kwargs=serve_kwargs, daemon=True
    ).start()
    box = {}
    thread = threading.Thread(
        target=lambda: box.setdefault(
            "r", CharacterCountingStreamer(host).run(lines, clean=clean)
        ),
        daemon=True,
    )
    thread.start()
    thread.join(10)
    host.close()
    return box.get("r"), received


def _wait(predicate, timeout=8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def _worker_with(transport, lines):
    """Connect, preflight and stream; return the worker and its events."""
    events: list[dict] = []
    worker = Worker(transport_factories={"mem": lambda params: transport}, emit=events.append)
    threading.Thread(target=worker.run, daemon=True).start()
    worker.submit({"cmd": "connect", "params": {"kind": "mem"}})
    assert _wait(lambda: worker.state == "connected")
    worker.submit({"cmd": "preflight", "params": {"lines": lines}})
    assert _wait(
        lambda: any(e["event"] == "preflight" and e["accepted"] for e in events)
    )
    worker.submit({"cmd": "stream", "params": {"lines": lines, "confirmed": True}})
    return worker, events


# --- bug 1: streamer must return after an error with lines still waiting ---


def test_streamer_returns_after_error_with_lines_still_waiting():
    lines = [f"G1 X{i} F100" for i in range(1, 60)]  # far more than 128 bytes
    result, _ = _run_streamer(lines, first_reply=b"error:20\n")
    assert result is not None, "streamer never returned after error:20"
    assert [e.code for e in result.errors] == [20]
    assert not result.completed
    assert result.sent < len(lines)  # nothing is sent after the error
    assert result.acked + len(result.errors) == result.sent


# --- bug 5: cleaning is optional, too-long lines are always reported -------


def test_comments_and_spaces_are_not_sent_when_cleaning_is_enabled():
    lines = ["G21", "(" + "x" * 138 + ")", "G1 X10 F100 ; rest of line", "G1 X20"]
    result, received = _run_streamer(lines, clean=True)
    assert result.completed and result.sent == 4
    assert received == ["G21", "", "G1X10F100", "G1X20"]


def test_source_lines_are_sent_verbatim_by_default():
    lines = ["G21", "( comment )", "G1 X10 F100 ; rest of line"]
    result, received = _run_streamer(lines)
    assert result.completed and result.sent == 3
    assert received == lines


def test_line_that_can_never_fit_is_reported():
    lines = ["G21", "G1X" + "1" * 140, "G1 X5"]
    result, _ = _run_streamer(lines)
    assert result is not None
    assert result.refused_line == 2
    assert not result.completed


def test_sanitize_line():
    assert sanitize_line("G1 X1.5  Y2 (move) ; note") == "G1X1.5Y2"
    assert sanitize_line("(only a comment)") == ""


def test_validate_job_lines_checks_the_text_that_will_be_sent():
    long_comment = "(" + "x" * 200 + ")"
    assert validate_job_lines(["G1 X1", long_comment], clean=True) == []
    # A long comment is accepted in default mode when it fits the buffer,
    # because GRBL ignores comments; only the raw serial buffer matters.
    assert validate_job_lines(["(" + "x" * 100 + ")"]) == []
    reasons = validate_job_lines(["G1X" + "1" * 90])
    assert any("line 1" in r and "error:11" in r for r in reasons)
    # A raw line that is long but whose useful text is short is refused
    # because of the serial buffer, not the 79-char GRBL limit.
    raw_long = "G1 X1 " + "(" + "y" * 120 + ")"
    reasons = validate_job_lines([raw_long])
    assert any("line 1" in r and "too long for the serial buffer" in r for r in reasons)


def test_worker_checks_raw_line_length_when_cleaning_is_off():
    host, grbl = MemoryTransport.pair()
    grbl.write(BANNER)
    threading.Thread(target=_serve, args=(grbl, []), daemon=True).start()
    events: list[dict] = []
    worker = Worker(
        transport_factories={"mem": lambda params: host}, emit=events.append
    )
    threading.Thread(target=worker.run, daemon=True).start()
    try:
        worker.submit({"cmd": "connect", "params": {"kind": "mem"}})
        assert _wait(lambda: worker.state == "connected")
        worker.submit(
            {
                "cmd": "preflight",
                "params": {"lines": ["(" + "x" * 200 + ")"]},
            }
        )
        assert _wait(
            lambda: any(e.get("code") == "invalid_job_lines" for e in events)
        )
    finally:
        worker.submit({"cmd": "shutdown"})
        host.close()


# --- bug 3: homed machine space is [-travel, 0] ------------------------------


def _homed(travel=300.0):
    return MachineLimits((travel, travel, 100.0), homing_enabled=True)


def test_homed_job_beyond_the_zero_side_is_refused():
    analysis = analyze(["G90", "G1 X0 F100", "G1 X250"])
    result = check_job(analysis, _homed(), work_offset=(-100.0, 0.0, 0.0))
    assert not result.accepted  # machine X reaches +150, outside -300..0
    assert any("X machine position" in r for r in result.reasons)


def test_homed_job_inside_machine_space_is_accepted():
    analysis = analyze(["G90", "G1 X0 F100", "G1 X200"])
    result = check_job(analysis, _homed(), work_offset=(-250.0, 0.0, 0.0))
    assert result.accepted  # machine X from -250 to -50


def test_homed_job_beyond_the_travel_side_is_refused():
    analysis = analyze(["G90", "G1 X0 F100", "G1 X200"])
    result = check_job(analysis, _homed(), work_offset=(-50.0, 0.0, 0.0))
    assert not result.accepted  # machine X from -50 to +150


def test_unhomed_machine_keeps_the_legacy_check_and_warns():
    limits = MachineLimits((300.0, 300.0, 100.0))
    result = check_job(analyze(["G90", "G1 X10 F100"]), limits, work_offset=ZERO)
    assert result.accepted
    assert any("$22" in w for w in result.warnings)


def test_machine_limits_read_the_homing_setting():
    values = {"130": 200.0, "131": 200.0, "132": 100.0, "22": 1.0}
    assert MachineLimits.from_settings(values).homing_enabled is True
    del values["22"]
    assert MachineLimits.from_settings(values).homing_enabled is False


# --- bug 4 / F7: work coordinate systems ------------------------------------


@pytest.mark.parametrize("code", ["G55", "G56", "G57", "G58", "G59"])
def test_switching_work_coordinate_system_is_checked_with_its_offset(code):
    # G54-G59 are supported: preflight uses the offset reported for the active
    # WCS (from $#). Here G55 has a large offset that pushes the move out.
    analysis = analyze(["G90", "G54", "G1 X0 F100", code, "G1 X10"])
    offsets = {name: ZERO for name in ("G54", "G55", "G56", "G57", "G58", "G59")}
    offsets[code] = (500.0, 0.0, 0.0)
    result = check_job(
        analysis,
        MachineLimits((300.0, 300.0, 100.0)),
        work_offset=ZERO,
        wcs_offsets=offsets,
    )
    assert not result.accepted
    assert any("X" in reason and code in reason for reason in result.reasons)


@pytest.mark.parametrize("code", ["G55", "G56", "G57", "G58", "G59"])
def test_switching_work_coordinate_system_is_accepted_when_in_bounds(code):
    analysis = analyze(["G90", "G54", "G1 X0 F100", code, "G1 X10"])
    offsets = {name: ZERO for name in ("G54", "G55", "G56", "G57", "G58", "G59")}
    result = check_job(
        analysis,
        MachineLimits((300.0, 300.0, 100.0)),
        work_offset=ZERO,
        wcs_offsets=offsets,
    )
    assert result.accepted


def test_non_g54_wcs_is_refused_when_its_offset_is_unknown():
    # Without $# offsets and no per-WCS status mapping, the offset for G55 is
    # unknown, so preflight must refuse rather than guess.
    analysis = analyze(["G90", "G55", "G1 X10 F100"])
    result = check_job(analysis, MachineLimits((300.0, 300.0, 100.0)), work_offset=ZERO)
    assert not result.accepted
    assert any("G55" in reason and "unavailable" in reason for reason in result.reasons)


@pytest.mark.parametrize("code", ["G59.1", "G59.2", "G59.3"])
def test_extended_work_coordinate_system_is_refused(code):
    analysis = analyze(["G90", code, "G1 X10 F100"])
    result = check_job(analysis, MachineLimits((300.0, 300.0, 100.0)), work_offset=ZERO)
    assert not result.accepted
    assert result.analysis is not None
    assert result.analysis.unsupported_motion


def test_g54_alone_is_still_accepted():
    analysis = analyze(["G90", "G54", "G1 X10 F100"])
    result = check_job(
        analysis, MachineLimits((300.0, 300.0, 100.0)), work_offset=ZERO
    )
    assert result.accepted


# --- bug 2: lost link --------------------------------------------------------


def test_worker_drops_a_lost_link_during_a_stream():
    host, grbl = MemoryTransport.pair()
    grbl.write(BANNER)
    received: list[str] = []
    threading.Thread(
        target=_serve, args=(grbl, received), kwargs={"cut_after": 10}, daemon=True
    ).start()
    lines = [f"G1 X{i} F100" for i in range(1, 40)]
    worker, events = _worker_with(host, lines)
    try:
        assert _wait(lambda: worker.state == "disconnected"), "worker still looks connected"
    finally:
        worker.stop()
    codes = [e.get("code") for e in events if e["event"] == "error"]
    assert "link_lost" in codes
    assert any(e["event"] == "disconnected" for e in events)
    done = [e for e in events if e["event"] == "stream_done"]
    assert done and done[-1]["completed"] is False


def test_worker_reports_stream_done_when_the_link_dies_mid_stream():
    """A link lost after a partial stream must still end with stream_done."""
    host, grbl = MemoryTransport.pair()
    grbl.write(BANNER)

    def unplug_after_first_line():
        buffer = b""
        while True:
            data = grbl.read()
            if data is None:
                return
            buffer += data
            while b"\n" in buffer:
                raw, _, buffer = buffer.partition(b"\n")
                if raw == b"$$":
                    grbl.write(b"$130=300\n$131=300\n$132=100\nok\n")
                elif raw == b"$G":
                    grbl.write(b"[GC:G0 G54 G17 G21 G90 G94 M0 M5 M9 T0 S0.0 F0.0]\nok\n")
                elif raw == b"$#":
                    grbl.write(
                        b"[G54:0.000,0.000,0.000]\n[G55:0.000,0.000,0.000]\n"
                        b"[G56:0.000,0.000,0.000]\n[G57:0.000,0.000,0.000]\n"
                        b"[G58:0.000,0.000,0.000]\n[G59:0.000,0.000,0.000]\n"
                        b"[G28:0.000,0.000,0.000]\n[G30:0.000,0.000,0.000]\n"
                        b"[G92:0.000,0.000,0.000]\n[TLO:0.000]\n[PRB:0.000,0.000,0.000:0]\nok\n"
                    )
                elif raw.startswith(b"G"):
                    grbl.close()  # cable pulled: the next write will raise
                    return
            while b"?" in buffer:
                buffer = buffer.replace(b"?", b"", 1)
                grbl.write(
                    b"<Idle|MPos:0.000,0.000,0.000|WCO:0.000,0.000,0.000>\n"
                )

    threading.Thread(target=unplug_after_first_line, daemon=True).start()
    lines = [f"G1 X{i} F100" for i in range(1, 40)]
    worker, events = _worker_with(host, lines)
    try:
        assert _wait(lambda: worker.state == "disconnected")
    finally:
        worker.stop()
    codes = [e.get("code") for e in events if e["event"] == "error"]
    assert "link_lost" in codes
    done = [e for e in events if e["event"] == "stream_done"]
    assert done and done[-1]["completed"] is False


def test_transport_error_is_a_connection_error():
    assert issubclass(TransportError, ConnectionError)


def test_serial_read_failure_closes_the_transport():
    class Unplugged:
        def read(self, _size):
            raise OSError("device disconnected")

    transport = SerialTransport("loop://")
    transport._serial = Unplugged()
    with pytest.raises(TransportError):
        transport.read()
    assert transport.is_closed


def test_socket_eof_marks_the_transport_closed():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]

    def run_server() -> None:
        conn, _ = server.accept()
        conn.sendall(BANNER)
        conn.close()

    threading.Thread(target=run_server, daemon=True).start()
    client = SocketTransport("127.0.0.1", port)
    try:
        client.open()
        assert client.read_line() == "Grbl 1.1h ['$' for help]"
        assert client.read_line() is None
        assert client.is_closed
    finally:
        client.close()
        server.close()
