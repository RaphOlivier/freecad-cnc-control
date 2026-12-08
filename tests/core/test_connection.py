"""GrblConnection tests against the fake GRBL over the in-memory transport."""

import threading

from freecad.cnc_control.core.connection import GrblConnection
from freecad.cnc_control.core.grbl_protocol import Alarm, Error, Ok, StatusReport
from freecad.cnc_control.core.transport import MemoryTransport
from freecad.cnc_control.testing.fake_grbl import FakeGrbl


class Conversation:
    """Fake GRBL served on one end of a memory pair."""

    def __init__(self) -> None:
        controller, client = MemoryTransport.pair()
        self.controller = controller
        self.client = client
        self.fake = FakeGrbl()
        self.stop = threading.Event()
        threading.Thread(
            target=self.fake.serve, args=(controller, self.stop), daemon=True
        ).start()

    def connect(self) -> GrblConnection:
        connection = GrblConnection(self.client)
        connection.connect()
        return connection

    def cleanup(self) -> None:
        self.stop.set()


def test_connect_reads_version():
    conv = Conversation()
    try:
        connection = conv.connect()
        assert connection.version == "1.1h"
    finally:
        conv.cleanup()


def test_send_line_ok():
    conv = Conversation()
    try:
        connection = conv.connect()
        assert isinstance(connection.send_line("G0 X1"), Ok)
    finally:
        conv.cleanup()


def test_send_line_error():
    conv = Conversation()
    try:
        connection = conv.connect()
        conv.fake.inject_error(33)
        result = connection.send_line("G0 X999999")
        assert isinstance(result, Error)
        assert result.code == 33
    finally:
        conv.cleanup()


def test_send_line_alarm():
    conv = Conversation()
    try:
        connection = conv.connect()
        conv.fake.inject_alarm(2)
        result = connection.send_line("G0 X1")
        assert isinstance(result, Alarm)
        assert result.code == 2
    finally:
        conv.cleanup()


def test_poll_status_idle():
    conv = Conversation()
    try:
        connection = conv.connect()
        status = connection.poll_status()
        assert isinstance(status, StatusReport)
        assert status.state == "Idle"
        assert status.mpos == (0.0, 0.0, 0.0)
        assert connection.last_status is status
    finally:
        conv.cleanup()


def test_poll_status_after_motion():
    conv = Conversation()
    try:
        connection = conv.connect()
        connection.send_line("G0 X5 Y7")
        status = connection.poll_status()
        assert status.state == "Run"
        assert status.mpos == (5.0, 7.0, 0.0)
    finally:
        conv.cleanup()


def test_stream_over_connection():
    conv = Conversation()
    try:
        connection = conv.connect()
        result = connection.stream(["G0 X1", "G0 Y2", "G0 Z3"])
        assert result.completed
        assert result.acked == 3
    finally:
        conv.cleanup()


def test_read_settings_from_dollar_dollar():
    conv = Conversation()
    try:
        connection = conv.connect()
        settings = connection.read_settings()
        assert settings["130"] == 200.0
        assert settings["100"] == 250.0
    finally:
        conv.cleanup()


def test_work_offset_comes_from_the_status_report():
    conv = Conversation()
    try:
        conv.fake.set_work_offset((190.0, -5.0, 0.0))
        connection = conv.connect()
        assert connection.work_offset() == (190.0, -5.0, 0.0)
    finally:
        conv.cleanup()


def test_poll_status_reuses_last_wco_when_omitted():
    """GRBL omits WCO intermittently; keep last known WCO (cncjs/UGS behavior)."""

    class ScriptedTransport:
        def __init__(self, lines):
            self._lines = list(lines)
            self.written = []

        def open(self):
            return None

        def close(self):
            return None

        @property
        def is_closed(self):
            return False

        def write(self, data):
            self.written.append(data)

        def read_line(self, timeout=None):
            if not self._lines:
                return None
            return self._lines.pop(0)

    t = ScriptedTransport(
        [
            "<Idle|MPos:1.000,2.000,3.000|FS:0,0|WCO:10.000,20.000,30.000>",
            "<Idle|MPos:5.000,6.000,7.000|FS:0,0>",
        ]
    )
    connection = GrblConnection(t)
    first = connection.poll_status()
    assert first.wco == (10.0, 20.0, 30.0)
    assert first.wpos == (-9.0, -18.0, -27.0)

    second = connection.poll_status()
    assert second.mpos == (5.0, 6.0, 7.0)
    assert second.wco == (10.0, 20.0, 30.0)
    assert second.wpos == (-5.0, -14.0, -23.0)


def test_close():
    conv = Conversation()
    try:
        connection = conv.connect()
        connection.close()
        assert conv.client.is_closed
    finally:
        conv.cleanup()


def test_connect_on_closed_transport_raises():
    _controller, client = MemoryTransport.pair()
    client.close()
    connection = GrblConnection(client)
    try:
        connection.connect()
        raised = False
    except ConnectionError:
        raised = True
    assert raised


def test_send_line_timeout_on_silent_link():
    _controller, client = MemoryTransport.pair()  # no server: never answers
    connection = GrblConnection(client)
    try:
        connection.send_line("G0 X1", timeout=0.2)
        raised = False
    except TimeoutError:
        raised = True
    assert raised


def test_poll_status_timeout_on_silent_link():
    _controller, client = MemoryTransport.pair()
    connection = GrblConnection(client)
    try:
        connection.poll_status(timeout=0.2)
        raised = False
    except TimeoutError:
        raised = True
    assert raised
