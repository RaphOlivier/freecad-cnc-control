"""A fake GRBL 1.1 controller in pure Python, for tests on all platforms.

Behavior follows the official GRBL 1.1 documentation (same sources as
core/grbl_protocol.py). It implements the subset needed by the milestone-1
tests: welcome banner, ok/error responses, status reports, $$ settings,
$G, $C check mode, $X, $H, feed hold/resume, soft reset, jog cancel, and
injectable errors/alarms. Unsolicited ALARM messages are delivered with the
next line's response (test-friendly approximation of asynchronous push).
"""

import os
import re
import select
import threading

from freecad.cnc_control.core.grbl_protocol import (
    ALL_REALTIME_BYTES,
    CMD_JOG_CANCEL,
    CMD_SOFT_RESET,
    FEED_OVERRIDE_COMMANDS,
    RAPID_OVERRIDE_COMMANDS,
    SPINDLE_OVERRIDE_COMMANDS,
)

DEFAULT_SETTINGS = {
    "0": "10", "1": "25", "2": "0", "3": "0", "4": "0", "5": "0", "6": "0",
    "10": "255", "11": "0.010", "12": "0.002", "13": "0", "20": "0", "21": "0",
    "22": "0", "23": "0", "24": "25.000", "25": "500.000", "26": "250",
    "27": "1.000", "30": "1000", "31": "0", "32": "0", "100": "250.000",
    "101": "250.000", "102": "250.000", "110": "500.000", "111": "500.000",
    "112": "500.000", "120": "10.000", "121": "10.000", "122": "10.000",
    "130": "200.000", "131": "200.000", "132": "200.000",
}

# Integer byte values, including feed/rapid/spindle overrides.
REALTIME_BYTES = frozenset(byte for command in ALL_REALTIME_BYTES for byte in command)


def _override_actions(commands):
    """Map real-time byte values to their named override action."""
    return {data[0]: name for name, data in commands.items()}


