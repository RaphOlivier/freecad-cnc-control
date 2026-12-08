"""Signal wiring for the CNC control panel."""

from freecad.cnc_control.freecad_adapter.host import translate

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def connect_signals(panel) -> None:
    panel.transport_combo.currentIndexChanged.connect(panel._on_transport_changed)
    panel.detect_ports_button.clicked.connect(panel.detect_ports)
    panel.detected_ports_combo.currentIndexChanged.connect(
        panel._on_detected_port_selected
    )
    if panel.fake_grbl_button is not None:
        panel.fake_grbl_button.clicked.connect(panel.connect_fake_grbl)
    panel.connect_button.clicked.connect(panel.connect)
    panel.disconnect_button.clicked.connect(panel.disconnect)
    if hasattr(panel, "read_settings_button") and panel.read_settings_button is not None:
        panel.read_settings_button.clicked.connect(panel.read_settings)
    if hasattr(panel, "write_settings_button") and panel.write_settings_button is not None:
        panel.write_settings_button.clicked.connect(panel.write_selected_setting)
    panel.send_job_button.clicked.connect(panel.load_cam_job)
    panel.load_file_button.clicked.connect(panel.load_gcode_file)
    panel.preflight_button.clicked.connect(panel.preflight)
    panel.start_job_button.clicked.connect(panel.start_job)
    panel.rerun_button.clicked.connect(panel.rerun_program)
    for axis, btn in (("X", getattr(panel, "zero_x_button", None)),
                      ("Y", getattr(panel, "zero_y_button", None)),
                      ("Z", getattr(panel, "zero_z_button", None))):
        if btn is not None:
            btn.clicked.connect(lambda _c=False, a=axis: panel.zero_axis(a))
    if getattr(panel, "zero_all_button", None) is not None:
        panel.zero_all_button.clicked.connect(panel.zero_all)
    if getattr(panel, "goto_zero_button", None) is not None:
        panel.goto_zero_button.clicked.connect(panel.goto_xy_zero)
    panel.copy_selected_log_button.clicked.connect(panel.copy_selected_log)
    panel.copy_all_log_button.clicked.connect(panel.copy_all_log)
    panel.console_send_button.clicked.connect(panel._send_console_command)
    panel.console_input.returnPressed.connect(panel._send_console_command)
    from freecad.cnc_control.freecad_adapter.qt import QtCore, QtGui
    up = QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key_Up), panel.console_input)
    up.activated.connect(panel._console_history_up)
    down = QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key_Down), panel.console_input)
    down.activated.connect(panel._console_history_down)
    if hasattr(panel, 'mdi_send_button'):
        panel.mdi_send_button.clicked.connect(panel.send_mdi)
        panel.mdi_input.returnPressed.connect(panel.send_mdi)
        from freecad.cnc_control.freecad_adapter.qt import QtCore, QtGui
        mup = QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key_Up), panel.mdi_input)
        mup.activated.connect(panel._mdi_history_up)
        mdown = QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key_Down), panel.mdi_input)
        mdown.activated.connect(panel._mdi_history_down)
    panel.developer_mode_checkbox.toggled.connect(panel._on_developer_mode_toggled)
    panel.log_list.copy_requested.connect(panel.copy_selected_log)
    panel.log_list.copy_all_requested.connect(panel.copy_all_log)
    panel.log_list.customContextMenuRequested.connect(panel._show_log_menu)
    panel.log_filter.currentIndexChanged.connect(panel._apply_log_filter)
    for command, button in panel.override_buttons.items():
        button.clicked.connect(
            lambda _checked=False, command=command: panel._bridge.realtime(command)
        )
    panel.home_button.clicked.connect(panel.home)
    panel.unlock_button.clicked.connect(panel.unlock)
    # Controls may be aliased to header buttons; connect once per object.
    connected = set()
    def _once(btn, slot):
        if btn is None:
            return
        key = id(btn)
        if key in connected:
            return
        connected.add(key)
        btn.clicked.connect(slot)
    _once(getattr(panel, "hold_button", None), panel.hold)
    _once(getattr(panel, "pause_button", None), panel.pause_program)
    _once(getattr(panel, "spindle_stop_button", None), panel.spindle_stop)
    _once(getattr(panel, "play_button", None), panel.play)
    _once(getattr(panel, "resume_button", None), panel.play)
    _once(getattr(panel, "reset_button", None), panel.stop)
    _once(getattr(panel, "header_hold_button", None), panel.hold)
    _once(getattr(panel, "header_pause_button", None), panel.pause_program)
    _once(getattr(panel, "header_spindle_stop_button", None), panel.spindle_stop)
    _once(getattr(panel, "header_play_button", None), panel.play)
    _once(getattr(panel, "header_stop_button", None), panel.stop)
    panel.jog_cancel_button.clicked.connect(lambda: panel._bridge.realtime("jog_cancel"))
    for (axis, sign), button in panel.jog_buttons.items():
        button.pressed.connect(lambda axis=axis, sign=sign: panel.start_jog(axis, sign))
        button.released.connect(panel.stop_jog)
