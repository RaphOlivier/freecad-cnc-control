"""Headless tests for the docked panel's user actions and event updates."""

from freecad.cnc_control.core.cam_post import PostResult
from freecad.cnc_control.freecad_adapter.qt import QtCore, QtGui, QtWidgets
from freecad.cnc_control.gui.icons import icon_path
from freecad.cnc_control.gui.panel import CncControlPanel


class FakeBridge(QtCore.QObject):
    """Bridge protocol fake: records commands, emits events on demand."""

    event_received = QtCore.Signal(dict)

    def __init__(self) -> None:
        super().__init__()
        self.submitted: list[dict] = []
        self.realtime_commands: list[str] = []

    def submit(self, command: dict) -> None:
        self.submitted.append(command)

    def realtime(self, command: str) -> None:
        self.realtime_commands.append(command)

    def start(self) -> None:
        return

    def cancel(self) -> None:
        return

    def stop(self) -> None:
        return


def make_panel(qapp, developer_mode=True):
    bridge = FakeBridge()
    panel = CncControlPanel(bridge, developer_mode=developer_mode)
    return panel, bridge

def test_fresh_panel_applies_disconnected_state(qapp):
    panel, _bridge = make_panel(qapp)
    # Only actions allowed while disconnected with no job loaded should be enabled.
    assert panel.connect_button.isEnabled()
    assert not panel.disconnect_button.isEnabled()
    assert not panel.hold_button.isEnabled()
    assert not panel.unlock_button.isEnabled()
    assert not panel.home_button.isEnabled()
    assert not panel.preflight_button.isEnabled()
    assert not panel.start_job_button.isEnabled()
    assert panel.load_job_button.isEnabled()
    assert panel.load_file_button.isEnabled()


class FakeClipboard:
    """Minimal QClipboard stand-in for headless copy tests."""

    def __init__(self) -> None:
        self.text = ""

    def setText(self, value: str) -> None:
        self.text = value


def test_log_lines_can_be_selected_and_copied(qapp, monkeypatch):
    panel, _bridge = make_panel(qapp)
    clipboard = FakeClipboard()
    monkeypatch.setattr(
        QtWidgets.QApplication, "clipboard", staticmethod(lambda: clipboard)
    )
    panel._log("first")
    panel._log("second")
    panel._log("third")

    panel.log_list.item(0).setSelected(True)
    panel.log_list.item(2).setSelected(True)
    panel.copy_selected_log_button.click()
    assert clipboard.text == "first\nthird"

    panel.log_list.item(1).setSelected(True)
    panel.log_list.copy_requested.emit()
    assert clipboard.text == "first\nsecond\nthird"

    panel.copy_all_log_button.click()
    assert clipboard.text == "first\nsecond\nthird"


def test_detect_ports_lists_and_selects_without_opening(qapp):
    bridge = FakeBridge()
    panel = CncControlPanel(
        bridge,
        port_lister=lambda: [
            ("/dev/ttyUSB0", "USB serial"),
            ("/dev/ttyACM0", "Modem"),
        ],
    )

    panel.detect_ports_button.click()
    assert panel.detected_ports_combo.count() == 2
    assert "USB serial" in panel.detected_ports_combo.itemText(0)
    assert panel.endpoint_edit.text() == "/dev/ttyUSB0"

    panel.detected_ports_combo.setCurrentIndex(1)
    assert panel.endpoint_edit.text() == "/dev/ttyACM0"

    panel.transport_combo.setCurrentIndex(1)
    assert panel.detect_ports_button.isHidden()
    assert panel.detected_ports_combo.isHidden()


def test_connect_builds_serial_params(qapp):
    panel, bridge = make_panel(qapp)
    panel.endpoint_edit.setText("loop://")
    panel.baud_spin.setValue(57600)
    panel.connect_button.click()

    assert bridge.submitted == [
        {
            "cmd": "connect",
            "params": {"kind": "serial", "port": "loop://", "baudrate": 57600},
        }
    ]


