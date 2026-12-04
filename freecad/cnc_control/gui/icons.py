"""Button icons shipped with the add-on.

The glyphs are simple SVG drawings authored for this project, in the same
palette as the workbench icon. No third-party icon set or licence is involved.
Qt loads them through its normal SVG support; text labels remain visible so
the buttons stay understandable without icon rendering.
"""

from functools import cache
from pathlib import Path

from freecad.cnc_control.freecad_adapter.qt import QtCore, QtGui

_ICON_DIR = Path(__file__).resolve().parents[1] / "resources" / "icons"

ICON_NAMES = frozenset(
    {
        "connect",
        "disconnect",
        "detect_ports",
        "fake_grbl",
        "hold",
        "resume",
        "play",
        "pause",
        "start",
        "spindle_stop",
        "reset",
        "jog_cancel",
        "send_job",
        "load_file",
        "rerun",
        "home",
        "unlock",
        "preflight",
        "feed",
        "rapid",
        "spindle",
        "jog_x_minus",
        "jog_x_plus",
        "jog_y_minus",
        "jog_y_plus",
        "jog_z_minus",
        "jog_z_plus",
    }
)


def icon_path(name: str) -> Path:
    """Return the SVG file registered under ``name``."""
    if name not in ICON_NAMES:
        raise KeyError(f"Unknown CNC Control icon: {name}")
    return _ICON_DIR / f"{name}.svg"


@cache
def icon(name: str) -> QtGui.QIcon:
    """Return the cached Qt icon for ``name``."""
    return QtGui.QIcon(str(icon_path(name)))


def set_button_icon(button, name: str, size: int = 16) -> None:
    """Attach an icon and record its name so tests can check the mapping."""
    button.setIcon(icon(name))
    button.setIconSize(QtCore.QSize(size, size))
    button.setProperty("cncIcon", name)
