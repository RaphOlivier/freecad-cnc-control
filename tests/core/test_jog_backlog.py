"""No jog step may reach GRBL after the operator released the button (audit 2, F1)."""

import threading
import time

from freecad.cnc_control.core.transport import MemoryTransport
from freecad.cnc_control.core.worker import Worker

JOG_CANCEL = 0x85
SLOW_OK_SECONDS = 0.4  # one jog step takes a while: its ok arrives late


def test_no_jog_line_reaches_grbl_after_release():
    host, grbl = MemoryTransport.pair()
    started = time.monotonic()
    timeline: list[tuple[float, str]] = []  # what the (fake) controller saw

    def controller() -> None:
        grbl.write(b"Grbl 1.1h ['$' for help]\r\n")
        line = b""
        while True:
            data = grbl.read()
            if data is None:
                return
            for byte in data:
                char = bytes([byte])
                if char == b"?":
                    grbl.write(
                        b"<Idle|MPos:0.000,0.000,0.000|WCO:0.000,0.000,0.000>\n"
                    )
                elif byte == JOG_CANCEL:
                    timeline.append((time.monotonic() - started, "cancel"))
                elif char == b"\n":
                    text, line = line.decode().strip(), b""
                    if text.startswith("$J="):
                        timeline.append((time.monotonic() - started, "jog"))
                        # The step takes a while, but the controller keeps reading
                        # its serial port: a late ok must not delay seeing 0x85.
                        threading.Timer(SLOW_OK_SECONDS, grbl.write, [b"ok\n"]).start()
                    elif text:
                        grbl.write(b"ok\n")
                else:
                    line += char

    threading.Thread(target=controller, daemon=True).start()
    worker = Worker(transport_factories={"mem": lambda params: host}, emit=lambda event: None)
    threading.Thread(target=worker.run, daemon=True).start()
    try:
        worker.submit({"cmd": "connect", "params": {"kind": "mem"}})
        deadline = time.monotonic() + 5
        while worker.state != "connected" and time.monotonic() < deadline:
            time.sleep(0.02)
        assert worker.state == "connected"

        started = time.monotonic()
        for _ in range(8):  # the operator holds the button: one tick every 150 ms
            worker.submit(
                {"cmd": "jog", "params": {"axis": "X", "distance": 5.0, "feed": 300.0}}
            )
            time.sleep(0.15)
        released = time.monotonic() - started
        worker.submit({"cmd": "realtime", "params": {"command": "jog_cancel"}})
        time.sleep(4.0)  # let any backlog drain
    finally:
        worker.stop()

    jogs_after_release = [t for t, kind in timeline if kind == "jog" and t > released + 0.05]
    assert not jogs_after_release, (
        f"{len(jogs_after_release)} jog step(s) were sent after the button was released"
    )
    cancels = [t for t, kind in timeline if kind == "cancel"]
    assert cancels and cancels[0] - released < 0.25, "0x85 must reach GRBL within 250 ms"
