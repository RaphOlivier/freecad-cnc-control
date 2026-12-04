"""Serve the pure-Python fake GRBL on local TCP sockets.

Virtual test tool only: it never opens a serial port and must not be used
with a real machine. Run it from the repository root, then connect the panel
with transport ``Socket`` and host/port ``127.0.0.1`` / ``23232``. A second
local socket (``23233`` by default) accepts short out-of-band commands such as
``ESTOP``, ``ZERO`` and ``POWER_OFF`` from the Fake GRBL Control dock; those
simulate operator actions without going through the G-code stream. Use
``--feed-clock`` to pace motion from the G-code's feed words, with the same
core estimator that supplies the panel's total-time display. ``--error-at N``
answers the Nth G-code line with ``error:20`` to exercise the streamer's error
path without a controller. Comments and settings are not counted, whether the
panel strips comments or sends them verbatim.
"""

from __future__ import annotations

import argparse
import select
import socket
import sys
import time
from pathlib import Path

if __package__ in (None, ""):  # direct invocation from the repository root
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from freecad.cnc_control.core.job_time import DEFAULT_RAPID_MM_MIN
from freecad.cnc_control.core.job_time import JobClock as FeedClock
from freecad.cnc_control.testing.fake_grbl import REALTIME_BYTES, FakeGrbl
from freecad.cnc_control.testing.fake_grbl_control import (
    DEFAULT_CONTROL_PORT,
    FakeGrblControlServer,
)


def split_requests(data: bytes) -> list[tuple[bytes, bool]]:
    """Split a read into lines and immediate real-time bytes.

    Real-time bytes are emitted immediately, in order, so a soft reset inside a
    buffered TCP chunk stops the following G-code lines. Newline-terminated
    chunks are flagged as lines (paced by --delay / --feed-clock).
    """
    requests: list[tuple[bytes, bool]] = []
    line = bytearray()
    for byte in data:
        if byte in REALTIME_BYTES:
            if line:
                requests.append((bytes(line), False))
                line.clear()
            requests.append((bytes([byte]), False))
            continue
        line.append(byte)
        if byte == 10:  # \n
            requests.append((bytes(line), True))
            line.clear()
    if line:
        requests.append((bytes(line), False))
    return requests


_POLL_INTERVAL = 0.02


class _PowerOffRequested(Exception):
    """Raised by the control poll so the data server can close its socket."""


def _pacing_stopped(fake) -> bool:
    """True after an emulator E-stop halted the simulated motion."""
    return bool(getattr(fake, "pacing_stopped", False))


def _maybe_inject_error(fake, chunk: bytes, is_line: bool, error_at: int | None,
                        state: dict) -> None:
    """Answer one chosen G-code line with error:20 (virtual test tool only).

    Settings (``$$``, ``$C``), comments and empty lines are not counted, so
    the number is the same whether or not the panel cleans the G-code.
    """
    if error_at is None or not is_line:
        return
    text = chunk.decode(errors="replace").strip()
    if (
        not text
        or text.startswith(("$", "(", ";"))
        or state["injected"]
    ):
        return
    state["count"] += 1
    if state["count"] == error_at:
        fake.inject_error(20)
        state["injected"] = True


def poll_realtime(conn, fake, pending: bytearray) -> None:
    """Answer real-time bytes that arrive while a move is being paced."""
    ready, _, _ = select.select([conn], [], [], 0)
    if not ready:
        return
    try:
        data = conn.recv(4096)
    except (BlockingIOError, OSError):
        return
    if not data:
        return
    immediate = bytes(byte for byte in data if byte in REALTIME_BYTES)
    if immediate:
        out = fake.process(immediate)
        if out:
            conn.sendall(out)
    pending.extend(byte for byte in data if byte not in REALTIME_BYTES)


