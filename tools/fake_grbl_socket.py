"""Serve the pure-Python fake GRBL on a local TCP socket.

Virtual test tool only: it never opens a serial port and must not be used
with a real machine. Run it from the repository root, then connect the panel
with transport ``Socket`` and host/port ``127.0.0.1`` / ``23232``. Use
``--delay`` to pace both motion and responses when watching the 3D overlay.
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


def split_requests(data: bytes) -> list[tuple[bytes, bool]]:
    """Split a read into lines and immediate real-time bytes.

    The flag is True for newline-terminated lines, which are the requests
    paced by ``--delay``. Real-time bytes (``?``, ``!``, ``~``) must stay
    immediate, even when they share a TCP packet with G-code.
    """
    parts = data.split(b"\n")
    requests = [(part + b"\n", True) for part in parts[:-1]]
    if parts[-1]:
        requests.append((parts[-1], False))
    return requests


def handle_data(fake, conn, data: bytes, delay: float = 0.0) -> None:
    """Process one read chunk, applying motion one line at a time if delayed.

    Pacing only the outgoing acknowledgements would make the fake controller
    jump to the end of a whole TCP packet at once: the path would reveal
    gradually while the status marker stayed at the start, then jumped to the
    end. Feeding one line at a time keeps reported WPos in sync with progress.
    """
    if delay <= 0:
        out = fake.process(data)
        if out:
            conn.sendall(out)
        return
    for chunk, is_line in split_requests(data):
        if is_line:
            time.sleep(delay)
        out = fake.process(chunk)
        if out:
            conn.sendall(out)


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
                    handle_data(fake, conn, data, delay)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=23232)
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        metavar="SECONDS",
        help="seconds between fake motion lines, e.g. 0.05 to watch path progress",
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
