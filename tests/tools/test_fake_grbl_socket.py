"""Offline tests for the fake GRBL socket tool (no socket is opened)."""

import importlib.util
import socket
import subprocess
import sys
from pathlib import Path

from freecad.cnc_control.core.job_time import DEFAULT_RAPID_MM_MIN, estimate_program
from freecad.cnc_control.testing.fake_grbl import DEFAULT_SETTINGS, FakeGrbl
from freecad.cnc_control.testing.fake_grbl_control import apply_command

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "fake_grbl_socket.py"


def load_tool():
    """Load the script as a module without opening a listening socket."""
    spec = importlib.util.spec_from_file_location("fake_grbl_socket_tool", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    # Dataclasses resolve annotations through sys.modules; register first.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Controller:
    """Minimal stand-in recording the chunks fed to the fake controller."""

    def __init__(self) -> None:
        self.chunks: list[bytes] = []

    def process(self, data: bytes) -> bytes:
        self.chunks.append(data)
        return b"ok\r\n" * data.count(b"\n")


class Recorder:
    """Minimal stand-in for a connected socket, with status snapshots."""

    def __init__(self, fake=None) -> None:
        self.sent: list[bytes] = []
        self.statuses: list[str] = []
        self.fake = fake

    def sendall(self, data: bytes) -> None:
        self.sent.append(data)
        if self.fake is not None:
            self.statuses.append(self.fake._status())


def test_chunk_is_processed_at_once_by_default(monkeypatch):
    tool = load_tool()
    sleeps: list[float] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    fake = Controller()
    conn = Recorder()

    tool.handle_data(fake, conn, b"G0 X1\nG0 Y2\n")

    assert fake.chunks == [b"G0 X1\nG0 Y2\n"]
    assert conn.sent == [b"ok\r\nok\r\n"]
    assert sleeps == []


def test_delay_applies_motion_one_line_at_a_time(monkeypatch):
    tool = load_tool()
    sleeps: list[float] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    fake = FakeGrbl()
    conn = Recorder(fake)

    tool.handle_data(fake, conn, b"G0 X1\nG0 Y2\n", 0.05)

    assert sleeps == [0.05, 0.05]
    assert conn.sent == [b"ok\r\n", b"ok\r\n"]
    assert "MPos:1.000,0.000" in conn.statuses[0]
    assert "MPos:1.000,2.000" in conn.statuses[1]


def test_error_at_hits_the_requested_program_line():
    tool = load_tool()
    fake = FakeGrbl()
    conn = Recorder(fake)
    state = {"count": 0, "injected": False}

    tool.handle_data(
        fake,
        conn,
        b"(comment)\nG21\nG0 X1\nG0 Y2\nG0 X3\n",
        error_at=3,
        state=state,
    )

    # The comment is not counted: G21, G0 X1 and G0 Y2 are lines 1-3.
    assert conn.sent == [
        b"ok\r\n",
        b"ok\r\n",
        b"ok\r\n",
        b"error:20\r\n",
        b"ok\r\n",
    ]


def test_realtime_bytes_are_not_delayed(monkeypatch):
    tool = load_tool()
    sleeps: list[float] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    fake = FakeGrbl()
    conn = Recorder(fake)

    tool.handle_data(fake, conn, b"G0 X1\n?", 0.05)

    assert tool.split_requests(b"G0 X1\n?") == [(b"G0 X1\n", True), (b"?", False)]
    assert sleeps == [0.05]
    assert len(conn.sent) == 2  # the ok and the status report
    assert "MPos:" in conn.sent[1].decode()


def test_feed_clock_uses_distance_and_modal_feed(monkeypatch):
    tool = load_tool()
    clock = tool.FeedClock(minimum=0.0)
    sleeps: list[float] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    fake = FakeGrbl()
    conn = Recorder(fake)

    tool.handle_data(
        fake,
        conn,
        b"G21\nG1 X10 F600\nG1 X10\nG0 Z10\n",
        clock=clock,
    )

    # 10 mm at 600 mm/min is 1 s (50 samples); 10 mm rapid at 500 is 1.2 s
    # (60 samples), matching the fake GRBL's $110-$112 settings.
    assert sleeps == [0.0] + [0.02] * 50 + [0.0] + [0.02] * 60
    assert abs(sum(sleeps) - 2.2) < 1e-9
    assert conn.sent == [b"ok\r\n"] * 4


def test_default_rapid_matches_the_fake_controller_settings():
    assert DEFAULT_RAPID_MM_MIN == float(DEFAULT_SETTINGS["110"])
    assert DEFAULT_RAPID_MM_MIN == float(DEFAULT_SETTINGS["111"])
    assert DEFAULT_RAPID_MM_MIN == float(DEFAULT_SETTINGS["112"])


def test_pacing_matches_the_job_time_estimate(monkeypatch):
    tool = load_tool()
    sleeps: list[float] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    lines = [
        "G21",
        "G90",
        "G0 X10 Y10",
        "G2 X20 Y10 I5 J0 F600",
        "G1 X30 F300",
        "G4 P0.25",
    ]

    tool.handle_data(
        FakeGrbl(), Recorder(), ("\n".join(lines) + "\n").encode(), clock=tool.FeedClock()
    )

    assert abs(sum(sleeps) - estimate_program(lines).total_seconds) < 1e-9


def test_feed_clock_converts_inches_and_applies_a_floor():
    tool = load_tool()
    clock = tool.FeedClock(minimum=0.01)

    assert clock.seconds_for(b"G20\n") == 0.01
    # 1 inch at 60 inch/min is one second, with a 10 ms floor.
    assert clock.seconds_for(b"G1 X1 F60\n") == 1.0
    assert clock.seconds_for(b"G1 F60\n") == 0.01  # no axis word, no motion


def test_feed_clock_sends_interpolated_positions(monkeypatch):
    tool = load_tool()
    clock = tool.FeedClock(minimum=0.0)
    sleeps: list[float] = []
    statuses: list[str] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    fake = FakeGrbl()
    conn = Recorder(fake)

    tool.handle_data(
        fake, conn, b"G1 X10 F600\n", clock=clock, poll=lambda: statuses.append(fake._status())
    )

    assert len(sleeps) == 50
    assert all("MPos:" in status for status in statuses)
    assert any("MPos:5.000," in status for status in statuses)
    assert conn.sent == [b"ok\r\n"]  # the ack still marks the end of the move


def test_feed_hold_pauses_the_pace_until_resume(monkeypatch):
    tool = load_tool()
    sleeps: list[float] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    fake = FakeGrbl()
    conn = Recorder(fake)
    events = iter([b"!", b"~"])
    observed: list[str] = []

    def poll():
        data = next(events, b"")
        if data:
            fake.process(data)
        observed.append(fake.state)

    tool.handle_data(fake, conn, b"G1 X10 F600\n", clock=tool.FeedClock(), poll=poll)

    assert "Hold" in observed  # the hold is visible while the pace is paused
    assert fake.state == "Run"  # resume restores motion, the line still owns the ack
    assert len(sleeps) > 50  # held slices add extra waits
    assert conn.sent == [b"ok\r\n"]


def test_soft_reset_drops_the_remaining_buffered_lines(monkeypatch):
    tool = load_tool()
    clock = tool.FeedClock()
    sleeps: list[float] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    fake = FakeGrbl()
    conn = Recorder(fake)

    def poll():
        if fake.resets == 0:
            fake.process(b"\x18")

    tool.handle_data(
        fake, conn, b"G1 X10 F600\nG1 X20 F600\n", clock=clock, poll=poll
    )

    assert fake.resets == 1
    assert conn.sent == []  # the reset drops both lines before their ack
    assert clock.elapsed == 0.0  # modal state restored like GRBL's soft reset


def test_out_of_band_estop_halts_pacing_before_the_next_ack(monkeypatch):
    tool = load_tool()
    sleeps: list[float] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    fake = FakeGrbl()
    conn = Recorder(fake)

    def poll():
        if not fake.pacing_stopped:
            apply_command(fake, "ESTOP")

    tool.handle_data(
        fake,
        conn,
        b"G1 X10 F600\nG1 X20 F600\n",
        clock=tool.FeedClock(),
        poll=poll,
    )

    assert fake.state == "Alarm"
    assert fake.pacing_stopped is True
    assert conn.sent == []  # neither line is acknowledged after an E-stop
    assert sleeps  # the E-stop arrived during a paced move


def test_poll_realtime_answers_status_during_a_paced_move():
    tool = load_tool()
    fake = FakeGrbl()
    server, client = socket.socketpair()
    pending = bytearray()
    try:
        client.sendall(b"?G1 X1\n")
        tool.poll_realtime(server, fake, pending)

        assert client.recv(4096).decode().startswith("<Idle|MPos:0.000")
        assert bytes(pending) == b"G1 X1\n"
    finally:
        server.close()
        client.close()


def test_cli_exposes_feed_clock_options():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    assert "--delay" in result.stdout
    assert "--feed-clock" in result.stdout
    assert "--rapid" in result.stdout
    assert "--error-at" in result.stdout
    assert "--control-port" in result.stdout
