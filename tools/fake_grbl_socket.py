"""Serve the pure-Python fake GRBL on a local TCP socket.

Virtual test tool only: it never opens a serial port and must not be used
with a real machine. Run it from the repository root, then connect the panel
with transport ``Socket`` and host/port ``127.0.0.1`` / ``23232``. Use
``--delay`` to pace responses when watching the 3D path progress.
"""

from __future__ import annotations

import argparse
import socket
import sys
import time
from pathlib import Path

if __package__ in (None, ""):  # direct invocation from the repository root
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from freecad.cnc_control.testing.fake_grbl import FakeGrbl


def send_responses(conn, data: bytes, delay: float = 0.0) -> None:
    """Send responses, optionally one line at a time with a pacing delay.

    The default sends one chunk, which is what automated tests expect. A
    positive ``delay`` makes a manual run slow enough to watch the path
    overlay reveal one segment per acknowledged line.
    """
    if delay <= 0:
        conn.sendall(data)
        return
    parts = data.split(b"\r\n")
    for part in parts[:-1]:
        time.sleep(delay)
        conn.sendall(part + b"\r\n")
    if parts[-1]:
        time.sleep(delay)
        conn.sendall(parts[-1])


def serve(host: str, port: int, delay: float = 0.0) -> None:
    """Accept local connections until interrupted with Ctrl+C."""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    with server:
        server.bind((host, port))
        server.listen(1)
        actual_port = server.getsockname()[1]
        print(f"Fake GRBL listening on {host}:{actual_port} (Ctrl+C to stop)", flush=True)
        while True:
            conn, _ = server.accept()
            with conn:
                fake = FakeGrbl()
                conn.sendall(fake.banner)
                while True:
                    data = conn.recv(4096)
                    if not data:
                        break
                    out = fake.process(data)
                    if out:
                        send_responses(conn, out, delay)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=23232)
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        metavar="SECONDS",
        help="seconds between fake responses, e.g. 0.05 to watch path progress",
    )
    args = parser.parse_args()
    if args.delay < 0:
        parser.error("--delay must be zero or positive")
    try:
        serve(args.host, args.port, args.delay)
    except KeyboardInterrupt:
        print("Fake GRBL stopped", flush=True)


if __name__ == "__main__":
    main()
