"""Docked control panel: connection, status, real-time controls and jog."""

import time

from freecad.cnc_control.core.cam_post import PostResult
from freecad.cnc_control.core.job_time import (
    JobClock,
    JobEstimate,
)
from freecad.cnc_control.core.transport import list_serial_ports
from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtCore, QtGui, QtWidgets
from freecad.cnc_control.gui.dialogs import JobDialogs
from freecad.cnc_control.gui.state_model import MachineState, is_allowed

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
                 file_dialog=None, developer_mode=False) -> None:
        super().__init__(parent)
        self._bridge = bridge
        self._job_source = job_source
        self._exported_job_source = exported_job_source
        self._file_dialog = file_dialog or self._choose_gcode_file
        self._dialogs = dialogs or JobDialogs()
        self._overlay = overlay
        self._port_lister = port_lister or list_serial_ports
        self._developer_mode = bool(developer_mode)
        self._developer_mode_callback = None
        self._job_lines: list[str] | None = None
        self._last_result: PostResult | None = None
        self._estimate: JobEstimate | None = None
        self._streaming = False
        self._connected = False
        self._machine_state_text = ""
        self._preflight_only = False
        self._preflight_ok = False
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
        self._build_ui()
        self._apply_icons()
        self._connect_signals()
        self._on_transport_changed()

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

    def preflight(self) -> None:
        if not self._job_lines:
            self._log(_text("No program loaded"))
            return
        self._preflight_only = True
        self._bridge.submit(
            {"cmd": "preflight", "params": self._job_params(lines=self._job_lines)}
        )

    def hold(self) -> None:
        self._bridge.realtime("hold")

    def resume(self) -> None:
        self._bridge.realtime("resume")

    def stop(self) -> None:
        self._bridge.realtime("reset")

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

    def _current_machine_state(self) -> MachineState:
        if not self._connected:
            return MachineState.DISCONNECTED
        s = (self._machine_state_text or "").lower()
        if s.startswith("alarm"):
            return MachineState.ALARM
        if s.startswith(("hold", "door")):
            return MachineState.HOLD
        if s.startswith("run"):
            return MachineState.RUN
        if s.startswith("jog"):
            return MachineState.JOG
        if s.startswith("check"):
            return MachineState.CHECK
        if s.startswith("home"):
            # Homing is motion but not a streaming job; treat like run for safety.
            return MachineState.RUN
        return MachineState.IDLE

    def _update_job_checklist(self) -> None:
        if not hasattr(self, "job_checklist") or self.job_checklist is None:
            return
        has_job = bool(self._job_lines)
        items = [
            ("[x]" if has_job else "[ ]") + " " + _text("Program loaded"),
            ("[x]" if self._preflight_ok else "[ ]") + " " + _text("Preflight accepted"),
            ("[ ] " + _text("Start confirmed (on Start job)")),
        ]
        self.job_checklist.setText("\n".join(items))

    def _apply_state_model(self) -> None:
        """Enable/disable controls based on state_model.ALLOWED."""
        state = self._current_machine_state()
        self._update_job_checklist()
        # Connection
        self.connect_button.setEnabled(is_allowed(state, "connect") or not self._connected)
        self.connect_button.setEnabled(not self._connected)
        self.disconnect_button.setEnabled(self._connected)
        # Job actions: only when allowed and a program is loaded.
        has_job = bool(self._job_lines)
        can_start = is_allowed(state, "start_job") and has_job and not self._streaming
        self.start_job_button.setEnabled(can_start)
        self.rerun_button.setEnabled(can_start)
        self.preflight_button.setEnabled(is_allowed(state, "preflight") and has_job)
        self.load_job_button.setEnabled(is_allowed(state, "load_job"))
        self.load_file_button.setEnabled(is_allowed(state, "load_file"))
        # Jog
        jog_allowed = is_allowed(state, "jog")
        for btn in self.jog_buttons.values():
            btn.setEnabled(jog_allowed)
        self.jog_cancel_button.setEnabled(jog_allowed or is_allowed(state, "stop"))
        # Realtime
        self.home_button.setEnabled(is_allowed(state, "home"))
        self.unlock_button.setEnabled(is_allowed(state, "unlock"))
        self.hold_button.setEnabled(is_allowed(state, "hold"))
        self.resume_button.setEnabled(is_allowed(state, "resume"))
        self.reset_button.setEnabled(is_allowed(state, "stop"))
        self.header_hold_button.setEnabled(is_allowed(state, "hold"))
        self.header_resume_button.setEnabled(is_allowed(state, "resume"))
        self.header_stop_button.setEnabled(is_allowed(state, "stop"))
        # Overrides
        for btn in self.override_buttons.values():
            btn.setEnabled(is_allowed(state, "overrides"))
        # Settings write
        if hasattr(self, "write_settings_button") and self.write_settings_button is not None:
            self.write_settings_button.setEnabled(is_allowed(state, "settings_write"))

    def _set_job_actions_enabled(self, enabled: bool) -> None:
        """Keep Start and Re-run available only for an idle loaded program."""
        # `enabled` is a legacy hint from streaming state transitions; the
        # state model is the source of truth, but we respect the hint for
        # streaming lockout.
        if not enabled:
            self.start_job_button.setEnabled(False)
            self.rerun_button.setEnabled(False)
            if hasattr(self, "preflight_button"):
                self.preflight_button.setEnabled(False)
            # Still refresh other controls.
        self._apply_state_model()

    def start_job(self) -> None:
        """Run the safety gates for the program that is already loaded."""
        if self._last_result is None or not self._job_lines:
            self._log(_text("No program loaded to start"))
            return
        if not self.start_job_button.isEnabled():
            return
        if not self._dialogs.confirm_job(self._last_result, self):
            self._log(_text("CAM job cancelled"))
            return
        self.start_job_button.setEnabled(False)
        self.rerun_button.setEnabled(False)
        self._preflight_only = False
        self._bridge.submit(
            {
                "cmd": "preflight",
                "params": self._job_params(lines=self._job_lines),
            }
        )

    @staticmethod
    def _summarize(result: PostResult) -> str:
        """Build the one-line job summary shown above the program view."""
        parts = [", ".join(result.operations) or "-"]
        if result.tools:
            parts.append(
                _text("Tools: {tools}").format(tools=", ".join(result.tools))
            )
        if result.cycle_time:
            parts.append(
                _text("CAM time: {time}").format(time=result.cycle_time)
            )
        if result.post_processor:
            parts.append(
                _text("Post: {post}").format(post=result.post_processor)
            )
        if result.source != "internal":
            parts.append(
                _text("Source: {source}").format(source=result.source)
            )
        return " | ".join(parts)

    def export_diagnostics(self) -> None:
        lines = [self.log_list.item(i).text() for i in range(self.log_list.count())]
        text = "\n".join(lines)
        self._log(_text("Diagnostics: {n} log lines").format(n=len(lines)))
        # Copy to clipboard for convenience.
        try:
            QtWidgets.QApplication.clipboard().setText(text)
        except Exception:  # noqa: BLE001, S110
            pass

    def _on_developer_mode_toggled(self, enabled: bool) -> None:
        self._developer_mode = bool(enabled)
        if self.fake_grbl_button is not None:
            self.fake_grbl_button.setVisible(bool(enabled))
        if self._developer_mode_callback is not None:
            self._developer_mode_callback(bool(enabled))
        # Persist the choice in FreeCAD preferences when available.
        try:
            import FreeCAD as _FreeCAD  # type: ignore[import-not-found]

            params = _FreeCAD.ParamGet(
                "User parameter:BaseApp/Preferences/Mod/CNCControl"
            )
            params.SetBool("DeveloperMode", bool(enabled))
        except Exception:  # noqa: BLE001, S110
            pass
        if self.fake_grbl_button is None:
            self._log(
                _text(
                    "Developer mode {state}: restart FreeCAD to apply.".format(
                        state="enabled" if enabled else "disabled"
                    )
                )
            )

    def _send_console_command(self) -> None:
        text = self.console_input.text().strip()
        if not text:
            return
        self._bridge.submit({"cmd": "send", "params": {"line": text}})
        self.console_input.clear()

    def read_settings(self) -> None:
        self._bridge.submit({"cmd": "settings"})

    def write_selected_setting(self) -> None:
        row = self.settings_table.currentRow()
        if row < 0:
            self._log(_text("No setting selected"))
            return
        code_item = self.settings_table.item(row, 0)
        value_item = self.settings_table.item(row, 1)
        if code_item is None or value_item is None:
            return
        code = code_item.text()
        try:
            value = float(value_item.text())
        except ValueError:
            self._log(_text("Invalid value"))
            return
        self._bridge.submit(
            {"cmd": "write_setting", "params": {"code": code, "value": value}}
        )

    def _poll_status(self) -> None:
        if self._streaming:
            # A normal "status" command would sit behind the stream in the
            # worker queue; GRBL's real-time '?' is answered inside the stream.
            self._bridge.submit(
                {"cmd": "realtime", "params": {"command": "status_query"}}
            )
        else:
            self._bridge.submit({"cmd": "status"})

    def jog_step(self, axis: str, sign: int) -> None:
        """Submit one explicit incremental jog step."""
        self._jog_pending = True
        self._bridge.submit(
            {
                "cmd": "jog",
                "params": {
                    "axis": axis,
                    "distance": self.step_spin.value() * sign,
                    "feed": self.feed_spin.value(),
                },
            }
        )

    def start_jog(self, axis: str, sign: int) -> None:
        """Start continuous jog on button press; stop on release/focus loss."""
        if self._jog_timer.isActive():
            return
        self._jog_axis = axis
        self._jog_sign = sign
        self.jog_step(axis, sign)
        self._jog_timer.start()

    def _continuous_tick(self) -> None:
        if self._jog_axis is None or self._jog_pending:
            return
        self.jog_step(self._jog_axis, self._jog_sign)

    def stop_jog(self) -> None:
        """Stop continuous jog with a real-time jog-cancel byte."""
        had_jog = self._jog_timer.isActive() or self._jog_pending
        self._jog_timer.stop()
        self._jog_axis = None
        self._jog_pending = False
        if had_jog:
            self._bridge.realtime("jog_cancel")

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
