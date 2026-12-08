"""Connection manager: handshake, line exchange, status polling, streaming.

Pure Python, on top of a Transport and the character-counting streamer.
"""

import threading

from freecad.cnc_control.core.grbl_protocol import (
    CMD_STATUS_QUERY,
    REALTIME_COMMANDS,
    Alarm,
    Error,
    Feedback,
    Ok,
    Setting,
    StatusReport,
    Welcome,
    parse_line,
)
from freecad.cnc_control.core.streamer import (
    RX_BUFFER_SIZE,
    CharacterCountingStreamer,
    StreamResult,
)


class ResponseDesync(Exception):
    """Raised when a late response never arrives and the link is out of sync."""


class GrblConnection:
    """One controller connection: handshake, commands, status, streaming."""

    def __init__(self, transport) -> None:
        self._transport = transport
        self._version: str | None = None
        self.last_status: StatusReport | None = None
        self._write_lock = threading.Lock()
        self._pending_response: str | None = None

    @property
    def version(self) -> str | None:
        """GRBL version reported by the welcome banner, once connected."""
        return self._version

    def connect(self, timeout: float = 10.0) -> str:
        """Read the welcome banner; returns the version string."""
        while True:
            line = self._transport.read_line(timeout=timeout)
            if line is None:
                raise ConnectionError("transport closed before the welcome message")
            parsed = parse_line(line)
            if isinstance(parsed, Welcome):
                self._version = parsed.version
                return parsed.version
            # Anything before the banner is ignored.

    @property
    def is_closed(self) -> bool:
        """True once the underlying link is closed or lost."""
        return self._transport.is_closed

    def close(self) -> None:
        self._transport.close()

    def _drain_pending_response(self) -> Ok | Error | Alarm | None:
        """Consume a response left behind by a timed-out command."""
        if self._pending_response is None:
            return None
        try:
            line = self._transport.read_line(timeout=0.5)
        except TimeoutError:
            self._pending_response = None
            raise ResponseDesync(
                "late response never arrived; link may be out of sync"
            )
        if line is None:
            raise ConnectionError("transport closed while recovering a response")
        parsed = parse_line(line)
        if isinstance(parsed, (Ok, Error, Alarm)):
            self._pending_response = None
            return parsed
        return None

    def send_line(self, line: str, timeout: float = 10.0) -> Ok | Error | Alarm:
        """Send one line and wait for its own ok/error/ALARM response."""
        self._drain_pending_response()
        with self._write_lock:
            self._transport.write_line(line)
        self._pending_response = line
        while True:
            response = self._transport.read_line(timeout=timeout)
            if response is None:
                raise ConnectionError("transport closed while waiting for a response")
            parsed = parse_line(response)
            if isinstance(parsed, (Ok, Error, Alarm)):
                self._pending_response = None
                return parsed
            # Push messages are not responses to this line.

    def send_realtime(self, command: str | bytes) -> None:
        """Write one real-time byte; never waits for an acknowledgement."""
        data = REALTIME_COMMANDS[command] if isinstance(command, str) else bytes(command)
        with self._write_lock:
            self._transport.write(data)

    def poll_status(self, timeout: float = 2.0) -> StatusReport:
        """Send the real-time status query and parse the report.

        If GRBL omits WCO (it is reported intermittently), reuse the last
        known WCO so MPos/WPos can still be derived. This matches common
        sender behaviour (e.g. cncjs caches status fields; UGS tracks WCO).
        """
        self._transport.write(CMD_STATUS_QUERY)
        while True:
            line = self._transport.read_line(timeout=timeout)
            if line is None:
                raise ConnectionError("transport closed while waiting for status")
            parsed = parse_line(line)
            if isinstance(parsed, StatusReport):
                if (
                    parsed.wco is None
                    and self.last_status is not None
                    and self.last_status.wco is not None
                ):
                    mpos, wpos, wco = parsed.mpos, parsed.wpos, self.last_status.wco
                    if mpos is not None and wpos is None:
                        wpos = tuple(m - w for m, w in zip(mpos, wco))
                    elif wpos is not None and mpos is None:
                        mpos = tuple(w + wc for w, wc in zip(wpos, wco))
                    parsed = StatusReport(
                        state=parsed.state,
                        sub_state=parsed.sub_state,
                        mpos=mpos,
                        wpos=wpos,
                        wco=wco,
                        feed=parsed.feed,
                        spindle=parsed.spindle,
                        overrides=parsed.overrides,
                        pins=parsed.pins,
                        accessories=parsed.accessories,
                        line=parsed.line,
                        buffer=parsed.buffer,
                    )
                self.last_status = parsed
                return parsed
            # Skip push messages that arrive first.

    def work_offset(self, timeout: float = 2.0) -> tuple[float, float, float] | None:
        """Return WCO in mm from the status report, or None if unavailable."""
        status = self.poll_status(timeout=timeout)
        if status.wco is not None and len(status.wco) >= 3:
            return tuple(status.wco[:3])
        if status.mpos is not None and status.wpos is not None:
            return tuple(
                machine - work
                for machine, work in zip(status.mpos[:3], status.wpos[:3])
            )
        return None

    def read_work_offsets(self, timeout: float = 10.0) -> dict[str, tuple[float, float, float]]:
        """Read $# coordinate system offsets (G54-G59, G28, G30, G92, TLO, PRB)."""
        from freecad.cnc_control.core.grbl_protocol import parse_wcs_offset
        self._transport.write_line("$#")
        offsets: dict[str, tuple[float, float, float]] = {}
        while True:
            line = self._transport.read_line(timeout=timeout)
            if line is None:
                raise ConnectionError("transport closed while reading $# offsets")
            parsed = parse_line(line)
            if isinstance(parsed, Feedback):
                item = parse_wcs_offset(parsed.kind, parsed.text)
                if item is not None:
                    offsets[item[0]] = item[1]
            elif isinstance(parsed, (Ok, Error, Alarm)):
                if isinstance(parsed, Ok):
                    return offsets
                raise ConnectionError(f"$# rejected: {parsed}")

    def read_gcode_state(self, timeout: float = 5.0):
        """Read $G parser state and return the active WCS (e.g. 'G54')."""
        from freecad.cnc_control.core.grbl_protocol import parse_gcode_state
        self._transport.write_line("$G")
        state = None
        while True:
            line = self._transport.read_line(timeout=timeout)
            if line is None:
                raise ConnectionError("transport closed while reading $G")
            parsed = parse_line(line)
            if isinstance(parsed, Feedback) and parsed.kind == "GC":
                state = parse_gcode_state(parsed.text)
            elif isinstance(parsed, (Ok, Error, Alarm)):
                if isinstance(parsed, Ok):
                    return state
                raise ConnectionError(f"$G rejected: {parsed}")

    def read_settings(self, timeout: float = 10.0) -> dict[str, float]:
        """Read ``$$`` settings as a code-to-value mapping."""
        self._transport.write_line("$$")
        settings: dict[str, float] = {}
        while True:
            line = self._transport.read_line(timeout=timeout)
            if line is None:
                raise ConnectionError("transport closed while reading settings")
            parsed = parse_line(line)
            if isinstance(parsed, Setting):
                try:
                    settings[parsed.code] = float(parsed.value)
                except ValueError:
                    continue
            elif isinstance(parsed, (Ok, Error, Alarm)):
                if isinstance(parsed, Ok):
                    return settings
                raise ConnectionError(f"$$ rejected: {parsed}")

    def stream(self, lines, stop_event=None, realtime_queue=None, on_realtime=None,
               on_progress=None, on_status=None, on_sent=None,
               clean: bool = False, rx_buffer_size: int = RX_BUFFER_SIZE,
               on_tick=None) -> StreamResult:
        """Stream G-code lines with character counting (see core/streamer.py)."""
        return CharacterCountingStreamer(
            self._transport, rx_buffer_size=rx_buffer_size
        ).run(
            lines,
            stop_event,
            realtime_queue=realtime_queue,
            on_realtime=on_realtime,
            on_progress=on_progress,
            on_status=on_status,
            on_sent=on_sent,
            clean=clean,
            on_tick=on_tick,
        )
