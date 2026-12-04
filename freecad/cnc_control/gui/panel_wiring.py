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
    panel.developer_mode_checkbox.toggled.connect(panel._on_developer_mode_toggled)
    panel.log_list.copy_requested.connect(panel.copy_selected_log)
    panel.log_list.copy_all_requested.connect(panel.copy_all_log)
    panel.log_list.customContextMenuRequested.connect(panel._show_log_menu)
    for command, button in panel.override_buttons.items():
        button.clicked.connect(
            lambda _checked=False, command=command: panel._bridge.realtime(command)
        )
    panel.home_button.clicked.connect(panel.home)
    panel.unlock_button.clicked.connect(panel.unlock)
    panel.hold_button.clicked.connect(lambda: panel._bridge.realtime("hold"))
    panel.resume_button.clicked.connect(lambda: panel._bridge.realtime("resume"))
    panel.reset_button.clicked.connect(lambda: panel._bridge.realtime("reset"))
    panel.header_hold_button.clicked.connect(lambda: panel._bridge.realtime("hold"))
    panel.header_resume_button.clicked.connect(lambda: panel._bridge.realtime("resume"))
    panel.header_stop_button.clicked.connect(lambda: panel._bridge.realtime("reset"))
    panel.jog_cancel_button.clicked.connect(lambda: panel._bridge.realtime("jog_cancel"))
    for (axis, sign), button in panel.jog_buttons.items():
        button.pressed.connect(lambda axis=axis, sign=sign: panel.start_jog(axis, sign))
        button.released.connect(panel.stop_jog)