def test_connect_builds_socket_params(qapp):
    panel, bridge = make_panel(qapp)
    panel.transport_combo.setCurrentIndex(1)
    panel.endpoint_edit.setText("127.0.0.1")
    panel.port_spin.setValue(23232)
    panel.connect_button.click()

    assert bridge.submitted == [
        {
            "cmd": "connect",
            "params": {"kind": "socket", "host": "127.0.0.1", "port": 23232},
        }
    ]


def test_fake_grbl_button_connects_to_the_local_socket(qapp):
    panel, bridge = make_panel(qapp)
    panel.transport_combo.setCurrentIndex(0)
    panel.endpoint_edit.setText("unused")

    panel.fake_grbl_button.click()

    assert bridge.submitted == [
        {
            "cmd": "connect",
            "params": {"kind": "socket", "host": "127.0.0.1", "port": 23232},
        }
    ]


def test_current_line_label_follows_sent_code(qapp):
    panel, _bridge = make_panel(qapp)

    panel.on_event({"event": "stream_line", "line": 4, "code": "G1 X12 F600"})
    assert panel.current_line_value.text() == "Current line: G1 X12 F600"

    panel.on_event({"event": "stream_done", "acked": 1, "total": 1})
    assert panel.current_line_value.text() == "Current line: -"


def _line_format(panel, number):
    cursor = QtGui.QTextCursor(panel.code_view.document())
    cursor.movePosition(QtGui.QTextCursor.Start)
    cursor.movePosition(QtGui.QTextCursor.Down, QtGui.QTextCursor.MoveAnchor, number - 1)
    cursor.movePosition(QtGui.QTextCursor.EndOfLine, QtGui.QTextCursor.KeepAnchor)
    return cursor.charFormat().background().color()


def test_program_view_shows_all_code_and_marks_the_active_line(qapp):
    dialogs = FakeDialogs()
    panel, _bridge, result = make_job_panel(qapp, dialogs)

    panel.send_job()

    assert panel.code_view.isReadOnly() is True
    assert panel.code_view.toPlainText().splitlines() == result.lines
    assert _line_format(panel, 1) == _line_format(panel, 3)

    panel.on_event({"event": "stream_line", "line": 3, "code": result.lines[2]})

    active = _line_format(panel, 3)
    assert active.isValid() is True
    assert active != _line_format(panel, 1)

    panel.on_event({"event": "stream_done", "acked": 3, "total": 3})
    assert _line_format(panel, 3) == _line_format(panel, 1)


def test_active_parameters_follow_the_sent_code(qapp):
    panel, _bridge, _result = make_job_panel(qapp, FakeDialogs())
    panel.send_job()

    assert "G0" in panel.params_value.text()
    assert "mm" in panel.params_value.text()

    panel.on_event({"event": "stream_line", "line": 3, "code": "G1X1F100"})
    assert "G1" in panel.params_value.text()
    assert "F100" in panel.params_value.text()

    standalone, _ = make_panel(qapp)
    standalone.on_event({"event": "stream_line", "line": 1, "code": "G1 X12 F600"})
    assert "F600" in standalone.params_value.text()


def test_time_progress_shows_total_elapsed_and_remaining(qapp):
    panel, _bridge, _result = make_job_panel(qapp, FakeDialogs())
    panel.send_job()

    assert "0:00:00.0 / 0:00:00.6" in panel.time_value.text()
    assert "remaining 0:00:00.6" in panel.time_value.text()
    assert panel.time_bar.value() == 0

    panel.on_event({"event": "stream_line", "line": 3, "code": "G1X1F100"})
    panel._now = lambda: panel._line_started_at + 0.3
    panel._tick_time()

    assert "0:00:00.3 / 0:00:00.6" in panel.time_value.text()
    assert "remaining 0:00:00.3" in panel.time_value.text()
    assert 0 < panel.time_bar.value() < panel.time_bar.maximum()

    panel.on_event(
        {"event": "stream_done", "acked": 3, "total": 3, "completed": True}
    )
    assert "0:00:00.6 / 0:00:00.6" in panel.time_value.text()
    assert "remaining 0:00:00.0" in panel.time_value.text()
    assert panel.time_bar.value() == panel.time_bar.maximum()


