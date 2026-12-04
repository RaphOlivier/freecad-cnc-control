"""State model, checklist and job-start helpers for the CNC control panel."""

from __future__ import annotations

from freecad.cnc_control.core.cam_post import PostResult
from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.gui.state_model import MachineState, is_allowed

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def current_machine_state(panel) -> MachineState:
    if not panel._connected:
        return MachineState.DISCONNECTED
    s = (panel._machine_state_text or "").lower()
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


def update_job_checklist(panel) -> None:
    if not hasattr(panel, "job_checklist") or panel.job_checklist is None:
        return
    has_job = bool(panel._job_lines)
    reasons = getattr(panel, "_preflight_reasons", []) or []
    items = [
        ("[x]" if has_job else "[ ]") + " " + _text("Program loaded"),
        ("[x]" if panel._preflight_ok else "[ ]") + " " + _text("Preflight accepted"),
    ]
    for reason in reasons:
        items.append(f"[!] {reason}")
    items.append("[ ] " + _text("Start confirmed (on Start job)"))
    panel.job_checklist.setText("\n".join(items))
    if hasattr(panel, "start_job_reason"):
        if not has_job:
            panel.start_job_reason.setText(_text("Load a program first"))
        elif panel._streaming:
            panel.start_job_reason.setText(_text("Job running"))
        elif not panel._preflight_ok:
            panel.start_job_reason.setText(_text("Run preflight before starting"))
        else:
            panel.start_job_reason.setText(_text("Ready to start"))


def apply_state_model(panel) -> None:
    """Enable/disable controls based on state_model.ALLOWED."""
    state = current_machine_state(panel)
    update_job_checklist(panel)
    if hasattr(panel, "header"):
        panel.header.set_state(state.value)
    # Connection
    panel.connect_button.setEnabled(not panel._connected)
    panel.disconnect_button.setEnabled(panel._connected)
    # Job actions: only when allowed and a program is loaded.
    has_job = bool(panel._job_lines)
    preflight_ok = bool(getattr(panel, "_preflight_ok", False))
    can_start = (
        is_allowed(state, "start_job")
        and has_job
        and not panel._streaming
        and preflight_ok
    )
    can_rerun = is_allowed(state, "start_job") and has_job and not panel._streaming
    panel.start_job_button.setEnabled(can_start)
    panel.rerun_button.setEnabled(can_rerun)
    if hasattr(panel, "start_job_reason"):
        if not has_job:
            panel.start_job_reason.setText(_text("Load a program first"))
        elif panel._streaming:
            panel.start_job_reason.setText(_text("Job running"))
        elif not preflight_ok:
            panel.start_job_reason.setText(_text("Run preflight before starting"))
        else:
            panel.start_job_reason.setText(_text("Ready to start"))
    panel.preflight_button.setEnabled(is_allowed(state, "preflight") and has_job)
    panel.load_job_button.setEnabled(is_allowed(state, "load_job"))
    panel.load_file_button.setEnabled(is_allowed(state, "load_file"))
    # Jog
    jog_allowed = is_allowed(state, "jog")
    for btn in panel.jog_buttons.values():
        btn.setEnabled(jog_allowed)
    panel.jog_cancel_button.setEnabled(jog_allowed or is_allowed(state, "stop"))
    # Work zero
    zero_allowed = is_allowed(state, "zero")
    for name in ("zero_x_button", "zero_y_button", "zero_z_button", "zero_all_button", "goto_zero_button"):
        btn = getattr(panel, name, None)
        if btn is not None:
            btn.setEnabled(zero_allowed)
    # Realtime
    panel.home_button.setEnabled(is_allowed(state, "home"))
    unlock_allowed = is_allowed(state, "unlock")
    panel.unlock_button.setEnabled(unlock_allowed)
    panel.unlock_button.setVisible(state.value == "Alarm")
    panel.hold_button.setEnabled(is_allowed(state, "hold"))
    panel.resume_button.setEnabled(is_allowed(state, "resume"))
    panel.reset_button.setEnabled(is_allowed(state, "stop"))
    panel.header_hold_button.setEnabled(is_allowed(state, "hold"))
    panel.header_resume_button.setEnabled(is_allowed(state, "resume"))
    panel.header_stop_button.setEnabled(is_allowed(state, "stop"))
    # Overrides
    for btn in panel.override_buttons.values():
        btn.setEnabled(is_allowed(state, "overrides"))
    # Settings write
    if hasattr(panel, "write_settings_button") and panel.write_settings_button is not None:
        panel.write_settings_button.setEnabled(is_allowed(state, "settings_write"))


def set_job_actions_enabled(panel, enabled: bool) -> None:
    """Keep Start and Re-run available only for an idle loaded program."""
    # `enabled` is a legacy hint from streaming state transitions; the
    # state model is the source of truth, but we respect the hint for
    # streaming lockout.
    if not enabled:
        panel.start_job_button.setEnabled(False)
        panel.rerun_button.setEnabled(False)
        if hasattr(panel, "preflight_button"):
            panel.preflight_button.setEnabled(False)
    apply_state_model(panel)


def start_job(panel) -> None:
    """Run the safety gates for the program that is already loaded."""
    if panel._last_result is None or not panel._job_lines:
        panel._log(_text("No program loaded to start"))
        return
    state = current_machine_state(panel)
    if not is_allowed(state, "start_job") or panel._streaming:
        return
    if not panel._dialogs.confirm_job(panel._last_result, panel):
        panel._log(_text("CAM job cancelled"))
        return
    panel.start_job_button.setEnabled(False)
    panel.rerun_button.setEnabled(False)
    if panel._preflight_ok:
        check_mode = panel._dialogs.choose_check_mode(panel)
        if check_mode is None:
            panel._log(_text("CAM job cancelled"))
            panel._set_job_actions_enabled(True)
            return
        panel._start_after_preflight = False
        panel._bridge.submit(
            {
                "cmd": "stream",
                "params": panel._job_params(
                    lines=panel._job_lines,
                    confirmed=True,
                    check_mode=check_mode,
                ),
            }
        )
        return
    panel._preflight_only = False
    panel._start_after_preflight = True
    panel._bridge.submit(
        {
            "cmd": "preflight",
            "params": panel._job_params(lines=panel._job_lines),
        }
    )


def summarize(result: PostResult) -> str:
    """Build the one-line job summary shown above the program view."""
    parts = [", ".join(result.operations) or "-"]
    if result.tools:
        parts.append(_text("Tools: {tools}").format(tools=", ".join(result.tools)))
    if result.cycle_time:
        parts.append(_text("CAM time: {time}").format(time=result.cycle_time))
    if result.post_processor:
        parts.append(_text("Post: {post}").format(post=result.post_processor))
    if result.source != "internal":
        parts.append(_text("Source: {source}").format(source=result.source))
    return " | ".join(parts)
