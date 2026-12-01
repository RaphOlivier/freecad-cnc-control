"""The vendored pyserial must really work when the system has none.

FreeCAD does not ship pyserial, so a user installing the add-on from the Addon
Manager relies on the copy in ``freecad/cnc_control/_vendor/serial``.
"""

import sys
from pathlib import Path

import pytest

from freecad.cnc_control.core import transport
from freecad.cnc_control.core.transport import SerialTransport, TransportError

VENDOR_DIR = Path(transport.__file__).resolve().parents[1] / "_vendor"


def _is_serial_module(name: str) -> bool:
    return name == "serial" or name.startswith("serial.")


@pytest.fixture
def without_system_pyserial(monkeypatch):
    """Hide any installed pyserial, then restore every touched module and path."""
    saved = {name: mod for name, mod in sys.modules.items() if _is_serial_module(name)}
    for name in saved:
        del sys.modules[name]
    hidden_paths = [
        entry
        for entry in sys.path
        if (Path(entry or ".") / "serial" / "__init__.py").exists()  # any pyserial copy
    ]
    monkeypatch.setattr(sys, "path", [e for e in sys.path if e not in hidden_paths])
    yield
    for name in [n for n in sys.modules if _is_serial_module(n)]:
        del sys.modules[name]
    sys.modules.update(saved)


def test_vendored_pyserial_is_used_when_the_system_has_none(without_system_pyserial):
    module = transport._import_serial()
    assert module is not None
    assert VENDOR_DIR in Path(module.__file__).resolve().parents
    assert module.VERSION == "3.5"
    link = SerialTransport("loop://")  # pyserial's software loopback, no hardware
    link.open()
    try:
        link.write(b"ping\n")
        assert link.read_line(timeout=1.0) == "ping"
    finally:
        link.close()


def test_vendored_copy_can_enumerate_ports(without_system_pyserial):
    ports = transport.list_serial_ports()  # may be empty, must never raise
    assert isinstance(ports, list)
    assert VENDOR_DIR in Path(sys.modules["serial"].__file__).resolve().parents


def test_system_pyserial_wins_over_the_vendored_copy():
    module = transport._import_serial()
    assert module is not None
    assert VENDOR_DIR not in Path(module.__file__).resolve().parents
    assert str(VENDOR_DIR) not in sys.path


def test_missing_everywhere_gives_a_clear_error(without_system_pyserial, monkeypatch, tmp_path):
    monkeypatch.setattr(transport, "_VENDOR_DIR", tmp_path)  # an empty directory
    with pytest.raises(TransportError) as raised:
        SerialTransport("COM1").open()
    assert "pyserial" in str(raised.value)
    assert str(tmp_path) in str(raised.value)
    assert transport.list_serial_ports() == []


def test_vendored_pyserial_keeps_its_license():
    text = (VENDOR_DIR / "serial" / "LICENSE.txt").read_text(encoding="utf-8")
    assert "Redistribution and use in source and binary forms" in text
