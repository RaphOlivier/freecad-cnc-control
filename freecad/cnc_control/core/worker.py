"""Worker thread owning the transport, with a JSON command/event protocol.

The passation rules impose that the GUI never owns the transport: every
machine interaction goes through this worker. Commands in, events out, one
command at a time (streaming runs to completion or until out-of-band cancel).

Command examples: {"cmd": "connect", "params": {"kind": "socket", "host": ...}}
Event examples: {"event": "connected", "version": "1.1h"}

Connection state machine (E8.2): the worker tracks an explicit state,
exposed through "connection_state" events:

    disconnected --connect ok--> connected --stream--> streaming --> connected
    connected  --disconnect--> disconnected
    streaming  --cancel/failure/done--> connected

Safety gate (post-review E8): every stream must be preceded, on this worker,
by an accepted preflight for the exact same lines. The check is repeated with
fresh ``$$`` and status data at stream time; a real run additionally needs
``confirmed: true``. Check mode streams need preflight but no confirmation.
Preflight approval is also bound to ``clean``: comment/space stripping is an
operator option (off by default), while forbidden bytes and line length are
always checked against the text that would be sent.
"""

import contextlib
import json
import math
import queue
import threading
import time

from freecad.cnc_control.core.connection import GrblConnection, ResponseDesync
from freecad.cnc_control.core.gcode import analyze
from freecad.cnc_control.core.grbl_protocol import (
    CMD_SOFT_RESET,
    REALTIME_COMMANDS,
    Alarm,
    Error,
    Ok,
)
from freecad.cnc_control.core.preflight import (
    MachineLimits,
    check_job,
    validate_job_lines,
)
from freecad.cnc_control.core.streamer import StreamResult
from freecad.cnc_control.core.transport import SerialTransport, SocketTransport

DEFAULT_TRANSPORT_FACTORIES = {
    "socket": lambda params: SocketTransport(params["host"], int(params["port"])),
    "serial": lambda params: SerialTransport(
        params["port"], int(params.get("baudrate", 115200))
    ),
}

DISCONNECTED = "disconnected"
CONNECTED = "connected"
STREAMING = "streaming"

# Commands rejected outright while a stream is in flight.
# Shutdown is deliberately absent: it is out-of-band and cancels the stream.
_BUSY_REJECT = ("send", "stream", "disconnect", "jog")

_REALTIME_NAMES = {data: name for name, data in REALTIME_COMMANDS.items()}

# Preflight approval is bound to both the exact lines and the cleaning mode.
_JobKey = tuple[bool, tuple[str, ...]]


def encode_json_line(payload: dict) -> bytes:
    """Encode one protocol message as a JSON line (bytes, newline ended)."""
    return (json.dumps(payload, sort_keys=True) + "\n").encode()


def decode_json_line(text: str) -> dict:
    """Decode one protocol message from a JSON line."""
    return json.loads(text)


def _response_payload(parsed) -> dict:
    """Flatten an ok/error/ALARM result into a JSON-ready dict."""
    if isinstance(parsed, Ok):
        return {"kind": "ok"}
    if isinstance(parsed, Error):
        return {"kind": "error", "code": parsed.code, "description": parsed.description}
    if isinstance(parsed, Alarm):
        return {"kind": "alarm", "code": parsed.code, "description": parsed.description}
    return {"kind": "unknown", "text": repr(parsed)}


