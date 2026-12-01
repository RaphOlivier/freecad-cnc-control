"""Human-readable messages for GRBL error and alarm codes (audit 2, section 3.6).

Each entry gives a short description and a suggested action. The panel uses
these to turn ``error:n`` / ``ALARM:n`` lines into an alert banner instead
of a raw code.
"""

from __future__ import annotations

GRBL_ERRORS: dict[int, tuple[str, str]] = {
    1: ("G-code words consist of a letter and a value", "Check the program for malformed words."),
    2: ("Numeric value format is not valid", "Fix the number (no exponent, valid digits)."),
    3: ("Invalid statement", "Remove unsupported or malformed G-code."),
    4: ("Negative value for an argument that requires a positive value", "Correct the sign."),
    5: ("Homing cycle is not enabled", "Enable homing in $$ or remove $H."),
    6: ("Minimum step pulse time must be greater than 3 microseconds", "Adjust $0."),
    7: ("EEPROM read failed; reset and restore defaults", "Reset the controller."),
    8: ("GRBL cannot perform the command during a cycle", "Wait for Idle or send a reset."),
    9: ("G-code locked out during alarm or jog state", "Clear the alarm first."),
    10: ("Soft limits cannot be enabled without homing", "Enable homing or disable soft limits."),
    11: ("Line overflow: line length exceeds the 128-char buffer", "Shorten the line."),
    12: ("Step rate greater than 30 kHz", "Reduce feed or steps/mm."),
    13: ("Check door: safety door is open", "Close the safety door."),
    14: ("Line length exceeds the 79-char limit (after cleaning)", "Shorten the G-code line."),
    15: ("Jog target exceeds machine travel", "Reduce the jog distance."),
    16: ("Jog command has no '=' or invalid format", "Fix the jog command."),
    17: ("Jog command contains G-code in the same block", "Send jog alone."),
    18: ("No homing defined in settings", "Set homing pins in $$."),
    19: ("Line number value is invalid", "Fix the N word."),
    20: ("Two G-code commands that both require an axis word", "Split the commands."),
    21: ("A G-code word appears more than once in a block", "Remove the duplicate."),
    22: ("Feed rate has not been set or is invalid", "Add an F word."),
    23: ("G-code command requires an integer value", "Use an integer."),
    24: ("More than one axis word in a non-modal G-code", "Split per axis."),
    25: ("Feed rate out of range", "Adjust F."),
    26: ("Invalid target: G53 requires an absolute command", "Use G90 with G53."),
    27: ("Invalid target: G28/G30 requires a homed machine", "Home first."),
    28: ("Invalid target: G2/G3 arc requires an offset", "Add I/J/K."),
    29: ("G54..G59 work coordinate systems are not supported", "Use G54."),
    30: ("G53 only valid with G0/G1 in absolute mode", "Switch to G90."),
    31: ("Unassigned axis word in a G-code block", "Assign the axis."),
    32: ("G2/G3 arc radius is out of tolerance", "Fix the arc."),
    33: ("G2/G3 arc endpoints are inconsistent", "Fix the endpoints."),
    34: ("Invalid P word (dwell / probe)", "Fix P."),
    35: ("Invalid tool number", "Use a valid tool."),
    36: ("Invalid line number", "Fix N."),
    37: ("Invalid G43.1 dynamic tool length offset", "Remove G43.1."),
    38: ("Invalid G49 (tool length cancel)", "Remove G49."),
}

GRBL_ALARMS: dict[int, tuple[str, str]] = {
    1: ("Hard limit triggered", "Move away from the limit switch, then click Unlock ($X)."),
    2: ("Soft limit triggered", "Move inside the travel, then click Unlock ($X)."),
    3: ("Abort during cycle", "Reset and re-home."),
    4: ("Probe fail: probe did not contact", "Check the probe and wiring."),
    5: ("Probe fail: probe did not clear", "Retract the probe."),
    6: ("Homing fail: reset during cycle", "Restart homing."),
    7: ("Homing fail: safety door open", "Close the door."),
    8: ("Homing fail: pull-off did not clear the switch", "Adjust pull-off."),
    9: ("Homing fail: could not find limit switch", "Check wiring and homing direction."),
}


def describe_error(code: int) -> tuple[str, str]:
    return GRBL_ERRORS.get(code, (f"GRBL error {code}", "See the GRBL documentation."))


def describe_alarm(code: int) -> tuple[str, str]:
    return GRBL_ALARMS.get(code, (f"GRBL alarm {code}", "Reset or unlock the controller."))