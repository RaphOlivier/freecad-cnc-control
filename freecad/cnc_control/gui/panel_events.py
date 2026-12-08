"""Event handling for the CNC control panel."""

from __future__ import annotations

from freecad.cnc_control.core.grbl_messages import describe_alarm, describe_error
from freecad.cnc_control.freecad_adapter.host import translate

_CONTEXT = "CncControl"
_IDLE_STATUS_INTERVAL_MS = 500
_STREAM_STATUS_INTERVAL_MS = 25


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def _gm(source: str) -> str:
    """Translate a GRBL error/alarm message (context ``GrblMessages``)."""
    return translate("GrblMessages", source)


def handle_event(panel, event: dict) -> None:
    """Update panel widgets from a worker event (GUI thread only)."""
    kind = event.get("event")
    if kind == "connection_state":
        panel.state_value.setText(str(event.get("value", "")))
        panel.header_link.setText(str(event.get("value", "")))
        if event.get("value") == "disconnected":
            panel._streaming = False
            panel._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
            panel._status_timer.stop()
            panel._time_timer.stop()
            panel._line_started_at = None
            panel._set_job_actions_enabled(True)
    elif kind == "connected":
        panel._connected = True
        panel.version_value.setText(str(event.get("version", "")))
        panel._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
        panel._status_timer.start()
        panel.header.set_link(_text("Connected"))
        if hasattr(panel, "connection_group"):
            panel.connection_group.setChecked(False)
        panel._log(_text("Connected"))
        panel._apply_state_model()
    elif kind == "disconnected":
        panel._connected = False
        panel._streaming = False
        panel._machine_state_text = ""
        panel._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
        panel._status_timer.stop()
        panel._heartbeat_timer.stop()
        panel._time_timer.stop()
        panel._line_started_at = None
        panel._jog_pending = False
        panel._check_mode_warned = False
        from freecad.cnc_control.core.job_time import JobClock

        panel._live_clock = JobClock()
        panel.machine_state_value.setText("-")
        panel.mpos_value.setText("-")
        panel.overrides_value.setText("-")
        if hasattr(panel, "wco_value"):
            panel.wco_value.setText("-")
        if hasattr(panel, "pins_value"):
            panel.pins_value.setText("-")
        panel._set_current_line(None)
        panel._set_active_parameters(panel._live_clock.state.label())
        panel._highlight_line(None)
        panel._apply_state_model()
        if panel._overlay is not None:
            panel._overlay.clear_tool_position()
        panel.header.set_state(_text("Disconnected"))
        panel.header.set_link(_text("Disconnected"))
        panel.header.clear_alert()
        if hasattr(panel, "connection_group"):
            panel.connection_group.setChecked(True)
        panel._log(_text("Disconnected"))
    elif kind == "status":
        state = str(event.get("state", ""))
        panel._machine_state_text = state
        panel.machine_state_value.setText(state)
        panel.header.set_state(state or "-")
        mpos = event.get("mpos")
        wpos = event.get("wpos")
        show_wpos = bool(getattr(getattr(panel, "_preferences", None), "show_wpos", True))
        pos = wpos if (show_wpos and wpos is not None) else mpos
        if pos is not None and len(pos) >= 3:
            panel.header.set_position(float(pos[0]), float(pos[1]), float(pos[2]))
        if mpos is not None:
            panel.mpos_value.setText(", ".join(f"{value:.3f}" for value in mpos))
        if hasattr(panel, "wpos_value") and wpos is not None:
            panel.wpos_value.setText(", ".join(f"{value:.3f}" for value in wpos))
        if hasattr(panel, "wco_value"):
            wco = event.get("wco")
            panel.wco_value.setText(
                ", ".join(f"{value:.3f}" for value in wco) if isinstance(wco, (list, tuple)) else "-"
            )
        if hasattr(panel, "pins_value"):
            pins = event.get("pins") or ""
            acc = event.get("accessories") or ""
            buf = event.get("buffer")
            line = event.get("line")
            parts = [p for p in (f"Pn:{pins}" if pins else "", f"A:{acc}" if acc else "") if p]
            if isinstance(buf, (list, tuple)) and len(buf) == 2:
                parts.append(f"Bf:{buf[0]},{buf[1]}")
            if line is not None:
                parts.append(f"Ln:{line}")
            panel.pins_value.setText(" ".join(parts) if parts else "-")
        if wpos is not None and panel._overlay is not None:
            panel._overlay.set_tool_position(wpos)
        feed = event.get("feed")
        spindle = event.get("spindle")
        ov = event.get("overrides") or {}
        ov_text = "-"
        if isinstance(ov, dict) and ov:
            ov_text = "/".join(str(ov.get(k, "-")) for k in ("feed", "rapid", "spindle") if k in ov) or "-"
        elif isinstance(ov, (list, tuple)) and len(ov) >= 3:
            ov_text = "/".join(str(v) for v in ov[:3])
        panel.header.set_feed_spindle(
            f"F {feed if feed is not None else '-'}  S {spindle if spindle is not None else '-'}  Ov {ov_text}"
        )
        vs = getattr(panel, "_viewport_status", None)
        if vs is not None:
            ptxt = "-" if pos is None else f"X {pos[0]:.3f}  Y {pos[1]:.3f}  Z {pos[2]:.3f}"
            lines = [f"CNC: {state or '-'}", f"{'WPos' if show_wpos and wpos is not None else 'MPos'} {ptxt}", f"F {feed if feed is not None else '-'}  S {spindle if spindle is not None else '-'}  Ov {ov_text}"]
            color = (0.95, 0.45, 0.45) if str(state).lower().startswith('alarm') else (0.75, 0.95, 0.8)
            try:
                vs.set_status(lines, color=color)
            except Exception:  # noqa: BLE001, S110
                # Best-effort overlay: no 3D view/scene available.
                pass
        state_lower = state.lower()
        if state_lower.startswith("check"):
            if not panel._check_mode_warned:
                panel._check_mode_warned = True
                message = _text(
                    "Controller is in check mode ($C): movements are ignored. "
                    "Send $C again or use Reset to exit."
                )
                panel._log(message)
                if not panel._streaming:  # not a dry run the operator chose
                    panel.header.show_alert(message)
        else:
            panel._check_mode_warned = False  # announce it again next time
        if state_lower.startswith("alarm"):
            alarm_code = None
            if ":" in state:
                try:
                    alarm_code = int(state.split(":", 1)[1])
                except Exception:  # noqa: BLE001
                    alarm_code = None
            if alarm_code is not None:
                desc, action = describe_alarm(alarm_code)
                panel.header.show_alert(
                    _text("Alarm {code}: {description} — {action}").format(
                        code=alarm_code, description=_gm(desc), action=_gm(action)
                    )
                )
            else:
                panel.header.show_alert(state)
        elif state_lower in {"idle", "run", "jog", "hold", "door", "home", "sleep"}:
            panel.header.clear_alert()
        panel._apply_state_model()
        overrides = event.get("overrides")
        if overrides is not None and len(overrides) == 3:
            panel.overrides_value.setText(
                _text("Feed {feed:.0f}%, Rapid {rapid:.0f}%, "
                      "Spindle {spindle:.0f}%").format(
                    feed=overrides[0], rapid=overrides[1], spindle=overrides[2]
                )
            )
        else:
            panel.overrides_value.setText("-")
    elif kind == "reset":
        panel._streaming = False
        panel._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
        panel._time_timer.stop()
        panel._line_started_at = None
        from freecad.cnc_control.core.job_time import JobClock

        panel._live_clock = JobClock()
        panel._set_time(max(panel._elapsed_time, panel._acked_seconds))
        panel._set_current_line(None)
        panel._highlight_line(None)
        panel._set_job_actions_enabled(True)
        if panel._overlay is not None:
            panel._overlay.clear_tool_position()
        panel._log(_text("Soft reset: job stopped and GRBL buffers cleared"))
    elif kind == "watchdog_hold":
        message = _text(
            "Job paused: the interface stopped responding. "
            "Check the machine, then press Resume."
        )
        panel._log(message, kind="error")
        panel.header.show_alert(message)
    elif kind == "error":
        code = event.get("code")
        detail = (
            event.get("message")
            or event.get("reasons")
            or event.get("command")
            or ""
        )
        panel._log(f"{code}: {detail}", kind="error")
        alert = f"{code}: {detail}"
        if isinstance(code, str) and code.startswith("grbl_error:"):
            try:
                num = int(code.split(":", 1)[1])
                desc, action = describe_error(num)
                alert = _text("Error {code}: {description} — {action}").format(
                    code=num, description=_gm(desc), action=_gm(action)
                )
            except Exception:  # noqa: BLE001, S110
                pass
        panel.header.show_alert(alert)
        if code in {"response_timeout", "preflight_unavailable"}:
            panel._jog_pending = False
    elif kind == "jog":
        panel._jog_pending = False
        panel._log(
            _text("Jog {axis} {distance} at {feed}").format(
                axis=event.get("axis", ""),
                distance=event.get("distance", ""),
                feed=event.get("feed", ""),
            )
        )
    elif kind == "settings":
        values = event.get("values", {})
        panel._log(_text("GRBL settings: {n} entries").format(n=len(values)))
        from freecad.cnc_control.freecad_adapter.qt import QtWidgets

        panel.settings_table.setRowCount(len(values))
        for row, (code, value) in enumerate(sorted(values.items())):
            panel.settings_table.setItem(row, 0, QtWidgets.QTableWidgetItem(str(code)))
            panel.settings_table.setItem(row, 1, QtWidgets.QTableWidgetItem(str(value)))
    elif kind == "setting_written":
        panel._log(
            _text("Wrote ${code}={value}").format(
                code=event.get("code"), value=event.get("value")
            )
        )
    elif kind == "response":
        rkind = event.get("kind")
        if rkind == "ok":
            panel._log("ok")
        elif rkind == "error":
            code = event.get("code")
            desc = event.get("description") or ""
            alert = f"error:{code} {desc}".strip()
            try:
                num = int(code)
            except (TypeError, ValueError):
                num = None
            if num is not None:
                d, action = describe_error(num)
                alert = _text("Error {code}: {description} — {action}").format(code=num, description=_gm(d), action=_gm(action))
            panel._log(alert, kind="error")
            panel.header.show_alert(alert)
        elif rkind == "alarm":
            code = event.get("code")
            desc = event.get("description") or ""
            alert = f"ALARM:{code} {desc}".strip()
            try:
                num = int(code)
            except (TypeError, ValueError):
                num = None
            if num is not None:
                d, action = describe_alarm(num)
                alert = _text("Alarm {code}: {description} — {action}").format(code=num, description=_gm(d), action=_gm(action))
            panel._log(alert, kind="error")
            panel.header.show_alert(alert)
        else:
            panel._log(str(event))
    elif kind == "realtime":
        if event.get("command") != "status_query":
            panel._log(
                _text("Real-time: {command}").format(
                    command=event.get("command", "")
                )
            )
    elif kind == "preflight":
        panel._log(
            _text("Preflight: accepted {accepted}, operations {operations}").format(
                accepted=event.get("accepted", False),
                operations=", ".join(event.get("operations", [])),
            )
        )
        for reason in event.get("reasons", []):
            panel._log(f"{_text('reason')}: {reason}")
        panel._preflight_ok = bool(event.get("accepted"))
        panel._preflight_reasons = list(event.get("reasons", []))
        panel._apply_state_model()
        should_start = bool(getattr(panel, "_start_after_preflight", False))
        panel._start_after_preflight = False
        if panel._preflight_only or not event.get("accepted") or panel._job_lines is None:
            panel._preflight_only = False
            panel._set_job_actions_enabled(True)
            return
        if not should_start:
            panel._preflight_only = False
            panel._set_job_actions_enabled(True)
            return
        check_mode = panel._dialogs.choose_check_mode(panel)
        if check_mode is None:
            panel._log(_text("CAM job cancelled"))
            panel._set_job_actions_enabled(True)
            return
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
    elif kind == "stream_line":
        panel._streaming = True
        panel._set_job_actions_enabled(False)
        if panel._status_timer.interval() != _STREAM_STATUS_INTERVAL_MS:
            panel._status_timer.setInterval(_STREAM_STATUS_INTERVAL_MS)
        if not panel._heartbeat_timer.isActive():
            panel._heartbeat_timer.start()
        panel._on_line_sent(event)
    elif kind == "stream_progress":
        panel._streaming = True
        panel._set_job_actions_enabled(False)
        if panel._status_timer.interval() != _STREAM_STATUS_INTERVAL_MS:
            panel._status_timer.setInterval(_STREAM_STATUS_INTERVAL_MS)
        acked = int(event.get("acked", 0))
        total = int(event.get("total", 0))
        panel._set_progress_label(acked, total)
        if panel._estimate is not None:
            count = min(acked, len(panel._estimate.lines))
            last = panel._estimate.lines[count - 1] if count else None
            panel._acked_seconds = (
                last.elapsed_before + last.seconds if last is not None else 0.0
            )
            panel._set_time(max(panel._elapsed_time, panel._acked_seconds))
        if panel._overlay is not None and not event.get("check_mode", False):
            panel._overlay.set_progress(int(event.get("line", 0)))
    elif kind == "stream_done":
        panel._streaming = False
        panel._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
        panel._heartbeat_timer.stop()
        panel._time_timer.stop()
        panel._line_started_at = None
        panel._set_job_actions_enabled(True)
        panel._set_current_line(None)
        panel._highlight_line(None)
        panel._set_time(
            panel._total_time
            if event.get("completed")
            else max(panel._elapsed_time, panel._acked_seconds)
        )
        panel._log(
            _text("Stream: sent {sent}, acked {acked}, completed {completed}").format(
                sent=event.get("sent", 0),
                acked=event.get("acked", 0),
                completed=event.get("completed", False),
            )
        )
        for error in event.get("errors") or []:
            panel._log(
                _text("GRBL error {code}: {description}").format(
                    code=error.get("code", "?"),
                    description=error.get("description", ""),
                ),
                kind="error",
            )
        for alarm in event.get("alarms") or []:
            panel._log(
                _text("GRBL alarm {code}: {description}").format(
                    code=alarm.get("code", "?"),
                    description=alarm.get("description", ""),
                ),
                kind="error",
            )
        refused_line = event.get("refused_line")
        if refused_line is not None:
            panel._log(
                _text("Line {line} is too long for GRBL and was not sent").format(
                    line=refused_line
                ),
                kind="error",
            )
    elif kind == "cancelled":
        panel._streaming = False
        panel._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
        panel._heartbeat_timer.stop()
        panel._log(_text("Stream cancelled: {reason}").format(reason=event.get("reason", "")))
        panel._set_job_actions_enabled(True)
