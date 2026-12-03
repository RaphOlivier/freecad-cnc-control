"""FreeCAD Preferences page for CNC Control (audit 3.4)."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets
from freecad.cnc_control.gui.preferences import load_preferences, save_preferences

_CONTEXT = "CncControlPreferences"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


class CncControlPreferencesPage(QtWidgets.QWidget):
    """Widget registered in Edit > Preferences > CNC Control."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("CncControlPreferencesPage")
        layout = QtWidgets.QFormLayout(self)

        self.developer_mode = QtWidgets.QCheckBox(_text("Developer mode"), self)
        self.clean_gcode_default = QtWidgets.QCheckBox(
            _text("Clean G-code before sending by default"), self
        )
        self.show_wpos = QtWidgets.QCheckBox(_text("Show WPos when available"), self)
        self.continuous_jog_enabled = QtWidgets.QCheckBox(
            _text("Enable continuous jog"), self
        )

        self.jog_step = QtWidgets.QDoubleSpinBox(self)
        self.jog_step.setRange(0.01, 1000.0)
        self.jog_step.setDecimals(3)
        self.jog_step.setSuffix(" mm")

        self.jog_feed = QtWidgets.QDoubleSpinBox(self)
        self.jog_feed.setRange(1.0, 100000.0)
        self.jog_feed.setDecimals(0)
        self.jog_feed.setSuffix(" mm/min")

        self.continuous_jog_max = QtWidgets.QDoubleSpinBox(self)
        self.continuous_jog_max.setRange(1.0, 10000.0)
        self.continuous_jog_max.setDecimals(1)
        self.continuous_jog_max.setSuffix(" mm")

        self.default_transport = QtWidgets.QComboBox(self)
        self.default_transport.addItem(_text("Socket"), "socket")
        self.default_transport.addItem(_text("Serial"), "serial")

        self.default_baud = QtWidgets.QSpinBox(self)
        self.default_baud.setRange(1200, 921600)
        self.default_baud.setSingleStep(1200)

        layout.addRow(self.developer_mode)
        layout.addRow(self.clean_gcode_default)
        layout.addRow(self.show_wpos)
        layout.addRow(_text("Default transport"), self.default_transport)
        layout.addRow(_text("Default baud rate"), self.default_baud)
        layout.addRow(_text("Default jog step"), self.jog_step)
        layout.addRow(_text("Default jog feed"), self.jog_feed)
        layout.addRow(self.continuous_jog_enabled)
        layout.addRow(_text("Continuous jog max distance"), self.continuous_jog_max)

        self.loadSettings()

    # FreeCAD preference page API -----------------------------------------
    def loadSettings(self) -> None:
        prefs = load_preferences()
        self.developer_mode.setChecked(prefs.developer_mode)
        self.clean_gcode_default.setChecked(prefs.clean_gcode_default)
        self.show_wpos.setChecked(prefs.show_wpos)
        self.continuous_jog_enabled.setChecked(prefs.continuous_jog_enabled)
        self.jog_step.setValue(prefs.jog_step_mm)
        self.jog_feed.setValue(prefs.jog_feed_mm_min)
        self.continuous_jog_max.setValue(prefs.continuous_jog_max_mm)
        self.default_baud.setValue(prefs.default_baud)
        index = self.default_transport.findData(prefs.default_transport)
        if index >= 0:
            self.default_transport.setCurrentIndex(index)

    def saveSettings(self) -> None:
        current = load_preferences()
        from dataclasses import replace

        save_preferences(
            replace(
                current,
                developer_mode=self.developer_mode.isChecked(),
                clean_gcode_default=self.clean_gcode_default.isChecked(),
                show_wpos=self.show_wpos.isChecked(),
                continuous_jog_enabled=self.continuous_jog_enabled.isChecked(),
                jog_step_mm=float(self.jog_step.value()),
                jog_feed_mm_min=float(self.jog_feed.value()),
                continuous_jog_max_mm=float(self.continuous_jog_max.value()),
                default_transport=str(self.default_transport.currentData() or "socket"),
                default_baud=int(self.default_baud.value()),
            )
        )


def register_preferences_page() -> None:
    """Register the page in FreeCAD Preferences; safe outside FreeCAD."""
    try:
        import FreeCADGui  # type: ignore[import-not-found]

        FreeCADGui.addPreferencePage(
            CncControlPreferencesPage,
            "CNC Control",
        )
    except Exception:  # noqa: BLE001
        return
