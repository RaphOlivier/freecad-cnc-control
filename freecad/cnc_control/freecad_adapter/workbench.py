"""FreeCAD workbench registration and docked-panel lifecycle.

This is the only module that touches ``FreeCADGui``; the GUI and core packages
stay independent of FreeCAD. When FreeCAD is absent (tests), the workbench
base class falls back to ``object`` so lifecycle code can still be tested.
"""

import os
import re
from pathlib import Path

from freecad.cnc_control.freecad_adapter.cam import (
    exported_job,
    post_process_selected_job,
)
from freecad.cnc_control.freecad_adapter.commands import (
    JOB_MENU,
    MACHINE_MENU,
    register_all_commands,
)
from freecad.cnc_control.freecad_adapter.host import FreeCADHost, attach_dock, translate
from freecad.cnc_control.freecad_adapter.path_overlay import PathOverlay
from freecad.cnc_control.freecad_adapter.qt import QtCore, QtWidgets
from freecad.cnc_control.freecad_adapter.viewport_status import ViewportStatusOverlay
from freecad.cnc_control.gui.fake_grbl_panel import FakeGrblControlPanel
from freecad.cnc_control.gui.panel import CncControlPanel
from freecad.cnc_control.gui.worker_bridge import WorkerBridge

try:  # pragma: no cover - exercised inside FreeCAD
    import FreeCADGui as _FreeCADGui  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - outside FreeCAD
    _FreeCADGui = None

_WorkbenchBase = _FreeCADGui.Workbench if _FreeCADGui is not None else object
_ICON = Path(__file__).resolve().parents[1] / "resources" / "icons" / "CNCControl.svg"
_DOCK_BACKGROUND = re.compile(
    r"(?:^|[\s,])QDockWidget\s*\{[^}]*?background-color:\s*([^;]+);", re.MULTILINE
)


def dock_background_color() -> str | None:
    """Read the resolved QDockWidget background from FreeCAD's application QSS."""
    app = QtWidgets.QApplication.instance()
    if app is None:
        return None
    match = _DOCK_BACKGROUND.search(app.styleSheet())
    return match.group(1).strip() if match else None


class _DockThemeWatcher(QtCore.QObject):
    """Watch for Qt reparenting the dock into a floating group window.

    Dragging a tabbed dock out of the main window does not emit
    ``QDockWidget.topLevelChanged``: Qt keeps those docks flagged as docked and
    moves them into a private ``QDockWidgetGroupWindow``. ``ParentChange`` is
    the event that actually announces the new top-level container.
    """

    def __init__(self, owner) -> None:
        super().__init__()
        self._owner = owner

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if event.type() in (QtCore.QEvent.ParentChange, QtCore.QEvent.Show):
            self._owner._apply_floating_theme()
        return False