def _sleep_with_poll(seconds: float, poll=None) -> None:
    """Sleep in short slices so hold/reset bytes stay responsive."""
    if poll is None:
        time.sleep(seconds)
        return
    remaining = max(seconds, 0.0)
    while remaining > _POLL_INTERVAL:
        time.sleep(_POLL_INTERVAL)
        if poll is not None:
            poll()
        remaining -= _POLL_INTERVAL
    time.sleep(remaining)  # one call even for a zero-length line
    if poll is not None:
        poll()


def _wait_until_running(fake, poll=None, resets: int | None = None) -> bool:
    """Pause the pace while the controller is held; stop if it was reset."""
    while getattr(fake, "state", "Idle") == "Hold":
        if resets is not None and getattr(fake, "resets", 0) != resets:
            return False
        if poll is not None:
            poll()
        time.sleep(_POLL_INTERVAL)
    return resets is None or getattr(fake, "resets", 0) == resets


def handle_data(fake, conn, data: bytes, delay: float = 0.0, clock=None,
                poll=None, error_at: int | None = None, state: dict | None = None) -> None:
    """Process one read chunk, applying motion one line at a time if paced.

    With ``--feed-clock`` each move is sampled at 50 Hz: status queries made
    during the move are answered with interpolated positions, while the line's
    ``ok`` is still sent only when the move ends. A feed hold pauses the pace
    (no position updates, no ``ok``) until resume; a soft reset drops the
    remaining buffered lines and restores the clock's modal state. An
    out-of-band E-stop halts the pace immediately and leaves the controller in
    Alarm until an explicit reset or unlock.
    """
    state = state if state is not None else {"count": 0, "injected": False, "resets": getattr(fake, "resets", 0)}
    if _pacing_stopped(fake):
        return
    # Soft reset clears GRBL RX buffer; discard data queued before we noticed it.
    if getattr(fake, "resets", 0) != state.get("resets", 0):
        state["resets"] = getattr(fake, "resets", 0)
        return
    if delay <= 0 and clock is None and error_at is None:
        out = fake.process(data)
        if out:
            conn.sendall(out)
        state["resets"] = getattr(fake, "resets", 0)
        return
    for chunk, is_line in split_requests(data):
        if _pacing_stopped(fake):
            return
        if getattr(fake, "resets", 0) != state.get("resets", 0):
            state["resets"] = getattr(fake, "resets", 0)
            if clock is not None:
                clock.reset()
            return
        _maybe_inject_error(fake, chunk, is_line, error_at, state)
        resets = getattr(fake, "resets", 0)

        def stopped(initial_resets: int = resets) -> bool:
            if _pacing_stopped(fake):
                return True
            if getattr(fake, "resets", 0) != initial_resets:
                state["resets"] = getattr(fake, "resets", 0)
                if clock is not None:
                    clock.reset()
                return True
            return False

        if is_line:
            if clock is None:
                _sleep_with_poll(delay, poll)
            else:
                duration = clock.seconds_for(chunk)
                move = clock.take_move()
                if move is None:
                    _sleep_with_poll(duration, poll)
                else:
                    # Real GRBL reports Run as soon as the move starts, so a
                    # hold sent during the first slice is already effective.
                    fake.set_machine_position(move.start, state="Run")
                    for step_delay, position in clock.slices(move):
                        time.sleep(step_delay)
                        if poll is not None:
                            poll()
                        if stopped():
                            return
                        # Poll may have delivered a hold: never overwrite it
                        # with "Run" before the operator resumes.
                        if not _wait_until_running(fake, poll, resets):
                            stopped()
                            return
                        fake.set_machine_position(position, state="Run")
                if not _wait_until_running(fake, poll, resets):
                    stopped()
                    return
        if stopped():
            return
        out = fake.process(chunk)
        if out:
            conn.sendall(out)
        # A soft reset byte may have been inside this chunk; drop buffered remains.
        if getattr(fake, "resets", 0) != resets:
            state["resets"] = getattr(fake, "resets", 0)
            if clock is not None:
                clock.reset()
            return


