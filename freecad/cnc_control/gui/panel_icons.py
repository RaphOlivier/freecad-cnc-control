"""Icon application for the CNC control panel."""

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.gui.icons import set_button_icon

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def apply_icons(panel) -> None:
    """Give every action button a small, consistent pictogram."""
    main_icons = {
        panel.detect_ports_button: ("detect_ports", "Detect serial ports"),
        panel.connect_button: ("connect", "Open the selected transport"),
        panel.disconnect_button: ("disconnect", "Close the link"),
        panel.home_button: ("home", "Run the GRBL homing cycle ($H)"),
        panel.unlock_button: ("unlock", "Clear alarm lock ($X)"),
        panel.hold_button: ("hold", "Feed hold only (!)"),
        panel.play_button: ("play", "Start or resume program/motion (cycle start, ~)"),
        panel.pause_button: ("pause", "Pause: feed hold + spindle stop (! + 0x9E)"),
        panel.spindle_stop_button: ("spindle_stop", "Stop spindle rotation only (0x9E)"),
        panel.reset_button: (
            "reset",
            "Stop motion + spindle + program and soft reset progress (0x18)",
        ),
        panel.jog_cancel_button: ("jog_cancel", "Cancel active jog (0x85)"),
        panel.send_job_button: (
            "send_job",
            "Load the exported CAM Job without starting it",
        ),
        panel.load_file_button: (
            "load_file",
            "Load an exported G-code file without starting it",
        ),
        panel.preflight_button: ("preflight", "Run preflight checks only"),
        panel.start_job_button: ("start", "Confirm and start the loaded program"),
        panel.rerun_button: ("rerun", "Re-run the loaded program with a new check"),
    }
    if panel.fake_grbl_button is not None:
        set_button_icon(panel.fake_grbl_button, "fake_grbl")
        panel.fake_grbl_button.setToolTip(_text("Connect to the local fake GRBL"))
    for button, (name, tip) in main_icons.items():
        if button is None:
            continue
        set_button_icon(button, name)
        button.setToolTip(_text(tip))
    for (axis, sign), button in panel.jog_buttons.items():
        direction = "minus" if sign < 0 else "plus"
        set_button_icon(button, f"jog_{axis.lower()}_{direction}", size=14)
        button.setToolTip(
            _text("Jog {axis} {sign}").format(
                axis=axis, sign="-" if sign < 0 else "+"
            )
        )
    for command, button in panel.override_buttons.items():
        group = command.split("_", 1)[0]
        set_button_icon(button, group, size=12)
        button.setToolTip(_text(command.replace("_", " ")))