class CncControlWorkbench(_WorkbenchBase):
    """Minimal workbench that owns the docked control panel."""

    MenuText = translate("CncControl", "CNC Control")
    ToolTip = translate("CncControl", "Drive GRBL 1.1 controllers from FreeCAD")
    Icon = str(_ICON)

    def __init__(self, host=None, bridge_factory=None, overlay_factory=None,
                 fake_panel_factory=None, developer_mode=None) -> None:
        super().__init__()
        self._host = host or FreeCADHost()
        self._bridge_factory = bridge_factory or WorkerBridge
        self._overlay_factory = overlay_factory or PathOverlay
        self._fake_panel_factory = fake_panel_factory or FakeGrblControlPanel
        self._overlay = None
        self._viewport_status = None
        self._bridge = None
        self._panel = None
        self._dock = None
        self._fake_panel = None
        self._fake_dock = None
        self._theme_watcher = None
        self._command_registered = False
        self._registered_commands = {}
        if developer_mode is None:
            self._developer_mode = self._read_developer_mode(self._host)
        else:
            self._developer_mode = bool(developer_mode)

    @staticmethod
    def _read_developer_mode(host) -> bool:
        from freecad.cnc_control.gui.preferences import load_preferences

        try:
            return bool(load_preferences().developer_mode)
        except Exception:  # noqa: BLE001  # pragma: no cover - outside FreeCAD
            return os.environ.get("CNC_CONTROL_DEV") == "1"

    @property
    def panel(self):
        """Return the docked panel, used by the CAM Job command."""
        return self._panel

    @property
    def fake_control_panel(self):
        """Return the separate dock that only drives the virtual emulator."""
        return self._fake_panel

    def _register_commands(self) -> None:
        """Register the CNC command set once when FreeCAD is available."""
        if self._command_registered or _FreeCADGui is None:
            return
        if not hasattr(_FreeCADGui, "addCommand"):
            return
        self._registered_commands = register_all_commands(self)
        self._command_registered = True

    def _floating_container(self):
        """Return the top-level widget Qt creates when a dock is floated."""
        if self._dock is None:
            return None
        if self._dock.isWindow():
            return self._dock
        parent = self._dock.parentWidget()
        main_window = self._host.main_window()
        if parent is not None and parent.isWindow() and parent is not main_window:
            return parent
        return None

    def _apply_floating_theme(self) -> None:
        """Keep host colours when the dock is docked, floated or regrouped."""
        palette = self._host.main_window().palette()
        self._dock.setPalette(palette)
        self._panel.setPalette(palette)
        container = self._floating_container()
        if container is None or container is self._host.main_window():
            return
        # Qt does not propagate palettes into a newly created top-level window.
        container.setAttribute(QtCore.Qt.WA_WindowPropagation, True)
        color = dock_background_color()
        if color is None:
            return
        if not container.objectName():
            container.setObjectName("CncControlFloatingDock")
        # The group window is a plain QWidget subclass: a name-selector rule is
        # only painted when styled backgrounds are enabled for it.
        container.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        container.setStyleSheet(
            f"QWidget#{container.objectName()} {{ background-color: {color}; }}"
        )

    def Initialize(self) -> None:
        """Create the bridge, panel, dock and command once."""
        if self._dock is not None:
            return
        self._bridge = self._bridge_factory()
        self._bridge.start()
        self._overlay = self._overlay_factory()
        self._overlay.observe_documents()
        self._viewport_status = ViewportStatusOverlay()
        self._panel = CncControlPanel(
            self._bridge,
            job_source=post_process_selected_job,
            exported_job_source=exported_job,
            overlay=self._overlay,
            viewport_status=self._viewport_status,
            developer_mode=self._developer_mode,
        )
        self._panel.set_developer_mode_callback(self._set_developer_mode)
        dock = QtWidgets.QDockWidget(translate("CncControl", "CNC Control"))
        self._dock = attach_dock(self._host, dock, "CncControlPanel")
        self._dock.setWidget(self._panel)
        self._dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        self._dock.setFeatures(
            QtWidgets.QDockWidget.DockWidgetClosable
            | QtWidgets.QDockWidget.DockWidgetMovable
            | QtWidgets.QDockWidget.DockWidgetFloatable
        )
        self._dock.setMinimumSize(200, 120)
        palette = self._host.main_window().palette()
        self._dock.setPalette(palette)
        self._panel.setPalette(palette)
        self._theme_watcher = _DockThemeWatcher(self)
        self._dock.installEventFilter(self._theme_watcher)
        self._dock.topLevelChanged.connect(
            lambda _floating: self._apply_floating_theme()
        )

        self._fake_panel = self._fake_panel_factory()
        fake_dock = QtWidgets.QDockWidget(
            translate("FakeGrblControl", "Fake GRBL Control (test only)")
        )
        self._fake_dock = attach_dock(
            self._host, fake_dock, "FakeGrblControlPanel"
        )
        self._fake_dock.setWidget(self._fake_panel)
        self._fake_dock.setAllowedAreas(QtCore.Qt.AllDockWidgetAreas)
        self._fake_dock.setFeatures(
            QtWidgets.QDockWidget.DockWidgetClosable
            | QtWidgets.QDockWidget.DockWidgetMovable
            | QtWidgets.QDockWidget.DockWidgetFloatable
        )
        self._fake_dock.setMinimumSize(240, 180)
        self._fake_dock.setPalette(palette)
        self._fake_panel.setPalette(palette)
        if not self._developer_mode:
            self._fake_dock.hide()

        self._register_commands()
        if hasattr(self, "appendToolbar"):  # pragma: no cover - FreeCAD only
            try:
                self.appendToolbar("CNC Machine", MACHINE_MENU[:5])
                self.appendToolbar("CNC Job", MACHINE_MENU[5:] + JOB_MENU)
                self.appendMenu("CNC", ["CNC Machine"] + MACHINE_MENU)
                self.appendMenu("CNC", ["CNC Job"] + JOB_MENU)
            except Exception:  # noqa: BLE001, S110
                # Happens in tests or when the workbench isn't registered in FreeCADGui.
                pass

    def _set_developer_mode(self, enabled: bool) -> None:
        self._developer_mode = bool(enabled)
        if self._fake_dock is not None:
            if enabled:
                self._fake_dock.show()
                self._fake_dock.raise_()
            else:
                self._fake_dock.hide()
        if self._panel is not None and hasattr(self._panel, "set_developer_mode_ui"):
            self._panel.set_developer_mode_ui(enabled)

    def Activated(self) -> None:
        """Show the panel when the workbench becomes active."""
        self.Initialize()
        self._dock.show()
        self._dock.raise_()
        if self._fake_dock is not None and self._developer_mode:
            self._fake_dock.show()
            self._fake_dock.raise_()
        if self._panel is not None and hasattr(self._panel, "show_first_run_if_needed"):
            try:
                self._panel.show_first_run_if_needed(parent=self._dock)
            except Exception:  # noqa: BLE001, S110
                pass

    def Deactivated(self) -> None:
        """Keep the panel and link alive when another workbench is selected."""

    def GetClassName(self) -> str:
        """Required FreeCAD Python-workbench class name."""
        return "Gui::PythonWorkbench"


def register_workbench() -> None:
    """Register one workbench instance with FreeCAD."""
    if _FreeCADGui is None:  # pragma: no cover - guarded by init_gui.py
        raise RuntimeError("FreeCADGui is not available")
    _FreeCADGui.addWorkbench(CncControlWorkbench())
