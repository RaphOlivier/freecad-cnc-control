"""Timing and modal-state tests shared by the panel and fake controller."""

import math

from freecad.cnc_control.core.job_time import estimate_program


def test_feed_and_rapid_use_modal_state():
    estimate = estimate_program(["G21", "G90", "G1 X10 F600", "G0 Z10"])

    assert abs(estimate.total_seconds - 2.2) < 1e-9
    assert [line.seconds for line in estimate.lines] == [0.0, 0.0, 1.0, 1.2]
    assert [line.elapsed_before for line in estimate.lines] == [0.0, 0.0, 0.0, 1.0]
    assert estimate.lines[2].state.motion == "G1"
    assert estimate.lines[2].state.feed == 600.0
    assert estimate.lines[2].state.position == (10.0, 0.0, 0.0)
    assert estimate.lines[3].state.motion == "G0"


def test_arc_uses_arc_length_not_chord():
    estimate = estimate_program(["G21", "G90", "G2 X10 Y10 I10 J0 F600"])
    quarter_circle_seconds = 10.0 * (math.pi / 2) / 600.0 * 60.0

    assert abs(estimate.total_seconds - quarter_circle_seconds) < 1e-9


def test_dwell_and_inches_are_counted():
    estimate = estimate_program(["G20", "G1 X1 F60", "G4 P0.5"])

    assert abs(estimate.total_seconds - 1.5) < 1e-9
    assert estimate.lines[1].state.units == "in"
    assert estimate.lines[1].state.feed == 1524.0  # 60 in/min in mm/min


def test_spindle_and_tool_are_exposed_as_active_parameters():
    estimate = estimate_program(["G21", "M3 S12000 T3", "G1 X5 F300"])
    label = estimate.lines[2].state.label()

    assert "F300" in label
    assert "S12000" in label
    assert "T3" in label
