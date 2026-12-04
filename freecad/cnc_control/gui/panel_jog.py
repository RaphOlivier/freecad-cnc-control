"""Jog and status-poll helpers for the CNC control panel."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def poll_status(panel) -> None:
    if panel._streaming:
        # A normal "status" command would sit behind the stream in the
        # worker queue; GRBL's real-time '?' is answered inside the stream.
        panel._bridge.submit(
            {"cmd": "realtime", "params": {"command": "status_query"}}
        )
    else:
        panel._bridge.submit({"cmd": "status"})


def jog_step(panel, axis: str, sign: int) -> None:
    """Submit one explicit incremental jog step."""
    if panel._streaming:
        panel._log(_text("Jog disabled while a program is running"))
        return
    panel._jog_pending = True
    panel._bridge.submit(
        {
            "cmd": "jog",
            "params": {
                "axis": axis,
                "distance": panel.step_spin.value() * sign,
                "feed": panel.feed_spin.value(),
            },
        }
    )


def start_jog(panel, axis: str, sign: int) -> None:
    """Start continuous jog on button press; stop on release/focus loss."""
    if panel._streaming:
        panel._log(_text("Jog disabled while a program is running"))
        return
    if panel._jog_timer.isActive():
        return
    panel._jog_axis = axis
    panel._jog_sign = sign
    jog_step(panel, axis, sign)
    panel._jog_timer.start()


def continuous_tick(panel) -> None:
    if panel._jog_axis is None or panel._jog_pending:
        return
    jog_step(panel, panel._jog_axis, panel._jog_sign)


def stop_jog(panel) -> None:
    """Stop continuous jog with a real-time jog-cancel byte."""
    had_jog = panel._jog_timer.isActive() or panel._jog_pending
    panel._jog_timer.stop()
    panel._jog_axis = None
    panel._jog_pending = False
    if had_jog:
        panel._bridge.realtime("jog_cancel")
