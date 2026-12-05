"""Character-counting G-code streamer for GRBL 1.1.

Sends lines while the bytes in flight fit in GRBL's serial RX buffer
(128 bytes per the official documentation), tracks one pending length per
sent line, and releases it on each ok/error response. Push messages
(banner, [MSG:...], status reports) never acknowledge a line. Any error:
stops sending, then remaining in-flight acknowledgements are drained; any
ALARM: aborts immediately. A line that can never fit the buffer is never
sent and ends the stream incomplete, with ``refused_line`` set.

Comments and whitespace are removed before sending only when ``clean=True``;
otherwise the source text is sent verbatim. Line numbers, progress and
``on_sent`` always refer to the source lines.

Sources: https://github.com/gnea/grbl/wiki/Grbl-v1.1-Interface (streaming
protocols section).
"""

import queue
import threading
from collections import deque
from dataclasses import dataclass, field

from freecad.cnc_control.core.gcode import sanitize_line
from freecad.cnc_control.core.grbl_protocol import (
    Alarm,
    Error,
    Ok,
    StatusReport,
    parse_line,
)

RX_BUFFER_SIZE = 128  # GRBL serial receive buffer, bytes (Interface wiki)


@dataclass
class StreamResult:
    """Outcome of a streaming run."""

    sent: int = 0
    acked: int = 0
    errors: list[Error] = field(default_factory=list)
    alarms: list[Alarm] = field(default_factory=list)
    completed: bool = False
    cancelled: bool = False
    refused_line: int | None = None  # 1-based line that can never fit the buffer


class CharacterCountingStreamer:
    """Stream G-code lines over a Transport using character counting."""

    def __init__(self, transport, rx_buffer_size: int = RX_BUFFER_SIZE) -> None:
        self._transport = transport
        self._limit = rx_buffer_size
        self._inflight = 0
        # (bytes sent, 1-based source line number) for each unacknowledged line
        self._pending: deque[tuple[int, int]] = deque()

    @property
    def inflight_bytes(self) -> int:
        """Bytes sent to GRBL but not yet acknowledged."""
        return self._inflight

    def write_realtime(self, data: bytes) -> None:
        """Send a real-time command byte (hold, resume, status query, ...)."""
        self._transport.write(data)

    def _can_send(self, line: str) -> bool:
        size = len(line.encode()) + 1  # payload + newline
        return self._inflight + size <= self._limit

    def _send(self, line: str, number: int) -> None:
        data = line.encode() + b"\n"
        self._transport.write(data)
        self._inflight += len(data)
        self._pending.append((len(data), number))

    def _ack(self) -> int:
        size, number = self._pending.popleft()
        self._inflight -= size
        return number

    def run(
        self,
        lines,
        stop_event: threading.Event | None = None,
        realtime_queue: "queue.Queue[bytes] | None" = None,
        on_realtime=None,
        on_progress=None,
        on_status=None,
        on_sent=None,
        clean: bool = False,
        on_tick=None,
    ) -> StreamResult:
        """Stream lines; returns a StreamResult. Never sends past the buffer.

        Real-time bytes are drained from ``realtime_queue`` at every loop head
        and written before the next poll, so they never wait for G-code acks.
        ``on_progress`` receives the 1-based source line number for each
        acknowledged line; error lines consume an ack but are not reported as
        machined progress. ``on_status`` receives interleaved status reports,
        so position queries made during the stream do not wait until its end.
        ``on_tick`` is called at every loop iteration (at least every read
        timeout), so the caller can run safety checks such as a UI watchdog
        while this call blocks. It must be quick and must not raise.
        ``on_sent`` receives the 1-based line number and the source text as
        soon as a line is written, before its acknowledgement arrives. With
        ``clean`` disabled the source text is sent unchanged.
        """
        result = StreamResult()
        # (1-based source number, source text, text actually sent)
        waiting = deque(
            (number, text, sanitize_line(text) if clean else text)
            for number, text in enumerate(lines, start=1)
        )
        while waiting or self._pending:
            if realtime_queue is not None:
                while True:
                    try:
                        data = realtime_queue.get_nowait()
                    except queue.Empty:
                        break
                    self.write_realtime(data)
                    if on_realtime is not None:
                        on_realtime(data)
            if on_tick is not None:
                on_tick()
            if stop_event is not None and stop_event.is_set():
                result.cancelled = True
                return result
            if not result.errors and not result.alarms:
                while waiting and self._can_send(waiting[0][2]):
                    number, source, wire = waiting.popleft()
                    self._send(wire, number)
                    result.sent += 1
                    if on_sent is not None:
                        on_sent(number, source)
            if (result.errors or result.alarms) and not self._pending:
                return result  # error: everything in flight is drained, stop here
            if waiting and not self._pending and not self._can_send(waiting[0][2]):
                result.refused_line = waiting[0][0]
                return result  # head line can never fit: never send it
            try:
                response = self._transport.read_line(timeout=0.2)
            except TimeoutError:
                continue  # loop head re-checks stop_event
            if response is None:
                return result  # transport closed under our feet
            parsed = parse_line(response)
            if isinstance(parsed, Error):
                result.errors.append(parsed)
                if self._pending:
                    self._ack()  # the failed line is acknowledged with error:x
            elif isinstance(parsed, Alarm):
                result.alarms.append(parsed)
                return result  # abort: position may be lost
            elif isinstance(parsed, Ok):
                if not self._pending:
                    continue  # stray ok: nothing is waiting for it
                number = self._ack()
                result.acked += 1
                if on_progress is not None:
                    on_progress(number)
            elif isinstance(parsed, StatusReport) and on_status is not None:
                on_status(parsed)
            # Push messages (welcome, [MSG:...]) do not acknowledge.
        result.completed = not result.errors and not result.alarms
        return result
