"""Docked control panel facade.

The panel keeps the public API and widget attributes expected by tests and
the FreeCAD workbench, while UI construction and behavior are delegated to
focused modules (header, tabs, state/events/actions).
"""

from __future__ import annotations

import time

from freecad.cnc_control.core.cam_post import PostResult
from freecad.cnc_control.core.job_time import JobClock, JobEstimate
from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtCore, QtGui, QtWidgets
from freecad.cnc_control.gui.dialogs import JobDialogs
from freecad.cnc_control.gui.state_model import MachineState

_CONTEXT = "CncControl"
_IDLE_STATUS_INTERVAL_MS = 500
_STREAM_STATUS_INTERVAL_MS = 25  # status reports drive the marker, not acks
_TIME_UPDATE_INTERVAL_MS = 100


def _text(source: str) -> str:
    """Translate a user-facing string."""
    return translate(_CONTEXT, source)


class CncControlPanel(QtWidgets.QWidget):
    """Qt panel that only talks to the WorkerBridge."""

    def __init__(self, bridge, parent=None, job_source=None, dialogs=None,
                 overlay=None, port_lister=None, exported_job_source=None,
                 file_dialog=None, developer_mode=False, viewport_status=None) -> None:
        super().__init__(parent)
        self._bridge = bridge
        from freecad.cnc_control.gui.controller import PanelController

        self._controller = PanelController(bridge)
        self._job_source = job_source
        self._exported_job_source = exported_job_source
        self._file_dialog = file_dialog or self._choose_gcode_file
        self._dialogs = dialogs or JobDialogs()
        self._overlay = overlay
        self._viewport_status = viewport_status
        if port_lister is None:
            from freecad.cnc_control.core.transport import list_serial_ports

            port_lister = list_serial_ports
        self._port_lister = port_lister
        self._developer_mode = bool(developer_mode)
        self._developer_mode_callback = None
        self._preferences = None
        self._first_run_dialog = None
        self._job_lines: list[str] | None = None
        self._last_result: PostResult | None = None
        self._estimate: JobEstimate | None = None
        self._streaming = False
        self._connected = False
        self._machine_state_text = ""
        self._preflight_only = False
        self._preflight_ok = False
        self._preflight_reasons = []
        self._start_after_preflight = False
        self._live_clock = JobClock()
        self._total_time = 0.0
        self._elapsed_time = 0.0
        self._acked_seconds = 0.0
        self._sent_seconds = 0.0
        self._line_duration = 0.0
        self._line_started_at: float | None = None
        self._active_line: int | None = None
        self._now = time.monotonic
        self._bridge.event_received.connect(self.on_event)
        self._status_timer = QtCore.QTimer(self)
        self._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
        self._status_timer.timeout.connect(self._poll_status)
        self._heartbeat_timer = QtCore.QTimer(self)
        self._heartbeat_timer.setInterval(500)
        self._heartbeat_timer.timeout.connect(
            lambda: self._bridge.submit({"cmd": "heartbeat"})
        )
        self._time_timer = QtCore.QTimer(self)
        self._time_timer.setInterval(_TIME_UPDATE_INTERVAL_MS)
        self._time_timer.timeout.connect(self._tick_time)
        self._jog_timer = QtCore.QTimer(self)
        self._jog_timer.setInterval(150)
        self._jog_timer.timeout.connect(self._continuous_tick)
        self._jog_axis: str | None = None
        self._jog_sign = 1
        self._jog_pending = False
        self._check_mode_warned = False
        self.setMinimumSize(200, 120)
        self._load_preferences()
        self._build_ui()
        self._apply_icons()
        self._apply_preferences_to_ui()
        self._connect_signals()
        self._on_transport_changed()
        self._apply_state_model()

    # --- UI construction --------------------------------------------------

    def _build_ui(self) -> None:
        from freecad.cnc_control.gui.panel_build import build_ui

        build_ui(self)


    def _apply_icons(self) -> None:
        from freecad.cnc_control.gui.panel_icons import apply_icons

        apply_icons(self)

    def _connect_signals(self) -> None:
        from freecad.cnc_control.gui.panel_wiring import connect_signals

        connect_signals(self)
    # --- user actions -----------------------------------------------------

    def _on_transport_changed(self) -> None:
        serial = self.transport_combo.currentData() == "serial"
        self.endpoint_label.setText(_text("Port") if serial else _text("Host"))
        self.port_label.setVisible(not serial)
        self.port_spin.setVisible(not serial)
        self.baud_label.setVisible(serial)
        self.baud_spin.setVisible(serial)
        self.detected_label.setVisible(serial)
        self.detected_ports_combo.setVisible(serial)
        self.detect_ports_button.setVisible(serial)

    def _on_detected_port_selected(self, index: int) -> None:
        device = self.detected_ports_combo.itemData(index)
        if device:
            self.endpoint_edit.setText(str(device))

    def detect_ports(self) -> None:
        from freecad.cnc_control.gui.panel_actions import detect_ports

        detect_ports(self)

    def connect_fake_grbl(self) -> None:
        from freecad.cnc_control.gui.panel_actions import connect_fake_grbl

        connect_fake_grbl(self)

    def connect(self) -> None:
        from freecad.cnc_control.gui.panel_actions import connect

        connect(self)

    def disconnect(self) -> None:
        self._bridge.submit({"cmd": "disconnect"})

    def home(self) -> None:
        self._bridge.submit({"cmd": "send", "params": {"line": "$H"}})

    def unlock(self) -> None:
        self._bridge.submit({"cmd": "send", "params": {"line": "$X"}})

    def soft_reset(self) -> None:
        self._bridge.realtime("reset")

    def zero_axis(self, axis: str) -> None:
        from freecad.cnc_control.gui.panel_actions import zero_axis

        zero_axis(self, axis)

    def zero_all(self) -> None:
        from freecad.cnc_control.gui.panel_actions import zero_all

        zero_all(self)

    def goto_xy_zero(self) -> None:
        from freecad.cnc_control.gui.panel_actions import goto_xy_zero

        goto_xy_zero(self)

    def send_mdi(self) -> None:
        from freecad.cnc_control.gui.panel_actions import send_mdi

        line = self.mdi_input.text() if hasattr(self, "mdi_input") else ""
        send_mdi(self, line)
        if hasattr(self, "mdi_input"):
            self.mdi_input.clear()

    def _mdi_history_up(self) -> None:
        history = getattr(self, "_mdi_history", []) or []
        if not history or not hasattr(self, "mdi_input"):
            return
        idx = max(0, getattr(self, "_mdi_history_index", len(history)) - 1)
        self._mdi_history_index = idx
        self.mdi_input.setText(history[idx])

    def _mdi_history_down(self) -> None:
        history = getattr(self, "_mdi_history", []) or []
        if not history or not hasattr(self, "mdi_input"):
            return
        idx = min(len(history), getattr(self, "_mdi_history_index", len(history)) + 1)
        self._mdi_history_index = idx
        self.mdi_input.setText("" if idx >= len(history) else history[idx])

    def _on_pos_mode_toggled(self, checked: bool) -> None:
        if hasattr(self, "header") and hasattr(self.header, "pos_mode_button"):
            self.header.pos_mode_button.setText("WPos" if checked else "MPos")
        try:
            from freecad.cnc_control.gui.preferences import set_preference

            set_preference("ShowWPos", bool(checked))
            if self._preferences is not None:
                from dataclasses import replace

                self._preferences = replace(self._preferences, show_wpos=bool(checked))
        except Exception:  # noqa: BLE001, S110
            pass

    def preflight(self) -> None:
        if not self._job_lines:
            self._log(_text("No program loaded"))
            return
        self._preflight_only = True
        self._bridge.submit(
            {"cmd": "preflight", "params": self._job_params(lines=self._job_lines)}
        )

    def hold(self) -> None:
        from freecad.cnc_control.gui.panel_actions import hold_motion

        hold_motion(self)

    def resume(self) -> None:
        self._bridge.realtime("resume")

    def play(self) -> None:
        from freecad.cnc_control.gui.panel_actions import play

        play(self)

    def pause_program(self) -> None:
        from freecad.cnc_control.gui.panel_actions import pause_program

        pause_program(self)

    def spindle_stop(self) -> None:
        from freecad.cnc_control.gui.panel_actions import spindle_stop

        spindle_stop(self)

    def stop(self) -> None:
        from freecad.cnc_control.gui.panel_actions import stop_all

        stop_all(self)

    def load_cam_job(self) -> PostResult | None:
        from freecad.cnc_control.gui.panel_actions import load_cam_job

        return load_cam_job(self)

    def send_job(self) -> None:
        """Compatibility shortcut: load the CAM Job, then ask to start it."""
        if self.load_cam_job() is not None:
            self.start_job()

    def _choose_gcode_file(self):
        """Ask for an exported G-code file (replaced in headless tests)."""
        path, _selected_filter = QtWidgets.QFileDialog.getOpenFileName(
            self,
            _text("Load G-code file"),
            "",
            _text("G-code files (*.nc *.tap *.gcode);;All files (*)"),
        )
        return path or None

    def load_gcode_file(self) -> None:
        from freecad.cnc_control.gui.panel_actions import load_gcode_file

        load_gcode_file(self)

    def rerun_program(self) -> None:
        from freecad.cnc_control.gui.panel_actions import rerun_program

        rerun_program(self)

    def _job_params(self, **params) -> dict:
        """Add the optional cleaning flag to a preflight/stream command."""
        if self.clean_gcode_checkbox.isChecked():
            params["clean"] = True
        return params

    def _store_program(self, result: PostResult) -> PostResult:
        from freecad.cnc_control.gui.panel_actions import store_program

        return store_program(self, result)

    def set_developer_mode_callback(self, callback) -> None:
        self._developer_mode_callback = callback

    def set_developer_mode_ui(self, enabled: bool) -> None:
        self._developer_mode = bool(enabled)
        if hasattr(self, "developer_mode_checkbox"):
            self.developer_mode_checkbox.setChecked(bool(enabled))
        if self.fake_grbl_button is not None:
            self.fake_grbl_button.setVisible(bool(enabled))

    def _load_preferences(self) -> None:
        from freecad.cnc_control.gui.preferences import load_preferences

        try:
            self._preferences = load_preferences()
        except Exception:  # noqa: BLE001
            self._preferences = None

    def _apply_preferences_to_ui(self) -> None:
        prefs = self._preferences
        if prefs is None:
            return
        if hasattr(self, "clean_gcode_checkbox"):
            self.clean_gcode_checkbox.setChecked(bool(prefs.clean_gcode_default))
        if hasattr(self, "step_spin"):
            self.step_spin.setValue(float(prefs.jog_step_mm))
        if hasattr(self, "feed_spin"):
            self.feed_spin.setValue(float(prefs.jog_feed_mm_min))
        if hasattr(self, "baud_spin"):
            self.baud_spin.setValue(int(prefs.default_baud))
        if hasattr(self, "transport_combo"):
            idx = self.transport_combo.findData(prefs.default_transport)
            if idx >= 0:
                self.transport_combo.setCurrentIndex(idx)
        if hasattr(self, "header") and hasattr(self.header, "pos_mode_button"):
            self.header.pos_mode_button.setChecked(bool(prefs.show_wpos))
            self.header.pos_mode_button.setText(
                "WPos" if prefs.show_wpos else "MPos"
            )

    def show_first_run_if_needed(self, parent=None):
        from freecad.cnc_control.gui.first_run import maybe_show_first_run

        self._first_run_dialog = maybe_show_first_run(self, parent=parent)
        return self._first_run_dialog

    def _current_machine_state(self) -> MachineState:
        from freecad.cnc_control.gui.panel_state import current_machine_state

        return current_machine_state(self)

    def _update_job_checklist(self) -> None:
        from freecad.cnc_control.gui.panel_state import update_job_checklist

        update_job_checklist(self)

    def _apply_state_model(self) -> None:
        from freecad.cnc_control.gui.panel_state import apply_state_model

        apply_state_model(self)

    def _set_job_actions_enabled(self, enabled: bool) -> None:
        from freecad.cnc_control.gui.panel_state import set_job_actions_enabled

        set_job_actions_enabled(self, enabled)

    def start_job(self) -> None:
        from freecad.cnc_control.gui.panel_state import start_job

        start_job(self)

    @staticmethod
    def _summarize(result: PostResult) -> str:
        from freecad.cnc_control.gui.panel_state import summarize

        return summarize(result)

    def export_diagnostics(self) -> None:
        from freecad.cnc_control.gui.panel_settings import export_diagnostics

        export_diagnostics(self)

    def _on_developer_mode_toggled(self, enabled: bool) -> None:
        from freecad.cnc_control.gui.panel_settings import on_developer_mode_toggled

        on_developer_mode_toggled(self, enabled)

    def _send_console_command(self) -> None:
        from freecad.cnc_control.gui.panel_settings import send_console_command

        send_console_command(self)

    def _console_history_up(self) -> None:
        from freecad.cnc_control.gui.panel_settings import console_history_up

        console_history_up(self)

    def _console_history_down(self) -> None:
        from freecad.cnc_control.gui.panel_settings import console_history_down

        console_history_down(self)

    def read_settings(self) -> None:
        from freecad.cnc_control.gui.panel_settings import read_settings

        read_settings(self)

    def write_selected_setting(self) -> None:
        from freecad.cnc_control.gui.panel_settings import write_selected_setting

        write_selected_setting(self)

    def _poll_status(self) -> None:
        from freecad.cnc_control.gui.panel_jog import poll_status

        poll_status(self)

    def jog_step(self, axis: str, sign: int) -> None:
        from freecad.cnc_control.gui.panel_jog import jog_step

        jog_step(self, axis, sign)

    def start_jog(self, axis: str, sign: int) -> None:
        from freecad.cnc_control.gui.panel_jog import start_jog

        start_jog(self, axis, sign)

    def _continuous_tick(self) -> None:
        from freecad.cnc_control.gui.panel_jog import continuous_tick

        continuous_tick(self)

    def stop_jog(self) -> None:
        from freecad.cnc_control.gui.panel_jog import stop_jog

        stop_jog(self)

    # --- event handling ---------------------------------------------------

    def on_event(self, event: dict) -> None:
        """Update widgets from worker events (always on the GUI thread)."""
        from freecad.cnc_control.gui.panel_events import handle_event

        handle_event(self, event)

    def _on_line_sent(self, event: dict) -> None:
        from freecad.cnc_control.gui.panel_time import on_line_sent

        on_line_sent(self, event)

    def _tick_time(self) -> None:
        from freecad.cnc_control.gui.panel_time import tick_time

        tick_time(self)

    def _set_time(self, elapsed: float) -> None:
        from freecad.cnc_control.gui.panel_time import set_time

        set_time(self, elapsed)

    def _set_active_parameters(self, label: str) -> None:
        from freecad.cnc_control.gui.panel_time import set_active_parameters

        set_active_parameters(self, label)

    def _format_line(self, number: int, char_format: QtGui.QTextCharFormat,
                     scroll: bool = False) -> None:
        from freecad.cnc_control.gui.panel_time import format_line

        format_line(self, number, char_format, scroll=scroll)

    def _highlight_line(self, number: int | None) -> None:
        from freecad.cnc_control.gui.panel_time import highlight_line

        highlight_line(self, number)

    def _set_progress_label(self, acked: int, total: int) -> None:
        from freecad.cnc_control.gui.panel_time import set_progress_label

        set_progress_label(self, acked, total)

    def _set_current_line(self, code: str | None) -> None:
        from freecad.cnc_control.gui.panel_time import set_current_line

        set_current_line(self, code)

    def _log(self, text: str, kind: str = "info") -> None:
        from freecad.cnc_control.gui.panel_log import log

        log(self, text, kind=kind)

    def _log_entry_visible(self, kind: str) -> bool:
        from freecad.cnc_control.gui.panel_log import log_entry_visible

        return log_entry_visible(self, kind)

    def _apply_log_filter(self) -> None:
        from freecad.cnc_control.gui.panel_log import apply_log_filter

        apply_log_filter(self)

    def _log_lines(self, selected_only: bool = False) -> str:
        from freecad.cnc_control.gui.panel_log import log_lines

        return log_lines(self, selected_only=selected_only)

    def copy_selected_log(self) -> None:
        from freecad.cnc_control.gui.panel_log import copy_selected_log

        copy_selected_log(self)

    def copy_all_log(self) -> None:
        from freecad.cnc_control.gui.panel_log import copy_all_log

        copy_all_log(self)

    def _show_log_menu(self, position) -> None:
        from freecad.cnc_control.gui.panel_log import show_log_menu

        show_log_menu(self, position)

    # --- Qt lifecycle -----------------------------------------------------

    def focusOutEvent(self, event) -> None:
        self.stop_jog()
        super().focusOutEvent(event)

    def hideEvent(self, event) -> None:
        self.stop_jog()
        super().hideEvent(event)