class Worker:
    """Owns the GrblConnection; processes one submitted command at a time."""

    def __init__(self, transport_factories=None, emit=None) -> None:
        self._factories = transport_factories or DEFAULT_TRANSPORT_FACTORIES
        self._emit = emit or (lambda event: None)
        self._commands: queue.Queue = queue.Queue()
        self._realtime_queue: queue.Queue[bytes] = queue.Queue()
        self._stop = threading.Event()
        self._cancel_event = threading.Event()
        self._connection: GrblConnection | None = None
        self._state = DISCONNECTED
        self._state_lock = threading.Lock()
        self._approved_job: tuple[_JobKey, bool] | None = None
        self._rejected_job: tuple[_JobKey, list[str]] | None = None
        self._jog_generation = 0
        self._heartbeat_interval: float = 3.0
        self._last_heartbeat: float = time.monotonic()
        self._watchdog_fired: bool = False

    # --- connection state -------------------------------------------------

    @property
    def state(self) -> str:
        """Current connection state (readable from the GUI thread)."""
        with self._state_lock:
            return self._state

    def _set_state(self, value: str) -> None:
        """Transition the state and announce it; every change is emitted."""
        with self._state_lock:
            previous = self._state
            self._state = value
        if previous != value:
            self._emit({"event": "connection_state", "value": value})

    # --- queue management -------------------------------------------------

    def submit(self, command: dict) -> None:
        """Queue one command dict; processed by run().

        Rejected immediately (with a busy_streaming error event, not queued)
        when a stream is in flight: only cancel, status, realtime and shutdown
        are meaningful then. Realtime bytes and shutdown are out-of-band.
        """
        cmd = command.get("cmd")
        if cmd == "shutdown":
            self.stop()
            return
        if cmd == "realtime":
            self._queue_realtime(command.get("params") or {})
            return
        if cmd == "heartbeat":
            # Out-of-band like real-time bytes: run() does not read the command
            # queue while a stream is in flight, which is exactly when the
            # watchdog needs the heartbeat.
            self._handle_heartbeat({})
            return
        if cmd in _BUSY_REJECT and self.state == STREAMING:
            self.emit_error("busy_streaming", command=cmd)
            return
        if cmd == "jog":
            command = dict(command)
            command["_jog_generation"] = self._jog_generation
        self._commands.put(command)

    def cancel(self) -> None:
        """Out-of-band stream cancellation (like real-time bytes, not queued).

        The flag is latched: a cancel issued before the stream handler starts
        cancels that stream instead of being silently erased.
        """
        self._cancel_event.set()

    def stop(self) -> None:
        """Stop the worker and cancel any in-flight stream immediately."""
        self._stop.set()
        self._cancel_event.set()
        self._clear_realtime()
        self._emit({"event": "bye"})

    def run(self) -> None:
        # Unconditional initial emission: there is no transition to a state
        # the worker already starts in, but the GUI must still learn it.
        with self._state_lock:
            initial = self._state
        self._emit({"event": "connection_state", "value": initial})
        self._emit({"event": "state", "value": "ready"})
        while not self._stop.is_set():
            if self._connection is not None:
                self._pump_realtime()
                self._check_link()
                self._check_watchdog()
            try:
                command = self._commands.get(timeout=0.05)
            except queue.Empty:
                continue
            try:
                keep_running = self._dispatch(command)
            except Exception as exc:  # noqa: BLE001 - surfaced as an error event
                self._emit({"event": "error", "code": "internal_error", "message": str(exc)})
                keep_running = True
            self._check_link()
            if not keep_running:
                break
        self._emit({"event": "state", "value": "stopped"})

    def _dispatch(self, command: dict) -> bool:
        handlers = {
            "connect": self._handle_connect,
            "disconnect": self._handle_disconnect,
            "send": self._handle_send,
            "send_line": self._handle_send,  # alias used by GUI actions
            "jog": self._handle_jog,
            "status": self._handle_status,
            "settings": self._handle_settings,
            "write_setting": self._handle_write_setting,
            "preflight": self._handle_preflight,
            "stream": self._handle_stream,
            "heartbeat": self._handle_heartbeat,
        }
        handler = handlers.get(command.get("cmd"))
        if handler is None:
            self.emit_error("unknown_command", command=str(command.get("cmd")))
            return True
        return handler(command.get("params") or {})

    def emit_error(self, code: str, **extra) -> None:
        self._emit({"event": "error", "code": code, **extra})

    def _emit_transport_error(self, exc: Exception, default_code: str, **extra) -> None:
        if isinstance(exc, ResponseDesync):
            self._emit({"event": "error", "code": "response_desync", "message": str(exc), **extra})
        else:
            self._emit({"event": "error", "code": default_code, "message": str(exc), **extra})

    # --- lost link ----------------------------------------------------------

    def _check_link(self) -> bool:
        """Detect a closed or lost transport and report it; True if it was lost."""
        connection = self._connection
        if connection is None or not connection.is_closed:
            return False
        self._link_lost("the link to the controller was closed or lost")
        return True

    def _check_watchdog(self) -> None:
        """Feed-hold the machine if the GUI heartbeat stops during a stream."""
        if self._heartbeat_interval <= 0 or self.state != STREAMING:
            return
        if self._watchdog_fired:
            return
        if time.monotonic() - self._last_heartbeat <= self._heartbeat_interval:
            return
        connection = self._connection
        if connection is None:
            return
        try:
            connection.send_realtime(REALTIME_COMMANDS["hold"])
        except Exception:  # noqa: BLE001
            return
        self._watchdog_fired = True
        self._emit({"event": "watchdog_hold"})

    def _link_lost(self, message: str) -> None:
        """Drop a dead connection so the GUI never shows it as connected.

        No motion is resumed automatically: the user must reconnect and start
        again (the controller may still be executing buffered moves).
        """
        connection, self._connection = self._connection, None
        if connection is not None:
            with contextlib.suppress(Exception):  # the link is already dead
                connection.close()
        self._approved_job = None
        self._rejected_job = None
        self._cancel_event.clear()
        self._clear_realtime()
        self._set_state(DISCONNECTED)
        self.emit_error("link_lost", message=message)
        self._emit({"event": "disconnected"})

    # --- real-time commands -----------------------------------------------

    def _queue_realtime(self, params: dict) -> None:
        """Accept a real-time byte without placing it behind G-code lines."""
        command = params.get("command")
        if command not in REALTIME_COMMANDS:
            self.emit_error("invalid_command", command="realtime")
            return
        connection = self._connection
        if connection is None:
            self.emit_error("not_connected")
            return
        data = REALTIME_COMMANDS[command]
        if command == "jog_cancel":
            self._invalidate_pending_jogs()
        try:
            connection.send_realtime(data)
        except Exception as exc:  # noqa: BLE001 - surfaced as an error event
            self.emit_error("link_lost", message=str(exc))
            self._link_lost(str(exc))
            return
        self._on_realtime_written(data)

    def _invalidate_pending_jogs(self) -> None:
        """Purge queued jog steps so cancel cannot be overtaken by them."""
        self._jog_generation += 1
        kept = []
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                break
            if command.get("cmd") == "jog":
                continue
            kept.append(command)
        for command in kept:
            self._commands.put(command)

    def _pump_realtime(self) -> None:
        """Write queued real-time bytes from the worker thread only."""
        while True:
            try:
                data = self._realtime_queue.get_nowait()
            except queue.Empty:
                return
            try:
                self._connection.send_realtime(data)
            except (TimeoutError, ConnectionError, ResponseDesync) as exc:
                self.emit_error("realtime_failed", message=str(exc))
                return
            self._on_realtime_written(data)

    def _on_realtime_written(self, data: bytes) -> None:
        """Announce a real-time byte and apply its local safety reaction.

        A soft reset discards GRBL's buffered lines, so the streamer must stop
        immediately: otherwise it waits forever for acknowledgements that will
        never arrive and the panel still looks like a job is running. The byte
        itself is sent first, in both idle and streaming states.
        """
        self._emit({"event": "realtime", "command": _REALTIME_NAMES.get(data, "unknown")})
        if data == CMD_SOFT_RESET:
            if self.state == STREAMING:
                self._cancel_event.set()
            self._approved_job = None
            self._rejected_job = None
            self._emit({"event": "reset", "command": "reset"})

    def _clear_realtime(self) -> None:
        """Discard stale bytes when the link is replaced or closed."""
        while True:
            try:
                self._realtime_queue.get_nowait()
            except queue.Empty:
                return

    # --- safety helpers ---------------------------------------------------

    def _prepare_job(self, params: dict, command: str):
        """Analyse and check a program with fresh controller data."""
        lines = params.get("lines")
        if not isinstance(lines, list):
            self.emit_error("invalid_command", command=command)
            return None
        require_confirmation = params.get("require_confirmation", True)
        clean = params.get("clean", False)
        if not isinstance(require_confirmation, bool) or not isinstance(clean, bool):
            self.emit_error("invalid_command", command=command)
            return None
        reasons = validate_job_lines(lines, clean=clean)
        if reasons:
            self.emit_error("invalid_job_lines", reasons=reasons)
            return None
        try:
            settings = self._connection.read_settings(
                timeout=params.get("timeout") or 10.0
            )
            status_offset = self._connection.work_offset(
                timeout=params.get("status_timeout") or 2.0
            )
            # Read active WCS so analysis starts from the real modal state.
            active_wcs = "G54"
            try:
                state = self._connection.read_gcode_state(
                    timeout=params.get("status_timeout") or 2.0
                )
            except (TimeoutError, ConnectionError, ResponseDesync) as exc:
                self.emit_error("preflight_unavailable", message=str(exc))
                return None
            if state is None:
                self.emit_error(
                    "preflight_unavailable",
                    message="could not read $G parser state",
                )
                return None
            active_wcs = state.wcs
            analysis = analyze(lines, initial_wcs=active_wcs)
            wcs_offsets = None
            try:
                wcs_offsets = self._connection.read_work_offsets(
                    timeout=params.get("status_timeout") or 5.0
                )
            except (TimeoutError, ConnectionError, ResponseDesync) as exc:
                # Fall back only when every referenced WCS is the active one and
                # we have its status offset. Other WCS offsets cannot be guessed.
                if (
                    status_offset is not None
                    and analysis.wcs_switches
                    and all(name == active_wcs for name in analysis.wcs_switches)
                ):
                    wcs_offsets = {active_wcs: status_offset}
                else:
                    self.emit_error("preflight_unavailable", message=str(exc))
                    return None
            # The status WCO belongs to the active WCS, not necessarily G54.
            if wcs_offsets is None and status_offset is not None:
                wcs_offsets = {active_wcs: status_offset}
        except (TimeoutError, ConnectionError, ResponseDesync) as exc:
            self.emit_error("preflight_unavailable", message=str(exc))
            return None
        limits = MachineLimits.from_settings(settings)
        result = check_job(
            analysis,
            limits,
            require_confirmation=require_confirmation,
            work_offset=status_offset,
            wcs_offsets=wcs_offsets,
        )
        return (clean, tuple(lines)), result

    # --- command handlers -------------------------------------------------

    def _handle_connect(self, params: dict) -> bool:
        if self.state != DISCONNECTED:
            self.emit_error("already_connected", state=self.state)
            return True
        factory = self._factories.get(params.get("kind"))
        if factory is None:
            self.emit_error("unknown_transport", transport=params.get("kind"))
            return True
        transport = None
        try:
            transport = factory(params)
            transport.open()
            connection = GrblConnection(transport)
            timeout = params.get("timeout")
            version = (
                connection.connect(timeout=timeout) if timeout else connection.connect()
            )
        except Exception as exc:  # noqa: BLE001 - surfaced as an error event
            if transport is not None:
                transport.close()
            self._connection = None
            self._approved_job = None
            self._rejected_job = None
            self._clear_realtime()
            self._set_state(DISCONNECTED)
            self.emit_error("connect_failed", message=str(exc))
            return True
        self._connection = connection
        self._approved_job = None
        self._rejected_job = None
        self._clear_realtime()
        self._set_state(CONNECTED)
        self._emit({"event": "connected", "version": version})
        return True

    def _handle_disconnect(self, _params: dict) -> bool:
        if self.state == STREAMING:
            # Defensive: submit() rejects it earlier; only reachable via a
            # command queued exactly at the streaming boundary.
            self.emit_error("busy_streaming", command="disconnect")
            return True
        if self._connection is None:
            self.emit_error("not_connected")
            return True
        self._connection.close()
        self._connection = None
        self._approved_job = None
        self._rejected_job = None
        self._clear_realtime()
        self._set_state(DISCONNECTED)
        self._emit({"event": "disconnected"})
        return True

    def _handle_send(self, params: dict) -> bool:
        if self._connection is None:
            self.emit_error("not_connected")
            return True
        line = params.get("line")
        if not isinstance(line, str):
            self.emit_error("invalid_command", command="send")
            return True
        try:
            parsed = self._connection.send_line(line, timeout=params.get("timeout") or 10.0)
        except (TimeoutError, ConnectionError, ResponseDesync) as exc:
            self._emit_transport_error(exc, "response_timeout", command="send")
            return True
        self._emit({"event": "response", **_response_payload(parsed)})
        return True

    @staticmethod
    def _jog_number(value: float) -> str:
        """Format a jog number without scientific notation."""
        text = f"{float(value):.3f}".rstrip("0").rstrip(".")
        return text or "0"

    def _handle_jog(self, params: dict) -> bool:
        """Run one explicit incremental jog step (``$J=G21G91``)."""
        if self._connection is None:
            self.emit_error("not_connected")
            return True
        if self.state == STREAMING:
            self.emit_error("job_running", message="Jog disabled while a program is running")
            return True
        generation = params.get("_jog_generation")
        if generation is not None and generation != self._jog_generation:
            return True
        axis = params.get("axis")
        distance = params.get("distance")
        feed = params.get("feed")
        if axis not in ("X", "Y", "Z"):
            self.emit_error("invalid_command", command="jog")
            return True
        if not all(isinstance(value, (int, float)) and math.isfinite(value)
                   for value in (distance, feed)):
            self.emit_error("invalid_command", command="jog")
            return True
        distance = float(distance)
        feed = float(feed)
        if distance == 0 or feed <= 0:
            self.emit_error("invalid_command", command="jog")
            return True
        if abs(distance) > 1000 or feed > 10000:
            self.emit_error("invalid_command", command="jog")
            return True
        try:
            status = self._connection.poll_status(timeout=1.0)
        except (TimeoutError, ConnectionError, ResponseDesync) as exc:
            self.emit_error("preflight_unavailable", message=str(exc))
            return True
        if status.state.lower().startswith("alarm"):
            self.emit_error("alarm_active", state=status.state)
            return True
        if generation is not None and generation != self._jog_generation:
            return True
        line = (
            f"$J=G21G91{axis}{self._jog_number(distance)}"
            f"F{self._jog_number(feed)}"
        )
        try:
            response = self._connection.send_line(line, timeout=params.get("timeout") or 2.0)
        except (TimeoutError, ConnectionError, ResponseDesync) as exc:
            self._emit_transport_error(exc, "response_timeout", command="jog")
            return True
        self._emit(
            {
                "event": "jog",
                "axis": axis,
                "distance": distance,
                "feed": feed,
                "line": line,
            }
        )
        self._emit({"event": "response", **_response_payload(response)})
        return True

    def _emit_status(self, status) -> None:
        """Forward one status report to the GUI, from polling or streaming."""
        self._emit(
            {
                "event": "status",
                "state": status.state,
                "mpos": list(status.mpos) if status.mpos is not None else None,
                "wpos": list(status.wpos) if status.wpos is not None else None,
                "wco": list(status.wco) if status.wco is not None else None,
                "overrides": (
                    list(status.overrides) if status.overrides is not None else None
                ),
                "feed": status.feed,
                "spindle": status.spindle,
                "pins": status.pins,
                "accessories": status.accessories,
                "line": status.line,
                "buffer": list(status.buffer) if status.buffer is not None else None,
            }
        )

    def _handle_status(self, params: dict) -> bool:
        if self._connection is None:
            self.emit_error("not_connected")
            return True
        try:
            status = self._connection.poll_status(timeout=params.get("timeout") or 2.0)
        except (TimeoutError, ConnectionError, ResponseDesync):
            self.emit_error("response_timeout", command="status")
            return True
        self._emit_status(status)
        return True

    def _handle_heartbeat(self, params: dict) -> bool:
        """Record a GUI heartbeat so the watchdog can detect a frozen UI."""
        self._last_heartbeat = time.monotonic()
        self._watchdog_fired = False
        return True

    def _handle_settings(self, params: dict) -> bool:
        if self._connection is None:
            self.emit_error("not_connected")
            return True
        try:
            settings = self._connection.read_settings(
                timeout=params.get("timeout") or 10.0
            )
        except (TimeoutError, ConnectionError, ResponseDesync):
            self.emit_error("response_timeout", command="settings")
            return True
        limits = MachineLimits.from_settings(settings)
        self._emit(
            {
                "event": "settings",
                "values": settings,
                "limits": limits.as_dict() if limits is not None else None,
            }
        )
        return True

    def _handle_write_setting(self, params: dict) -> bool:
        if self._connection is None:
            self.emit_error("not_connected")
            return True
        code = params.get("code")
        value = params.get("value")
        if not isinstance(code, str) or not isinstance(value, (int, float)):
            self.emit_error("invalid_command", command="write_setting")
            return True
        line = f"${code}={value}"
        try:
            parsed = self._connection.send_line(line, timeout=params.get("timeout") or 10.0)
        except (TimeoutError, ConnectionError, ResponseDesync) as exc:
            self.emit_error("response_timeout", command="write_setting", message=str(exc))
            return True
        self._emit({"event": "setting_written", "code": code, "value": value,
                    "response": _response_payload(parsed)})
        return True

    def _handle_preflight(self, params: dict) -> bool:
        if self._connection is None:
            self.emit_error("not_connected")
            return True
        prepared = self._prepare_job(params, "preflight")
        if prepared is None:
            self._approved_job = None
            self._rejected_job = None
            return True
        key, result = prepared
        if result.accepted:
            self._approved_job = (key, result.requires_confirmation)
            self._rejected_job = None
        else:
            self._approved_job = None
            self._rejected_job = (key, list(result.reasons))
        self._emit({"event": "preflight", **result.as_dict()})
        return True

    def _handle_stream(self, params: dict) -> bool:
        if self._connection is None:
            self.emit_error("not_connected")
            return True
        if self.state == STREAMING:
            self.emit_error("busy_streaming", command="stream")
            return True
        lines = params.get("lines")
        if not isinstance(lines, list):
            self.emit_error("invalid_command", command="stream")
            return True
        check_mode = params.get("check_mode", False)
        confirmed = params.get("confirmed", False)
        clean = params.get("clean", False)
        if (
            not isinstance(check_mode, bool)
            or not isinstance(confirmed, bool)
            or not isinstance(clean, bool)
        ):
            self.emit_error("invalid_command", command="stream")
            return True

        key = (clean, tuple(lines))
        if self._approved_job is None or self._approved_job[0] != key:
            if self._rejected_job is not None and self._rejected_job[0] == key:
                self.emit_error(
                    "preflight_rejected", reasons=list(self._rejected_job[1])
                )
            else:
                self.emit_error("preflight_required", command="stream")
            return True
        prepared = self._prepare_job(
            {
                "lines": lines,
                "require_confirmation": self._approved_job[1],
                "clean": clean,
                "timeout": params.get("timeout"),
                "status_timeout": params.get("status_timeout"),
            },
            "stream",
        )
        if prepared is None:
            self._approved_job = None
            self._rejected_job = None
            return True
        _, result = prepared
        if not result.accepted:
            self._approved_job = None
            self._rejected_job = (key, list(result.reasons))
            self.emit_error("preflight_rejected", reasons=result.reasons)
            return True
        if not check_mode and result.requires_confirmation and not confirmed:
            self.emit_error("confirmation_required", command="stream")
            return True

        if self._cancel_event.is_set():
            # A cancel issued before this point is latched: send nothing.
            self._cancel_event.clear()
            self._approved_job = None
            self._rejected_job = None
            self._emit(
                {
                    "event": "stream_done",
                    "sent": 0,
                    "acked": 0,
                    "completed": False,
                    "cancelled": True,
                    "check_mode": False,
                    "errors": [],
                    "alarms": [],
                }
            )
            return True

        if check_mode:
            try:
                response = self._connection.send_line("$C")
            except (TimeoutError, ConnectionError, ResponseDesync) as exc:
                self._approved_job = None
                self._rejected_job = None
                self.emit_error("check_mode_on_failed", message=str(exc))
                return True
            if not isinstance(response, Ok):
                self._approved_job = None
                self._rejected_job = None
                self.emit_error(
                    "check_mode_on_failed", response=_response_payload(response)
                )
                return True
            self._emit({"event": "check_mode", "enabled": True})

        acked = 0

        def report_progress(line: int) -> None:
            nonlocal acked
            acked += 1
            self._emit(
                {
                    "event": "stream_progress",
                    "line": line,
                    "acked": acked,
                    "total": len(lines),
                    "check_mode": check_mode,
                }
            )

        def report_sent(line: int, code: str) -> None:
            """Announce the line being executed before its motion completes."""
            self._emit(
                {
                    "event": "stream_line",
                    "line": line,
                    "code": code,
                    "total": len(lines),
                    "check_mode": check_mode,
                }
            )

        result_stream = StreamResult()
        self._last_heartbeat = time.monotonic()
        self._watchdog_fired = False
        self._set_state(STREAMING)
        try:
            result_stream = self._connection.stream(
                lines,
                stop_event=self._cancel_event,
                realtime_queue=self._realtime_queue,
                on_realtime=self._on_realtime_written,
                on_progress=report_progress,
                on_status=self._emit_status,
                on_sent=report_sent,
                clean=clean,
                on_tick=self._check_watchdog,
            )
        except (TimeoutError, ConnectionError, ResponseDesync) as exc:
            self.emit_error("stream_failed", message=str(exc))
            if isinstance(exc, ConnectionError):
                self._link_lost(str(exc))
        finally:
            if self._connection is not None:
                self._set_state(CONNECTED)
            self._approved_job = None
            self._rejected_job = None
            self._cancel_event.clear()
            if check_mode and self._connection is not None:
                try:
                    off_response = self._connection.send_line("$C")
                except (TimeoutError, ConnectionError, ResponseDesync) as exc:
                    self.emit_error("check_mode_off_failed", message=str(exc))
                else:
                    if isinstance(off_response, Ok):
                        self._emit({"event": "check_mode", "enabled": False})
                    else:
                        self.emit_error(
                            "check_mode_off_failed",
                            response=_response_payload(off_response),
                        )

        self._emit(
            {
                "event": "stream_done",
                "total": len(lines),
                "sent": result_stream.sent,
                "acked": result_stream.acked,
                "completed": result_stream.completed,
                "cancelled": result_stream.cancelled,
                "check_mode": check_mode,
                "errors": [_response_payload(e) for e in result_stream.errors],
                "alarms": [_response_payload(a) for a in result_stream.alarms],
                "refused_line": result_stream.refused_line,
            }
        )
        return True
