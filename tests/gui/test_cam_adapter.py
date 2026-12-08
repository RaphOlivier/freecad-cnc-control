"""FreeCAD CAM adapter tests with fake Path objects (no FreeCAD needed)."""

import builtins
import sys
import types
from types import SimpleNamespace
from typing import ClassVar

from freecad.cnc_control.freecad_adapter import cam as cam_adapter


class FakeCommand:
    def __init__(self, name, parameters=None) -> None:
        self.Name = name
        self.Parameters = parameters or {}


class FakePath:
    def __init__(self, commands) -> None:
        self.Commands = commands


class FakeOperation:
    def __init__(self, label, commands=None, group=None, active=True) -> None:
        self.Label = label
        self.Name = label
        self.Active = active
        self.Path = FakePath(commands or [])
        if group is not None:
            self.Group = group


class FakeJob:
    def __init__(self, operations) -> None:
        self.Operations = SimpleNamespace(Group=operations)


def install_fake_gui(monkeypatch, objects) -> None:
    gui = types.ModuleType("FreeCADGui")
    gui.Selection = SimpleNamespace(
        getSelectionEx=lambda: [SimpleNamespace(Object=obj) for obj in objects]
    )
    monkeypatch.setitem(sys.modules, "FreeCADGui", gui)


def test_find_parent_job_walks_inlist_to_the_job(qapp):
    job = FakeJob([])
    operations_group = SimpleNamespace(InList=[job])
    operation = SimpleNamespace(InList=[operations_group])

    assert cam_adapter._find_parent_job(operation) is job
    assert cam_adapter._find_parent_job(job) is job


def test_find_parent_job_ignores_cycles_and_non_cam_objects(qapp):
    first = SimpleNamespace(InList=[])
    second = SimpleNamespace(InList=[first])
    first.InList = [second]

    assert cam_adapter._find_parent_job(first) is None


def test_selected_job_does_not_import_legacy_pathutils(qapp, monkeypatch):
    real_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "PathUtils":
            raise AssertionError("the legacy PathUtils import must not be used")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    job = FakeJob([])
    install_fake_gui(monkeypatch, [job])

    assert cam_adapter.selected_job() is job


def test_post_process_selected_job_reads_active_operations(qapp, monkeypatch):
    job = FakeJob(
        [
            FakeOperation(
                "Pocket",
                [
                    FakeCommand("G0", {"X": 1.0}),
                    FakeCommand("G1", {"X": 2.0, "F": 100.0}),
                ],
            ),
            FakeOperation("Disabled", [FakeCommand("G1", {"X": 9.0})], active=False),
            FakeOperation(
                "Group",
                group=[
                    FakeOperation(
                        "Child", [FakeCommand("G1", {"Y": 3.0})]
                    )
                ],
            ),
        ]
    )
    install_fake_gui(monkeypatch, [object()])
    monkeypatch.setattr(cam_adapter, "_find_parent_job", lambda _obj: job)
    monkeypatch.setattr(cam_adapter, "_is_active", lambda op: op.Active)

    result = cam_adapter.post_process_selected_job()

    assert result is not None
    assert result.operations == ["Pocket", "Child"]
    assert result.lines[-6:] == [
        "G0X1",
        "G1X2F100",
        "(OP: Child)",
        "G1Y3",
        "M5",
        "M9",
    ]
    assert all("Disabled" not in line for line in result.lines)


class FakeController:
    def __init__(self, number, label) -> None:
        self.ToolNumber = number
        self.Label = label


class FakePostProcessor:
    """Stand-in for FreeCAD's post processor, recording editor suppression."""

    instances: ClassVar[list["FakePostProcessor"]] = []

    def __init__(self, job, name) -> None:
        self.job = job
        self.name = name
        self.values: dict[str, object] = {}
        self.instances.append(self)

    @staticmethod
    def exists(name) -> bool:
        return name in {"grbl", "legacy"}

    def process_arguments(self):
        return True, None

    def export(self):
        """Mirror PostProcessor.export(): arguments, then postables."""
        accepted, _arguments = self.process_arguments()
        if not accepted:
            return None
        return self.process_postables()

    def process_postables(self):
        assert self.values["SHOW_EDITOR"] is False
        return [
            ("allitems", "(header)\nG21\nG1 X10 F600\n"),
            ("fixture2", "G1 X20 F600\n"),
        ]


