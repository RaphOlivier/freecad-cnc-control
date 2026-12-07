"""E7: G-code analysis (bounds, path, source mapping, operation names)."""

import math

import pytest

from freecad.cnc_control.core.gcode import analyze


def test_linear_motion_builds_bounds_and_line_map():
    analysis = analyze(
        [
            "(Operation: Roughing)",
            "G21 G90",
            "G0 X10 Y20",
            "G1 X30 Y40 F100",
        ]
    )
    assert analysis.units == "mm"
    assert analysis.operations == ["Roughing"]
    assert analysis.command_count == 3
    assert len(analysis.segments) == 2
    assert analysis.line_segments == {3: [0], 4: [1]}
    assert analysis.bounds.minimum == (0.0, 0.0, 0.0)
    assert analysis.bounds.maximum == (30.0, 40.0, 0.0)
    assert analysis.segments[0].motion == "G0"
    assert analysis.segments[1].motion == "G1"
    assert analysis.segments[1].feed == 100.0
    assert analysis.segments[1].operation == "Roughing"


def test_inches_and_incremental_are_converted_to_millimetres():
    analysis = analyze(["G20 G91", "G1 X1 Y2", "G1 X-0.5 Z1"])
    assert analysis.units == "in"
    assert analysis.bounds.minimum == pytest.approx((0.0, 0.0, 0.0))
    assert analysis.bounds.maximum == pytest.approx((25.4, 50.8, 25.4))


def test_arc_is_sampled_and_its_full_extent_is_in_bounds():
    analysis = analyze(["G21 G90 G17", "G0 X0 Y0", "G2 X10 Y0 I5 J0"])
    assert len(analysis.segments) == 2
    arc = analysis.segments[1]
    assert arc.motion == "G2"
    assert len(arc.points) == 9
    assert max(point[1] for point in arc.points) == pytest.approx(5.0)
    assert analysis.bounds.maximum[1] == pytest.approx(5.0)
    assert analysis.bounds.maximum[0] == pytest.approx(10.0)
    assert any("arc sampled" in warning for warning in analysis.warnings)


def test_full_circle_without_endpoint_is_analysed_and_bounded():
    # Some posts emit a full circle with centre offsets only, no X/Y word.
    analysis = analyze(["G21 G90 G17", "G0 X0 Y0", "G2 I5 J0"])
    assert len(analysis.segments) == 2
    arc = analysis.segments[1]
    assert arc.motion == "G2"
    assert arc.start == pytest.approx((0.0, 0.0, 0.0))
    assert arc.end == pytest.approx((0.0, 0.0, 0.0))
    assert analysis.bounds.minimum == pytest.approx((0.0, -5.0, 0.0))
    assert analysis.bounds.maximum == pytest.approx((10.0, 5.0, 0.0))


def test_full_circle_in_the_zx_plane_is_analysed():
    # G18 selects XZ; the centre sits at Z=5, so the circle spans X -5..5 and
    # Z 0..10.
    analysis = analyze(["G21 G90 G18", "G0 X0 Z0", "G3 I0 K5"])
    assert len(analysis.segments) == 2
    assert analysis.bounds.minimum == pytest.approx((-5.0, 0.0, 0.0))
    assert analysis.bounds.maximum == pytest.approx((5.0, 0.0, 10.0))


def test_semicolon_comments_and_operation_names():
    analysis = analyze(["; header", "(OP: Finish)", "G1 X1 ; trailing comment"])
    assert analysis.operations == ["Finish"]
    assert analysis.command_count == 1
    assert analysis.segments[0].operation == "Finish"


def test_unsupported_motion_is_warned_and_not_analysed():
    analysis = analyze(["G21 G90", "G28 X0 Y0", "G1 X1"])
    assert len(analysis.segments) == 1
    assert analysis.segments[0].end == (1.0, 0.0, 0.0)
    assert analysis.unsupported_motion is True
    assert any("G28" in warning for warning in analysis.warnings)


def test_probing_and_offset_commands_are_flagged():
    analysis = analyze(
        ["G21 G90", "G38.2 Z-100 F50", "G10 L2 P1 X190", "G43.1 Z10", "G1 X1"]
    )
    assert analysis.unsupported_motion is True
    assert len(analysis.segments) == 1
    assert analysis.segments[0].end == (1.0, 0.0, 0.0)
    assert any("G38.2" in warning for warning in analysis.warnings)
    assert any("G10" in warning for warning in analysis.warnings)


def test_arc_bounds_include_exact_extrema_between_samples():
    angle = math.radians(22.5)
    start_x, start_y = 100 * math.cos(angle), 100 * math.sin(angle)
    analysis = analyze(
        [
            "G21 G90 G17",
            f"G0 X{start_x:.6f} Y{start_y:.6f}",
            f"G2 X{start_x:.6f} Y{start_y:.6f} I{-start_x:.6f} J{-start_y:.6f}",
        ]
    )
    assert analysis.bounds.minimum == pytest.approx((-100.0, -100.0, 0.0))
    assert analysis.bounds.maximum == pytest.approx((100.0, 100.0, 0.0))


def test_r_arc_uses_the_short_arc_for_positive_radius():
    analysis = analyze(["G21 G90 G17", "G0 X0 Y0", "G2 X10 Y0 R10"])
    assert analysis.bounds.minimum == pytest.approx((0.0, 0.0, 0.0))
    assert analysis.bounds.maximum == pytest.approx((10.0, 10 - math.sqrt(75), 0.0))


def test_helical_arc_interpolates_the_off_plane_axis():
    analysis = analyze(["G21 G90 G17", "G0 X0 Y0", "G2 X10 Y0 Z-5 I5 J0"])
    arc = analysis.segments[1]
    assert arc.points[4][2] == pytest.approx(-2.5)
    assert arc.points[-1][2] == pytest.approx(-5.0)
    assert analysis.bounds.minimum[2] == pytest.approx(-5.0)


def test_empty_program_has_no_bounds():
    analysis = analyze(["", "(just a comment)"])
    assert analysis.bounds is None
    assert analysis.segments == []
    assert analysis.command_count == 0


def test_g54_to_g59_are_tracked_as_modal_wcs():
    analysis = analyze(["G90", "G55", "G1 X10 F100", "G56", "G1 X20"])
    assert analysis.start_wcs == "G55"
    assert analysis.end_wcs == "G56"
    assert [seg.wcs for seg in analysis.segments] == ["G55", "G56"]
    assert "G55" in analysis.wcs_switches
    assert "G56" in analysis.wcs_switches


def test_g59_1_is_unsupported():
    analysis = analyze(["G90", "G59.1", "G1 X10 F100"])
    assert analysis.unsupported_motion is True
    assert any("G59.1" in warning for warning in analysis.warnings)


def test_initial_wcs_is_used_when_program_has_no_wcs_word():
    analysis = analyze(["G90", "G1 X10 F100"], initial_wcs="G55")
    assert analysis.start_wcs == "G55"
    assert analysis.end_wcs == "G55"
    assert analysis.segments[0].wcs == "G55"