def test_status_event_updates_labels(qapp):
    panel, _bridge = make_panel(qapp)
    panel.on_event({"event": "connected", "version": "1.1h"})
    panel.on_event({"event": "status", "state": "Idle", "mpos": [1.0, 2.0, 3.0]})

    assert panel.version_value.text() == "1.1h"
    assert panel.machine_state_value.text() == "Idle"
    assert panel.mpos_value.text() == "1.000, 2.000, 3.000"


def test_jog_button_sends_one_explicit_step(qapp):
    panel, bridge = make_panel(qapp)
    panel.on_event({"event": "connected", "version": "1.1h"})
    panel.step_spin.setValue(2.5)
    panel.feed_spin.setValue(200)
    panel.jog_buttons[("X", 1)].click()

    assert bridge.submitted[-1] == {
        "cmd": "jog",
        "params": {"axis": "X", "distance": 2.5, "feed": 200.0},
    }


def test_realtime_buttons_send_out_of_band_commands(qapp):
    panel, bridge = make_panel(qapp)
    panel.on_event({"event": "connected", "version": "1.1h"})  # Idle
    panel.play_button.click()
    panel.on_event({"event": "status", "state": "Run"})
    panel.hold_button.click()
    panel.pause_button.click()
    panel.spindle_stop_button.click()
    panel.reset_button.click()
    panel.on_event({"event": "status", "state": "Jog"})
    panel.jog_cancel_button.click()

    assert bridge.realtime_commands == [
        "resume",
        "hold",
        "hold",
        "spindle_stop",
        "spindle_stop",
        "spindle_stop",
        "reset",
        "jog_cancel",
    ]
    assert bridge.submitted == []


def test_stop_program_only_resets_without_motion(qapp):
    """Stop program resets, stops spindle, cancels jog, and never queues motion."""
    panel, bridge = make_panel(qapp)
    panel.on_event({"event": "connected", "version": "1.1h"})

    panel.reset_button.click()

    assert bridge.realtime_commands == ["spindle_stop", "reset"]
    assert bridge.submitted == []


def test_override_buttons_send_named_realtime_bytes(qapp):
    panel, bridge = make_panel(qapp)
    panel.on_event({"event": "connected", "version": "1.1h"})
    panel.on_event({"event": "status", "state": "Run"})

    panel.override_buttons["feed_increase_10"].click()
    panel.override_buttons["rapid_set_50"].click()
    panel.override_buttons["spindle_decrease_1"].click()

    assert bridge.realtime_commands == [
        "feed_increase_10",
        "rapid_set_50",
        "spindle_decrease_1",
    ]


def test_status_event_shows_the_reported_overrides(qapp):
    panel, _bridge = make_panel(qapp)

    panel.on_event(
        {"event": "status", "state": "Run", "overrides": [110.0, 50.0, 90.0]}
    )

    assert "Feed 110%" in panel.overrides_value.text()
    assert "Rapid 50%" in panel.overrides_value.text()
    assert "Spindle 90%" in panel.overrides_value.text()


def test_reset_event_stops_the_job_and_logs_the_safety_action(qapp):
    dialogs = FakeDialogs()
    panel, _bridge, _result = make_job_panel(qapp, dialogs)
    panel.send_job()
    panel.on_event({"event": "stream_line", "line": 3, "code": "G1X1F100"})
    panel._now = lambda: panel._line_started_at + 0.3
    panel._tick_time()

    panel.on_event({"event": "reset", "command": "reset"})

    assert panel._streaming is False
    assert not panel._time_timer.isActive()
    assert panel.current_line_value.text() == "Current line: -"
    assert panel._live_clock.elapsed == 0.0
    assert any("Soft reset: job stopped" in panel.log_list.item(i).text()
               for i in range(panel.log_list.count()))