class LegacyPostProcessor(FakePostProcessor):
    """Mimic WrapperPost: its script's export() bypasses process_postables()."""

    def export(self):
        self.legacy_exported = True
        return [("allitems", "(legacy)\nG1 X5 F100\n")]

    def process_postables(self):
        raise AssertionError("a legacy script must not use process_postables()")


class FakePostProcessorFactory:
    @staticmethod
    def get_post_processor(job, name):
        cls = LegacyPostProcessor if name == "legacy" else FakePostProcessor
        return cls(job, name)


def install_fake_path(monkeypatch) -> None:
    """Install the small subset of FreeCAD's Path package used by export."""
    path_module = types.ModuleType("Path")
    path_module.Preferences = SimpleNamespace(
        defaultPostProcessor=lambda: "grbl"
    )
    base_module = types.ModuleType("Path.Base")
    util_module = types.ModuleType("Path.Base.Util")
    util_module.activeForOp = lambda op: bool(getattr(op, "Active", True))
    util_module.toolControllerForOp = lambda op: getattr(op, "ToolController", None)
    post_module = types.ModuleType("Path.Post")
    processor_module = types.ModuleType("Path.Post.Processor")
    processor_module.PostProcessor = FakePostProcessor
    processor_module.PostProcessorFactory = FakePostProcessorFactory

    base_module.Util = util_module
    path_module.Base = base_module
    path_module.Post = post_module
    post_module.Processor = processor_module
    for name, module in (
        ("Path", path_module),
        ("Path.Base", base_module),
        ("Path.Base.Util", util_module),
        ("Path.Post", post_module),
        ("Path.Post.Processor", processor_module),
    ):
        monkeypatch.setitem(sys.modules, name, module)


def test_exported_job_uses_freecad_post_processor_and_job_data(qapp, monkeypatch):
    controller = FakeController(1, "6mm endmill")
    operation = FakeOperation(
        "Pocket",
        [FakeCommand("G1", {"X": 10.0})],
        active=True,
    )
    operation.ToolController = controller
    job = FakeJob([operation])
    job.PostProcessor = "grbl"
    job.CycleTime = "0:00:12"
    install_fake_gui(monkeypatch, [job])
    monkeypatch.setattr(cam_adapter, "_find_parent_job", lambda _obj: job)
    install_fake_path(monkeypatch)
    FakePostProcessor.instances.clear()

    result = cam_adapter.exported_job()

    assert result is not None
    assert result.lines == [
        "(header)", "G21", "G1 X10 F600", "G1 X20 F600"
    ]
    assert result.operations == ["Pocket"]
    assert result.tools == ["T1 6mm endmill"]
    assert result.cycle_time == "0:00:12"
    assert result.post_processor == "grbl"
    assert result.source == "freecad-export"
    assert result.warnings  # two sections would be two files in FreeCAD
    assert len(FakePostProcessor.instances) == 1


def test_exported_job_uses_the_legacy_script_export_verbatim(qapp, monkeypatch):
    job = FakeJob([FakeOperation("Pocket", [FakeCommand("G1", {"X": 1.0})])])
    job.PostProcessor = "legacy"
    install_fake_gui(monkeypatch, [job])
    monkeypatch.setattr(cam_adapter, "_find_parent_job", lambda _obj: job)
    install_fake_path(monkeypatch)
    LegacyPostProcessor.instances.clear()

    result = cam_adapter.exported_job()

    assert result is not None
    assert result.lines == ["(legacy)", "G1 X5 F100"]
    assert result.post_processor == "legacy"
    assert result.source == "freecad-export"
    assert getattr(LegacyPostProcessor.instances[0], "legacy_exported", False) is True


def test_exported_job_without_selection_returns_none(qapp, monkeypatch):
    install_fake_gui(monkeypatch, [])
    install_fake_path(monkeypatch)

    assert cam_adapter.exported_job() is None


def test_no_selection_returns_none(qapp, monkeypatch):
    install_fake_gui(monkeypatch, [])

    assert cam_adapter.selected_job() is None
    assert cam_adapter.post_process_selected_job() is None


def test_job_without_active_commands_returns_none(qapp, monkeypatch):
    job = FakeJob([FakeOperation("Empty", active=False)])
    install_fake_gui(monkeypatch, [object()])
    monkeypatch.setattr(cam_adapter, "_find_parent_job", lambda _obj: job)
    monkeypatch.setattr(cam_adapter, "_is_active", lambda op: op.Active)

    assert cam_adapter.post_process_selected_job() is None