def serve(host: str, port: int, delay: float = 0.0, clock=None,
          error_at: int | None = None,
          control_port: int = DEFAULT_CONTROL_PORT) -> None:
    """Accept local data and control connections until stopped by the operator."""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    control = FakeGrblControlServer(host, control_port)
    try:
        with server:
            server.bind((host, port))
            server.listen(1)
            actual_port = server.getsockname()[1]
            print(
                f"Fake GRBL listening on {host}:{actual_port} "
                f"(control: {host}:{control.port}, Ctrl+C to stop)",
                flush=True,
            )
            try:
                while True:
                    ready, _, _ = select.select([server, control.socket], [], [], 0.1)
                    if control.socket in ready and control.poll():
                        raise _PowerOffRequested
                    if server not in ready:
                        continue
                    conn, _ = server.accept()
                    with conn:
                        fake = FakeGrbl()
                        pending = bytearray()
                        error_state = {"count": 0, "injected": False}
                        conn.sendall(fake.banner)

                        def notify(data: bytes, conn=conn) -> None:
                            conn.sendall(data)

                        def poll_control(fake=fake, notify=notify) -> None:
                            if control.poll(fake, notify):
                                raise _PowerOffRequested

                        def poll_all(conn=conn, fake=fake, pending=pending) -> None:
                            poll_realtime(conn, fake, pending)
                            poll_control()

                        while True:
                            if pending:
                                data = bytes(pending)
                                pending.clear()
                            else:
                                ready, _, _ = select.select(
                                    [conn, control.socket], [], [], 0.05
                                )
                                if control.socket in ready:
                                    poll_control()
                                if conn not in ready:
                                    continue
                                try:
                                    data = conn.recv(4096)
                                except (BlockingIOError, OSError):
                                    continue
                                if not data:
                                    break
                            before_resets = getattr(fake, "resets", 0)
                            handle_data(
                                fake,
                                conn,
                                data,
                                delay,
                                clock,
                                poll=poll_all,
                                error_at=error_at,
                                state=error_state,
                            )
                            if getattr(fake, "resets", 0) != before_resets:
                                # Soft reset cleared GRBL planner/RX buffer; drop any
                                # already-received TCP bytes that were queued locally.
                                pending.clear()
                                error_state["resets"] = getattr(fake, "resets", 0)
            except _PowerOffRequested:
                print("Fake GRBL power off: data link closed", flush=True)
                return
    finally:
        control.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=23232)
    parser.add_argument(
        "--control-port",
        type=int,
        default=DEFAULT_CONTROL_PORT,
        metavar="PORT",
        help=(
            "local out-of-band control port for the Fake GRBL Control dock "
            f"(default: {DEFAULT_CONTROL_PORT})"
        ),
    )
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
        default=DEFAULT_RAPID_MM_MIN,
        metavar="MM_PER_MIN",
        help=f"rapid rate used by --feed-clock (default: {DEFAULT_RAPID_MM_MIN:g})",
    )
    parser.add_argument(
        "--error-at",
        type=int,
        metavar="LINE",
        help="answer the Nth G-code line, excluding comments, with error:20 (test only)",
    )
    args = parser.parse_args()
    if args.error_at is not None and args.error_at < 1:
        parser.error("--error-at must be positive")
    if args.delay < 0 or args.rapid <= 0:
        parser.error("--delay must be zero or positive and --rapid positive")
    if not 0 <= args.port <= 65535 or not 0 <= args.control_port <= 65535:
        parser.error("ports must be between 0 and 65535 (0 chooses a free port)")
    if args.port and args.control_port and args.port == args.control_port:
        parser.error("--control-port must differ from --port")
    clock = (
        FeedClock(rapid_mm_min=args.rapid, minimum=args.delay)
        if args.feed_clock
        else None
    )
    try:
        serve(
            args.host,
            args.port,
            args.delay,
            clock,
            args.error_at,
            args.control_port,
        )
    except KeyboardInterrupt:
        print("Fake GRBL stopped", flush=True)


if __name__ == "__main__":
    main()
