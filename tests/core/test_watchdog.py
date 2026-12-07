"""The GUI watchdog must feed-hold a running job when the heartbeat stops (audit F6)."""

import threading
import time

from freecad.cnc_control.core.transport import MemoryTransport
from freecad.cnc_control.core.worker import Worker

LINE_SECONDS = 0.25  # each G-code line "takes" this long to be acknowledged


class _Rig:
    """Worker + tiny fake GRBL that records the real-time hold byte."""

    def __init__(self, interval: float) -> None:
        host, grbl = MemoryTransport.pair()
        self.holds: list[float] = []
        self.events: list[dict] = []
        self._start = time.monotonic()
        threading.Thread(target=self._controller, args=(grbl,), daemon=True).start()
        self.worker = Worker(
            transport_factories={"mem": lambda params: host}, emit=self.events.append
        )
        self.worker._heartbeat_interval = interval
        threading.Thread(target=self.worker.run, daemon=True).start()

    def _controller(self, grbl) -> None:
        grbl.write(b"Grbl 1.1h ['$' for help]\r\n")
        line = b""
        while True:
            data = grbl.read()
            if data is None:
                return
            for byte in data:
                char = bytes([byte])
                if char == b"?":
                    grbl.write(b"<Run|MPos:0.000,0.000,0.000|WCO:0.000,0.000,0.000>\n")
                elif char == b"!":
                    self.holds.append(time.monotonic() - self._start)
                elif char == b"\n":
                    text, line = line.decode().strip(), b""
                    if text == "$$":
                        grbl.write(b"$130=300\n$131=300\n$132=100\nok\n")
                    elif text == "$G":
                        grbl.write(b"[GC:G0 G54 G17 G21 G90 G94 M0 M5 M9 T0 S0.0 F0.0]\nok\n")
                    elif text == "$#":
                        grbl.write(
                            b"[G54:0.000,0.000,0.000]\n[G55:0.000,0.000,0.000]\n"
                            b"[G56:0.000,0.000,0.000]\n[G57:0.000,0.000,0.000]\n"
                            b"[G58:0.000,0.000,0.000]\n[G59:0.000,0.000,0.000]\n"
                            b"[G28:0.000,0.000,0.000]\n[G30:0.000,0.000,0.000]\n"
                            b"[G92:0.000,0.000,0.000]\n[TLO:0.000]\n[PRB:0.000,0.000,0.000:0]\nok\n"
                        )
                    elif text.startswith("$") or not text:
                        grbl.write(b"ok\n")
                    else:
                        threading.Timer(LINE_SECONDS, grbl.write, [b"ok\n"]).start()
                else:
                    line += char

    def wait(self, predicate, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.02)
        return False

    def start_stream(self, count: int = 40) -> None:
        lines = [f"G1 X{i} F100" for i in range(1, count + 1)]
        self.worker.submit({"cmd": "connect", "params": {"kind": "mem"}})
        assert self.wait(lambda: self.worker.state == "connected", 5)
        self.worker.submit({"cmd": "preflight", "params": {"lines": lines}})
        assert self.wait(
            lambda: any(e["event"] == "preflight" and e["accepted"] for e in self.events), 5
        )
        self.worker.submit({"cmd": "stream", "params": {"lines": lines, "confirmed": True}})
        assert self.wait(lambda: self.worker.state == "streaming", 5)

    def stop(self) -> None:
        self.worker.cancel()
        self.worker.stop()


def test_watchdog_holds_the_machine_when_heartbeats_stop():
    rig = _Rig(interval=0.6)
    try:
        rig.start_stream()
        assert rig.wait(lambda: rig.holds, 4.0), "no feed hold although the UI went silent"
        assert rig.wait(
            lambda: any(e["event"] == "watchdog_hold" for e in rig.events), 1.0
        )
        time.sleep(1.0)
        assert len(rig.holds) == 1, "the hold must be sent once, not repeated"
    finally:
        rig.stop()


def test_watchdog_stays_quiet_while_heartbeats_keep_arriving():
    rig = _Rig(interval=0.6)
    try:
        rig.start_stream()
        end = time.monotonic() + 2.5  # four times the interval
        while time.monotonic() < end:
            rig.worker.submit({"cmd": "heartbeat"})
            time.sleep(0.1)
        assert rig.holds == []
        assert not any(e["event"] == "watchdog_hold" for e in rig.events)
    finally:
        rig.stop()


def test_heartbeat_is_recorded_immediately_not_queued_behind_the_stream():
    worker = Worker(transport_factories={}, emit=lambda event: None)
    # An old, fixed timestamp: comparing two monotonic readings taken a few
    # milliseconds apart is not reliable on Windows (about 15 ms resolution).
    worker._last_heartbeat = -1.0
    worker.submit({"cmd": "heartbeat"})
    assert worker._commands.qsize() == 0
    assert worker._last_heartbeat > -1.0
