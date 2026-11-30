"""Tests for the machine state -> allowed commands table (audit 2, 3.5)."""

from freecad.cnc_control.gui.state_model import MachineState, is_allowed


def test_idle_allows_jog_and_start():
    assert is_allowed(MachineState.IDLE, "jog")
    assert is_allowed(MachineState.IDLE, "start_job")
    assert not is_allowed(MachineState.IDLE, "resume")


def test_run_allows_hold_and_stop():
    assert is_allowed(MachineState.RUN, "hold")
    assert is_allowed(MachineState.RUN, "stop")
    assert not is_allowed(MachineState.RUN, "jog")


def test_alarm_allows_unlock():
    assert is_allowed(MachineState.ALARM, "unlock")
    assert not is_allowed(MachineState.ALARM, "jog")


def test_unknown_state_denies_everything():
    assert not is_allowed("Bogus", "jog")