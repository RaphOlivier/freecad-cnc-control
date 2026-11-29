"""Offline tests for the fake GRBL socket tool (no socket is opened)."""

import importlib.util
import subprocess
import sys
from pathlib import Path

from freecad.cnc_control.testing.fake_grbl import FakeGrbl

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "fake_grbl_socket.py"


def load_tool():
    """Load the script as a module without opening a listening socket."""
    spec = importlib.util.spec_from_file_location("fake_grbl_socket_tool", SCRIPT)
    module = importlib.util.module_from_spec(spec)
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

    assert sleeps == [0.0, 1.0, 0.0, 0.2]
    assert conn.sent == [b"ok\r\n"] * 4


def test_feed_clock_converts_inches_and_applies_a_floor():
    tool = load_tool()
    clock = tool.FeedClock(minimum=0.01)

    assert clock.seconds_for(b"G20\n") == 0.01
    # 1 inch at 60 inch/min is one second, with a 10 ms floor.
    assert clock.seconds_for(b"G1 X1 F60\n") == 1.0
    assert clock.seconds_for(b"G1 F60\n") == 0.01  # no axis word, no motion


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