def test_continuous_jog_stops_on_release(qapp):
    panel, bridge = make_panel(qapp)
    button = panel.jog_buttons[("Y", -1)]
    button.pressed.emit()
    panel._continuous_tick()
    button.released.emit()

    # With the F1 safety gate, a continuous tick is ignored while the
    # previous jog step is still in flight, so release never lets a queued
    # step reach the controller.
    assert [command["params"]["axis"] for command in bridge.submitted] == ["Y"]
    assert [command["params"]["distance"] for command in bridge.submitted] == [-1.0]
    assert bridge.realtime_commands == ["jog_cancel"]
    assert not panel._jog_timer.isActive()


def test_focus_loss_stops_continuous_jog(qapp):
    panel, bridge = make_panel(qapp)
    panel.jog_buttons[("Z", 1)].pressed.emit()
    panel.focusOutEvent(QtGui.QFocusEvent(QtCore.QEvent.Type.FocusOut))

    assert bridge.realtime_commands == ["jog_cancel"]
    assert not panel._jog_timer.isActive()


def test_error_event_is_logged(qapp):
    panel, _bridge = make_panel(qapp)
    panel.on_event({"event": "error", "code": "alarm_active", "state": "Alarm"})

    assert panel.log_list.count() == 1
    assert "alarm_active" in panel.log_list.item(0).text()


def test_stream_done_logs_grbl_responses_and_refused_line(qapp):
    panel, _bridge = make_panel(qapp)
    panel.on_event(
        {
            "event": "stream_done",
            "sent": 2,
            "acked": 1,
            "completed": False,
            "errors": [{"code": 20, "description": "unsupported command"}],
            "alarms": [{"code": 1, "description": "hard limit"}],
            "refused_line": 7,
        }
    )
    texts = [panel.log_list.item(i).text() for i in range(panel.log_list.count())]

    assert any("GRBL error 20" in text for text in texts)
    assert any("GRBL alarm 1" in text for text in texts)
    assert any("Line 7 is too long for GRBL" in text for text in texts)


def test_realtime_event_is_logged(qapp):
    panel, _bridge = make_panel(qapp)
    panel.on_event({"event": "realtime", "command": "jog_cancel"})

    assert "Real-time: jog_cancel" in panel.log_list.item(0).text()


def test_panel_shrinks_and_scrolls_for_bottom_docking(qapp):
    panel, _bridge = make_panel(qapp)
    scroll = panel.findChild(QtWidgets.QScrollArea, "cnc_scroll_area")

    assert scroll is not None
    assert scroll.widgetResizable() is True
    assert panel.minimumSize().height() <= 160
    assert scroll.viewport().autoFillBackground() is True


def test_panel_groups_options_in_tabs(qapp):
    panel, _bridge = make_panel(qapp)

    assert panel.tabs.count() == 4
    assert [panel.tabs.tabText(i) for i in range(panel.tabs.count())] == [
        "Connection",
        "Movement",
        "Console",
        "Settings",
    ]
    for name in ("tab_connection", "tab_movement", "tab_console", "tab_settings"):
        assert panel.findChild(QtWidgets.QWidget, name) is not None
    assert panel.movement_modes.count() == 5


class FakeOverlay:
    """Records what the panel asks the 3D overlay to display."""

    def __init__(self) -> None:
        self.programs: list[list[str]] = []
        self.progress: list[int] = []
        self.positions: list[tuple[float, float, float]] = []
        self.tool_cleared = 0
        self.observed = False

    def set_program(self, lines) -> bool:
        self.programs.append(list(lines))
        return True

    def set_progress(self, line: int) -> bool:
        self.progress.append(line)
        return True

    def set_tool_position(self, point) -> None:
        self.positions.append(tuple(point))

    def clear_tool_position(self) -> None:
        self.tool_cleared += 1

    def observe_documents(self) -> None:
        self.observed = True

    def close(self) -> None:
        return


class FakeDialogs:
    """Deterministic replacement for the Qt job dialogs."""

    def __init__(self, confirm=True, check_mode=False) -> None:
        self.confirm = confirm
        self.check_mode = check_mode
        self.confirmed: list[PostResult] = []
        self.modes: list[bool | None] = []

    def confirm_job(self, result, parent=None) -> bool:
        self.confirmed.append(result)
        return self.confirm

    def choose_check_mode(self, parent=None) -> bool | None:
        self.modes.append(self.check_mode)
        return self.check_mode


