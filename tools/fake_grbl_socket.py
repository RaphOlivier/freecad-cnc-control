"""Serve the pure-Python fake GRBL on a local TCP socket.

Virtual test tool only: it never opens a serial port and must not be used
with a real machine. Run it from the repository root, then connect the panel
with transport ``Socket`` and host/port ``127.0.0.1`` / ``23232``. Use
``--delay`` to pace both motion and responses when watching the 3D overlay.
"""

from __future__ import annotations

import argparse
import math
import re
import socket
import sys
import time
from pathlib import Path

if __package__ in (None, ""):  # direct invocation from the repository root
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from freecad.cnc_control.testing.fake_grbl import FakeGrbl

_AXIS_RE = re.compile(r"([XYZ])\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))", re.IGNORECASE)
_FEED_RE = re.compile(r"\bF\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))", re.IGNORECASE)
_MOTION_RE = re.compile(r"^G\s*([013])(?![0-9.])", re.IGNORECASE)
_DEFAULT_RAPID_MM_MIN = 3000.0


class FeedClock:
    """Approximate the duration of each G-code line from F and distance.

    Modal G/G0/G1 and F words are tracked across lines. G20 values are
    converted to millimetres; rapid moves use a fixed documented rate. Arcs
    are approximated by the chord between their endpoints, so this clock is
    for visual comparison with CAM simulation, not for cycle-time accuracy.
    """

    def __init__(
        self, rapid_mm_min: float = _DEFAULT_RAPID_MM_MIN, minimum: float = 0.0
    ) -> None:
        self.rapid = rapid_mm_min
        self.minimum = minimum
        self.position = (0.0, 0.0, 0.0)
        self.feed: float | None = None
        self.units = 1.0

    def seconds_for(self, data: bytes) -> float:
        """Return the simulated seconds to spend before applying ``data``."""
        text = data.decode(errors="replace").strip().upper()
        if "G21" in text:
            self.units = 1.0
        elif "G20" in text:
            self.units = 25.4
        motion = _MOTION_RE.match(text)
        found_feed = _FEED_RE.search(text)
        if found_feed is not None:
            self.feed = float(found_feed.group(1)) * self.units
        axes = {
            letter: float(value) * self.units
            for letter, value in _AXIS_RE.findall(text)
        }
        if motion is None or not axes:
            return self.minimum
        target = list(self.position)
        for index, letter in enumerate("XYZ"):
            if letter in axes:
                target[index] = axes[letter]
        distance = math.dist(self.position, target)
        self.position = tuple(target)
        rate = self.rapid if motion.group(1) == "0" else (self.feed or self.rapid)
        if rate <= 0:
            return self.minimum
        return max(self.minimum, distance / rate * 60.0)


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


def handle_data(fake, conn, data: bytes, delay: float = 0.0, clock=None) -> None:
    """Process one read chunk, applying motion one line at a time if paced.

    Pacing only the outgoing acknowledgements would make the fake controller
    jump to the end of a whole TCP packet at once: the path would reveal
    gradually while the status marker stayed at the start, then jumped to the
    end. Feeding one line at a time keeps reported WPos in sync with progress.
    A ``FeedClock`` replaces the fixed delay with G-code feed-based timing.
    """
    if delay <= 0 and clock is None:
        out = fake.process(data)
        if out:
            conn.sendall(out)
        return
    for chunk, is_line in split_requests(data):
        if is_line:
            time.sleep(clock.seconds_for(chunk) if clock is not None else delay)
        out = fake.process(chunk)
        if out:
            conn.sendall(out)


def serve(host: str, port: int, delay: float = 0.0, clock=None) -> None:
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
                    handle_data(fake, conn, data, delay, clock)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=23232)
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        metavar="SECONDS",
        help="fixed seconds per line, or a minimum floor with --feed-clock",
    )
    parser.add_argument(
        "--feed-clock",
        action="store_true",
        help="pace motion from G-code feeds F and distances instead of --delay",
    )
    parser.add_argument(
        "--rapid",
        type=float,
        default=_DEFAULT_RAPID_MM_MIN,
        metavar="MM_PER_MIN",
        help="rapid rate used by --feed-clock (default: 3000)",
    )
    args = parser.parse_args()
    if args.delay < 0 or args.rapid <= 0:
        parser.error("--delay must be zero or positive and --rapid positive")
    clock = (
        FeedClock(rapid_mm_min=args.rapid, minimum=args.delay)
        if args.feed_clock
        else None
    )
    try:
        serve(args.host, args.port, args.delay, clock)
    except KeyboardInterrupt:
        print("Fake GRBL stopped", flush=True)


if __name__ == "__main__":
    main()
