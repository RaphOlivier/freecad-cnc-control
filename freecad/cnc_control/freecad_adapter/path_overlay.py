"""Temporary Coin nodes showing the G-code path and the tool position.

Only this module imports FreeCAD and pivy, and both imports are lazy so the
adapter can be tested without a FreeCAD installation. The nodes are attached to
the active 3D view's scene graph: no document object is created or modified, so
the overlay can never be saved in the user's document.
"""

from __future__ import annotations

from freecad.cnc_control.core.gcode import analyze
from freecad.cnc_control.core.path_progress import PathProgress

_OVERLAY_NAME = "CncControlPathOverlay"
_PLANNED_COLOR = (0.35, 0.35, 0.35)
_MACHINED_COLOR = (0.0, 0.85, 0.25)
_MARKER_COLOR = (1.0, 0.25, 0.1)
_MARKER_RADIUS = 1.0  # mm, in the same program coordinates as the path


class _DocumentObserver:
    """Forwards document deletion to the overlay without touching documents."""

    def __init__(self, overlay: PathOverlay) -> None:
        self._overlay = overlay

    def slotDeletedDocument(self, _document) -> None:
        """Remove the nodes before their view disappears."""
        self._overlay.clear(reset_tool=True)


class PathOverlay:
    """Draw planned/machine path prefixes and a tool marker in the 3D view."""

    def __init__(self, coin=None, view_provider=None) -> None:
        self._coin = coin
        self._view_provider = view_provider
        self._app = None
        self._observer = None
        self._scene = None
        self._root = None
        self._progress: PathProgress | None = None
        self._tool_position: tuple[float, float, float] | None = None
        self._machined_line = None
        self._machined_counts: tuple[int, ...] = ()
        self._machined_applied = 0  # entries already written to the Coin field
        self._marker_switch = None
        self._marker_transform = None

    @property
    def revealed_count(self) -> int:
        """Number of path segments already revealed."""
        return self._progress.revealed_count if self._progress is not None else 0

    def _coin_module(self):
        if self._coin is None:  # pragma: no cover - inside FreeCAD
            from pivy import coin  # type: ignore[import-not-found]

            self._coin = coin
        return self._coin

    def _view(self):
        if self._view_provider is not None:
            return self._view_provider()
        try:  # pragma: no cover - only outside FreeCAD
            import FreeCADGui  # type: ignore[import-not-found]
        except ImportError:
            return None
        document = FreeCADGui.activeDocument()
        return document.activeView() if document is not None else None

    def observe_documents(self, app=None) -> None:
        """Register once, so a deleted document cannot leave stale nodes."""
        if self._observer is not None:
            return
        if app is None:  # pragma: no cover - inside FreeCAD
            try:
                import FreeCAD as app  # type: ignore[import-not-found]
            except ImportError:
                return
        self._app = app
        self._observer = _DocumentObserver(self)
        app.addDocumentObserver(self._observer)

    def close(self) -> None:
        """Detach the nodes and unregister the document observer."""
        self.clear(reset_tool=True)
        if self._observer is not None and self._app is not None:
            remove = getattr(self._app, "removeDocumentObserver", None)
            if remove is not None:
                remove(self._observer)
        self._observer = None
        self._app = None

    def _detach(self) -> None:
        """Remove the current root from its scene without resetting the job."""
        scene, root = self._scene, self._root
        self._scene = None
        if scene is None or root is None:
            return
        try:
            find = getattr(scene, "findChild", None)
            if find is None or find(root) >= 0:
                scene.removeChild(root)
        except RuntimeError:
            # Closing the document may already have destroyed the Coin scene
            # and its nodes before this slot runs; there is nothing left to
            # detach and the stale references must still be dropped.
            pass

    def clear(self, reset_tool: bool = False) -> None:
        """Remove the overlay from the scene graph and forget the job."""
        self._detach()
        self._root = None
        self._progress = None
        self._machined_line = None
        self._machined_counts = ()
        self._machined_applied = 0
        self._marker_switch = None
        self._marker_transform = None
        if reset_tool:
            self._tool_position = None

    def _attach(self) -> bool:
        """Attach to the current 3D view; return False when there is no view."""
        if self._root is None:
            return False
        view = self._view()
        scene = view.getSceneGraph() if view is not None else None
        if scene is None:
            return False
        if scene != self._scene:
            self._detach()
            scene.addChild(self._root)
            self._scene = scene
        return True

    def _make_path(self, coin, points, counts, color, width):
        separator = coin.SoSeparator()
        rgb = coin.SoBaseColor()
        rgb.rgb.setValue(color)
        style = coin.SoDrawStyle()
        style.lineWidth.setValue(width)
        coordinates = coin.SoCoordinate3()
        if points:
            coordinates.point.setValues(0, len(points), points)
        line = coin.SoLineSet()
        if counts:
            line.numVertices.setValues(0, len(counts), counts)
        else:
            line.numVertices.deleteValues(0)
        separator.addChild(style)
        separator.addChild(rgb)
        separator.addChild(coordinates)
        separator.addChild(line)
        return separator, line

    def _build_nodes(self, points=(), counts=()) -> None:
        coin = self._coin_module()
        root = coin.SoSeparator()
        root.setName(_OVERLAY_NAME)
        if points:
            planned, _line = self._make_path(
                coin, points, counts, _PLANNED_COLOR, 1.0
            )
            machined, machined_line = self._make_path(
                coin, points, (), _MACHINED_COLOR, 3.0
            )
            root.addChild(planned)
            root.addChild(machined)
            self._machined_line = machined_line
            self._machined_counts = tuple(counts)
            self._machined_applied = 0
        else:
            self._machined_line = None
            self._machined_counts = ()

        marker = coin.SoSeparator()
        rgb = coin.SoBaseColor()
        rgb.rgb.setValue(_MARKER_COLOR)
        transform = coin.SoTransform()
        transform.translation.setValue((0.0, 0.0, 0.0))
        sphere = coin.SoSphere()
        sphere.radius.setValue(_MARKER_RADIUS)
        marker.addChild(rgb)
        marker.addChild(transform)
        marker.addChild(sphere)
        switch = coin.SoSwitch()
        switch.addChild(marker)
        switch.whichChild.setValue(-1)
        root.addChild(switch)

        self._root = root
        self._marker_switch = switch
        self._marker_transform = transform

    def set_program(self, lines) -> bool:
        """Replace the previous path with one built from post-processed lines."""
        position = self._tool_position
        self.clear()
        analysis = analyze(lines)
        if not analysis.segments:
            if position is not None:
                self.set_tool_position(position)
            return False
        points = [point for segment in analysis.segments for point in segment.points]
        counts = [len(segment.points) for segment in analysis.segments]
        self._progress = PathProgress(analysis)
        self._build_nodes(points, counts)
        attached = self._attach()
        if position is not None:
            self.set_tool_position(position)
        return attached

    def set_progress(self, line: int) -> bool:
        """Reveal the segments completed by an acknowledged source line."""
        if self._progress is None or not self._progress.advance(line):
            return False
        self._attach()
        if self._machined_line is not None:
            self._reveal_machined_segments()
        return True

    def _reveal_machined_segments(self) -> None:
        """Append the newly revealed segments to the machined path.

        Only the new entries are written: rewriting the whole revealed prefix at
        every acknowledged line costs more and more as the job advances.
        """
        field = self._machined_line.numVertices
        target = self.revealed_count
        if target < self._machined_applied:  # progress never goes back; be safe
            field.deleteValues(0)
            self._machined_applied = 0
        if target > self._machined_applied:
            new = list(self._machined_counts[self._machined_applied : target])
            field.setValues(self._machined_applied, len(new), new)
            self._machined_applied = target

    def set_tool_position(self, point) -> bool:
        """Move the marker to work coordinates and show it."""
        if point is None:
            return self.clear_tool_position()
        values = tuple(float(value) for value in point[:3])
        if len(values) != 3:
            return False
        self._tool_position = values
        if self._root is None:
            self._build_nodes()
        self._attach()
        self._marker_transform.translation.setValue(values)
        self._marker_switch.whichChild.setValue(0)
        return True

    def clear_tool_position(self) -> bool:
        """Hide the marker, for example when the link goes down."""
        self._tool_position = None
        if self._marker_switch is not None:
            self._marker_switch.whichChild.setValue(-1)
        return True