_FEED_ACTIONS = _override_actions(FEED_OVERRIDE_COMMANDS)
_RAPID_ACTIONS = _override_actions(RAPID_OVERRIDE_COMMANDS)
_SPINDLE_ACTIONS = _override_actions(SPINDLE_OVERRIDE_COMMANDS)
HELP_LINE = "[HLP:$$ $# $G $I $N $x=val $Nx=line $J=line $SLP $C $X $H ~ ! ? ctrl-x]"
_AXIS_RE = re.compile(r"([XYZ])(-?\d+(?:\.\d+)?)")
_JOG_RE = re.compile(
    r"\$J=(?:(?:G2[01]|G9[01])\s*)*([XYZ])(-?\d+(?:\.\d+)?)\s*F(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


class FakeGrbl:
    """Scriptable GRBL 1.1 emulator over any byte stream."""

    def __init__(self, version: str = "1.1h") -> None:
        self.version = version
        self._line_buffer = bytearray()
        self._state = "Idle"
        self._mpos = (0.0, 0.0, 0.0)
        self._wco = (0.0, 0.0, 0.0)
        self._wcs_offsets = {
            "G54": (0.0, 0.0, 0.0),
            "G55": (0.0, 0.0, 0.0),
            "G56": (0.0, 0.0, 0.0),
            "G57": (0.0, 0.0, 0.0),
            "G58": (0.0, 0.0, 0.0),
            "G59": (0.0, 0.0, 0.0),
        }
        self._active_wcs = "G54"
        self._check_mode = False
        self._settings = dict(DEFAULT_SETTINGS)
        self._error_queue: list[int] = []
        self._alarm_queue: list[int] = []
        self._fail_check_mode_off = False
        self._silence_motion = False
        self._overrides = [100.0, 100.0, 100.0]  # feed, rapid, spindle (%)
        self.resets = 0
        self._pacing_stopped = False
        self._hold_resume_state = "Run"

    # ----- test controls -------------------------------------------------
    def inject_error(self, code: int) -> None:
        """Make the next line's response an error:x."""
        self._error_queue.append(code)

    def inject_alarm(self, code: int) -> None:
        """Deliver ALARM:x with the next response and lock G-code."""
        self._alarm_queue.append(code)
        self._state = "Alarm"

    def set_work_offset(self, offset: tuple[float, float, float], wcs: str = "G54") -> None:
        """Set the reported WCO without moving the machine (test control)."""
        self._wco = tuple(offset)
        if wcs in self._wcs_offsets:
            self._wcs_offsets[wcs] = tuple(offset)

    def set_wcs_offset(self, wcs: str, offset: tuple[float, float, float]) -> None:
        """Set one work coordinate system offset (test control)."""
        if wcs not in self._wcs_offsets:
            raise ValueError(wcs)
        self._wcs_offsets[wcs] = tuple(offset)
        if wcs == self._active_wcs:
            self._wco = tuple(offset)

    def fail_check_mode_off(self) -> None:
        """Make the next ``$C`` that would disable check mode fail."""
        self._fail_check_mode_off = True

    def silence_motion(self) -> None:
        """Stop acknowledging motion lines while still serving $$ and status."""
        self._silence_motion = True

    def emergency_stop(self) -> None:
        """Simulate a physical E-stop: alarm, buffers cleared, motion halted."""
        self._state = "Alarm"
        self._line_buffer.clear()
        self._error_queue.clear()
        self._alarm_queue.clear()
        self._pacing_stopped = True

    @property
    def pacing_stopped(self) -> bool:
        """True while an explicit E-stop requires acknowledgement."""
        return self._pacing_stopped

    def set_machine_position(self, position, state: str | None = None) -> None:
        """Move the reported position without acknowledging a G-code line.

        Used by the socket pacing tool to expose interpolated positions while
        a feed-paced move is in progress.
        """
        self._mpos = tuple(position)
        if state is not None:
            self._state = state
            if state == "Idle":
                self._pacing_stopped = False

    # ----- protocol --------------------------------------------------------
    @property
    def state(self) -> str:
        """Current GRBL state, readable while a move is being paced."""
        return self._state

    @property
    def banner(self) -> bytes:
        return f"Grbl {self.version} ['$' for help]\r\n".encode()

    def process(self, data: bytes) -> bytes:
        """Feed raw bytes (lines and/or real-time bytes); return the reply."""
        out = bytearray()
        for byte in data:
            if byte in REALTIME_BYTES:
                out += self._realtime(byte)
            elif byte == 0x0A:
                out += self._handle_line(self._line_buffer.decode(errors="replace"))
                self._line_buffer = bytearray()
            elif byte == 0x0D:
                continue
            else:
                self._line_buffer.append(byte)
        return bytes(out)

    def serve(self, transport, stop_event: threading.Event | None = None) -> None:
        """Serve the fake GRBL over a Transport until stopped or closed."""
        stop = stop_event if stop_event is not None else threading.Event()
        transport.write(self.banner)
        while not stop.is_set():
            data = transport.read()
            if data is None:
                return
            out = self.process(data)
            if out:
                transport.write(out)

    def serve_fd(self, fd: int, stop_event: threading.Event | None = None) -> None:
        """Serve the fake GRBL on a raw file descriptor (pty slave)."""
        stop = stop_event if stop_event is not None else threading.Event()
        os.write(fd, self.banner)
        while not stop.is_set():
            ready, _, _ = select.select([fd], [], [], 0.05)
            if not ready:
                continue
            try:
                data = os.read(fd, 4096)
            except OSError:
                return
            if not data:
                return
            out = self.process(data)
            if out:
                os.write(fd, out)

    def _realtime(self, byte: int) -> bytes:
        if byte == ord("?"):
            return self._status().encode()
        if byte == ord("!"):
            if self._state in ("Run", "Jog"):
                self._hold_resume_state = self._state
                self._state = "Hold"
            return b""
        if byte == ord("~"):
            if self._state == "Hold":
                self._state = getattr(self, "_hold_resume_state", "Run") or "Run"
                self._hold_resume_state = "Run"
            return b""
        if byte == CMD_SOFT_RESET[0]:
            self._state = "Idle"
            self._line_buffer = bytearray()
            self._error_queue.clear()
            self._alarm_queue.clear()
            self._check_mode = False
            self._overrides = [100.0, 100.0, 100.0]
            self._pacing_stopped = False
            self._hold_resume_state = "Run"
            self.resets += 1
            return self.banner
        if byte == CMD_JOG_CANCEL[0]:
            if self._state in ("Jog", "Hold"):
                self._state = "Idle"
                self._hold_resume_state = "Run"
            return b""
        # Spindle stop (0x9E) - realtime, not a percentage override.
        if byte == 0x9E:
            return b""
        for index, actions in enumerate((_FEED_ACTIONS, _RAPID_ACTIONS, _SPINDLE_ACTIONS)):
            action = actions.get(byte)
            if action is not None:
                self._apply_override(index, action)
                return b""
        return b""

    def _apply_override(self, index: int, action: str) -> None:
        """Update one override percentage, clamped to GRBL's allowed range."""
        if action.startswith("set_"):
            value = float(action.removeprefix("set_"))
        else:
            step = float(action.rsplit("_", 1)[1])
            value = self._overrides[index] + (step if "increase" in action else -step)
        self._overrides[index] = max(10.0, min(200.0, value))

    def _status(self) -> str:
        mpos = ",".join(f"{value:.3f}" for value in self._mpos)
        wco = ",".join(f"{value:.3f}" for value in self._wco)
        overrides = ",".join(f"{value:.0f}" for value in self._overrides)
        return (
            f"<{self._state}|MPos:{mpos}|WCO:{wco}|FS:0.0,0|Ov:{overrides}>\r\n"
        )

    def _handle_line(self, line: str) -> bytes:
        text = line.strip()
        if not text:
            # GRBL acknowledges an empty line (comment-only lines are sent
            # empty after the streamer removes comments and whitespace).
            return b"ok\r\n"
        if self._alarm_queue:
            code = self._alarm_queue.pop(0)
            return f"ALARM:{code}\r\n".encode()
        if self._error_queue:
            code = self._error_queue.pop(0)
            return f"error:{code}\r\n".encode()
        if text == "$$":
            lines = [f"${code}={value}" for code, value in self._settings.items()]
            return ("\r\n".join(lines) + "\r\nok\r\n").encode()
        if text == "$G":
            return (
                f"[GC:G0 {self._active_wcs} G17 G21 G90 G94 M0 M5 M9 T0 S0.0 F0.0]\r\n"
                "ok\r\n"
            ).encode()
        if text == "$#":
            lines = [
                f"[{name}:{','.join(f'{v:.3f}' for v in self._wcs_offsets[name])}]"
                for name in ("G54", "G55", "G56", "G57", "G58", "G59")
            ]
            lines.extend([
                "[G28:0.000,0.000,0.000]",
                "[G30:0.000,0.000,0.000]",
                "[G92:0.000,0.000,0.000]",
                "[TLO:0.000]",
                "[PRB:0.000,0.000,0.000:0]",
            ])
            return ("\r\n".join(lines) + "\r\nok\r\n").encode()
        if text == "$":
            return (HELP_LINE + "\r\nok\r\n").encode()
        if text == "$H":
            if self._state == "Alarm":
                return b"error:9\r\n"
            # Instant fake homing completes immediately.
            self._state = "Idle"
            self._pacing_stopped = False
            return b"ok\r\n"
        if text == "$X":
            if self._state == "Alarm":
                self._state = "Idle"
                self._pacing_stopped = False
            return b"ok\r\n"
        if text == "$C":
            if self._fail_check_mode_off and self._check_mode:
                self._fail_check_mode_off = False
                return b"error:20\r\n"
            self._check_mode = not self._check_mode
            if self._check_mode:
                self._state = "Check"
            else:
                self._state = "Idle"
            return b"ok\r\n"
        jog = _JOG_RE.fullmatch(text.strip())
        if jog is not None:
            if self._state == "Alarm":
                return b"error:9\r\n"
            axis, distance, _feed = jog.groups()
            current = dict(zip("XYZ", self._mpos))
            current[axis.upper()] = current[axis.upper()] + float(distance)
            self._mpos = tuple(current[name] for name in "XYZ")
            # Instantaneous fake motion: report Idle after jog completes.
            self._state = "Idle"
            return b"ok\r\n"
        if text.startswith("$"):
            return b"error:3\r\n"
        if self._state == "Alarm":
            return b"error:9\r\n"
        if self._silence_motion:
            return b""
        self._apply_motion(text)
        return b"ok\r\n"

    def _apply_motion(self, text: str) -> None:
        upper = text.upper()
        # Track active WCS (modal). Match G54-G59 but not G59.1/G59.2/G59.3.
        # Allow compact tokens like G90G55 while rejecting G59.1.
        for m in re.finditer(r"(?<![A-Z.])G(5[4-9])(?![0-9.])", upper):
            name = f"G{m.group(1)}"
            if name in self._wcs_offsets:
                self._active_wcs = name
                self._wco = self._wcs_offsets[name]
        if self._check_mode:
            return
        if not upper.startswith(("G0", "G1")):
            return
        self._state = "Run"
        coords = {match.group(1): float(match.group(2)) for match in _AXIS_RE.finditer(upper)}
        x, y, z = self._mpos
        self._mpos = (coords.get("X", x), coords.get("Y", y), coords.get("Z", z))
