"""Explicit confirmation dialogs for sending a CAM job.

The panel takes a dialog provider so headless tests can replace Qt message
boxes with deterministic fakes. Safety decisions are never automatic.
"""

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    """Translate a user-facing string."""
    return translate(_CONTEXT, source)


def _job_details(result) -> str:
    """Summarise the job metadata that came with the program."""
    parts: list[str] = []
    if getattr(result, "tools", None):
        parts.append(
            _text("Tools: {tools}").format(tools=", ".join(result.tools))
        )
    if getattr(result, "cycle_time", None):
        parts.append(
            _text("CAM time: {time}").format(time=result.cycle_time)
        )
    if getattr(result, "post_processor", None):
        parts.append(
            _text("Post processor: {post}").format(post=result.post_processor)
        )
    source = getattr(result, "source", None)
    if source and source != "internal":
        parts.append(_text("Source: {source}").format(source=source))
    return "\n".join(parts) or _text("none")


class JobDialogs:
    """Qt implementation of the two required job decisions."""

    def confirm_job(self, result, parent=None) -> bool:
        """Ask for explicit confirmation before any pre-job check."""
        warnings = "\n".join(result.warnings) or _text("none")
        operations = ", ".join(result.operations) or _text("none")
        message = _text(
            "Send this CAM job?\n\nOperations: {operations}\n"
            "Job data: {details}\nLines: {lines}\nWarnings: {warnings}"
        ).format(
            operations=operations,
            details=_job_details(result),
            lines=len(result.lines),
            warnings=warnings,
        )
        answer = QtWidgets.QMessageBox.question(
            parent,
            _text("Confirm CAM job"),
            message,
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel,
            QtWidgets.QMessageBox.Cancel,
        )
        return answer == QtWidgets.QMessageBox.Yes

    def choose_check_mode(self, parent=None) -> bool | None:
        """Return True for check mode, False for a real run, None to cancel."""
        message = _text(
            "Safety checks passed. Run in GRBL check mode first?\n\n"
            "Yes: dry run ($C), the axes will not move.\n"
            "No: real run, the axes will move."
        )
        answer = QtWidgets.QMessageBox.question(
            parent,
            _text("Run mode"),
            message,
            QtWidgets.QMessageBox.Yes
            | QtWidgets.QMessageBox.No
            | QtWidgets.QMessageBox.Cancel,
            QtWidgets.QMessageBox.Yes,
        )
        if answer == QtWidgets.QMessageBox.Yes:
            return True
        if answer == QtWidgets.QMessageBox.No:
            return False
        return None
