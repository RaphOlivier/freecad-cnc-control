"""Workbench lifecycle tests with a fake FreeCADGui and host."""

from freecad.cnc_control.freecad_adapter import workbench as workbench_module
from freecad.cnc_control.freecad_adapter.qt import QtCore, QtGui, QtWidgets
from tests.gui.test_adapter import FakeHost
from tests.gui.test_panel import FakeOverlay


class FakeBridge(QtCore.QObject):
    """Bridge protocol fake used by the panel."""

    event_received = QtCore.Signal(dict)

    def __init__(self) -> None:
        super().__init__()
        self.started = False

    def start(self) -> None:
        self.started = True

    def submit(self, _command: dict) -> None:
        return

    def realtime(self, _command: str) -> None:
        return

    def cancel(self) -> None:
        return

    def stop(self) -> None:
        return


class FakeGui:
    """Stand-in for FreeCADGui's registration API."""

    Workbench = object

    def __init__(self) -> None:
        self.added: list[object] = []
        self.commands: dict[str, object] = {}

    def addWorkbench(self, instance) -> None:
        self.added.append(instance)

    def addCommand(self, name, command) -> None:
        self.commands[name] = command


def test_workbench_hides_fake_control_without_developer_mode(qapp):
    host = FakeHost()
    wb = workbench_module.CncControlWorkbench(
        host=host, bridge_factory=FakeBridge, developer_mode=False
    )
    wb.Activated()
    assert wb.fake_control_panel is None
    assert wb._fake_dock is None


def test_workbench_creates_one_dock_and_starts_the_bridge(qapp):
    host = FakeHost()
    bridges: list[FakeBridge] = []

    def factory():
        bridge = FakeBridge()
        bridges.append(bridge)
        return bridge

    wb = workbench_module.CncControlWorkbench(
        host=host, bridge_factory=factory, developer_mode=True
    )
    assert wb.GetClassName() == "Gui::PythonWorkbench"
    assert wb.Icon.endswith("CNCControl.svg")

    wb.Activated()
    wb.Activated()  # idempotent: no second dock or bridge

    assert len(bridges) == 1
    assert bridges[0].started is True
    assert wb._dock is not None
    assert wb._dock.objectName() == "CncControlPanel"
    assert wb._fake_dock is not None
    assert wb._fake_dock.objectName() == "FakeGrblControlPanel"
    assert host.added == [wb._dock, wb._fake_dock]


def test_fake_control_dock_keeps_the_simulator_separate(qapp):
    host = FakeHost()
    created: list[QtWidgets.QWidget] = []

    def factory():
        panel = QtWidgets.QWidget()
        created.append(panel)
        return panel

    wb = workbench_module.CncControlWorkbench(
        host=host, bridge_factory=FakeBridge, fake_panel_factory=factory,
        developer_mode=True,
    )

    wb.Activated()

    assert created == [wb.fake_control_panel]
    assert wb._fake_dock.widget() is wb.fake_control_panel
    assert wb._fake_dock.allowedAreas() == QtCore.Qt.AllDockWidgetAreas
    assert wb._fake_dock.features() & QtWidgets.QDockWidget.DockWidgetClosable
    assert wb._fake_dock.isHidden() is False


def test_workbench_wires_both_job_sources(qapp, monkeypatch):
    exported = lambda: None
    internal = lambda: None
    monkeypatch.setattr(workbench_module, "exported_job", exported)
    monkeypatch.setattr(workbench_module, "post_process_selected_job", internal)
    wb = workbench_module.CncControlWorkbench(
        host=FakeHost(), bridge_factory=FakeBridge
    )

    wb.Activated()

    assert wb._panel._exported_job_source is exported
    assert wb._panel._job_source is internal


def test_workbench_shares_one_overlay_with_the_panel(qapp):
    overlay = FakeOverlay()
    wb = workbench_module.CncControlWorkbench(
        host=FakeHost(), bridge_factory=FakeBridge, overlay_factory=lambda: overlay
    )

    wb.Activated()

    assert overlay.observed is True
    assert wb.panel._overlay is overlay


def test_register_workbench_uses_freecadgui(monkeypatch):
    gui = FakeGui()
    monkeypatch.setattr(workbench_module, "_FreeCADGui", gui)

    workbench_module.register_workbench()

    assert len(gui.added) == 1
    assert isinstance(gui.added[0], workbench_module.CncControlWorkbench)


