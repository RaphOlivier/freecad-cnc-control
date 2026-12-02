"""Docked control panel: connection, status, real-time controls and jog."""

import time
from pathlib import Path

from freecad.cnc_control.core.cam_post import PostResult
from freecad.cnc_control.core.grbl_messages import describe_alarm, describe_error
from freecad.cnc_control.core.job_time import (
    JobClock,
    JobEstimate,
    estimate_program,
    format_duration,
)
from freecad.cnc_control.core.transport import list_serial_ports
from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtCore, QtGui, QtWidgets
from freecad.cnc_control.gui.dialogs import JobDialogs
from freecad.cnc_control.gui.icons import set_button_icon
from freecad.cnc_control.gui.state_model import MachineState, is_allowed

_CONTEXT = "CncControl"
_IDLE_STATUS_INTERVAL_MS = 500
_STREAM_STATUS_INTERVAL_MS = 25  # status reports drive the marker, not acks
_FAKE_GRBL_HOST = "127.0.0.1"
_FAKE_GRBL_PORT = 23232
_TIME_UPDATE_INTERVAL_MS = 100

# Classic GRBL override buttons: one byte each, never queued behind G-code.
_OVERRIDE_GROUPS = (
    ("Feed", ("feed_set_100", "feed_increase_10", "feed_decrease_10",
              "feed_increase_1", "feed_decrease_1")),
    ("Rapid", ("rapid_set_100", "rapid_set_50", "rapid_set_25")),
    ("Spindle", ("spindle_set_100", "spindle_increase_10", "spindle_decrease_10",
                 "spindle_increase_1", "spindle_decrease_1")),
)


def _override_label(command: str) -> str:
    """Short button label derived from a named override command."""
    action = command.split("_", 1)[1]
    if action.startswith("set_"):
        return f"{action.removeprefix('set_')}%"
    step = action.rsplit("_", 1)[1]
    return f"{'+' if 'increase' in action else '-'}{step}%"


def _text(source: str) -> str:
    """Translate a user-facing string."""
    return translate(_CONTEXT, source)


class _LogList(QtWidgets.QListWidget):
    """Selectable log lines with Ctrl+C support."""

    copy_requested = QtCore.Signal()
    copy_all_requested = QtCore.Signal()

    def keyPressEvent(self, event) -> None:
        if (
            event.key() == QtCore.Qt.Key_C
            and event.modifiers() & QtCore.Qt.ControlModifier
        ):
            self.copy_requested.emit()
            return
        super().keyPressEvent(event)


