"""Job progress and time display helpers for the CNC control panel."""

from freecad.cnc_control.core.job_time import format_duration
from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtGui

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def on_line_sent(panel, event: dict) -> None:
    code = str(event.get("code", ""))
    number = int(event.get("line", 0) or 0)
    before = panel._live_clock.elapsed
    panel._live_clock.seconds_for(code)
    panel._set_active_parameters(panel._live_clock.state.label())
    panel._set_current_line(code)
    panel._highlight_line(number if number > 0 else None)
    timed = None
    if panel._estimate is not None and 1 <= number <= len(panel._estimate.lines):
        timed = panel._estimate.lines[number - 1]
    panel._sent_seconds = timed.elapsed_before if timed else before
    panel._line_duration = timed.seconds if timed else panel._live_clock.elapsed - before
    panel._line_started_at = panel._now()
    if not panel._time_timer.isActive():
        panel._time_timer.start()
    tick_time(panel)


def tick_time(panel) -> None:
    if panel._line_started_at is None:
        return
    wall = max(panel._now() - panel._line_started_at, 0.0)
    elapsed = panel._sent_seconds + min(wall, panel._line_duration)
    set_time(panel, max(elapsed, panel._acked_seconds))


def set_time(panel, elapsed: float) -> None:
    total = panel._total_time
    elapsed = min(max(elapsed, 0.0), total) if total > 0 else 0.0
    remaining = max(total - elapsed, 0.0)
    panel._elapsed_time = elapsed
    panel.time_value.setText(
        _text("Time: {elapsed} / {total} (remaining {remaining})").format(
            elapsed=format_duration(elapsed),
            total=format_duration(total),
            remaining=format_duration(remaining),
        )
    )
    fraction = elapsed / total if total > 0 else 0.0
    panel.time_bar.setValue(round(fraction * panel.time_bar.maximum()))


def set_active_parameters(panel, label: str) -> None:
    panel.params_value.setText(_text("Active parameters: {state}").format(state=label))


def format_line(panel, number: int, char_format: QtGui.QTextCharFormat, scroll: bool = False) -> None:
    cursor = QtGui.QTextCursor(panel.code_view.document())
    cursor.movePosition(QtGui.QTextCursor.Start)
    cursor.movePosition(QtGui.QTextCursor.Down, QtGui.QTextCursor.MoveAnchor, number - 1)
    cursor.movePosition(QtGui.QTextCursor.EndOfLine, QtGui.QTextCursor.KeepAnchor)
    cursor.setCharFormat(char_format)
    if scroll:
        panel.code_view.setTextCursor(cursor)
        panel.code_view.ensureCursorVisible()


def highlight_line(panel, number: int | None) -> None:
    if panel._active_line == number:
        return
    clear_format = QtGui.QTextCharFormat()
    if panel._active_line is not None:
        format_line(panel, panel._active_line, clear_format)
    panel._active_line = number
    if number is not None:
        highlight = QtGui.QTextCharFormat()
        highlight.setBackground(QtGui.QBrush(QtGui.QColor("#fff2a8")))
        format_line(panel, number, highlight, scroll=True)


def set_progress_label(panel, acked: int, total: int) -> None:
    panel.progress_value.setText(
        _text("Progress: {acked}/{total}").format(acked=acked, total=total)
    )


def set_current_line(panel, code: str | None) -> None:
    panel.current_line_value.setText(
        _text("Current line: {code}").format(code=code if code else "-")
    )
