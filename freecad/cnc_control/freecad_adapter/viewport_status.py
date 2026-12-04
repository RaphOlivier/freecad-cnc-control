"""Viewport status overlay (transparent text) for FreeCAD 3D view.

Uses Coin SoAnnotation/SoText2 so it floats over geometry with no opaque panel.
Lazy imports keep it testable outside FreeCAD.
"""

from __future__ import annotations


class ViewportStatusOverlay:
    def __init__(self, coin=None, view_provider=None) -> None:
        self._coin = coin
        self._view_provider = view_provider
        self._scene = None
        self._root = None
        self._text = None
        self._color = None

    def _coin_module(self):
        if self._coin is None:  # pragma: no cover
            from pivy import coin  # type: ignore[import-not-found]

            self._coin = coin
        return self._coin

    def _view(self):
        if self._view_provider is not None:
            return self._view_provider()
        try:  # pragma: no cover
            import FreeCADGui  # type: ignore[import-not-found]
        except ImportError:
            return None
        doc = FreeCADGui.activeDocument()
        return doc.activeView() if doc is not None else None

    def _ensure(self) -> bool:
        view = self._view()
        scene = view.getSceneGraph() if view is not None else None
        if scene is None:
            return False
        if self._root is None:
            coin = self._coin_module()
            root = coin.SoAnnotation()
            root.setName("CncControlStatusOverlay")
            translation = coin.SoTranslation()
            translation.translation.setValue(-0.98, 0.95, 0)
            self._color = coin.SoBaseColor()
            self._color.rgb.setValue((0.9, 0.95, 1.0))
            font = coin.SoFont()
            font.size.setValue(14)
            self._text = coin.SoText2()
            self._text.string.setValues(0, 0, [])
            root.addChild(translation)
            root.addChild(self._color)
            root.addChild(font)
            root.addChild(self._text)
            self._root = root
        if scene != self._scene:
            self._detach()
            scene.addChild(self._root)
            self._scene = scene
        return True

    def _detach(self) -> None:
        if self._scene is not None and self._root is not None:
            find = getattr(self._scene, "findChild", None)
            if find is None or find(self._root) >= 0:
                self._scene.removeChild(self._root)
        self._scene = None

    def set_status(self, lines: list[str], color=(0.9, 0.95, 1.0)) -> bool:
        if not self._ensure():
            return False
        assert self._text is not None
        assert self._color is not None
        self._color.rgb.setValue(color)
        self._text.string.setValues(0, len(lines), lines)
        return True

    def clear(self) -> None:
        self._detach()
        self._root = None
        self._text = None
        self._color = None