def test_dock_allows_all_areas_floating_and_host_palette(qapp):
    host = FakeHost()
    host.window.setPalette(QtGui.QPalette(QtGui.QColor("#123456")))
    wb = workbench_module.CncControlWorkbench(
        host=host, bridge_factory=FakeBridge, developer_mode=True
    )

    wb.Activated()

    expected = QtGui.QColor("#123456")
    features = wb._dock.features()
    assert wb._dock.allowedAreas() == QtCore.Qt.AllDockWidgetAreas
    assert features & QtWidgets.QDockWidget.DockWidgetClosable
    assert features & QtWidgets.QDockWidget.DockWidgetMovable
    assert features & QtWidgets.QDockWidget.DockWidgetFloatable
    assert wb._dock.palette().color(QtGui.QPalette.Window) == expected
    assert wb._panel.palette().color(QtGui.QPalette.Window) == expected
    assert wb._fake_dock.palette().color(QtGui.QPalette.Window) == expected
    assert wb.fake_control_panel.palette().color(QtGui.QPalette.Window) == expected


def test_dock_background_color_is_read_from_the_application_qss(qapp):
    app = QtWidgets.QApplication.instance()
    previous = app.styleSheet()
    app.setStyleSheet("QDockWidget { background-color: #191919; }")
    try:
        assert workbench_module.dock_background_color() == "#191919"
    finally:
        app.setStyleSheet(previous)


def test_tabified_floating_dock_gets_the_freecad_background(qapp):
    app = QtWidgets.QApplication.instance()
    previous = app.styleSheet()
    app.setStyleSheet("QDockWidget { background-color: #191919; }")
    try:
        host = FakeHost()
        wb = workbench_module.CncControlWorkbench(
            host=host, bridge_factory=FakeBridge
        )
        wb.Activated()

        model = QtWidgets.QDockWidget("Model", host.window)
        host.window.addDockWidget(QtCore.Qt.RightDockWidgetArea, model)
        host.window.tabifyDockWidget(model, wb._dock)
        wb._dock.setFloating(True)

        container = wb._floating_container()
        assert container is not None
        assert container is not host.window
        assert container.isWindow() is True
        assert container.testAttribute(QtCore.Qt.WA_WindowPropagation) is True
        assert "#191919" in container.styleSheet()
    finally:
        app.setStyleSheet(previous)


def test_reparented_dock_gets_the_host_background(qapp):
    """A grouped float reparents the dock instead of emitting topLevelChanged."""
    app = QtWidgets.QApplication.instance()
    previous = app.styleSheet()
    app.setStyleSheet("QDockWidget { background-color: #191919; }")
    try:
        host = FakeHost()
        wb = workbench_module.CncControlWorkbench(
            host=host, bridge_factory=FakeBridge
        )
        wb.Activated()

        # Qt's private QDockWidgetGroupWindow is not exposed to PySide, so a
        # plain top-level widget reproduces the parent change it performs.
        group = QtWidgets.QWidget()
        group.setWindowTitle("Floating group")
        wb._dock.setParent(group)
        app.processEvents()

        assert wb._dock.isWindow() is False  # Qt still flags grouped docks as docked
        assert wb._floating_container() is group
        assert group.testAttribute(QtCore.Qt.WA_WindowPropagation) is True
        assert group.testAttribute(QtCore.Qt.WA_StyledBackground) is True
        assert "#191919" in group.styleSheet()
    finally:
        app.setStyleSheet(previous)


def test_workbench_registers_send_job_command(qapp, monkeypatch):
    gui = FakeGui()
    monkeypatch.setattr(workbench_module, "_FreeCADGui", gui)
    wb = workbench_module.CncControlWorkbench(
        host=FakeHost(), bridge_factory=FakeBridge
    )

    wb.Activated()
    wb.Activated()

    name = "CNCControl_SendJob"
    assert list(gui.commands) == [name]
    command = gui.commands[name]
    assert command.IsActive() is True
    assert command.GetResources()["Pixmap"].endswith("CNCControl.svg")
    called: list[bool] = []
    wb._panel.send_job = lambda: called.append(True)
    command.Activated()
    assert called == [True]
