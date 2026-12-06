"""Headless tests for the temporary Coin path overlay."""

from types import SimpleNamespace

from freecad.cnc_control.freecad_adapter.path_overlay import PathOverlay


class Field:
    """Minimal stand-in for a Coin field."""

    def __init__(self) -> None:
        self.values: list | tuple | float | int = []
        self.writes: list[tuple[int, int]] = []

    def setValue(self, *values) -> None:
        self.values = list(values) if len(values) > 1 else values[0]

    def setValues(self, start, count, values) -> None:
        # Like Coin's SoMField::setValues: write at ``start`` and grow if needed.
        current = list(self.values) if isinstance(self.values, list) else []
        current[start : start + count] = list(values)
        self.values = current
        self.writes.append((start, count))

    def deleteValues(self, start) -> None:
        self.values = []


class Node:
    """Minimal stand-in for a Coin node."""

    def __init__(self) -> None:
        self.children: list[Node] = []
        self.name: str | None = None

    def addChild(self, child) -> None:
        self.children.append(child)

    def removeChild(self, child) -> None:
        self.children.remove(child)

    def findChild(self, child) -> int:
        return self.children.index(child) if child in self.children else -1

    def setName(self, name: str) -> None:
        self.name = name


class SoSeparator(Node):
    pass


class SoSwitch(Node):
    def __init__(self) -> None:
        super().__init__()
        self.whichChild = Field()


class SoCoordinate3(Node):
    def __init__(self) -> None:
        super().__init__()
        self.point = Field()


class SoLineSet(Node):
    def __init__(self) -> None:
        super().__init__()
        self.numVertices = Field()


class SoBaseColor(Node):
    def __init__(self) -> None:
        super().__init__()
        self.rgb = Field()


class SoDrawStyle(Node):
    def __init__(self) -> None:
        super().__init__()
        self.lineWidth = Field()


class SoTransform(Node):
    def __init__(self) -> None:
        super().__init__()
        self.translation = Field()


class SoSphere(Node):
    def __init__(self) -> None:
        super().__init__()
        self.radius = Field()


COIN = SimpleNamespace(
    SoSeparator=SoSeparator,
    SoSwitch=SoSwitch,
    SoCoordinate3=SoCoordinate3,
    SoLineSet=SoLineSet,
    SoBaseColor=SoBaseColor,
    SoDrawStyle=SoDrawStyle,
    SoTransform=SoTransform,
    SoSphere=SoSphere,
)


class View:
    def __init__(self, scene) -> None:
        self.scene = scene

    def getSceneGraph(self):
        return self.scene


class App:
    """Fake App module: only the observer API the overlay is allowed to use."""

    def __init__(self) -> None:
        self.observers: list[object] = []

    def addDocumentObserver(self, observer) -> None:
        self.observers.append(observer)

    def removeDocumentObserver(self, observer) -> None:
        self.observers.remove(observer)


def find(node, node_type):
    if isinstance(node, node_type):
        return node
    for child in node.children:
        found = find(child, node_type)
        if found is not None:
            return found
    return None


def make_overlay():
    scene = Node()
    overlay = PathOverlay(coin=COIN, view_provider=lambda: View(scene))
    return overlay, scene


def test_program_creates_only_scene_nodes(qapp):
    overlay, scene = make_overlay()

    assert overlay.set_program(["G21 G90", "G0 X1", "G1 Y2"]) is True

    assert len(scene.children) == 1
    assert isinstance(scene.children[0], SoSeparator)
    assert scene.children[0].name == "CncControlPathOverlay"
    assert find(scene, SoCoordinate3).point.values == [
        (0.0, 0.0, 0.0),
        (1.0, 0.0, 0.0),
        (1.0, 0.0, 0.0),
        (1.0, 2.0, 0.0),
    ]
    assert len([node for node in _walk(scene) if isinstance(node, SoLineSet)]) == 2
    assert isinstance(find(scene, SoSwitch), SoSwitch)


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def test_progress_reveals_a_prefix_and_marker_follows_work_position(qapp):
    overlay, scene = make_overlay()
    overlay.set_program(["G21 G90", "G0 X1", "G1 Y2"])
    line_sets = [node for node in _walk(scene) if isinstance(node, SoLineSet)]
    revealed = line_sets[1].numVertices

    assert revealed.values == []
    assert overlay.set_progress(2) is True
    assert revealed.values == [2]
    assert overlay.set_progress(3) is True
    assert revealed.values == [2, 2]
    assert overlay.set_progress(3) is False

    switch = find(scene, SoSwitch)
    assert switch.whichChild.values == -1
    overlay.set_tool_position((1.0, 2.0, 3.0))
    assert find(scene, SoTransform).translation.values == (1.0, 2.0, 3.0)
    assert switch.whichChild.values == 0
    overlay.clear_tool_position()
    assert switch.whichChild.values == -1


def test_deleting_a_document_removes_overlay_without_touching_it(qapp):
    overlay, scene = make_overlay()
    app = App()
    overlay.observe_documents(app=app)
    overlay.set_program(["G21 G90", "G0 X1"])
    assert len(scene.children) == 1
    assert len(app.observers) == 1

    app.observers[0].slotDeletedDocument(object())

    assert scene.children == []
    assert overlay.revealed_count == 0
    assert overlay.set_progress(2) is False

    overlay.close()
    assert app.observers == []


def test_empty_program_is_not_attached(qapp):
    overlay, scene = make_overlay()

    assert overlay.set_program(["(no motion)"]) is False
    assert scene.children == []


def test_destroyed_scene_is_tolerated_when_a_document_closes(qapp):
    """FreeCAD may destroy the Coin scene before the observer slot runs."""

    class DestroyedScene(Node):
        def findChild(self, child):
            raise RuntimeError("Internal C++ object already deleted")

    scene = DestroyedScene()
    overlay = PathOverlay(coin=COIN, view_provider=lambda: View(scene))
    app = App()
    overlay.observe_documents(app=app)
    overlay.set_program(["G21 G90", "G0 X1"])

    # No exception, and the overlay forgets the job so a later document can
    # attach a fresh path.
    app.observers[0].slotDeletedDocument(object())

    assert overlay.revealed_count == 0
    assert overlay.set_progress(2) is False

    overlay.close()
    assert app.observers == []


def test_progress_writes_only_the_newly_revealed_segments(qapp):
    overlay, scene = make_overlay()
    overlay.set_program(["G21 G90", "G0 X1", "G1 Y2", "G1 X3"])
    line_sets = [node for node in _walk(scene) if isinstance(node, SoLineSet)]
    revealed = line_sets[1].numVertices
    revealed.writes.clear()

    overlay.set_progress(2)
    overlay.set_progress(3)
    overlay.set_progress(4)

    # One segment per call at a growing offset, never the whole prefix again:
    # copying it every time made big jobs slower and slower.
    assert revealed.writes == [(0, 1), (1, 1), (2, 1)]
    assert revealed.values == [2, 2, 2]
