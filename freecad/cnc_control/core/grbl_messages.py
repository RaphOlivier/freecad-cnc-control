"""Human-readable messages for GRBL 1.1 error and alarm codes.

Each entry is ``(what happened, what to do)``. The wording is our own; only
the meaning of each code follows the GRBL 1.1 documentation
(https://github.com/gnea/grbl/wiki/Grbl-v1.1-Interface#grbl-response-messages).
Codes 18 and 19 do not exist in GRBL 1.1.

The panel turns ``error:n`` / ``ALARM:n`` lines into an alert banner with
these texts; they are translated in the ``GrblMessages`` context.
"""

from __future__ import annotations

GRBL_ERRORS: dict[int, tuple[str, str]] = {
    1: ("A G-code word has no letter in front of its value",
        "Look for a number without a letter, or a stray character."),
    2: ("A G-code word is missing its number, or the number is malformed",
        "Fix the number: digits only, no exponent notation."),
    3: ("The $ system command is not recognized or not supported",
        "Check the spelling of the command and your GRBL version."),
    4: ("A negative number was given where a positive one is required",
        "Correct the sign of the value."),
    5: ("Homing was requested but it is not enabled in the settings",
        "Set $22=1 to enable homing, or do not send $H."),
    6: ("The step pulse time setting is below the 3 microsecond minimum",
        "Set $0 to at least 3."),
    7: ("Reading the settings memory failed; the defaults were restored",
        "Check your settings ($$) and enter them again."),
    8: ("This $ command can only be used while the controller is idle",
        "Wait for the job to finish or stop it, then try again."),
    9: ("G-code is locked out while an alarm is active or a jog is running",
        "Clear the alarm with Unlock ($X), or wait for the jog to end."),
    10: ("Soft limits cannot be enabled unless homing is enabled",
         "Enable homing ($22=1) or switch soft limits off ($20=0)."),
    11: ("A line was too long and was not executed",
         "Shorten the line: at most 79 characters once comments and spaces are removed."),
    12: ("A setting makes the step rate exceed the supported maximum",
         "Lower the maximum rate or the steps per mm."),
    13: ("The safety door is open",
         "Close the door, then resume."),
    14: ("A stored startup or build line is too long and was not saved",
         "Shorten the stored line."),
    15: ("The jog target exceeds the machine travel and was ignored",
         "Jog a shorter distance."),
    16: ("The jog command is malformed or contains forbidden G-code",
         "Fix the jog command: it needs '=' and only jog-compatible words."),
    17: ("Laser mode needs a spindle output that supports PWM",
         "Check the laser mode setting ($32) and the spindle wiring."),
    20: ("The block contains an unsupported or invalid G-code command",
         "Remove the command, or use a post-processor made for GRBL."),
    21: ("Two commands of the same modal group are in one block",
         "Split them onto separate lines."),
    22: ("No feed rate has been set yet",
         "Add an F word before the first feed move."),
    23: ("A command needs a whole number and got a decimal value",
         "Use an integer for that word."),
    24: ("Two commands that both use axis words are in one block",
         "Put each command on its own line."),
    25: ("A G-code word is repeated in the same block",
         "Remove the duplicate word."),
    26: ("A command needs axis words but none were given",
         "Add the missing X, Y or Z word."),
    27: ("The line number (N word) is not valid",
         "Fix or remove the N word."),
    28: ("A command is missing a required value word (P or L)",
         "Add the missing P or L word."),
    29: ("The work coordinate systems G59.1 to G59.3 are not supported",
         "Use G54 to G59 only."),
    30: ("G53 can only be used with G0 or G1",
         "Make sure G0 or G1 is the active motion mode when you use G53."),
    31: ("Axis words were given but no command uses them",
         "Remove the extra axis words."),
    32: ("An arc (G2/G3) has no axis word in its plane",
         "Add at least one axis word of the arc plane."),
    33: ("The motion target is not valid",
         "Check the arc or probe target."),
    34: ("The arc radius is not valid",
         "Check the radius against the start and end points."),
    35: ("An arc (G2/G3) has no offset word in its plane",
         "Add the I, J or K offset of the arc plane."),
    36: ("The block contains value words that no command uses",
         "Remove the extra words."),
    37: ("The G43.1 tool length offset is not on the configured tool length axis",
         "Use G43.1 on the configured axis only."),
    38: ("The tool number is above the maximum supported",
         "Use a lower tool number."),
}

GRBL_ALARMS: dict[int, tuple[str, str]] = {
    1: ("A hard limit switch was triggered; the position is probably lost",
        "Move away from the switch, click Unlock ($X), then home the machine again."),
    2: ("A soft limit was reached: the move would exceed the machine travel",
        "The position is kept, so Unlock ($X) is safe. Check the job against the travel."),
    3: ("Reset while the machine was moving; the position is probably lost",
        "Home the machine again before continuing."),
    4: ("The probe is not in its expected starting state",
        "Check the probe wiring, and that the probe is open before probing."),
    5: ("The probe did not touch the workpiece within the allowed travel",
        "Check the probe wiring and the probing distance."),
    6: ("The homing cycle was reset before it finished",
        "Start homing again."),
    7: ("The safety door was opened during homing",
        "Close the door and start homing again."),
    8: ("Homing could not clear the limit switch when pulling off",
        "Increase the pull-off setting ($27) or check the switch wiring."),
    9: ("Homing could not find the limit switch within the search distance",
        "Check the switch wiring, the homing direction and the maximum travel."),
    10: ("Homing failed: the second switch of a dual axis did not trigger",
         "Check the second switch wiring and the search distance."),
}


def describe_error(code: int) -> tuple[str, str]:
    return GRBL_ERRORS.get(code, (f"GRBL error {code}", "See the GRBL documentation."))


def describe_alarm(code: int) -> tuple[str, str]:
    return GRBL_ALARMS.get(code, (f"GRBL alarm {code}", "Reset or unlock the controller."))