def make_job_panel(qapp, dialogs, overlay=None):
    bridge = FakeBridge()
    result = PostResult(
        lines=["G21", "(OP: Pocket)", "G1X1F100"], operations=["Pocket"]
    )
    panel = CncControlPanel(
        bridge, job_source=lambda: result, dialogs=dialogs, overlay=overlay
    )
    return panel, bridge, result


def test_send_job_prefers_the_freecad_export_and_its_job_data(qapp):
    dialogs = FakeDialogs()
    exported = PostResult(
        lines=["G21", "(OP: Pocket)", "G1X1F100"],
        operations=["Pocket"],
        tools=["T1 6mm endmill"],
        cycle_time="0:00:12",
        post_processor="grbl",
        source="freecad-export",
    )
    internal_calls: list[bool] = []
    bridge = FakeBridge()
    panel = CncControlPanel(
        bridge,
        job_source=lambda: internal_calls.append(True) or exported,
        exported_job_source=lambda: exported,
        dialogs=dialogs,
    )

    panel.load_job_button.click()
    panel.preflight_button.click()
    panel.on_event({"event": "preflight", "accepted": True, "operations": ["Pocket"], "reasons": []})
    panel.start_job_button.click()

    assert internal_calls == []
    assert dialogs.confirmed == [exported]
    assert panel.code_view.toPlainText().splitlines() == exported.lines
    assert "T1 6mm endmill" in panel.job_summary.text()
    assert "0:00:12" in panel.job_summary.text()
    assert "freecad-export" in panel.job_summary.text()
    assert bridge.submitted[0] == {"cmd": "preflight", "params": {"lines": exported.lines}}
    assert bridge.submitted[-1]["cmd"] == "stream"


def test_export_failure_does_not_silently_fall_back_to_internal_post(qapp):
    dialogs = FakeDialogs()
    internal_calls: list[bool] = []
    bridge = FakeBridge()
    panel = CncControlPanel(
        bridge,
        job_source=lambda: internal_calls.append(True) or PostResult(lines=["G1X1"]),
        exported_job_source=lambda: (_ for _ in ()).throw(RuntimeError("no post")),
        dialogs=dialogs,
    )

    panel.send_job()

    assert internal_calls == []
    assert dialogs.confirmed == []
    assert bridge.submitted == []
    assert "FreeCAD export failed" in panel.log_list.item(0).text()


def test_load_gcode_file_uses_the_exported_lines_without_post_processing(
    qapp, tmp_path
):
    path = tmp_path / "job.nc"
    path.write_bytes(
        b"(Exported by FreeCAD)\r\nG21\r\nG1 X10 F600\r\nM2\r\n"
    )
    dialogs = FakeDialogs()
    bridge = FakeBridge()
    panel = CncControlPanel(
        bridge, dialogs=dialogs, file_dialog=lambda: str(path)
    )

    panel.load_file_button.click()
    panel.preflight_button.click()
    panel.on_event({"event": "preflight", "accepted": True, "operations": ["job.nc"], "reasons": []})
    panel.start_job_button.click()

    expected = ["(Exported by FreeCAD)", "G21", "G1 X10 F600", "M2"]
    assert panel.code_view.toPlainText().splitlines() == expected
    assert dialogs.confirmed[0].lines == expected
    assert dialogs.confirmed[0].operations == ["job.nc"]
    assert dialogs.confirmed[0].source == "file"
    assert bridge.submitted[0] == {"cmd": "preflight", "params": {"lines": expected}}
    assert bridge.submitted[-1]["cmd"] == "stream"


