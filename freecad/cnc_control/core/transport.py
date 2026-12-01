"""Byte transports for controller links (virtual only in tests)."""

import os
import queue
import socket
import sys
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Self


class TransportError(ConnectionError):
    """Transport-level failure (closed, broken connection).

    A ConnectionError, so the worker handles it like any lost link.
    """


class Transport(ABC):
    """Blocking byte transport with line helpers."""

    def __init__(self) -> None:
        self._closed = threading.Event()
        self._buffer = b""

    def open(self) -> None:
        """Prepare the link; no-op for transports ready on creation."""

    @abstractmethod
    def write(self, data: bytes) -> None:
        """Send raw bytes (G-code lines and real-time command bytes)."""

    @abstractmethod
    def read(self) -> bytes | None:
        """Return bytes now: data, b"" when idle, None once closed and drained."""

    def close(self) -> None:
        self._closed.set()

    @property
    def is_closed(self) -> bool:
        return self._closed.is_set()

    def read_line(self, timeout: float | None = None) -> str | None:
        """Return the next line without its newline; None when closed.

        With a timeout, raises TimeoutError when no line arrives in time.
        """
        deadline = time.monotonic() + timeout if timeout is not None else None
        while True:
            # Check the buffer FIRST: a previous read may already hold
            # complete lines (controllers can send several at once).
            if b"\n" in self._buffer:
                line, _, self._buffer = self._buffer.partition(b"\n")
                return line.decode(errors="replace").rstrip("\r")
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError(f"no line within {timeout} seconds")
            data = self.read()
            if data is None:
                if self._buffer:
                    line, self._buffer = self._buffer, b""
                    return line.decode(errors="replace")
                return None
            self._buffer += data

    def write_line(self, line: str) -> None:
        self.write(line.encode() + b"\n")

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


class MemoryTransport(Transport):
    """In-memory transport; use pair() to create two linked endpoints."""

    def __init__(
        self,
        incoming: "queue.Queue[bytes]",
        outgoing: "queue.Queue[bytes]",
        closed: threading.Event,
    ) -> None:
        super().__init__()
        self._incoming = incoming
        self._outgoing = outgoing
        self._shared_closed = closed

    @classmethod
    def pair(cls) -> tuple["MemoryTransport", "MemoryTransport"]:
        closed = threading.Event()
        to_a: queue.Queue[bytes] = queue.Queue()
        to_b: queue.Queue[bytes] = queue.Queue()
        return cls(to_a, to_b, closed), cls(to_b, to_a, closed)

    def write(self, data: bytes) -> None:
        if self._shared_closed.is_set():
            raise TransportError("transport is closed")
        self._outgoing.put(data)

    def read(self) -> bytes | None:
        """One bounded attempt; b"" when idle, None once closed and drained."""
        try:
            return self._incoming.get(timeout=0.05)
        except queue.Empty:
            return None if self._shared_closed.is_set() else b""

    def close(self) -> None:
        self._shared_closed.set()

    @property
    def is_closed(self) -> bool:
        return self._shared_closed.is_set()


class SocketTransport(Transport):
    """Client transport over TCP; used against virtual test servers only."""

    def __init__(self, host: str, port: int) -> None:
        super().__init__()
        self._host = host
        self._port = port
        self._sock: socket.socket | None = None

    def open(self) -> None:
        self._sock = socket.create_connection((self._host, self._port), timeout=5.0)
        self._sock.settimeout(0.05)

    def write(self, data: bytes) -> None:
        if self._sock is None:
            raise TransportError("socket is not open")
        try:
            self._sock.sendall(data)
        except OSError as exc:
            self._closed.set()
            raise TransportError(str(exc)) from exc

    def read(self) -> bytes | None:
        while not self._closed.is_set():
            if self._sock is None:
                return None
            try:
                data = self._sock.recv(4096)
            except TimeoutError:
                return b""
            except OSError as exc:
                self._closed.set()
                raise TransportError(str(exc)) from exc
            if not data:
                self._closed.set()  # EOF: the peer went away
                return None
            return data
        return None

    def close(self) -> None:
        super().close()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None


