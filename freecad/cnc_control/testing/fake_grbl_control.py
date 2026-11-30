"""Out-of-band control channel for the fake GRBL socket tool.

This is virtual-test plumbing only: it never touches a serial port or a real
controller. The data socket carries G-code and real-time bytes; this second
local TCP socket carries short operator commands such as ``ESTOP`` or ``ZERO``
so a test panel can simulate physical buttons without going through the job
stream.
"""

from __future__ import annotations

import math
import re
import socket

from freecad.cnc_control.core.grbl_protocol import CMD_SOFT_RESET

DEFAULT_CONTROL_PORT = 23233
_TRIPLET = re.compile(
    r"^[\s,]*(-?\d+(?:\.\d+)?)(?:[\s,]+(-?\d+(?:\.\d+)?))?"
    r"(?:[\s,]+(-?\d+(?:\.\d+)?))?[\s,]*$"
)
_HELP = (
    "PING HELP STATUS RESET ESTOP ZERO ERROR ALARM "
    "SET_MPOS SET_WCO POWER_OFF"
)
_FAKE_COMMANDS = frozenset(
    {
        "STATUS", "RESET", "ESTOP", "ZERO", "ERROR", "ALARM",
        "SET_MPOS", "SET_WCO",
    }
)


def _triplet(value: str) -> tuple[float, float, float]:
    """Parse three comma- or space-separated coordinates."""
    match = _TRIPLET.fullmatch(value.strip())
    if match is None or any(part is None for part in match.groups()):
        raise ValueError("expected three coordinates")
    numbers = tuple(float(part) for part in match.groups())
    if not all(math.isfinite(number) for number in numbers):
        raise ValueError("coordinates must be finite")
    return numbers  # type: ignore[return-value]


def _needs_fake(fake):
    """Return an error reply when no data client owns a fake controller."""
    if fake is None:
        return "ERROR no active fake GRBL connection", False, None
    return None


def apply_command(fake, command: str) -> tuple[str, bool, bytes | None]:
    """Apply one control command; return reply, power-off flag and data bytes.

    ``data bytes`` are a notification for the G-code socket (a banner after a
    reset, an alarm after an emergency stop) and are ``None`` for commands that
    only change the fake controller's reported state.
    """
    verb, _, argument = command.strip().partition(" ")
    verb = verb.upper()

    if verb == "PING":
        return "PONG", False, None
    if verb == "HELP":
        return _HELP, False, None
    if verb == "POWER_OFF":
        return "OK power off", True, None
    if verb not in _FAKE_COMMANDS:
        return f"ERROR unknown command: {verb or 'empty'}", False, None

    missing = _needs_fake(fake)
    if missing is not None:
        return missing

    if verb == "STATUS":
        status = fake.process(b"?").decode(errors="replace").strip()
        return status, False, None
    if verb == "RESET":
        banner = fake.process(CMD_SOFT_RESET)
        return "OK reset", False, banner
    if verb == "ESTOP":
        fake.emergency_stop()
        return "OK estop", False, b"ALARM:1\r\n"
    if verb == "ZERO":
        fake.set_machine_position((0.0, 0.0, 0.0), state="Idle")
        fake.set_work_offset((0.0, 0.0, 0.0))
        status = fake.process(b"?").decode(errors="replace").strip()
        return status, False, None
    if verb in ("ERROR", "ALARM"):
        try:
            code = int(argument.strip())
        except ValueError:
            return "ERROR code must be an integer", False, None
        if code < 1:
            return "ERROR code must be positive", False, None
        if verb == "ERROR":
            fake.inject_error(code)
        else:
            fake.inject_alarm(code)
        return f"OK {verb.lower()}:{code}", False, None
    if verb in ("SET_MPOS", "SET_WCO"):
        try:
            position = _triplet(argument)
        except ValueError as exc:
            return f"ERROR {exc}", False, None
        if verb == "SET_MPOS":
            fake.set_machine_position(position)
        else:
            fake.set_work_offset(position)
        status = fake.process(b"?").decode(errors="replace").strip()
        return status, False, None
    return f"ERROR unsupported command: {verb}", False, None


class FakeGrblControlServer:
    """Non-blocking local server that applies one command per connection."""

    def __init__(self, host: str = "127.0.0.1", port: int = DEFAULT_CONTROL_PORT) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._socket.bind((host, port))
        self._socket.listen(1)
        self._socket.setblocking(False)
        self.port = int(self._socket.getsockname()[1])
        self._power_off = False

    @property
    def socket(self) -> socket.socket:
        """Socket to include in ``select`` calls from the data server."""
        return self._socket

    def poll(self, fake=None, notify=None) -> bool:
        """Serve one pending command; return True after ``POWER_OFF``."""
        if self._power_off:
            return True
        try:
            conn, _ = self._socket.accept()
        except BlockingIOError:
            return False
        with conn:
            conn.settimeout(0.5)
            try:
                data = conn.recv(4096)
            except (TimeoutError, OSError):
                return False
            command = data.decode(errors="replace").strip()
            response, power_off, notification = apply_command(fake, command)
            if notification is not None and notify is not None:
                try:
                    notify(notification)
                except OSError:
                    pass
            conn.sendall((response + "\n").encode(errors="replace"))
        self._power_off = power_off
        return power_off

    def close(self) -> None:
        self._socket.close()


class FakeGrblControlClient:
    """One-command client for the fake GRBL control socket."""

    def __init__(self, host: str = "127.0.0.1", port: int = DEFAULT_CONTROL_PORT) -> None:
        self.host = host
        self.port = port

    def send(self, command: str, timeout: float = 1.0) -> str:
        """Send a command and return its single-line reply."""
        with socket.create_connection((self.host, self.port), timeout=timeout) as sock:
            sock.sendall((command.strip() + "\n").encode())
            chunks = []
            while True:
                chunk = sock.recv(4096)
                if not chunk or b"\n" in chunk:
                    chunks.append(chunk)
                    break
                chunks.append(chunk)
        return b"".join(chunks).decode(errors="replace").strip()
