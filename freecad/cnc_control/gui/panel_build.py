"""UI construction for CncControlPanel."""

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtCore, QtGui, QtWidgets
from freecad.cnc_control.gui.log_list import LogList as _LogList

_CONTEXT = "CncControl"
_FAKE_GRBL_HOST = "127.0.0.1"
_FAKE_GRBL_PORT = 23232


_OVERRIDE_GROUPS = (
    ("Feed", ("feed_set_100", "feed_increase_10", "feed_decrease_10",
              "feed_increase_1", "feed_decrease_1")),
    ("Rapid", ("rapid_set_100", "rapid_set_50", "rapid_set_25")),
    ("Spindle", ("spindle_set_100", "spindle_increase_10", "spindle_decrease_10",
                 "spindle_increase_1", "spindle_decrease_1")),
)


def _override_label(command: str) -> str:
    action = command.split("_", 1)[1]
    if action.startswith("set_"):
        return f"{action.removeprefix('set_')}%"
    step = action.rsplit("_", 1)[1]
    return f"{'+' if 'increase' in action else '-'}{step}%"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def build_ui(self) -> None:
    outer = QtWidgets.QVBoxLayout(self)
    outer.setContentsMargins(0, 0, 0, 0)

    # --- Fixed header: always visible, even while scrolling tabs -------
    from freecad.cnc_control.gui.header import HeaderWidget

    self.header = HeaderWidget(self)
    self.header.link_label.setText(_text("Disconnected"))
    self.header.state_label.setText(_text("Idle"))
    outer.addWidget(self.header)
    # Keep legacy attribute aliases for existing code/tests.
    self.header_link = self.header.link_label
    self.header_state = self.header.state_label
    self.header_position = self.header.position_label
    self.alert_banner = self.header.alert_banner
    self.header_hold_button = self.header.hold_button
    self.header_resume_button = self.header.resume_button
    self.header_stop_button = self.header.stop_button

    self._scroll = QtWidgets.QScrollArea(self)
    self._scroll.setObjectName("cnc_scroll_area")
    self._scroll.setWidgetResizable(True)
    self._scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
    self._scroll.viewport().setBackgroundRole(QtGui.QPalette.Window)
    self._scroll.viewport().setAutoFillBackground(True)
    outer.addWidget(self._scroll)

    content = QtWidgets.QWidget(self._scroll)
    content.setObjectName("cnc_panel_content")
    self._scroll.setWidget(content)
    layout = QtWidgets.QVBoxLayout(content)
    layout.setContentsMargins(4, 4, 4, 4)

    self.tabs = QtWidgets.QTabWidget(content)
    self.tabs.setObjectName("cnc_tabs")
    layout.addWidget(self.tabs)

    def make_tab(title: str, name: str) -> QtWidgets.QVBoxLayout:
        tab = QtWidgets.QWidget(self.tabs)
        tab.setObjectName(name)
        tab_layout = QtWidgets.QVBoxLayout(tab)
        tab_layout.setContentsMargins(4, 4, 4, 4)
        self.tabs.addTab(tab, _text(title))
        return tab_layout

    connection_layout = make_tab("Machine", "tab_machine")
    program_layout = make_tab("Job", "tab_job")
    jog_layout = make_tab("Console", "tab_console")
    log_layout = make_tab("Settings", "tab_settings")

    connection = QtWidgets.QGroupBox(_text("Connection"), self)
    form = QtWidgets.QFormLayout(connection)
    self.transport_combo = QtWidgets.QComboBox(connection)
    self.transport_combo.addItem(_text("Serial"), "serial")
    self.transport_combo.addItem(_text("Socket"), "socket")
    self.endpoint_label = QtWidgets.QLabel(connection)
    self.endpoint_edit = QtWidgets.QLineEdit(connection)
    self.endpoint_edit.setText(_FAKE_GRBL_HOST)
    self.port_label = QtWidgets.QLabel(_text("Port"), connection)
    self.port_spin = QtWidgets.QSpinBox(connection)
    self.port_spin.setRange(1, 65535)
    self.port_spin.setValue(_FAKE_GRBL_PORT)
    self.baud_label = QtWidgets.QLabel(_text("Baud rate"), connection)
    self.baud_spin = QtWidgets.QSpinBox(connection)
    self.baud_spin.setRange(1200, 921600)
    self.baud_spin.setValue(115200)
    self.detected_label = QtWidgets.QLabel(_text("Detected"), connection)
    self.detected_ports_combo = QtWidgets.QComboBox(connection)
    self.detect_ports_button = QtWidgets.QPushButton(
        _text("Detect ports"), connection
    )
    buttons = QtWidgets.QHBoxLayout()
    self.connect_button = QtWidgets.QPushButton(_text("Connect"), connection)
    self.disconnect_button = QtWidgets.QPushButton(_text("Disconnect"), connection)
    self.fake_grbl_button = None
    if self._developer_mode:
        self.fake_grbl_button = QtWidgets.QPushButton(
            _text("Connect fake GRBL"), connection
        )
        self.fake_grbl_button.setObjectName("fake_grbl_button")
    buttons.addWidget(self.connect_button)
    buttons.addWidget(self.disconnect_button)
    buttons.addWidget(self.detect_ports_button)
    if self.fake_grbl_button is not None:
        buttons.addWidget(self.fake_grbl_button)

    form.addRow(_text("Transport"), self.transport_combo)
    form.addRow(self.endpoint_label, self.endpoint_edit)
    form.addRow(self.port_label, self.port_spin)
    form.addRow(self.baud_label, self.baud_spin)
    form.addRow(self.detected_label, self.detected_ports_combo)
    form.addRow(buttons)
    connection_layout.addWidget(connection)

    status = QtWidgets.QGroupBox(_text("Machine status"), self)
    status_layout = QtWidgets.QFormLayout(status)
    self.state_value = QtWidgets.QLabel(_text("disconnected"), status)
    self.machine_state_value = QtWidgets.QLabel("-", status)
    self.mpos_value = QtWidgets.QLabel("-", status)
    self.overrides_value = QtWidgets.QLabel("-", status)
    self.version_value = QtWidgets.QLabel("-", status)
    for name, label in (
        ("state_value", _text("Link")),
        ("machine_state_value", _text("State")),
        ("mpos_value", _text("Machine position")),
        ("overrides_value", _text("Overrides")),
        ("version_value", _text("GRBL version")),
    ):
        widget = getattr(self, name)
        widget.setObjectName(name)
        status_layout.addRow(label, widget)
    connection_layout.addWidget(status)

    settings_box = QtWidgets.QGroupBox(_text("GRBL settings ($$)"), self)
    settings_layout = QtWidgets.QVBoxLayout(settings_box)
    self.read_settings_button = QtWidgets.QPushButton(_text("Read settings"), self)
    self.read_settings_button.setObjectName("read_settings_button")
    self.write_settings_button = QtWidgets.QPushButton(_text("Write selected"), self)
    self.write_settings_button.setObjectName("write_settings_button")
    settings_buttons = QtWidgets.QHBoxLayout()
    settings_buttons.addWidget(self.read_settings_button)
    settings_buttons.addWidget(self.write_settings_button)
    settings_layout.addLayout(settings_buttons)
    self.settings_table = QtWidgets.QTableWidget(self)
    self.settings_table.setObjectName("settings_table")
    self.settings_table.setColumnCount(2)
    self.settings_table.setHorizontalHeaderLabels([_text("Code"), _text("Value")])
    self.settings_table.setEditTriggers(
        QtWidgets.QAbstractItemView.DoubleClicked
    )
    settings_layout.addWidget(self.settings_table)
    connection_layout.addWidget(settings_box)

    self.developer_mode_checkbox = QtWidgets.QCheckBox(
        _text("Developer mode (test controls)"), self
    )
    self.developer_mode_checkbox.setObjectName("developer_mode_checkbox")
    self.developer_mode_checkbox.setChecked(self._developer_mode)
    connection_layout.addWidget(self.developer_mode_checkbox)

    realtime = QtWidgets.QGroupBox(_text("Program control"), self)
    realtime_layout = QtWidgets.QHBoxLayout(realtime)
    self.home_button = QtWidgets.QPushButton(_text("Home ($H)"), realtime)
    self.home_button.setObjectName("home_button")
    self.unlock_button = QtWidgets.QPushButton(_text("Unlock ($X)"), realtime)
    self.unlock_button.setObjectName("unlock_button")
    self.hold_button = QtWidgets.QPushButton(_text("Hold / pause"), realtime)
    self.resume_button = QtWidgets.QPushButton(_text("Resume"), realtime)
    self.reset_button = QtWidgets.QPushButton(_text("Stop program"), realtime)
    self.reset_button.setObjectName("stop_job_button")
    self.jog_cancel_button = QtWidgets.QPushButton(_text("Jog cancel"), realtime)
    for button in (
        self.home_button,
        self.unlock_button,
        self.hold_button,
        self.resume_button,
        self.reset_button,
        self.jog_cancel_button,
    ):
        realtime_layout.addWidget(button)
    program_layout.addWidget(realtime)

    overrides = QtWidgets.QGroupBox(_text("Overrides"), self)
    override_grid = QtWidgets.QGridLayout(overrides)
    self.override_buttons: dict[str, QtWidgets.QPushButton] = {}
    for row, (group, commands) in enumerate(_OVERRIDE_GROUPS):
        override_grid.addWidget(QtWidgets.QLabel(_text(group), overrides), row, 0)
        for column, command in enumerate(commands, start=1):
            button = QtWidgets.QPushButton(_override_label(command), overrides)
            button.setObjectName(f"override_{command}")
            self.override_buttons[command] = button
            override_grid.addWidget(button, row, column)
    jog_layout.addWidget(overrides)

    jog = QtWidgets.QGroupBox(_text("Jog"), self)
    jog_form = QtWidgets.QFormLayout(jog)
    self.step_spin = QtWidgets.QDoubleSpinBox(jog)
    self.step_spin.setRange(0.01, 100.0)
    self.step_spin.setValue(1.0)
    self.feed_spin = QtWidgets.QDoubleSpinBox(jog)
    self.feed_spin.setRange(1.0, 5000.0)
    self.feed_spin.setValue(100.0)
    step_buttons = QtWidgets.QHBoxLayout()
    for value in (0.01, 0.1, 1.0, 10.0, 100.0):
        button = QtWidgets.QPushButton(f"{value:g}", jog)
        button.setCheckable(True)
        button.clicked.connect(
            lambda _checked=False, v=value: self.step_spin.setValue(v)
        )
        step_buttons.addWidget(button)
    jog_form.addRow(_text("Step (mm)"), self.step_spin)
    jog_form.addRow(step_buttons)
    jog_form.addRow(_text("Feed (mm/min)"), self.feed_spin)
    grid = QtWidgets.QGridLayout()
    grid.setSpacing(4)
    self.jog_buttons: dict[tuple[str, int], QtWidgets.QPushButton] = {}
    # Directional pad (audit 2, 3.3): cross for XY, Z on the right.
    pad = [
        (None, ("Y", 1), ("Z", 1)),
        (("X", -1), None, ("X", 1)),
        (None, ("Y", -1), ("Z", -1)),
    ]
    for r, row in enumerate(pad):
        for c, item in enumerate(row):
            if item is None:
                continue
            axis, sign = item
            label = f"{axis}{'+' if sign > 0 else '-'}"
            button = QtWidgets.QPushButton(label, jog)
            button.setObjectName(f"jog_{axis}_{'minus' if sign < 0 else 'plus'}")
            button.setMinimumSize(44, 44)
            self.jog_buttons[(axis, sign)] = button
            grid.addWidget(button, r, c)
    jog_form.addRow(grid)
    jog_layout.addWidget(jog)

    job = QtWidgets.QGroupBox(_text("CAM job"), self)
    job_layout = QtWidgets.QVBoxLayout(job)
    job_actions = QtWidgets.QHBoxLayout()
    self.send_job_button = QtWidgets.QPushButton(_text("Load CAM job"), job)
    self.send_job_button.setObjectName("load_job_button")
    self.load_job_button = self.send_job_button
    self.load_file_button = QtWidgets.QPushButton(_text("Load .nc file…"), job)
    self.load_file_button.setObjectName("load_file_button")
    self.preflight_button = QtWidgets.QPushButton(_text("Preflight check"), job)
    self.preflight_button.setObjectName("preflight_button")
    self.preflight_button.setEnabled(False)
    self.start_job_button = QtWidgets.QPushButton(_text("Start job"), job)
    self.start_job_button.setObjectName("start_job_button")
    self.start_job_button.setEnabled(False)
    job_actions.addWidget(self.load_job_button)
    job_actions.addWidget(self.load_file_button)
    job_actions.addWidget(self.preflight_button)
    job_actions.addWidget(self.start_job_button)
    job_layout.addLayout(job_actions)
    self.clean_gcode_checkbox = QtWidgets.QCheckBox(
        _text("Clean G-code before sending"), job
    )
    self.clean_gcode_checkbox.setObjectName("clean_gcode_checkbox")
    self.clean_gcode_checkbox.setChecked(False)
    self.clean_gcode_checkbox.setToolTip(
        _text(
            "Remove comments and spaces before sending. "
            "Unsafe lines are always rejected."
        )
    )
    job_layout.addWidget(self.clean_gcode_checkbox)
    self.rerun_button = QtWidgets.QPushButton(
        _text("Re-run loaded program"), job
    )
    self.rerun_button.setObjectName("rerun_button")
    self.rerun_button.setEnabled(False)
    job_layout.addWidget(self.rerun_button)
    self.job_summary = QtWidgets.QLabel(_text("No job loaded"), job)
    self.job_summary.setObjectName("job_summary")
    job_layout.addWidget(self.job_summary)
    self.job_checklist = QtWidgets.QLabel("", job)
    self.job_checklist.setObjectName("job_checklist")
    self.job_checklist.setWordWrap(True)
    job_layout.addWidget(self.job_checklist)
    self.start_job_reason = QtWidgets.QLabel("", job)
    self.start_job_reason.setObjectName("start_job_reason")
    self.start_job_reason.setWordWrap(True)
    job_layout.addWidget(self.start_job_reason)
    self.current_line_value = QtWidgets.QLabel(_text("Current line: -"), job)
    self.current_line_value.setObjectName("current_line_value")
    job_layout.addWidget(self.current_line_value)
    self.params_value = QtWidgets.QLabel(_text("Active parameters: -"), job)
    self.params_value.setObjectName("params_value")
    job_layout.addWidget(self.params_value)
    self.progress_value = QtWidgets.QLabel(_text("Progress: -"), job)
    self.progress_value.setObjectName("progress_value")
    job_layout.addWidget(self.progress_value)
    self.time_bar = QtWidgets.QProgressBar(job)
    self.time_bar.setObjectName("time_bar")
    self.time_bar.setRange(0, 1000)
    self.time_bar.setTextVisible(False)
    job_layout.addWidget(self.time_bar)
    self.time_value = QtWidgets.QLabel(_text("Time: -"), job)
    self.time_value.setObjectName("time_value")
    job_layout.addWidget(self.time_value)
    self.code_view = QtWidgets.QTextEdit(job)
    self.code_view.setObjectName("code_view")
    self.code_view.setReadOnly(True)
    self.code_view.setLineWrapMode(QtWidgets.QTextEdit.NoWrap)
    self.code_view.setMaximumHeight(180)
    font = self.code_view.font()
    font.setFamily("monospace")
    self.code_view.setFont(font)
    job_layout.addWidget(QtWidgets.QLabel(_text("Program"), job))
    job_layout.addWidget(self.code_view)
    program_layout.addWidget(job)

    log_actions = QtWidgets.QHBoxLayout()
    log_actions.addWidget(QtWidgets.QLabel(_text("Log"), self))
    self.copy_selected_log_button = QtWidgets.QPushButton(
        _text("Copy selected lines"), self
    )
    self.copy_selected_log_button.setObjectName("copy_selected_log_button")
    self.copy_selected_log_button.setToolTip(
        _text("Copy the selected log lines; use Ctrl or Shift for several")
    )
    self.copy_all_log_button = QtWidgets.QPushButton(_text("Copy all"), self)
    self.copy_all_log_button.setObjectName("copy_all_log_button")
    self.copy_all_log_button.setToolTip(_text("Copy the whole log"))
    self.export_diagnostics_button = QtWidgets.QPushButton(
        _text("Export diagnostics"), self
    )
    self.export_diagnostics_button.setObjectName("export_diagnostics_button")
    log_actions.addWidget(self.copy_selected_log_button)
    self.log_filter = QtWidgets.QComboBox(self)
    self.log_filter.setObjectName("log_filter")
    self.log_filter.addItem(_text("All"), "all")
    self.log_filter.addItem(_text("Errors"), "errors")
    self.log_filter.addItem(_text("Sent/Received"), "traffic")
    self.log_filter.currentIndexChanged.connect(self._apply_log_filter)
    log_actions.addWidget(self.log_filter)
    log_actions.addWidget(self.copy_all_log_button)
    log_actions.addWidget(self.export_diagnostics_button)
    log_actions.addStretch(1)
    log_layout.addLayout(log_actions)
    self._log_entries: list[tuple[str, str]] = []  # (kind, text)
    self.log_list = _LogList(self)
    self.log_list.setObjectName("log_list")
    self.log_list.setMinimumHeight(200)
    self.log_list.setSelectionMode(
        QtWidgets.QAbstractItemView.ExtendedSelection
    )
    self.log_list.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
    log_layout.addWidget(self.log_list)

    console_row = QtWidgets.QHBoxLayout()
    self.console_input = QtWidgets.QLineEdit(self)
    self.console_input.setObjectName("console_input")
    self.console_input.setPlaceholderText(_text("Manual G-code command"))
    self.console_send_button = QtWidgets.QPushButton(_text("Send"), self)
    self.console_send_button.setObjectName("console_send_button")
    console_row.addWidget(self.console_input)
    console_row.addWidget(self.console_send_button)
    log_layout.addLayout(console_row)

    self._on_transport_changed()