def test_every_action_button_has_a_shipped_svg_icon(qapp):
    panel, _bridge = make_panel(qapp)
    expected = {
        panel.detect_ports_button: "detect_ports",
        panel.connect_button: "connect",
        panel.disconnect_button: "disconnect",
        panel.fake_grbl_button: "fake_grbl",
        panel.hold_button: "hold",
        panel.play_button: "play",
        panel.pause_button: "pause",
        panel.spindle_stop_button: "spindle_stop",
        panel.reset_button: "reset",
        panel.jog_cancel_button: "jog_cancel",
        panel.send_job_button: "send_job",
        panel.load_file_button: "load_file",
        panel.start_job_button: "start",
        panel.rerun_button: "rerun",
    }
    expected.update(
        {button: "feed" for key, button in panel.override_buttons.items()
         if key.startswith("feed_")}
    )
    expected.update(
        {button: "rapid" for key, button in panel.override_buttons.items()
         if key.startswith("rapid_")}
    )
    expected.update(
        {button: "spindle" for key, button in panel.override_buttons.items()
         if key.startswith("spindle_")}
    )
    for (axis, sign), button in panel.jog_buttons.items():
        expected[button] = f"jog_{axis.lower()}_{'minus' if sign < 0 else 'plus'}"

    for button, name in expected.items():
        assert button.property("cncIcon") == name
        assert icon_path(name).is_file()


def test_rerun_button_is_disabled_until_a_program_is_loaded(qapp):
    panel, bridge = make_panel(qapp)

    assert panel.rerun_button.isEnabled() is False
    panel.rerun_button.click()  # a disabled button emits nothing
    panel.rerun_program()  # the guard also holds for a direct call
    assert bridge.submitted == []
    assert "No program loaded to re-run" in panel.log_list.item(0).text()


def test_loading_a_job_is_separate_from_starting_it(qapp):
    dialogs = FakeDialogs()
    panel, bridge, result = make_job_panel(qapp, dialogs)

    assert panel.start_job_button.isEnabled() is False
    panel.load_job_button.click()

    assert panel.code_view.toPlainText().splitlines() == result.lines
    assert panel.start_job_button.isEnabled() is False
    assert panel.preflight_button.isEnabled() is True
    assert panel.rerun_button.isEnabled() is True
    assert dialogs.confirmed == []
    assert bridge.submitted == []

    panel.preflight_button.click()
    panel.on_event({"event": "preflight", "accepted": True, "operations": ["Pocket"], "reasons": []})
    assert panel.start_job_button.isEnabled() is True
    panel.start_job_button.click()

    assert dialogs.confirmed == [result]
    assert bridge.submitted[0] == {"cmd": "preflight", "params": {"lines": result.lines}}
    assert bridge.submitted[-1]["cmd"] == "stream"
    assert panel.start_job_button.isEnabled() is False


def test_job_actions_are_locked_while_streaming_and_restored_afterwards(qapp):
    dialogs = FakeDialogs()
    panel, _bridge, result = make_job_panel(qapp, dialogs)
    panel.send_job()

    panel.on_event({"event": "stream_line", "line": 1, "code": result.lines[0]})
    assert panel.start_job_button.isEnabled() is False
    assert panel.rerun_button.isEnabled() is False

    panel.on_event({"event": "stream_done", "acked": 3, "total": 3})
    assert panel.start_job_button.isEnabled() is False
    assert panel.rerun_button.isEnabled() is True
    panel.preflight_button.click()
    panel.on_event({"event": "preflight", "accepted": True, "operations": ["Pocket"], "reasons": []})
    assert panel.start_job_button.isEnabled() is True


def test_rerun_uses_the_loaded_lines_with_a_new_confirmation_and_preflight(qapp):
    dialogs = FakeDialogs()
    panel, bridge, result = make_job_panel(qapp, dialogs)
    panel.load_job_button.click()
    panel.preflight_button.click()
    panel.on_event({"event": "preflight", "accepted": True, "operations": ["Pocket"], "reasons": []})
    panel.start_job_button.click()
    panel.on_event({"event": "stream_done", "sent": 3, "acked": 3, "completed": True})
    assert panel.rerun_button.isEnabled() is True

    panel.rerun_button.click()
    panel.on_event({"event": "preflight", "accepted": True, "operations": ["Pocket"], "reasons": []})

    assert dialogs.confirmed == [result, result]
    cmds = [c["cmd"] for c in bridge.submitted]
    assert cmds.count("preflight") >= 2
    assert panel.code_view.toPlainText().splitlines() == result.lines
    assert panel.time_bar.value() == 0
    assert any(
        "Re-running 3 loaded line(s)" in panel.log_list.item(i).text()
        for i in range(panel.log_list.count())
    )


