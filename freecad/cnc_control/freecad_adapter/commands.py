"""FreeCAD GUI commands for the CNC Control workbench (audit 2, section 3.2)."""

from pathlib import Path

from freecad.cnc_control.freecad_adapter.host import translate

_ICON = Path(__file__).resolve().parents[1] / "resources" / "icons" / "CNCControl.svg"


def _make_command(method_name, menu_text, tooltip):
    """Factory returning a FreeCAD command class delegating to a panel method."""

    class _Cmd:
        def __init__(self, workbench_provider):
            self._workbench_provider = workbench_provider

        def GetResources(self):
            return {
                "MenuText": translate("CncControl", menu_text),
                "ToolTip": translate("CncControl", tooltip),
                "Pixmap": str(_ICON),
            }

        def IsActive(self):
            return True

        def Activated(self):
            workbench = self._workbench_provider()
            panel = getattr(workbench, "panel", None)
            if panel is not None and hasattr(panel, method_name):
                getattr(panel, method_name)()

    _Cmd.__name__ = "CNCControl_" + method_name.title().replace("_", "")
    return _Cmd


# Command registry: (name, panel method, menu text, tooltip)
_COMMANDS = [
    ("CNCControl_Connect", "connect", "Connect", "Open the selected transport"),
    ("CNCControl_Disconnect", "disconnect", "Disconnect", "Close the link"),
    ("CNCControl_Home", "home", "Home ($H)", "Run the homing cycle"),
    ("CNCControl_Unlock", "unlock", "Unlock ($X)", "Clear an alarm state"),
    ("CNCControl_SoftReset", "soft_reset", "Soft reset", "Stop the program and clear buffers"),
    ("CNCControl_LoadJob", "load_cam_job", "Load CAM job", "Post-process the selected CAM Job"),
    ("CNCControl_LoadFile", "load_gcode_file", "Load G-code file…", "Load an exported .nc file"),
    ("CNCControl_Preflight", "preflight", "Preflight check", "Run pre-job checks"),
    ("CNCControl_Start", "start_job", "Start job", "Confirm and start the loaded program"),
    ("CNCControl_Hold", "hold", "Hold", "Feed hold"),
    ("CNCControl_Resume", "resume", "Resume", "Resume after a hold"),
    ("CNCControl_Stop", "stop", "Stop", "Stop the program (soft reset)"),
    ("CNCControl_SendJob", "send_job", "Send selected CAM Job", "Post-process and send"),
]


def command_name():
    return "CNCControl_SendJob"


def register_all_commands(workbench_provider):
    """Register every CNC command with FreeCAD (best effort, no-op outside)."""
    try:
        import freecad.cnc_control.freecad_adapter.workbench as _wb_mod
        _FreeCADGui = getattr(_wb_mod, "_FreeCADGui", None)
    except Exception:  # noqa: BLE001
        _FreeCADGui = None
    if _FreeCADGui is None:
        try:
            import FreeCADGui as _FreeCADGui  # type: ignore[import-not-found]
        except ImportError:  # pragma: no cover
            return {}
    if not hasattr(_FreeCADGui, "addCommand"):
        return {}
    result = {}
    for name, method, _mt, _tt in _COMMANDS:
        cls = _make_command(method, _mt, _tt)
        _FreeCADGui.addCommand(name, cls(lambda: workbench_provider))
        result[name] = cls
    return result


# Menu/toolbar layout (audit 2, section 3.2)
MACHINE_MENU = ["CNCControl_Connect", "CNCControl_Disconnect", "CNCControl_Home",
                "CNCControl_Unlock", "CNCControl_SoftReset"]
JOB_MENU = ["CNCControl_LoadJob", "CNCControl_LoadFile", "CNCControl_Preflight",
            "CNCControl_Start", "CNCControl_Hold", "CNCControl_Resume",
            "CNCControl_Stop"]
ALL_MENUS = MACHINE_MENU + JOB_MENU