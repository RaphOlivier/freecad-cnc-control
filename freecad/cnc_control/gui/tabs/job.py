"""Job tab: program control, CAM job, progress."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def build_job_tab(panel, layout: QtWidgets.QVBoxLayout) -> None:
    realtime = QtWidgets.QGroupBox(_text("Program control"), panel)
    realtime_layout = QtWidgets.QHBoxLayout(realtime)
    panel.home_button = QtWidgets.QPushButton(_text("Home ($H)"), realtime)
    panel.home_button.setObjectName("home_button")
    panel.unlock_button = QtWidgets.QPushButton(_text("Unlock ($X)"), realtime)
    panel.unlock_button.setObjectName("unlock_button")
    panel.hold_button = QtWidgets.QPushButton(_text("Hold / pause"), realtime)
    panel.resume_button = QtWidgets.QPushButton(_text("Resume"), realtime)
    panel.reset_button = QtWidgets.QPushButton(_text("Stop program"), realtime)
    panel.reset_button.setObjectName("stop_job_button")
    panel.jog_cancel_button = QtWidgets.QPushButton(_text("Jog cancel"), realtime)
    for button in (
        panel.home_button,
        panel.unlock_button,
        panel.hold_button,
        panel.resume_button,
        panel.reset_button,
        panel.jog_cancel_button,
    ):
        realtime_layout.addWidget(button)
    layout.addWidget(realtime)

    job = QtWidgets.QGroupBox(_text("CAM job"), panel)
    job_layout = QtWidgets.QVBoxLayout(job)
    job_actions = QtWidgets.QHBoxLayout()
    panel.send_job_button = QtWidgets.QPushButton(_text("Load CAM job"), job)
    panel.send_job_button.setObjectName("load_job_button")
    panel.load_job_button = panel.send_job_button
    panel.load_file_button = QtWidgets.QPushButton(_text("Load .nc file…"), job)
    panel.load_file_button.setObjectName("load_file_button")
    panel.preflight_button = QtWidgets.QPushButton(_text("Preflight check"), job)
    panel.preflight_button.setObjectName("preflight_button")
    panel.preflight_button.setEnabled(False)
    panel.start_job_button = QtWidgets.QPushButton(_text("Start job"), job)
    panel.start_job_button.setObjectName("start_job_button")
    panel.start_job_button.setEnabled(False)
    job_actions.addWidget(panel.load_job_button)
    job_actions.addWidget(panel.load_file_button)
    job_actions.addWidget(panel.preflight_button)
    job_actions.addWidget(panel.start_job_button)
    job_layout.addLayout(job_actions)
    panel.clean_gcode_checkbox = QtWidgets.QCheckBox(
        _text("Clean G-code before sending"), job
    )
    panel.clean_gcode_checkbox.setObjectName("clean_gcode_checkbox")
    panel.clean_gcode_checkbox.setChecked(False)
    panel.clean_gcode_checkbox.setToolTip(
        _text(
            "Remove comments and spaces before sending. "
            "Unsafe lines are always rejected."
        )
    )
    job_layout.addWidget(panel.clean_gcode_checkbox)
    panel.rerun_button = QtWidgets.QPushButton(
        _text("Re-run loaded program"), job
    )
    panel.rerun_button.setObjectName("rerun_button")
    panel.rerun_button.setEnabled(False)
    job_layout.addWidget(panel.rerun_button)
    panel.job_summary = QtWidgets.QLabel(_text("No job loaded"), job)
    panel.job_summary.setObjectName("job_summary")
    job_layout.addWidget(panel.job_summary)
    panel.job_checklist = QtWidgets.QLabel("", job)
    panel.job_checklist.setObjectName("job_checklist")
    panel.job_checklist.setWordWrap(True)
    job_layout.addWidget(panel.job_checklist)
    panel.start_job_reason = QtWidgets.QLabel("", job)
    panel.start_job_reason.setObjectName("start_job_reason")
    panel.start_job_reason.setWordWrap(True)
    job_layout.addWidget(panel.start_job_reason)
    panel.current_line_value = QtWidgets.QLabel(_text("Current line: -"), job)
    panel.current_line_value.setObjectName("current_line_value")
    job_layout.addWidget(panel.current_line_value)
    panel.params_value = QtWidgets.QLabel(_text("Active parameters: -"), job)
    panel.params_value.setObjectName("params_value")
    job_layout.addWidget(panel.params_value)
    panel.progress_value = QtWidgets.QLabel(_text("Progress: -"), job)
    panel.progress_value.setObjectName("progress_value")
    job_layout.addWidget(panel.progress_value)
    panel.time_bar = QtWidgets.QProgressBar(job)
    panel.time_bar.setObjectName("time_bar")
    panel.time_bar.setRange(0, 1000)
    panel.time_bar.setTextVisible(False)
    job_layout.addWidget(panel.time_bar)
    panel.time_value = QtWidgets.QLabel(_text("Time: -"), job)
    panel.time_value.setObjectName("time_value")
    job_layout.addWidget(panel.time_value)
    panel.code_view = QtWidgets.QTextEdit(job)
    panel.code_view.setObjectName("code_view")
    panel.code_view.setReadOnly(True)
    panel.code_view.setLineWrapMode(QtWidgets.QTextEdit.NoWrap)
    panel.code_view.setMaximumHeight(180)
    font = panel.code_view.font()
    font.setFamily("monospace")
    panel.code_view.setFont(font)
    job_layout.addWidget(QtWidgets.QLabel(_text("Program"), job))
    job_layout.addWidget(panel.code_view)
    layout.addWidget(job)
