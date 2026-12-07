"""Worker tests: JSON protocol driven against the fake GRBL."""

import threading
import time

from freecad.cnc_control.core.connection import GrblConnection
from freecad.cnc_control.core.grbl_protocol import StatusReport
from freecad.cnc_control.core.transport import MemoryTransport
from freecad.cnc_control.core.worker import (
    Worker,
    decode_json_line,
    encode_json_line,
)
from freecad.cnc_control.testing.fake_grbl import FakeGrbl


class Backend:
    """Injects a memory-pair factory and serves the fake GRBL on the peer."""

    def __init__(self) -> None:
        self.peer = None
        self.fake = FakeGrbl()
        self.stop = threading.Event()
        self.thread = None

    def factory(self, _params):
        controller, client = MemoryTransport.pair()
        self.peer = controller
        self.start_fake()  # the banner must flow before connect() reads it
        return client

    def start_fake(self) -> None:
        self.thread = threading.Thread(
            target=self.fake.serve, args=(self.peer, self.stop), daemon=True
        )
        self.thread.start()

    def stop_fake(self) -> None:
        """Stop the fake AND wait for its death: a serve loop blocked in
        read() can still process one last submitted line, which would
        defeat the 'silent link' guarantee."""
        self.stop.set()
        if self.thread is not None:
            self.thread.join(timeout=1.0)
            self.thread = None

    def cleanup(self) -> None:
        self.stop.set()


