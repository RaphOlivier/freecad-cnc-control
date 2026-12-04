"""UI construction for CncControlPanel."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtGui, QtWidgets

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def build_ui(self) -> None:
    outer = QtWidgets.QVBoxLayout(self)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(2)

    from freecad.cnc_control.gui.header import HeaderWidget

    self.header = HeaderWidget(self)
    self.header.link_label.setText(_text("Disconnected"))
    self.header.state_label.setText(_text("Idle"))
    outer.addWidget(self.header)
    self.header_link = self.header.link_label
    self.header_state = self.header.state_label
    self.header_position = self.header.position_label
    self.alert_banner = self.header.alert_banner
    self.header_hold_button = self.header.hold_button
    self.header_pause_button = self.header.pause_button
    self.header_spindle_stop_button = self.header.spindle_stop_button
    self.header_play_button = self.header.play_button
    self.header_stop_button = self.header.stop_button

    self._scroll = QtWidgets.QScrollArea(self)
    self._scroll.setObjectName("cnc_scroll_area")
    self._scroll.setWidgetResizable(True)
    self._scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
    self._scroll.viewport().setBackgroundRole(QtGui.QPalette.Window)
    self._scroll.viewport().setAutoFillBackground(True)
    outer.addWidget(self._scroll)

    content = QtWidgets.QWidget(self._scroll)
    content.setObjectName("cnc_panel_content")
    self._scroll.setWidget(content)
    layout = QtWidgets.QVBoxLayout(content)
    layout.setContentsMargins(2, 2, 2, 2)
    layout.setSpacing(4)

    self.tabs = QtWidgets.QTabWidget(content)
    self.tabs.setObjectName("cnc_tabs")
    layout.addWidget(self.tabs)

    def make_tab(title: str, name: str) -> QtWidgets.QVBoxLayout:
        tab = QtWidgets.QWidget(self.tabs)
        tab.setObjectName(name)
        tl = QtWidgets.QVBoxLayout(tab)
        tl.setContentsMargins(4, 4, 4, 4)
        tl.setSpacing(4)
        self.tabs.addTab(tab, _text(title))
        return tl

    from freecad.cnc_control.gui.tabs.connection import build_connection_tab
    from freecad.cnc_control.gui.tabs.console import build_console_tab
    from freecad.cnc_control.gui.tabs.movement import build_movement_tab
    from freecad.cnc_control.gui.tabs.settings import build_settings_tab

    build_connection_tab(self, make_tab("Connection", "tab_connection"))
    build_movement_tab(self, make_tab("Movement", "tab_movement"))
    build_console_tab(self, make_tab("Console", "tab_console"))
    build_settings_tab(self, make_tab("Settings", "tab_settings"))

    # Compatibility attributes expected by older code/tests.
    self.header_resume_button = self.header.play_button
    # The Movement tab reuses the header controls (no duplicate buttons).
    # Ensure aliases exist early for icon/wiring code paths.
    self.play_button = self.header.play_button
    self.pause_button = self.header.pause_button
    self.hold_button = self.header.hold_button
    self.spindle_stop_button = self.header.spindle_stop_button
    self.reset_button = self.header.stop_button
    self.resume_button = self.header.play_button
    self._status_mode = "WPos"

    if hasattr(self, "header") and hasattr(self.header, "pos_mode_button"):
        show_wpos = bool(getattr(getattr(self, "_preferences", None), "show_wpos", True))
        self.header.pos_mode_button.setChecked(show_wpos)
        self.header.pos_mode_button.setText("WPos" if show_wpos else "MPos")
        self.header.pos_mode_button.toggled.connect(self._on_pos_mode_toggled)

    # legacy aliases expected by older tests/code
    self.console_send = self.console_send_button

    self._on_transport_changed()
