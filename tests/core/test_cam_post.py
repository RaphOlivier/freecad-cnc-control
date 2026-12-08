"""Pure-Python GRBL post-processing of fabricated CAM operations."""

from freecad.cnc_control.core.cam_post import (
    CamCommand,
    CamOperation,
    command_from_line,
    post_process,
    safe_operation_name,
)
from freecad.cnc_control.core.gcode import analyze
from freecad.cnc_control.core.preflight import MachineLimits, check_job


def test_operation_markers_and_motion_lines():
    operations = [
        CamOperation(
            "Roughing",
            [
                CamCommand("G0", {"X": 1, "Y": 2}),
                CamCommand("G1", {"Z": -2, "F": 100}),
                CamCommand("M3", {"S": 1000}),
            ],
        )
    ]

    result = post_process(operations)

    assert result.lines == [
        "(CNC Control GRBL program)",
        "G21",
        "G90",
        "(OP: Roughing)",
        "G0X1Y2",
        "G1Z-2F100",
        "M3S1000",
        "M5",
        "M9",
    ]
    assert result.operations == ["Roughing"]
    assert result.warnings == []
    analysis = analyze(result.lines)
    assert analysis.operations == ["Roughing"]
    assert analysis.unsupported_motion is False


def test_preflight_accepts_a_post_processed_program():
    operations = [
        CamOperation(
            "Pocket",
            [
                CamCommand("G0", {"X": 5, "Y": 5}),
                CamCommand("G1", {"X": 10, "F": 200}),
            ],
        )
    ]
    result = post_process(operations)

    analysis = analyze(result.lines)
    limits = MachineLimits((100.0, 100.0, 100.0))
    report = check_job(analysis, limits, work_offset=(0.0, 0.0, 0.0))

    assert report.accepted is True
    assert report.requires_confirmation is True
    assert "Pocket" in report.as_dict()["operations"]


def test_unsafe_codes_are_skipped_with_warnings():
    operations = [
        CamOperation(
            "Op",
            [
                CamCommand("G28", {}),
                CamCommand("G38.2", {"Z": -5}),
                CamCommand("M6", {"T": 1}),
                CamCommand("G10", {"X": 1}),
                CamCommand("G92", {"X": 0}),
                CamCommand("G1", {"X": 1, "F": 100}),
            ],
        )
    ]

    result = post_process(operations)

    assert "G1X1F100" in result.lines
    assert result.lines[-2:] == ["M5", "M9"]
    assert len(result.warnings) == 5
    assert all("skipped" in warning for warning in result.warnings)
    assert not any("G28" in line or "G38" in line for line in result.lines)
    assert analyze(result.lines).unsupported_motion is False


def test_inch_values_are_converted_to_millimetres():
    operations = [
        CamOperation(
            "Inch",
            [
                CamCommand("G20", {}),
                CamCommand("G1", {"X": 1, "F": 10}),
                CamCommand("G21", {}),
                CamCommand("G1", {"X": 1}),
            ],
        )
    ]

    result = post_process(operations)

    assert "G20" not in result.lines
    assert "G1X25.4F254" in result.lines
    assert "G1X1" in result.lines
    assert result.lines[-2:] == ["M5", "M9"]


def test_operation_names_are_safe_ascii_comments():
    assert safe_operation_name("Pocket ($) ?\n") == "Pocket"
    assert safe_operation_name("!!!") == "Operation"

    result = post_process([CamOperation("A/B: C", [])])

    assert result.lines[-3] == "(OP: A/B: C)"
    assert result.lines[-2:] == ["M5", "M9"]


def test_command_from_line_parses_words_and_ignores_comments():
    assert command_from_line("G1 X2 Y-3 F100 (note)") == CamCommand(
        "G1", {"X": 2.0, "Y": -3.0, "F": 100.0}
    )
    assert command_from_line("(only a comment)") is None


def _post_lines(*commands):
    from freecad.cnc_control.core.cam_post import CamOperation, post_process

    return post_process(
        [CamOperation("t", list(commands))], header=False, footer=False
    ).lines[1:]


def test_numbers_never_use_exponent_notation_which_grbl_rejects():
    lines = _post_lines(
        CamCommand("G1", {"X": 1_000_000.0, "Y": 0.00001, "F": 800}),
        CamCommand("M3", {"S": 1_000_000}),
    )
    assert lines == ["G1X1000000Y0F800", "M3S1000000"]
    assert not any("e" in line.lower() for line in lines)


def test_coordinates_keep_0_1_micrometre_precision_on_long_travel():
    assert _post_lines(CamCommand("G1", {"X": 1234.5678})) == ["G1X1234.5678"]
    assert _post_lines(CamCommand("G0", {"X": 123456.789})) == ["G0X123456.789"]


def test_negative_zero_is_written_as_zero():
    assert _post_lines(CamCommand("G1", {"Z": -0.0, "Y": -0.00004})) == ["G1Y0Z0"]


def test_inch_values_are_still_converted_exactly():
    lines = _post_lines(CamCommand("G20", {}), CamCommand("G1", {"X": 1.0, "F": 10.0}))
    assert lines == ["G1X25.4F254"]


def test_footer_adds_spindle_and_coolant_stop_once():
    operations = [CamOperation("Cut", [CamCommand("M3", {"S": 1000}), CamCommand("G1", {"X": 1, "F": 100})])]
    result = post_process(operations)
    assert result.lines[-2:] == ["M5", "M9"]

    already_safe = [CamOperation("Cut", [CamCommand("M5", {}), CamCommand("M9", {})])]
    result2 = post_process(already_safe, header=False)
    assert result2.lines.count("M5") == 1
    assert result2.lines.count("M9") == 1

    no_footer = post_process(operations, footer=False)
    assert "M5" not in no_footer.lines
    assert "M9" not in no_footer.lines


def test_footer_is_inserted_before_program_end():
    operations = [CamOperation("Cut", [CamCommand("M3", {"S": 1000}), CamCommand("M2", {})])]
    result = post_process(operations, header=False)
    assert result.lines[-3:] == ["M5", "M9", "M2"]