class Session:
    """Worker running on its own thread, events collected in a list."""

    def __init__(self, factories) -> None:
        self.events = []
        self.worker = Worker(transport_factories=factories, emit=self.events.append)
        self.thread = threading.Thread(target=self.worker.run, daemon=True)
        self.thread.start()

    def submit(self, command: dict) -> None:
        self.worker.submit(command)

    def wait_event(self, name: str, timeout: float = 2.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            for event in self.events:
                if event.get("event") == name:
                    return event
            time.sleep(0.01)
        return None

    def shutdown(self) -> None:
        self.submit({"cmd": "shutdown"})
        self.thread.join(timeout=2.0)

    def approve(self, lines) -> None:
        """Run a preflight and wait for its result before streaming."""
        self.submit({"cmd": "preflight", "params": {"lines": lines}})
        event = self.wait_event("preflight")
        assert event is not None and event["accepted"] is True


def test_json_line_roundtrip():
    encoded = encode_json_line({"event": "connected", "version": "1.1h"})
    assert encoded.endswith(b"\n")
    assert decode_json_line(encoded.decode()) == {
        "event": "connected",
        "version": "1.1h",
    }


def test_connect_and_version():
    backend = Backend()
    session = Session({"memory": backend.factory})
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        event = session.wait_event("connected")
        assert event is not None
        assert event["version"] == "1.1h"
    finally:
        backend.cleanup()
        session.shutdown()


def test_unknown_transport():
    session = Session({})
    try:
        session.submit({"cmd": "connect", "params": {"kind": "nope"}})
        event = session.wait_event("error")
        assert event is not None
        assert event["code"] == "unknown_transport"
    finally:
        session.shutdown()


def test_send_and_response_ok():
    backend = Backend()
    session = Session({"memory": backend.factory})
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        session.wait_event("connected")
        session.submit({"cmd": "send", "params": {"line": "G0 X1"}})
        event = session.wait_event("response")
        assert event is not None
        assert event["kind"] == "ok"
    finally:
        backend.cleanup()
        session.shutdown()


def test_send_line_alias_for_gui_actions():
    backend = Backend()
    session = Session({"memory": backend.factory})
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        session.wait_event("connected")
        # GUI actions historically emitted this command name.
        session.submit({"cmd": "send_line", "params": {"line": "G0 X1"}})
        event = session.wait_event("response")
        assert event is not None
        assert event["kind"] == "ok"
        assert not any(e.get("code") == "unknown_command" for e in session.events)
    finally:
        backend.cleanup()
        session.shutdown()


def test_send_error_injected():
    backend = Backend()
    session = Session({"memory": backend.factory})
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        session.wait_event("connected")
        backend.fake.inject_error(33)
        session.submit({"cmd": "send", "params": {"line": "G0 X999999"}})
        event = session.wait_event("response")
        assert event is not None
        assert event["kind"] == "error"
        assert event["code"] == 33
    finally:
        backend.cleanup()
        session.shutdown()


def test_status_event():
    backend = Backend()
    session = Session({"memory": backend.factory})
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        session.wait_event("connected")
        session.submit({"cmd": "send", "params": {"line": "G0 X5 Y2"}})
        session.wait_event("response")
        backend.fake.set_work_offset((1.0, 2.0, 3.0))
        session.submit({"cmd": "status"})
        event = session.wait_event("status")
        assert event is not None
        assert event["state"] == "Run"
        assert event["mpos"] == [5.0, 2.0, 0.0]
        # The fake reports WCO, so the parser derives work coordinates.
        assert event["wpos"] == [4.0, 0.0, -3.0]
    finally:
        backend.cleanup()
        session.shutdown()


def test_stream_done():
    backend = Backend()
    session = Session({"memory": backend.factory})
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        session.wait_event("connected")
        session.approve(["G0 X1", "G0 Y2"])
        session.submit({"cmd": "stream", "params": {"confirmed": True, "lines": ["G0 X1", "G0 Y2"]}})
        event = session.wait_event("stream_done")
        assert event is not None
        assert event["sent"] == 2
        assert event["acked"] == 2
        assert event["completed"] is True
    finally:
        backend.cleanup()
        session.shutdown()


def test_stream_emits_progress_for_each_acked_line():
    backend = Backend()
    session = Session({"memory": backend.factory})
    lines = ["G0 X1", "G0 Y2", "G0 Z3"]
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        session.wait_event("connected")
        session.approve(lines)
        session.submit(
            {"cmd": "stream", "params": {"confirmed": True, "lines": lines}}
        )
        session.wait_event("stream_done")

        progress = [event for event in session.events if event.get("event") == "stream_progress"]
        assert [event["line"] for event in progress] == [1, 2, 3]
        assert [event["acked"] for event in progress] == [1, 2, 3]
        assert all(event["total"] == 3 for event in progress)
        assert all(event["check_mode"] is False for event in progress)

        sent = [event for event in session.events if event.get("event") == "stream_line"]
        assert [(event["line"], event["code"]) for event in sent] == [
            (1, "G0 X1"),
            (2, "G0 Y2"),
            (3, "G0 Z3"),
        ]
    finally:
        backend.cleanup()
        session.shutdown()


def test_stream_forwards_status_reports_to_the_gui(monkeypatch):
    backend = Backend()
    session = Session({"memory": backend.factory})
    lines = ["G0 X1", "G0 Y2"]
    original_stream = GrblConnection.stream

    def stream_with_status(self, lines, **kwargs):
        callback = kwargs.get("on_status")
        if callback is not None:
            callback(
                StatusReport(
                    state="Run", mpos=(1.0, 2.0, 0.0), wpos=(1.0, 2.0, 0.0)
                )
            )
        return original_stream(self, lines, **kwargs)

    monkeypatch.setattr(GrblConnection, "stream", stream_with_status)
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        session.wait_event("connected")
        session.approve(lines)
        session.submit(
            {"cmd": "stream", "params": {"confirmed": True, "lines": lines}}
        )
        session.wait_event("stream_done")

        statuses = [event for event in session.events if event.get("event") == "status"]
        assert any(event.get("wpos") == [1.0, 2.0, 0.0] for event in statuses)
    finally:
        backend.cleanup()
        session.shutdown()


def test_send_without_connection():
    session = Session({})
    try:
        session.submit({"cmd": "send", "params": {"line": "G0 X1"}})
        event = session.wait_event("error")
        assert event is not None
        assert event["code"] == "not_connected"
    finally:
        session.shutdown()


def test_unknown_command():
    session = Session({})
    try:
        session.submit({"cmd": "does_not_exist"})
        event = session.wait_event("error")
        assert event is not None
        assert event["code"] == "unknown_command"
    finally:
        session.shutdown()


def test_disconnect_and_shutdown_events():
    backend = Backend()
    session = Session({"memory": backend.factory})
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        session.wait_event("connected")
        session.submit({"cmd": "disconnect"})
        assert session.wait_event("disconnected") is not None
    finally:
        backend.cleanup()
        session.shutdown()
        assert session.wait_event("bye") is not None
        assert not session.thread.is_alive()


def test_cancel_stopped_stream():
    backend = Backend()
    session = Session({"memory": backend.factory})
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        assert session.wait_event("connected") is not None
        session.approve(["G0 X1", "G0 Y2"])
        backend.fake.silence_motion()  # no ack for motion lines, $$ still works
        session.submit({"cmd": "stream", "params": {"confirmed": True, "lines": ["G0 X1", "G0 Y2"]}})
        time.sleep(0.5)
        session.worker.cancel()
        event = session.wait_event("stream_done")
        assert event is not None
        assert event["cancelled"] is True
    finally:
        backend.cleanup()
        session.shutdown()


def test_send_timeout_event():
    backend = Backend()
    session = Session({"memory": backend.factory})
    try:
        session.submit({"cmd": "connect", "params": {"kind": "memory"}})
        assert session.wait_event("connected") is not None
        backend.stop_fake()
        session.submit({"cmd": "send", "params": {"line": "G0 X1", "timeout": 0.3}})
        event = session.wait_event("error")
        assert event is not None
        assert event["code"] == "response_timeout"
    finally:
        backend.cleanup()
        session.shutdown()
