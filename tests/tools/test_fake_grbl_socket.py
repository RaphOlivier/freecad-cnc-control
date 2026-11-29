"""Offline tests for the fake GRBL socket tool (no socket is opened)."""

import importlib.util
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "fake_grbl_socket.py"


def load_tool():
    """Load the script as a module without opening a listening socket."""
    spec = importlib.util.spec_from_file_location("fake_grbl_socket_tool", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Recorder:
    """Minimal stand-in for a connected socket."""

    def __init__(self) -> None:
        self.sent: list[bytes] = []

    def sendall(self, data: bytes) -> None:
        self.sent.append(data)


def test_responses_are_sent_in_one_chunk_by_default(monkeypatch):
    tool = load_tool()
    sleeps: list[float] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    conn = Recorder()

    tool.send_responses(conn, b"ok\r\nok\r\n")

    assert conn.sent == [b"ok\r\nok\r\n"]
    assert sleeps == []


def test_delay_paces_each_response(monkeypatch):
    tool = load_tool()
    sleeps: list[float] = []
    monkeypatch.setattr(tool.time, "sleep", sleeps.append)
    conn = Recorder()

    tool.send_responses(conn, b"ok\r\nok\r\nok\r\n", 0.05)

    assert conn.sent == [b"ok\r\n"] * 3
    assert sleeps == [0.05] * 3


def test_cli_exposes_delay_option():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    assert "--delay" in result.stdout