def test_send_job_requests_preflight_only_after_confirmation(qapp):
    dialogs = FakeDialogs()
    panel, bridge, result = make_job_panel(qapp, dialogs)

    panel.load_job_button.click()
    panel.preflight_button.click()
    panel.on_event(
        {"event": "preflight", "accepted": True, "operations": ["Pocket"], "reasons": []}
    )
    panel.start_job_button.click()

    assert dialogs.confirmed == [result]
    assert dialogs.modes == [False]
    assert bridge.submitted[0] == {"cmd": "preflight", "params": {"lines": result.lines}}
    assert bridge.submitted[-1] == {
        "cmd": "stream",
        "params": {
            "lines": result.lines,
            "confirmed": True,
            "check_mode": False,
        },
    }
    assert panel.job_summary.text() == "Pocket"


def test_clean_gcode_checkbox_controls_both_preflight_and_stream(qapp):
    dialogs = FakeDialogs()
    panel, bridge, result = make_job_panel(qapp, dialogs)

    assert panel.clean_gcode_checkbox.isChecked() is False
    panel.clean_gcode_checkbox.setChecked(True)
    panel.load_job_button.click()
    panel.preflight_button.click()
    panel.on_event(
        {"event": "preflight", "accepted": True, "operations": [], "reasons": []}
    )
    panel.start_job_button.click()

    assert bridge.submitted[0] == {"cmd": "preflight", "params": {"lines": result.lines, "clean": True}}
    assert bridge.submitted[-1] == {
        "cmd": "stream",
        "params": {
            "lines": result.lines,
            "confirmed": True,
            "check_mode": False,
            "clean": True,
        },
    }


def test_send_job_can_start_in_check_mode(qapp):
    dialogs = FakeDialogs(check_mode=True)
    panel, bridge, _result = make_job_panel(qapp, dialogs)

    panel.load_job_button.click()
    panel.preflight_button.click()
    panel.on_event({"event": "preflight", "accepted": True, "operations": []})
    panel.start_job_button.click()

    assert bridge.submitted[-1]["params"]["check_mode"] is True


def test_declining_confirmation_prevents_preflight(qapp):
    dialogs = FakeDialogs(confirm=False)
    panel, bridge, _result = make_job_panel(qapp, dialogs)

    panel.load_job_button.click()
    panel.preflight_button.click()
    panel.on_event({"event": "preflight", "accepted": True, "operations": []})
    panel.start_job_button.click()

    assert all(cmd["cmd"] != "stream" for cmd in bridge.submitted)
    assert any(
        "CAM job cancelled" in panel.log_list.item(i).text()
        for i in range(panel.log_list.count())
    )


def test_declining_check_mode_prevents_stream(qapp):
    dialogs = FakeDialogs(check_mode=None)
    panel, bridge, _result = make_job_panel(qapp, dialogs)

    panel.load_job_button.click()
    panel.preflight_button.click()
    panel.on_event({"event": "preflight", "accepted": True, "operations": []})
    panel.start_job_button.click()

    assert all(cmd["cmd"] != "stream" for cmd in bridge.submitted)
    assert any(cmd["cmd"] == "preflight" for cmd in bridge.submitted)
    assert dialogs.modes == [None]


def test_rejected_preflight_prevents_stream(qapp):
    dialogs = FakeDialogs()
    panel, bridge, _result = make_job_panel(qapp, dialogs)

    panel.load_job_button.click()
    panel.preflight_button.click()
    panel.on_event(
        {
            "event": "preflight",
            "accepted": False,
            "operations": [],
            "reasons": ["X travel exceeds limit"],
        }
    )
    panel.start_job_button.click()

    assert all(cmd["cmd"] != "stream" for cmd in bridge.submitted)
    assert dialogs.modes == []
    assert any("X travel exceeds limit" in panel.log_list.item(i).text()
               for i in range(panel.log_list.count()))


