"""Movement panel: Program / MDI / Jog / Incremental Jog / Home modes."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def _compact(btn: QtWidgets.QPushButton, tip: str = "") -> QtWidgets.QPushButton:
    btn.setMaximumHeight(28)
    btn.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
    if tip:
        btn.setToolTip(tip)
    return btn


def build_movement_tab(panel, layout: QtWidgets.QVBoxLayout) -> None:
    panel.movement_modes = QtWidgets.QTabWidget(panel)
    panel.movement_modes.setObjectName("movement_modes")
    layout.addWidget(panel.movement_modes)
    # Aliases are set in panel_build; keep them here for direct tab builders.
    for name, src in [("play_button", "play_button"), ("pause_button","pause_button"), ("hold_button","hold_button"), ("spindle_stop_button","spindle_stop_button"), ("reset_button","stop_button"), ("resume_button","play_button")]:
        if hasattr(panel.header, src):
            setattr(panel, name, getattr(panel.header, src))

    def subtab(title: str, name: str):
        w = QtWidgets.QWidget(panel.movement_modes)
        w.setObjectName(name)
        l = QtWidgets.QVBoxLayout(w)
        l.setContentsMargins(4, 4, 4, 4)
        l.setSpacing(4)
        panel.movement_modes.addTab(w, _text(title))
        return l

    # Program
    prog = subtab("Program", "mode_program")
    job = QtWidgets.QGroupBox(_text("CAM job / G-code"), panel)
    jl = QtWidgets.QVBoxLayout(job)
    actions = QtWidgets.QHBoxLayout()
    actions.setSpacing(4)
    panel.send_job_button = _compact(QtWidgets.QPushButton(_text("Load CAM job"), job))
    panel.send_job_button.setObjectName("load_job_button")
    panel.load_job_button = panel.send_job_button
    panel.load_file_button = _compact(QtWidgets.QPushButton(_text("Load .nc file"), job))
    panel.load_file_button.setObjectName("load_file_button")
    panel.preflight_button = _compact(QtWidgets.QPushButton(_text("Preflight check"), job))
    panel.preflight_button.setObjectName("preflight_button")
    panel.preflight_button.setEnabled(False)
    panel.start_job_button = _compact(QtWidgets.QPushButton(_text("Start job (stream)"), job))
    panel.start_job_button.setObjectName("start_job_button")
    panel.start_job_button.setEnabled(False)
    panel.rerun_button = _compact(QtWidgets.QPushButton(_text("Re-run loaded"), job))
    panel.rerun_button.setObjectName("rerun_button")
    panel.rerun_button.setEnabled(False)
    for b in (panel.load_job_button, panel.load_file_button, panel.preflight_button, panel.start_job_button, panel.rerun_button):
        actions.addWidget(b)
    actions.addStretch(1)
    jl.addLayout(actions)
    panel.job_summary = QtWidgets.QLabel(_text("No job loaded"), job)
    panel.job_summary.setObjectName("job_summary")
    jl.addWidget(panel.job_summary)
    panel.job_checklist = QtWidgets.QLabel("", job)
    panel.job_checklist.setObjectName("job_checklist")
    panel.job_checklist.setWordWrap(True)
    jl.addWidget(panel.job_checklist)
    panel.start_job_reason = QtWidgets.QLabel("", job)
    panel.start_job_reason.setObjectName("start_job_reason")
    panel.start_job_reason.setWordWrap(True)
    jl.addWidget(panel.start_job_reason)

    status_grid = QtWidgets.QGridLayout()
    status_grid.setHorizontalSpacing(8)
    status_grid.setVerticalSpacing(2)
    panel.current_line_value = QtWidgets.QLabel("-", job)
    panel.current_line_value.setObjectName("current_line_value")
    panel.params_value = QtWidgets.QLabel("-", job)
    panel.params_value.setObjectName("params_value")
    panel.progress_value = QtWidgets.QLabel("-", job)
    panel.progress_value.setObjectName("progress_value")
    panel.time_value = QtWidgets.QLabel("-", job)
    panel.time_value.setObjectName("time_value")
    status_grid.addWidget(QtWidgets.QLabel(_text("Current line:")), 0, 0)
    status_grid.addWidget(panel.current_line_value, 0, 1)
    status_grid.addWidget(QtWidgets.QLabel(_text("Progress:")), 0, 2)
    status_grid.addWidget(panel.progress_value, 0, 3)
    status_grid.addWidget(QtWidgets.QLabel(_text("Active params:")), 1, 0)
    status_grid.addWidget(panel.params_value, 1, 1)
    status_grid.addWidget(QtWidgets.QLabel(_text("Time:")), 1, 2)
    status_grid.addWidget(panel.time_value, 1, 3)
    jl.addLayout(status_grid)
    panel.time_bar = QtWidgets.QProgressBar(job)
    panel.time_bar.setObjectName("time_bar")
    panel.time_bar.setRange(0, 1000)
    panel.time_bar.setTextVisible(False)
    panel.time_bar.setMaximumHeight(10)
    jl.addWidget(panel.time_bar)
    panel.code_view = QtWidgets.QTextEdit(job)
    panel.code_view.setObjectName("code_view")
    panel.code_view.setReadOnly(True)
    panel.code_view.setLineWrapMode(QtWidgets.QTextEdit.NoWrap)
    panel.code_view.setMaximumHeight(160)
    font = panel.code_view.font()
    font.setFamily("monospace")
    panel.code_view.setFont(font)
    jl.addWidget(QtWidgets.QLabel(_text("Program"), job))
    jl.addWidget(panel.code_view)
    prog.addWidget(job)
    prog.addStretch(1)

    # MDI
    mdi = subtab("MDI", "mode_mdi")
    mdi_row = QtWidgets.QHBoxLayout()
    panel.mdi_input = QtWidgets.QLineEdit(panel)
    panel.mdi_input.setObjectName("mdi_input")
    panel.mdi_input.setPlaceholderText(_text("MDI G-code (e.g. G0 X0 Y0)"))
    panel.mdi_send_button = _compact(QtWidgets.QPushButton(_text("Send MDI"), panel))
    panel.mdi_send_button.setObjectName("mdi_send_button")
    mdi_row.addWidget(panel.mdi_input, 1)
    mdi_row.addWidget(panel.mdi_send_button)
    mdi.addLayout(mdi_row)
    mdi.addWidget(QtWidgets.QLabel(_text("MDI sends one command when machine is idle."), panel))
    mdi.addStretch(1)

    # Jog
    jog = subtab("Jog", "mode_jog")
    jog_box = QtWidgets.QGroupBox(_text("Continuous/step jog"), panel)
    form = QtWidgets.QGridLayout(jog_box)
    form.setHorizontalSpacing(6)
    form.setVerticalSpacing(4)
    panel.step_spin = QtWidgets.QDoubleSpinBox(jog_box)
    panel.step_spin.setRange(0.01, 100.0)
    panel.step_spin.setValue(1.0)
    panel.step_spin.setMaximumWidth(90)
    panel.feed_spin = QtWidgets.QDoubleSpinBox(jog_box)
    panel.feed_spin.setRange(1.0, 5000.0)
    panel.feed_spin.setValue(100.0)
    panel.feed_spin.setMaximumWidth(100)
    form.addWidget(QtWidgets.QLabel(_text("Step (mm)")), 0, 0)
    form.addWidget(panel.step_spin, 0, 1)
    form.addWidget(QtWidgets.QLabel(_text("Feed (mm/min)")), 0, 2)
    form.addWidget(panel.feed_spin, 0, 3)
    step_row = QtWidgets.QHBoxLayout()
    for value in (0.1, 1.0, 10.0):
        b = _compact(QtWidgets.QPushButton(f"{value:g}", jog_box))
        b.clicked.connect(lambda _c=False, v=value: panel.step_spin.setValue(v))
        step_row.addWidget(b)
    step_row.addStretch(1)
    form.addLayout(step_row, 1, 0, 1, 4)
    grid = QtWidgets.QGridLayout()
    grid.setSpacing(3)
    panel.jog_buttons = {}
    pad = [(None, ("Y", 1), ("Z", 1)), (("X", -1), None, ("X", 1)), (None, ("Y", -1), ("Z", -1))]
    for r, rowp in enumerate(pad):
        for c, item in enumerate(rowp):
            if item is None:
                continue
            axis, sign = item
            label = f"{axis}{'+' if sign > 0 else '-'}"
            btn = QtWidgets.QPushButton(label, jog_box)
            btn.setObjectName(f"jog_{axis}_{'minus' if sign < 0 else 'plus'}")
            btn.setMinimumSize(44, 36)
            panel.jog_buttons[(axis, sign)] = btn
            grid.addWidget(btn, r, c)
    # Jog cancel next to direction buttons
    panel.jog_cancel_button = _compact(QtWidgets.QPushButton(_text("Jog cancel"), jog_box), _text("Cancel active jog (0x85)"))
    panel.jog_cancel_button.setObjectName("jog_cancel_button")
    grid.addWidget(panel.jog_cancel_button, 1, 1)
    form.addLayout(grid, 2, 0, 1, 4)
    jog.addWidget(jog_box)
    jog.addStretch(1)

    # Incremental Jog (same controls, explicit mode label)
    ijog = subtab("Incremental Jog", "mode_incremental_jog")
    ij = QtWidgets.QGroupBox(_text("Incremental jog (one step per click)"), panel)
    ijl = QtWidgets.QVBoxLayout(ij)
    ijl.addWidget(QtWidgets.QLabel(_text("Use Jog tab buttons; each click sends one $J step. No motion while program runs."), panel))
    ijog.addWidget(ij)
    ijog.addStretch(1)

    # Home
    home = subtab("Home", "mode_home")
    hb = QtWidgets.QGroupBox(_text("Homing / Unlock / Zero"), panel)
    hrow = QtWidgets.QHBoxLayout(hb)
    hrow.setSpacing(4)
    panel.home_button = _compact(QtWidgets.QPushButton(_text("Home"), hb), _text("Run homing cycle ($H)"))
    panel.home_button.setObjectName("home_button")
    panel.unlock_button = _compact(QtWidgets.QPushButton(_text("Unlock"), hb), _text("Clear alarm lock ($X)"))
    panel.unlock_button.setObjectName("unlock_button")
    panel.zero_x_button = _compact(QtWidgets.QPushButton(_text("Zero X"), hb), _text("Set work X zero (G10 L20 P0 X0)"))
    panel.zero_y_button = _compact(QtWidgets.QPushButton(_text("Zero Y"), hb), _text("Set work Y zero (G10 L20 P0 Y0)"))
    panel.zero_z_button = _compact(QtWidgets.QPushButton(_text("Zero Z"), hb), _text("Set work Z zero (G10 L20 P0 Z0)"))
    panel.zero_all_button = _compact(QtWidgets.QPushButton(_text("Zero XYZ"), hb), _text("Set work XYZ zero (G10 L20 P0 X0 Y0 Z0)"))
    panel.goto_zero_button = _compact(QtWidgets.QPushButton(_text("Go XY zero"), hb), _text("User-initiated rapid move to work XY zero (G90 G0 X0 Y0)"))
    panel.goto_zero_button.setObjectName("goto_zero_button")
    for b in (panel.home_button, panel.unlock_button, panel.zero_x_button, panel.zero_y_button, panel.zero_z_button, panel.zero_all_button, panel.goto_zero_button):
        hrow.addWidget(b)
    hrow.addStretch(1)
    home.addWidget(hb)
    home.addStretch(1)
