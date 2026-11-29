"""Read-only serial port enumeration tests (no real port is accessed)."""

import sys
import types

from freecad.cnc_control.core.transport import list_serial_ports


class Entry:
    """Minimal stand-in for a pyserial ListPortInfo entry."""

    def __init__(self, device: str, description: str) -> None:
        self.device = device
        self.description = description


def install_fake_pyserial(monkeypatch, entries):
    serial = types.ModuleType("serial")
    tools = types.ModuleType("serial.tools")
    list_ports = types.ModuleType("serial.tools.list_ports")
    list_ports.comports = lambda: list(entries)
    monkeypatch.setitem(sys.modules, "serial", serial)
    monkeypatch.setitem(sys.modules, "serial.tools", tools)
    monkeypatch.setitem(sys.modules, "serial.tools.list_ports", list_ports)


def test_lists_devices_without_opening_them(monkeypatch):
    install_fake_pyserial(
        monkeypatch,
        [Entry("/dev/ttyUSB0", "USB serial"), Entry("/dev/ttyACM0", "")],
    )

    assert list_serial_ports() == [
        ("/dev/ttyUSB0", "USB serial"),
        ("/dev/ttyACM0", "/dev/ttyACM0"),
    ]


def test_missing_pyserial_returns_empty_list(monkeypatch):
    monkeypatch.setitem(sys.modules, "serial", None)

    assert list_serial_ports() == []