def test_job_progress_and_work_position_drive_the_overlay(qapp):
    overlay = FakeOverlay()
    dialogs = FakeDialogs()
    panel, _bridge, result = make_job_panel(qapp, dialogs, overlay)

    panel.send_job()
    panel.on_event(
        {"event": "stream_progress", "line": 3, "acked": 1,
         "total": 4, "check_mode": False}
    )
    panel.on_event(
        {"event": "stream_progress", "line": 4, "acked": 2,
         "total": 4, "check_mode": True}
    )
    panel.on_event({"event": "status", "state": "Run", "wpos": [1.0, 2.0, 3.0]})
    panel.on_event({"event": "disconnected"})

    assert overlay.programs == [result.lines]
    assert overlay.progress == [3]  # check mode never reveals machined material
    assert overlay.positions == [(1.0, 2.0, 3.0)]
    assert overlay.tool_cleared == 1
    assert "2/4" in panel.progress_value.text()


def test_status_polling_speeds_up_during_a_stream(qapp):
    panel, _bridge = make_panel(qapp)

    assert panel._status_timer.interval() == 500
    panel.on_event({"event": "stream_progress", "line": 1, "acked": 1, "total": 2})
    assert panel._status_timer.interval() == 25
    panel.on_event({"event": "stream_done", "acked": 2, "total": 2})
    assert panel._status_timer.interval() == 500
    panel.on_event({"event": "disconnected"})
    assert panel._status_timer.interval() == 500


def test_status_queries_use_realtime_bytes_during_a_stream(qapp):
    panel, bridge = make_panel(qapp)

    panel._poll_status()
    assert bridge.submitted[-1] == {"cmd": "status"}

    panel.on_event({"event": "stream_line", "line": 1, "code": "G1 X1 F600"})
    panel._poll_status()
    assert bridge.submitted[-1] == {
        "cmd": "realtime",
        "params": {"command": "status_query"},
    }

    panel.on_event({"event": "stream_done", "acked": 2, "total": 2})
    panel._poll_status()
    assert bridge.submitted[-1] == {"cmd": "status"}


def test_overlay_is_optional_for_the_panel(qapp):
    panel, _bridge = make_panel(qapp)

    panel.on_event({"event": "stream_progress", "line": 1, "acked": 1, "total": 1})
    panel.on_event({"event": "status", "state": "Idle", "wpos": [0.0, 0.0, 0.0]})

    assert panel._overlay is None


def test_watchdog_hold_is_announced_to_the_operator(qapp):
    panel, bridge = make_panel(qapp)
    bridge.event_received.emit({"event": "watchdog_hold"})
    banner = panel.header.alert_banner
    assert not banner.isHidden()
    assert "paused" in banner.text().lower()
    assert "resume" in banner.text().lower()


def test_leftover_check_mode_is_announced_with_a_banner_and_cleared_on_exit(qapp):
    panel, _bridge = make_panel(qapp)
    banner = panel.header.alert_banner
    panel.on_event({"event": "status", "state": "Check"})
    assert not banner.isHidden()
    assert "check mode" in banner.text().lower()
    logged = panel.log_list.count()
    panel.on_event({"event": "status", "state": "Check"})
    assert panel.log_list.count() == logged  # announced once, not on every report
    panel.on_event({"event": "status", "state": "Idle"})
    assert banner.isHidden()  # the controller left check mode
    panel.on_event({"event": "status", "state": "Check"})
    assert not banner.isHidden()  # entering it again is announced again


def test_deliberate_dry_run_does_not_raise_the_check_mode_banner(qapp):
    panel, _bridge = make_panel(qapp)
    panel._streaming = True  # a dry run chosen by the operator is in progress
    panel.on_event({"event": "status", "state": "Check"})
    assert panel.header.alert_banner.isHidden()
