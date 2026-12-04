"""Machine state model and the state -> allowed-commands table (audit 2, section 3.5).

The table is the single source of truth for which controls are active in each
machine state. Both the Qt panel and the FreeCAD commands read it; no
scattered ``setEnabled`` calls should duplicate it.
"""

from __future__ import annotations

from enum import Enum


class MachineState(str, Enum):
    DISCONNECTED = "Disconnected"
    IDLE = "Idle"
    JOG = "Jog"
    RUN = "Run"
    HOLD = "Hold"
    ALARM = "Alarm"
    CHECK = "Check"


# Commands that may be issued in each state. Values are sets of command names.
ALLOWED: dict[MachineState, frozenset[str]] = {
    MachineState.DISCONNECTED: frozenset(
        {"connect", "load_job", "load_file", "preflight", "start_job", "console_send"}
    ),
    MachineState.IDLE: frozenset(
        {
            "disconnect",
            "jog",
            "zero",
            "home",
            "load_job",
            "load_file",
            "preflight",
            "start_job",
            "play",
            "stop",
            "spindle_stop",
            "console_send",
            "settings_write",
            "mdi",
        }
    ),
    MachineState.JOG: frozenset(
        {"disconnect", "hold", "pause", "stop", "spindle_stop", "jog_cancel"}
    ),
    MachineState.RUN: frozenset({"hold", "pause", "stop", "spindle_stop", "overrides"}),
    MachineState.HOLD: frozenset({"play", "resume", "stop", "spindle_stop", "overrides"}),
    MachineState.ALARM: frozenset(
        {"disconnect", "load_job", "load_file", "unlock", "home", "stop", "spindle_stop", "console_send"}
    ),
    MachineState.CHECK: frozenset(
        {
            "disconnect",
            "load_job",
            "load_file",
            "preflight",
            "start_job",
            "hold",
            "pause",
            "stop",
            "spindle_stop",
        }
    ),
}


def is_allowed(state: MachineState | str, command: str) -> bool:
    """Return True when ``command`` may be issued in ``state``."""
    try:
        ms = state if isinstance(state, MachineState) else MachineState(state)
    except ValueError:
        return False
    return command in ALLOWED.get(ms, frozenset())