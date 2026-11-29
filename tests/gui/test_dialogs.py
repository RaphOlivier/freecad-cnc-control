"""Headless tests for the explicit CAM job confirmation dialog."""

from freecad.cnc_control.core.cam_post import PostResult
from freecad.cnc_control.gui import dialogs as dialogs_module
from freecad.cnc_control.gui.dialogs import JobDialogs


def test_confirm_job_shows_exported_job_data(qapp, monkeypatch):
    messages: list[str] = []

    def question(_parent, _title, message, *_rest):
        messages.append(message)
        return dialogs_module.QtWidgets.QMessageBox.Yes

    monkeypatch.setattr(dialogs_module.QtWidgets.QMessageBox, "question", question)
    result = PostResult(
        lines=["G21", "G1 X1 F100"],
        operations=["Pocket"],
        tools=["T1 6mm endmill", "T2 drill"],
        cycle_time="0:00:12",
        post_processor="grbl",
        source="freecad-export",
        warnings=["2 exported parts concatenated"],
    )

    assert JobDialogs().confirm_job(result) is True

    message = messages[0]
    assert "Pocket" in message
    assert "T1 6mm endmill, T2 drill" in message
    assert "CAM time: 0:00:12" in message
    assert "Post processor: grbl" in message
    assert "Source: freecad-export" in message
    assert "2 exported parts concatenated" in message
    assert "Lines: 2" in message


def test_confirm_job_without_job_data_still_asks(qapp, monkeypatch):
    messages: list[str] = []

    def question(_parent, _title, message, *_rest):
        messages.append(message)
        return dialogs_module.QtWidgets.QMessageBox.Cancel

    monkeypatch.setattr(dialogs_module.QtWidgets.QMessageBox, "question", question)

    assert JobDialogs().confirm_job(PostResult(lines=["G1 X1"])) is False
    assert "Job data: none" in messages[0]