class CncControlPanel(QtWidgets.QWidget):
    """Qt panel that only talks to the WorkerBridge."""

    def __init__(self, bridge, parent=None, job_source=None, dialogs=None,
                 overlay=None, port_lister=None, exported_job_source=None,
                 file_dialog=None, developer_mode=False) -> None:
        super().__init__(parent)
        self._bridge = bridge
        self._job_source = job_source
        self._exported_job_source = exported_job_source
        self._file_dialog = file_dialog or self._choose_gcode_file
        self._dialogs = dialogs or JobDialogs()
        self._overlay = overlay
        self._port_lister = port_lister or list_serial_ports
        self._developer_mode = bool(developer_mode)
        self._developer_mode_callback = None
        self._job_lines: list[str] | None = None
        self._last_result: PostResult | None = None
        self._estimate: JobEstimate | None = None
        self._streaming = False
        self._connected = False
        self._machine_state_text = ""
        self._preflight_only = False
        self._preflight_ok = False
        self._live_clock = JobClock()
        self._total_time = 0.0
        self._elapsed_time = 0.0
        self._acked_seconds = 0.0
        self._sent_seconds = 0.0
        self._line_duration = 0.0
        self._line_started_at: float | None = None
        self._active_line: int | None = None
        self._now = time.monotonic
        self._bridge.event_received.connect(self.on_event)
        self._status_timer = QtCore.QTimer(self)
        self._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
        self._status_timer.timeout.connect(self._poll_status)
        self._heartbeat_timer = QtCore.QTimer(self)
        self._heartbeat_timer.setInterval(500)
        self._heartbeat_timer.timeout.connect(
            lambda: self._bridge.submit({"cmd": "heartbeat"})
        )
        self._time_timer = QtCore.QTimer(self)
        self._time_timer.setInterval(_TIME_UPDATE_INTERVAL_MS)
        self._time_timer.timeout.connect(self._tick_time)
        self._jog_timer = QtCore.QTimer(self)
        self._jog_timer.setInterval(150)
        self._jog_timer.timeout.connect(self._continuous_tick)
        self._jog_axis: str | None = None
        self._jog_sign = 1
        self._jog_pending = False
        self._check_mode_warned = False
        self.setMinimumSize(200, 120)
        self._build_ui()
        self._apply_icons()
        self._connect_signals()
        self._on_transport_changed()

    # --- UI construction --------------------------------------------------

    def _build_ui(self) -> None:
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

    def _apply_icons(self) -> None:
        """Give every action button a small, consistent pictogram."""
        main_icons = {
            self.detect_ports_button: ("detect_ports", "Detect serial ports"),
            self.connect_button: ("connect", "Open the selected transport"),
            self.disconnect_button: ("disconnect", "Close the link"),
            self.home_button: ("home", "Run the GRBL homing cycle ($H)"),
            self.unlock_button: ("unlock", "Clear alarm lock ($X)"),
            self.hold_button: ("hold", "Feed hold: pause the current program"),
            self.resume_button: ("resume", "Resume after a hold"),
            self.reset_button: (
                "reset",
                "Stop the program and clear the GRBL buffers (no movement)",
            ),
            self.jog_cancel_button: ("jog_cancel", "Cancel the active jog"),
            self.send_job_button: (
                "send_job",
                "Load the exported CAM Job without starting it",
            ),
            self.load_file_button: (
                "load_file",
                "Load an exported G-code file without starting it",
            ),
            self.preflight_button: ("preflight", "Run preflight checks only"),
            self.start_job_button: ("resume", "Confirm and start the loaded program"),
            self.rerun_button: ("rerun", "Re-run the loaded program with a new check"),
        }
        if self.fake_grbl_button is not None:
            set_button_icon(self.fake_grbl_button, "fake_grbl")
            self.fake_grbl_button.setToolTip(_text("Connect to the local fake GRBL"))
        for button, (name, tip) in main_icons.items():
            set_button_icon(button, name)
            button.setToolTip(_text(tip))
        for (axis, sign), button in self.jog_buttons.items():
            direction = "minus" if sign < 0 else "plus"
            set_button_icon(button, f"jog_{axis.lower()}_{direction}", size=14)
            button.setToolTip(
                _text("Jog {axis} {sign}").format(
                    axis=axis, sign="-" if sign < 0 else "+"
                )
            )
        for command, button in self.override_buttons.items():
            group = command.split("_", 1)[0]
            set_button_icon(button, group, size=12)
            button.setToolTip(_text(command.replace("_", " ")))

    def _connect_signals(self) -> None:
        self.transport_combo.currentIndexChanged.connect(self._on_transport_changed)
        self.detect_ports_button.clicked.connect(self.detect_ports)
        self.detected_ports_combo.currentIndexChanged.connect(
            self._on_detected_port_selected
        )
        if self.fake_grbl_button is not None:
            self.fake_grbl_button.clicked.connect(self.connect_fake_grbl)
        self.connect_button.clicked.connect(self.connect)
        self.disconnect_button.clicked.connect(self.disconnect)
        if hasattr(self, "read_settings_button") and self.read_settings_button is not None:
            self.read_settings_button.clicked.connect(self.read_settings)
        if hasattr(self, "write_settings_button") and self.write_settings_button is not None:
            self.write_settings_button.clicked.connect(self.write_selected_setting)
        self.send_job_button.clicked.connect(self.load_cam_job)
        self.load_file_button.clicked.connect(self.load_gcode_file)
        self.preflight_button.clicked.connect(self.preflight)
        self.start_job_button.clicked.connect(self.start_job)
        self.rerun_button.clicked.connect(self.rerun_program)
        self.copy_selected_log_button.clicked.connect(self.copy_selected_log)
        self.copy_all_log_button.clicked.connect(self.copy_all_log)
        self.console_send_button.clicked.connect(self._send_console_command)
        self.console_input.returnPressed.connect(self._send_console_command)
        self.developer_mode_checkbox.toggled.connect(self._on_developer_mode_toggled)
        self.log_list.copy_requested.connect(self.copy_selected_log)
        self.log_list.copy_all_requested.connect(self.copy_all_log)
        self.log_list.customContextMenuRequested.connect(self._show_log_menu)
        for command, button in self.override_buttons.items():
            button.clicked.connect(
                lambda _checked=False, command=command: self._bridge.realtime(command)
            )
        self.home_button.clicked.connect(self.home)
        self.unlock_button.clicked.connect(self.unlock)
        self.hold_button.clicked.connect(lambda: self._bridge.realtime("hold"))
        self.resume_button.clicked.connect(lambda: self._bridge.realtime("resume"))
        self.reset_button.clicked.connect(lambda: self._bridge.realtime("reset"))
        self.header_hold_button.clicked.connect(lambda: self._bridge.realtime("hold"))
        self.header_resume_button.clicked.connect(lambda: self._bridge.realtime("resume"))
        self.header_stop_button.clicked.connect(lambda: self._bridge.realtime("reset"))
        self.jog_cancel_button.clicked.connect(
            lambda: self._bridge.realtime("jog_cancel")
        )
        for (axis, sign), button in self.jog_buttons.items():
            button.pressed.connect(lambda axis=axis, sign=sign: self.start_jog(axis, sign))
            button.released.connect(self.stop_jog)

    # --- user actions -----------------------------------------------------

    def _on_transport_changed(self) -> None:
        serial = self.transport_combo.currentData() == "serial"
        self.endpoint_label.setText(_text("Port") if serial else _text("Host"))
        self.port_label.setVisible(not serial)
        self.port_spin.setVisible(not serial)
        self.baud_label.setVisible(serial)
        self.baud_spin.setVisible(serial)
        self.detected_label.setVisible(serial)
        self.detected_ports_combo.setVisible(serial)
        self.detect_ports_button.setVisible(serial)

    def _on_detected_port_selected(self, index: int) -> None:
        device = self.detected_ports_combo.itemData(index)
        if device:
            self.endpoint_edit.setText(str(device))

    def detect_ports(self) -> None:
        """Enumerate serial ports without opening any of them."""
        try:
            ports = list(self._port_lister())
        except Exception as exc:  # noqa: BLE001 - report in the journal
            self._log(f"{_text('Port detection failed')}: {exc}")
            return
        self.detected_ports_combo.clear()
        for device, description in ports:
            self.detected_ports_combo.addItem(f"{device} - {description}", device)
        if ports:
            self.endpoint_edit.setText(ports[0][0])
        self._log(_text("Detected {count} serial port(s)").format(count=len(ports)))

    def connect_fake_grbl(self) -> None:
        """Select and connect to the local virtual controller in one click."""
        for index in range(self.transport_combo.count()):
            if self.transport_combo.itemData(index) == "socket":
                self.transport_combo.setCurrentIndex(index)
                break
        self.endpoint_edit.setText(_FAKE_GRBL_HOST)
        self.port_spin.setValue(_FAKE_GRBL_PORT)
        self.connect()

    def connect(self) -> None:
        """Submit a connect command; no transport is opened by the panel."""
        endpoint = self.endpoint_edit.text().strip()
        if self.transport_combo.currentData() == "serial":
            params = {
                "kind": "serial",
                "port": endpoint,
                "baudrate": int(self.baud_spin.value()),
            }
        else:
            params = {
                "kind": "socket",
                "host": endpoint,
                "port": int(self.port_spin.value()),
            }
        self._bridge.submit({"cmd": "connect", "params": params})

    def disconnect(self) -> None:
        self._bridge.submit({"cmd": "disconnect"})

    def home(self) -> None:
        self._bridge.submit({"cmd": "send", "params": {"line": "$H"}})

    def unlock(self) -> None:
        self._bridge.submit({"cmd": "send", "params": {"line": "$X"}})

    def soft_reset(self) -> None:
        self._bridge.realtime("reset")

    def preflight(self) -> None:
        if not self._job_lines:
            self._log(_text("No program loaded"))
            return
        self._preflight_only = True
        self._bridge.submit(
            {"cmd": "preflight", "params": self._job_params(lines=self._job_lines)}
        )

    def hold(self) -> None:
        self._bridge.realtime("hold")

    def resume(self) -> None:
        self._bridge.realtime("resume")

    def stop(self) -> None:
        self._bridge.realtime("reset")

    def load_cam_job(self) -> PostResult | None:
        """Load the selected Job's exported G-code without starting it.

        When running inside FreeCAD the Job's own post processor is used, so
        the panel shows the same G-code the owner would export. Standalone
        panels keep the internal post-processor as a fallback. No confirmation,
        preflight or motion is triggered by this action alone.
        """
        source = self._exported_job_source or self._job_source
        if source is None:
            self._log(_text("No CAM Job source available"))
            return None
        try:
            result = source()
        except Exception as exc:  # noqa: BLE001 - FreeCAD errors must not crash the panel
            label = "FreeCAD export failed" if source is self._exported_job_source else "job_failed"
            self._log(f"{_text(label)}: {exc}")
            return None
        if result is None or not result.lines:
            self._log(_text("No CAM Job selected"))
            return None
        return self._store_program(result)

    def send_job(self) -> None:
        """Compatibility shortcut: load the CAM Job, then ask to start it."""
        if self.load_cam_job() is not None:
            self.start_job()

    def _choose_gcode_file(self):
        """Ask for an exported G-code file (replaced in headless tests)."""
        path, _selected_filter = QtWidgets.QFileDialog.getOpenFileName(
            self,
            _text("Load G-code file"),
            "",
            _text("G-code files (*.nc *.tap *.gcode);;All files (*)"),
        )
        return path or None

    def load_gcode_file(self) -> None:
        """Read an exported .nc file verbatim and follow the usual safety path."""
        try:
            path = self._file_dialog()
        except Exception as exc:  # noqa: BLE001 - a dialog failure is not a job failure
            self._log(f"{_text('File selection failed')}: {exc}")
            return
        if not path:
            return
        try:
            text = Path(path).read_bytes().decode("utf-8")
        except (OSError, UnicodeError) as exc:
            self._log(f"{_text('File read failed')}: {exc}")
            return
        lines = text.splitlines()
        if not lines:
            self._log(_text("G-code file is empty"))
            return
        result = PostResult(
            lines=lines,
            operations=[Path(path).name],
            source="file",
        )
        self._store_program(result)

    def rerun_program(self) -> None:
        """Re-send the exact program already loaded, with the same safety gates.

        Nothing is re-exported and no movement is implied by this click alone:
        the operator still confirms the job, preflight runs again and the
        usual check-mode choice is offered. The worker clears its approval
        after each stream, so a fresh preflight is required anyway.
        """
        if self._last_result is None or not self._last_result.lines:
            self._log(_text("No program loaded to re-run"))
            return
        self._log(
            _text("Re-running {lines} loaded line(s)").format(
                lines=len(self._last_result.lines)
            )
        )
        self._store_program(self._last_result)
        self.start_job()

    def _job_params(self, **params) -> dict:
        """Add the optional cleaning flag to a preflight/stream command."""
        if self.clean_gcode_checkbox.isChecked():
            params["clean"] = True
        return params

    def _store_program(self, result: PostResult) -> PostResult:
        """Show a program and arm Start without moving the machine."""
        self._preflight_ok = False
        self._last_result = result
        self._job_lines = list(result.lines)
        self._estimate = estimate_program(self._job_lines)
        self._total_time = self._estimate.total_seconds
        self._live_clock = JobClock()
        self._acked_seconds = 0.0
        self._sent_seconds = 0.0
        self._line_duration = 0.0
        self._line_started_at = None
        self._time_timer.stop()
        self.job_summary.setText(self._summarize(result))
        self._set_progress_label(0, len(self._job_lines))
        self._set_current_line(None)
        self._set_active_parameters(self._live_clock.state.label())
        self.code_view.setPlainText("\n".join(self._job_lines))
        self._highlight_line(None)
        self._set_time(0.0)
        self._set_job_actions_enabled(True)
        if self._overlay is not None:
            try:
                self._overlay.set_program(self._job_lines)
            except Exception as exc:  # noqa: BLE001 - display must not block a job
                self._log(f"{_text('Path overlay unavailable')}: {exc}")
        self._log(
            _text("Loaded {lines} line(s); press Start job to run").format(
                lines=len(self._job_lines)
            )
        )
        return result

    def set_developer_mode_callback(self, callback) -> None:
        self._developer_mode_callback = callback

    def set_developer_mode_ui(self, enabled: bool) -> None:
        self._developer_mode = bool(enabled)
        if hasattr(self, "developer_mode_checkbox"):
            self.developer_mode_checkbox.setChecked(bool(enabled))
        if self.fake_grbl_button is not None:
            self.fake_grbl_button.setVisible(bool(enabled))

    def _current_machine_state(self) -> MachineState:
        if not self._connected:
            return MachineState.DISCONNECTED
        s = (self._machine_state_text or "").lower()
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

    def _update_job_checklist(self) -> None:
        if not hasattr(self, "job_checklist") or self.job_checklist is None:
            return
        has_job = bool(self._job_lines)
        items = [
            ("[x]" if has_job else "[ ]") + " " + _text("Program loaded"),
            ("[x]" if self._preflight_ok else "[ ]") + " " + _text("Preflight accepted"),
            ("[ ] " + _text("Start confirmed (on Start job)")),
        ]
        self.job_checklist.setText("\n".join(items))

    def _apply_state_model(self) -> None:
        """Enable/disable controls based on state_model.ALLOWED."""
        state = self._current_machine_state()
        self._update_job_checklist()
        # Connection
        self.connect_button.setEnabled(is_allowed(state, "connect") or not self._connected)
        self.connect_button.setEnabled(not self._connected)
        self.disconnect_button.setEnabled(self._connected)
        # Job actions: only when allowed and a program is loaded.
        has_job = bool(self._job_lines)
        can_start = is_allowed(state, "start_job") and has_job and not self._streaming
        self.start_job_button.setEnabled(can_start)
        self.rerun_button.setEnabled(can_start)
        self.preflight_button.setEnabled(is_allowed(state, "preflight") and has_job)
        self.load_job_button.setEnabled(is_allowed(state, "load_job"))
        self.load_file_button.setEnabled(is_allowed(state, "load_file"))
        # Jog
        jog_allowed = is_allowed(state, "jog")
        for btn in self.jog_buttons.values():
            btn.setEnabled(jog_allowed)
        self.jog_cancel_button.setEnabled(jog_allowed or is_allowed(state, "stop"))
        # Realtime
        self.home_button.setEnabled(is_allowed(state, "home"))
        self.unlock_button.setEnabled(is_allowed(state, "unlock"))
        self.hold_button.setEnabled(is_allowed(state, "hold"))
        self.resume_button.setEnabled(is_allowed(state, "resume"))
        self.reset_button.setEnabled(is_allowed(state, "stop"))
        self.header_hold_button.setEnabled(is_allowed(state, "hold"))
        self.header_resume_button.setEnabled(is_allowed(state, "resume"))
        self.header_stop_button.setEnabled(is_allowed(state, "stop"))
        # Overrides
        for btn in self.override_buttons.values():
            btn.setEnabled(is_allowed(state, "overrides"))
        # Settings write
        if hasattr(self, "write_settings_button") and self.write_settings_button is not None:
            self.write_settings_button.setEnabled(is_allowed(state, "settings_write"))

    def _set_job_actions_enabled(self, enabled: bool) -> None:
        """Keep Start and Re-run available only for an idle loaded program."""
        # `enabled` is a legacy hint from streaming state transitions; the
        # state model is the source of truth, but we respect the hint for
        # streaming lockout.
        if not enabled:
            self.start_job_button.setEnabled(False)
            self.rerun_button.setEnabled(False)
            if hasattr(self, "preflight_button"):
                self.preflight_button.setEnabled(False)
            # Still refresh other controls.
        self._apply_state_model()

    def start_job(self) -> None:
        """Run the safety gates for the program that is already loaded."""
        if self._last_result is None or not self._job_lines:
            self._log(_text("No program loaded to start"))
            return
        if not self.start_job_button.isEnabled():
            return
        if not self._dialogs.confirm_job(self._last_result, self):
            self._log(_text("CAM job cancelled"))
            return
        self.start_job_button.setEnabled(False)
        self.rerun_button.setEnabled(False)
        self._preflight_only = False
        self._bridge.submit(
            {
                "cmd": "preflight",
                "params": self._job_params(lines=self._job_lines),
            }
        )

    @staticmethod
    def _summarize(result: PostResult) -> str:
        """Build the one-line job summary shown above the program view."""
        parts = [", ".join(result.operations) or "-"]
        if result.tools:
            parts.append(
                _text("Tools: {tools}").format(tools=", ".join(result.tools))
            )
        if result.cycle_time:
            parts.append(
                _text("CAM time: {time}").format(time=result.cycle_time)
            )
        if result.post_processor:
            parts.append(
                _text("Post: {post}").format(post=result.post_processor)
            )
        if result.source != "internal":
            parts.append(
                _text("Source: {source}").format(source=result.source)
            )
        return " | ".join(parts)

    def export_diagnostics(self) -> None:
        lines = [self.log_list.item(i).text() for i in range(self.log_list.count())]
        text = "\n".join(lines)
        self._log(_text("Diagnostics: {n} log lines").format(n=len(lines)))
        # Copy to clipboard for convenience.
        try:
            QtWidgets.QApplication.clipboard().setText(text)
        except Exception:  # noqa: BLE001, S110
            pass

    def _on_developer_mode_toggled(self, enabled: bool) -> None:
        self._developer_mode = bool(enabled)
        if self.fake_grbl_button is not None:
            self.fake_grbl_button.setVisible(bool(enabled))
        if self._developer_mode_callback is not None:
            self._developer_mode_callback(bool(enabled))
        # Persist the choice in FreeCAD preferences when available.
        try:
            import FreeCAD as _FreeCAD  # type: ignore[import-not-found]

            params = _FreeCAD.ParamGet(
                "User parameter:BaseApp/Preferences/Mod/CNCControl"
            )
            params.SetBool("DeveloperMode", bool(enabled))
        except Exception:  # noqa: BLE001, S110
            pass
        if self.fake_grbl_button is None:
            self._log(
                _text(
                    "Developer mode {state}: restart FreeCAD to apply.".format(
                        state="enabled" if enabled else "disabled"
                    )
                )
            )

    def _send_console_command(self) -> None:
        text = self.console_input.text().strip()
        if not text:
            return
        self._bridge.submit({"cmd": "send", "params": {"line": text}})
        self.console_input.clear()

    def read_settings(self) -> None:
        self._bridge.submit({"cmd": "settings"})

    def write_selected_setting(self) -> None:
        row = self.settings_table.currentRow()
        if row < 0:
            self._log(_text("No setting selected"))
            return
        code_item = self.settings_table.item(row, 0)
        value_item = self.settings_table.item(row, 1)
        if code_item is None or value_item is None:
            return
        code = code_item.text()
        try:
            value = float(value_item.text())
        except ValueError:
            self._log(_text("Invalid value"))
            return
        self._bridge.submit(
            {"cmd": "write_setting", "params": {"code": code, "value": value}}
        )

    def _poll_status(self) -> None:
        if self._streaming:
            # A normal "status" command would sit behind the stream in the
            # worker queue; GRBL's real-time '?' is answered inside the stream.
            self._bridge.submit(
                {"cmd": "realtime", "params": {"command": "status_query"}}
            )
        else:
            self._bridge.submit({"cmd": "status"})

    def jog_step(self, axis: str, sign: int) -> None:
        """Submit one explicit incremental jog step."""
        self._jog_pending = True
        self._bridge.submit(
            {
                "cmd": "jog",
                "params": {
                    "axis": axis,
                    "distance": self.step_spin.value() * sign,
                    "feed": self.feed_spin.value(),
                },
            }
        )

    def start_jog(self, axis: str, sign: int) -> None:
        """Start continuous jog on button press; stop on release/focus loss."""
        if self._jog_timer.isActive():
            return
        self._jog_axis = axis
        self._jog_sign = sign
        self.jog_step(axis, sign)
        self._jog_timer.start()

    def _continuous_tick(self) -> None:
        if self._jog_axis is None or self._jog_pending:
            return
        self.jog_step(self._jog_axis, self._jog_sign)

    def stop_jog(self) -> None:
        """Stop continuous jog with a real-time jog-cancel byte."""
        had_jog = self._jog_timer.isActive() or self._jog_pending
        self._jog_timer.stop()
        self._jog_axis = None
        self._jog_pending = False
        if had_jog:
            self._bridge.realtime("jog_cancel")

    # --- event handling ---------------------------------------------------

    def on_event(self, event: dict) -> None:
        """Update widgets from worker events (always on the GUI thread)."""
        kind = event.get("event")
        if kind == "connection_state":
            self.state_value.setText(str(event.get("value", "")))
            self.header_link.setText(str(event.get("value", "")))
            if event.get("value") == "disconnected":
                self._streaming = False
                self._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
                self._status_timer.stop()
                self._time_timer.stop()
                self._line_started_at = None
                self._set_job_actions_enabled(True)
        elif kind == "connected":
            self._connected = True
            self.version_value.setText(str(event.get("version", "")))
            self._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
            self._status_timer.start()
            self._log(_text("Connected"))
            self._apply_state_model()
        elif kind == "disconnected":
            self._connected = False
            self._streaming = False
            self._machine_state_text = ""
            self._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
            self._status_timer.stop()
            self._heartbeat_timer.stop()
            self._time_timer.stop()
            self._line_started_at = None
            self._jog_pending = False
            self._check_mode_warned = False
            self._live_clock = JobClock()
            self.machine_state_value.setText("-")
            self.mpos_value.setText("-")
            self.overrides_value.setText("-")
            self._set_current_line(None)
            self._set_active_parameters(self._live_clock.state.label())
            self._highlight_line(None)
            self._apply_state_model()
            if self._overlay is not None:
                self._overlay.clear_tool_position()
            self._log(_text("Disconnected"))
        elif kind == "status":
            state = str(event.get("state", ""))
            self._machine_state_text = state
            self.machine_state_value.setText(state)
            self.header_state.setText(state or "-")
            mpos = event.get("mpos")
            if mpos is not None:
                self.header_position.setText(
                    "X {:.3f}  Y {:.3f}  Z {:.3f}".format(*mpos)
                )
                self.mpos_value.setText(", ".join(f"{value:.3f}" for value in mpos))
            wpos = event.get("wpos")
            if wpos is not None and self._overlay is not None:
                self._overlay.set_tool_position(wpos)
            state_lower = state.lower()
            if state_lower.startswith("check") and not self._check_mode_warned:
                self._check_mode_warned = True
                self._log(
                    _text(
                        "Controller is in check mode ($C): movements are ignored. "
                        "Use Reset or $X to exit."
                    )
                )
            if state_lower.startswith("alarm"):
                alarm_code = None
                if ":" in state:
                    try:
                        alarm_code = int(state.split(":", 1)[1])
                    except Exception:  # noqa: BLE001
                        alarm_code = None
                if alarm_code is not None:
                    desc, action = describe_alarm(alarm_code)
                    self.header.show_alert(f"Alarm {alarm_code}: {desc} — {action}")
                else:
                    self.header.show_alert(state)
            elif state_lower in {"idle", "run", "jog", "hold", "door", "home", "sleep"}:
                self.header.clear_alert()
            self._apply_state_model()
            overrides = event.get("overrides")
            if overrides is not None and len(overrides) == 3:
                self.overrides_value.setText(
                    _text("Feed {feed:.0f}%, Rapid {rapid:.0f}%, "
                          "Spindle {spindle:.0f}%").format(
                        feed=overrides[0], rapid=overrides[1], spindle=overrides[2]
                    )
                )
            else:
                self.overrides_value.setText("-")
        elif kind == "reset":
            self._streaming = False
            self._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
            self._time_timer.stop()
            self._line_started_at = None
            self._live_clock = JobClock()
            self._set_time(max(self._elapsed_time, self._acked_seconds))
            self._set_current_line(None)
            self._highlight_line(None)
            self._set_job_actions_enabled(True)
            if self._overlay is not None:
                self._overlay.clear_tool_position()
            self._log(_text("Soft reset: job stopped and GRBL buffers cleared"))
        elif kind == "error":
            code = event.get("code")
            detail = (
                event.get("message")
                or event.get("reasons")
                or event.get("command")
                or ""
            )
            self._log(f"{code}: {detail}", kind="error")
            # Build a human-readable alert with action hint.
            alert = f"{code}: {detail}"
            if isinstance(code, str) and code.startswith("grbl_error:"):
                try:
                    num = int(code.split(":", 1)[1])
                    desc, action = describe_error(num)
                    alert = f"Error {num}: {desc} — {action}"
                except Exception:  # noqa: BLE001, S110
                    pass
            self.header.show_alert(alert)
            if code in {"response_timeout", "preflight_unavailable"}:
                self._jog_pending = False
        elif kind == "jog":
            self._jog_pending = False
            self._log(
                _text("Jog {axis} {distance} at {feed}").format(
                    axis=event.get("axis", ""),
                    distance=event.get("distance", ""),
                    feed=event.get("feed", ""),
                )
            )
        elif kind == "settings":
            values = event.get("values", {})
            self._log(_text("GRBL settings: {n} entries").format(n=len(values)))
            self.settings_table.setRowCount(len(values))
            for row, (code, value) in enumerate(sorted(values.items())):
                self.settings_table.setItem(row, 0, QtWidgets.QTableWidgetItem(str(code)))
                self.settings_table.setItem(row, 1, QtWidgets.QTableWidgetItem(str(value)))
        elif kind == "setting_written":
            self._log(
                _text("Wrote ${code}={value}").format(
                    code=event.get("code"), value=event.get("value")
                )
            )
            # Refresh the settings table.
            self.read_settings()
        elif kind == "realtime":
            if event.get("command") != "status_query":
                self._log(
                    _text("Real-time: {command}").format(
                        command=event.get("command", "")
                    )
                )
        elif kind == "preflight":
            self._log(
                _text("Preflight: accepted {accepted}, operations {operations}").format(
                    accepted=event.get("accepted", False),
                    operations=", ".join(event.get("operations", [])),
                )
            )
            for reason in event.get("reasons", []):
                self._log(f"{_text('reason')}: {reason}")
            self._preflight_ok = bool(event.get("accepted"))
            self._apply_state_model()
            if self._preflight_only or not event.get("accepted") or self._job_lines is None:
                self._preflight_only = False
                self._set_job_actions_enabled(True)
                return
            check_mode = self._dialogs.choose_check_mode(self)
            if check_mode is None:
                self._log(_text("CAM job cancelled"))
                self._set_job_actions_enabled(True)
                return
            self._bridge.submit(
                {
                    "cmd": "stream",
                    "params": self._job_params(
                        lines=self._job_lines,
                        confirmed=True,
                        check_mode=check_mode,
                    ),
                }
            )
        elif kind == "stream_line":
            self._streaming = True
            self._set_job_actions_enabled(False)
            if self._status_timer.interval() != _STREAM_STATUS_INTERVAL_MS:
                self._status_timer.setInterval(_STREAM_STATUS_INTERVAL_MS)
            if not self._heartbeat_timer.isActive():
                self._heartbeat_timer.start()
            self._on_line_sent(event)
        elif kind == "stream_progress":
            self._streaming = True
            self._set_job_actions_enabled(False)
            if self._status_timer.interval() != _STREAM_STATUS_INTERVAL_MS:
                self._status_timer.setInterval(_STREAM_STATUS_INTERVAL_MS)
            acked = int(event.get("acked", 0))
            total = int(event.get("total", 0))
            self._set_progress_label(acked, total)
            if self._estimate is not None:
                count = min(acked, len(self._estimate.lines))
                last = self._estimate.lines[count - 1] if count else None
                self._acked_seconds = (
                    last.elapsed_before + last.seconds if last is not None else 0.0
                )
                self._set_time(max(self._elapsed_time, self._acked_seconds))
            if self._overlay is not None and not event.get("check_mode", False):
                self._overlay.set_progress(int(event.get("line", 0)))
        elif kind == "stream_done":
            self._streaming = False
            self._status_timer.setInterval(_IDLE_STATUS_INTERVAL_MS)
            self._heartbeat_timer.stop()
            self._time_timer.stop()
            self._line_started_at = None
            self._set_job_actions_enabled(True)
            self._set_current_line(None)
            self._highlight_line(None)
            self._set_time(
                self._total_time
                if event.get("completed")
                else max(self._elapsed_time, self._acked_seconds)
            )
            self._log(
                _text("Stream: sent {sent}, acked {acked}, completed {completed}").format(
                    sent=event.get("sent", 0),
                    acked=event.get("acked", 0),
                    completed=event.get("completed", False),
                )
            )
            for error in event.get("errors") or []:
                self._log(
                    _text("GRBL error {code}: {description}").format(
                        code=error.get("code", "?"),
                        description=error.get("description", ""),
                    )
                )
            for alarm in event.get("alarms") or []:
                self._log(
                    _text("GRBL alarm {code}: {description}").format(
                        code=alarm.get("code", "?"),
                        description=alarm.get("description", ""),
                    )
                )
            if event.get("refused_line"):
                self._log(
                    _text("Line {line} is too long for GRBL and was not sent").format(
                        line=event["refused_line"]
                    )
                )

    def _on_line_sent(self, event: dict) -> None:
        """Highlight a sent line and start its simulated-time interpolation."""
        code = str(event.get("code", ""))
        number = int(event.get("line", 0) or 0)
        before = self._live_clock.elapsed
        self._live_clock.seconds_for(code)
        self._set_active_parameters(self._live_clock.state.label())
        self._set_current_line(code)
        self._highlight_line(number if number > 0 else None)
        timed = None
        if self._estimate is not None and 1 <= number <= len(self._estimate.lines):
            timed = self._estimate.lines[number - 1]
        self._sent_seconds = timed.elapsed_before if timed else before
        self._line_duration = (
            timed.seconds if timed else self._live_clock.elapsed - before
        )
        self._line_started_at = self._now()
        if not self._time_timer.isActive():
            self._time_timer.start()
        self._tick_time()

    def _tick_time(self) -> None:
        """Advance the time bar while the current line is being executed."""
        if self._line_started_at is None:
            return
        wall = max(self._now() - self._line_started_at, 0.0)
        elapsed = self._sent_seconds + min(wall, self._line_duration)
        self._set_time(max(elapsed, self._acked_seconds))

    def _set_time(self, elapsed: float) -> None:
        """Show elapsed, total and remaining simulated time."""
        total = self._total_time
        elapsed = min(max(elapsed, 0.0), total) if total > 0 else 0.0
        remaining = max(total - elapsed, 0.0)
        self._elapsed_time = elapsed
        self.time_value.setText(
            _text("Time: {elapsed} / {total} (remaining {remaining})").format(
                elapsed=format_duration(elapsed),
                total=format_duration(total),
                remaining=format_duration(remaining),
            )
        )
        fraction = elapsed / total if total > 0 else 0.0
        self.time_bar.setValue(round(fraction * self.time_bar.maximum()))

    def _set_active_parameters(self, label: str) -> None:
        self.params_value.setText(
            _text("Active parameters: {state}").format(state=label)
        )

    def _format_line(self, number: int, char_format: QtGui.QTextCharFormat,
                     scroll: bool = False) -> None:
        """Apply a character format to one line of the read-only program view."""
        cursor = QtGui.QTextCursor(self.code_view.document())
        cursor.movePosition(QtGui.QTextCursor.Start)
        cursor.movePosition(QtGui.QTextCursor.Down, QtGui.QTextCursor.MoveAnchor, number - 1)
        cursor.movePosition(QtGui.QTextCursor.EndOfLine, QtGui.QTextCursor.KeepAnchor)
        cursor.setCharFormat(char_format)
        cursor.clearSelection()
        if scroll:
            self.code_view.setTextCursor(cursor)

    def _highlight_line(self, number: int | None) -> None:
        """Mark one line of the read-only program view without editing it."""
        document = self.code_view.document()
        if number == self._active_line:
            return
        if (
            self._active_line is not None
            and 1 <= self._active_line <= document.blockCount()
        ):
            self._format_line(self._active_line, QtGui.QTextCharFormat())
        self._active_line = number
        if number is not None and 1 <= number <= document.blockCount():
            highlight = QtGui.QTextCharFormat()
            highlight.setBackground(self.palette().color(QtGui.QPalette.Highlight))
            highlight.setForeground(self.palette().color(QtGui.QPalette.HighlightedText))
            self._format_line(number, highlight, scroll=True)

    def _set_progress_label(self, acked: int, total: int) -> None:
        self.progress_value.setText(
            _text("Progress: {acked}/{total}").format(acked=acked, total=total)
        )

    def _set_current_line(self, code: str | None) -> None:
        """Show the line being sent, cleared between jobs."""
        text = code.strip() if code else "-"
        self.current_line_value.setText(
            _text("Current line: {code}").format(code=text)
        )

    def _log(self, text: str, kind: str = "info") -> None:
        self._log_entries.append((kind, text))
        if self._log_entry_visible(kind):
            self.log_list.addItem(text)
            self.log_list.scrollToBottom()

    def _log_entry_visible(self, kind: str) -> bool:
        filt = "all"
        if hasattr(self, "log_filter") and self.log_filter is not None:
            filt = self.log_filter.currentData() or "all"
        if filt == "all":
            return True
        if filt == "errors":
            return kind == "error"
        if filt == "traffic":
            return kind in {"sent", "recv"}
        return True

    def _apply_log_filter(self) -> None:
        if not hasattr(self, "log_list") or self.log_list is None:
            return
        self.log_list.clear()
        for kind, message in self._log_entries:
            if self._log_entry_visible(kind):
                self.log_list.addItem(message)
        self.log_list.scrollToBottom()

    def _log_lines(self, selected_only: bool = False) -> str:
        """Return log lines in display order, optionally only selected ones."""
        if selected_only:
            rows = sorted({index.row() for index in self.log_list.selectedIndexes()})
        else:
            rows = range(self.log_list.count())
        return "\n".join(self.log_list.item(row).text() for row in rows)

    def copy_selected_log(self) -> None:
        """Put the selected log lines on the clipboard, one per line."""
        text = self._log_lines(selected_only=True)
        if text:
            QtWidgets.QApplication.clipboard().setText(text)

    def copy_all_log(self) -> None:
        """Put the whole journal on the clipboard, one line per entry."""
        text = self._log_lines()
        if text:
            QtWidgets.QApplication.clipboard().setText(text)

    def _show_log_menu(self, position) -> None:
        menu = QtWidgets.QMenu(self.log_list)
        selected = menu.addAction(_text("Copy selected lines"))
        everything = menu.addAction(_text("Copy all"))
        chosen = menu.exec_(self.log_list.mapToGlobal(position))
        if chosen == selected:
            self.copy_selected_log()
        elif chosen == everything:
            self.copy_all_log()

    # --- Qt lifecycle -----------------------------------------------------

    def focusOutEvent(self, event) -> None:
        self.stop_jog()
        super().focusOutEvent(event)

    def hideEvent(self, event) -> None:
        self.stop_jog()
        super().hideEvent(event)
