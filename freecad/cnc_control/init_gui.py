"""FreeCAD GUI entry point for the CNC Control workbench."""

import os

# Load translations if a compiled .qm is available next to this file.
try:
    import FreeCADGui as _FreeCADGui  # type: ignore[import-not-found]

    _here = os.path.dirname(os.path.abspath(__file__))
    _lang_dir = os.path.join(_here, "resources", "translations")
    if os.path.isdir(_lang_dir):
        _FreeCADGui.addLanguagePath(_lang_dir)
        _FreeCADGui.updateLocale()
except Exception:  # noqa: S110, BLE001  # pragma: no cover - outside FreeCAD
    pass

from freecad.cnc_control.freecad_adapter.workbench import register_workbench
from freecad.cnc_control.gui.preferences_page import register_preferences_page

register_preferences_page()
register_workbench()