class PtyTransport(Transport):
    """Master side of a pseudo-terminal; the fake GRBL serves on the slave fd.

    POSIX only (Linux/macOS); used by tests, never with real hardware.
    """

    def __init__(self) -> None:
        super().__init__()
        if os.name != "posix":
            raise TransportError("pty transport requires a POSIX system")
        self._master_fd: int | None = None
        self._slave_fd: int | None = None

    def open(self) -> None:
        import pty
        import termios

        self._master_fd, self._slave_fd = pty.openpty()
        os.set_blocking(self._master_fd, False)
        attrs = termios.tcgetattr(self._slave_fd)
        # No echo, and non-canonical mode: real-time bytes like '?' have no
        # newline and must be delivered to the reader immediately.
        attrs[3] &= ~(termios.ECHO | termios.ICANON)
        termios.tcsetattr(self._slave_fd, termios.TCSANOW, attrs)

    @property
    def slave_fd(self) -> int:
        if self._slave_fd is None:
            raise TransportError("pty is not open")
        return self._slave_fd

    def write(self, data: bytes) -> None:
        if self._master_fd is None:
            raise TransportError("pty is not open")
        os.write(self._master_fd, data)

    def read(self) -> bytes | None:
        import select

        while not self._closed.is_set():
            if self._master_fd is None:
                return None
            ready, _, _ = select.select([self._master_fd], [], [], 0.05)
            if ready:
                try:
                    return os.read(self._master_fd, 4096)
                except OSError:
                    return None
            return b""
        return None

    def close(self) -> None:
        super().close()
        for fd in (self._master_fd, self._slave_fd):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        self._master_fd = None
        self._slave_fd = None

# Directory holding the vendored pyserial. The copy is kept byte-for-byte as
# released (its modules use absolute ``import serial`` statements), so it can
# only be imported as the top-level package ``serial``.
_VENDOR_DIR = Path(__file__).resolve().parents[1] / "_vendor"


def _load_pyserial():
    """Return ``(module, None)`` or ``(None, reason)``.

    The system pyserial always wins. When it is missing (FreeCAD does not ship
    it), the vendored copy is made importable by appending its parent
    directory to ``sys.path`` *last*, so it can never shadow a system install.
    """
    try:
        import serial  # type: ignore[import-not-found]

        return serial, None
    except ImportError:
        pass
    vendor = str(_VENDOR_DIR)
    added = vendor not in sys.path
    if added:
        sys.path.append(vendor)
    try:
        import serial  # type: ignore[import-not-found]

        return serial, None  # stays on sys.path: pyserial imports submodules lazily
    except ImportError as exc:
        if added:
            sys.path.remove(vendor)  # do not leave a useless entry behind
        return None, (
            f"pyserial is not installed and the vendored copy in {vendor} "
            f"could not be imported ({exc})"
        )


def _import_serial():
    """Return the pyserial module (system or vendored), or None."""
    return _load_pyserial()[0]


def list_serial_ports() -> list[tuple[str, str]]:
    """Return ``(device, description)`` pairs without opening any port.

    Enumeration is read-only and safe to call from the GUI. An empty list is
    returned when pyserial is unavailable or the platform cannot enumerate.
    """
    if _import_serial() is None:
        return []
    try:
        from serial.tools import list_ports  # type: ignore[import-not-found]

        return [
            (entry.device, entry.description or entry.device)
            for entry in list_ports.comports()
        ]
    except Exception:  # noqa: BLE001 - never break the GUI over enumeration
        return []


class SerialTransport(Transport):
    """Serial transport (pyserial) — the real hardware path.

    Uses serial_for_url, so URLs like loop:// work for hardware-free tests
    (with pyserial installed). pyserial is imported lazily at open().
    """

    def __init__(self, port: str, baudrate: int = 115200) -> None:
        super().__init__()
        self._port = port
        self._baudrate = baudrate
        self._serial = None

    def open(self) -> None:
        serial, reason = _load_pyserial()  # deferred: the package imports without pyserial
        if serial is None:
            raise TransportError(reason)
        self._serial = serial.serial_for_url(
            self._port, baudrate=self._baudrate, timeout=0.05
        )

    def write(self, data: bytes) -> None:
        if self._serial is None:
            raise TransportError("serial port is not open")
        try:
            self._serial.write(data)
        except Exception as exc:
            self._closed.set()  # cable pulled or port gone: the link is lost
            raise TransportError(str(exc)) from exc

    def read(self) -> bytes | None:
        port = self._serial
        if port is None:
            return None
        try:
            data = port.read(4096)
        except Exception as exc:
            self._closed.set()  # e.g. SerialException when a USB cable is pulled
            raise TransportError(str(exc)) from exc
        if data:
            return data
        return None if self._closed.is_set() else b""

    def close(self) -> None:
        super().close()
        if self._serial is not None:
            self._serial.close()
            self._serial = None
