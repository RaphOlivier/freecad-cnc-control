"""User actions and helpers for the CNC control panel."""

from __future__ import annotations

from pathlib import Path

from freecad.cnc_control.core.cam_post import PostResult
from freecad.cnc_control.core.job_time import JobClock, estimate_program
from freecad.cnc_control.freecad_adapter.host import translate

_CONTEXT = "CncControl"
_FAKE_GRBL_HOST = "127.0.0.1"
_FAKE_GRBL_PORT = 23232


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def detect_ports(panel) -> None:
    try:
        ports = list(panel._port_lister())
    except Exception as exc:  # noqa: BLE001
        panel._log(f"{_text('Port detection failed')}: {exc}")
        return
    panel.detected_ports_combo.clear()
    for device, description in ports:
        panel.detected_ports_combo.addItem(f"{device} - {description}", device)
    if ports:
        panel.endpoint_edit.setText(ports[0][0])
    panel._log(_text("Detected {count} serial port(s)").format(count=len(ports)))


def connect_fake_grbl(panel) -> None:
    for index in range(panel.transport_combo.count()):
        if panel.transport_combo.itemData(index) == "socket":
            panel.transport_combo.setCurrentIndex(index)
            break
    panel.endpoint_edit.setText(_FAKE_GRBL_HOST)
    panel.port_spin.setValue(_FAKE_GRBL_PORT)
    panel.connect()


def connect(panel) -> None:
    endpoint = panel.endpoint_edit.text().strip()
    if panel.transport_combo.currentData() == "serial":
        params = {"kind": "serial", "port": endpoint, "baudrate": int(panel.baud_spin.value())}
    else:
        params = {"kind": "socket", "host": endpoint, "port": int(panel.port_spin.value())}
    panel._bridge.submit({"cmd": "connect", "params": params})


def store_program(panel, result: PostResult) -> PostResult:
    panel._preflight_ok = False
    panel._preflight_reasons = []
    panel._start_after_preflight = False
    panel._last_result = result
    panel._job_lines = list(result.lines)
    panel._estimate = estimate_program(panel._job_lines)
    panel._total_time = panel._estimate.total_seconds
    panel._live_clock = JobClock()
    panel._acked_seconds = 0.0
    panel._sent_seconds = 0.0
    panel._line_duration = 0.0
    panel._line_started_at = None
    panel._time_timer.stop()
    panel.job_summary.setText(panel._summarize(result))
    panel._set_progress_label(0, len(panel._job_lines))
    panel._set_current_line(None)
    panel._set_active_parameters(panel._live_clock.state.label())
    panel.code_view.setPlainText("\n".join(panel._job_lines))
    panel._highlight_line(None)
    panel._set_time(0.0)
    panel._set_job_actions_enabled(True)
    if panel._overlay is not None:
        try:
            panel._overlay.set_program(panel._job_lines)
        except Exception as exc:  # noqa: BLE001
            panel._log(f"{_text('Path overlay unavailable')}: {exc}")
    panel._log(
        _text("Loaded {lines} line(s); press Start job to run").format(
            lines=len(panel._job_lines)
        )
    )
    return result


def load_cam_job(panel) -> PostResult | None:
    source = panel._exported_job_source or panel._job_source
    if source is None:
        panel._log(_text("No CAM Job source available"))
        return None
    try:
        result = source()
    except Exception as exc:  # noqa: BLE001
        label = "FreeCAD export failed" if source is panel._exported_job_source else "job_failed"
        panel._log(f"{_text(label)}: {exc}")
        return None
    if result is None or not result.lines:
        panel._log(_text("No CAM Job selected"))
        return None
    return panel._store_program(result)


def load_gcode_file(panel) -> None:
    try:
        path = panel._file_dialog()
    except Exception as exc:  # noqa: BLE001
        panel._log(f"{_text('File selection failed')}: {exc}")
        return
    if not path:
        return
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception as exc:  # noqa: BLE001
        panel._log(f"{_text('File read failed')}: {exc}")
        return
    if not lines:
        panel._log(_text("G-code file is empty"))
        return
    result = PostResult(
        lines=lines,
        operations=[Path(path).name],
        source="file",
    )
    panel._store_program(result)


def rerun_program(panel) -> None:
    if panel._last_result is None or not panel._job_lines:
        panel._log(_text("No program loaded to re-run"))
        return
    panel._log(
        _text("Re-running {lines} loaded line(s)").format(
            lines=len(panel._last_result.lines)
        )
    )
    panel._store_program(panel._last_result)
    panel.start_job()


def zero_axis(panel, axis: str) -> None:
    axis = str(axis).upper()
    if axis not in {"X", "Y", "Z"}:
        return
    panel._bridge.submit({"cmd": "send", "params": {"line": f"G10 L20 P0 {axis}0"}})


def zero_all(panel) -> None:
    panel._bridge.submit({"cmd": "send", "params": {"line": "G10 L20 P0 X0 Y0 Z0"}})


def goto_xy_zero(panel) -> None:
    """User-initiated move to XY work zero (no automatic motion)."""
    panel._bridge.submit({"cmd": "send", "params": {"line": "G90 G0 X0 Y0"}})


def send_mdi(panel, line: str) -> None:
    line = (line or "").strip()
    if not line:
        return
    history = getattr(panel, "_mdi_history", None)
    if history is None:
        history = []
        panel._mdi_history = history
    if not history or history[-1] != line:
        history.append(line)
    panel._mdi_history_index = len(history)
    panel._bridge.submit({"cmd": "send", "params": {"line": line}})


def stop_all(panel) -> None:
    """Stop motion/spindle/program and reset progress (user action)."""
    # Cancel local jog timer first to prevent queued GUI jog steps.
    had_jog = bool(getattr(panel, "_jog_timer", None) and panel._jog_timer.isActive()) or bool(getattr(panel, "_jog_pending", False))
    if hasattr(panel, "_jog_timer"):
        panel._jog_timer.stop()
    panel._jog_axis = None
    panel._jog_pending = False
    if had_jog:
        panel._bridge.realtime("jog_cancel")
    panel._bridge.realtime("spindle_stop")
    panel._bridge.realtime("reset")
    panel._streaming = False
    panel._start_after_preflight = False
    panel._set_job_actions_enabled(True)
    panel._set_progress_label(0, len(panel._job_lines or []))
    panel._set_time(0.0)
    panel._highlight_line(None)
    panel._set_current_line(None)
    panel._log(_text("Stop (0x18): motion/spindle/program stopped, progress reset"))


def pause_program(panel) -> None:
    """Pause: feed hold + spindle stop (user action)."""
    panel._bridge.realtime("hold")
    panel._bridge.realtime("spindle_stop")


def hold_motion(panel) -> None:
    panel._bridge.realtime("hold")


def spindle_stop(panel) -> None:
    panel._bridge.realtime("spindle_stop")


def play(panel) -> None:
    """Resume hold or start loaded/preflighted job."""
    state = panel._current_machine_state()
    from freecad.cnc_control.gui.state_model import MachineState

    if state == MachineState.HOLD:
        panel._bridge.realtime("resume")
        return
    if state == MachineState.IDLE and panel._preflight_ok and panel._job_lines:
        panel.start_job()
        return
    panel._bridge.realtime("resume")
