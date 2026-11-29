"""E11: progress mapping from acknowledged G-code lines to path segments."""

from freecad.cnc_control.core.gcode import analyze
from freecad.cnc_control.core.path_progress import PathProgress


def test_progress_reveals_segments_in_source_order():
    progress = PathProgress(
        analyze(["G21 G90", "G0 X1", "G1 Y2 F100", "G0 Z3"])
    )

    assert progress.revealed_count == 0
    assert progress.current_point is None
    assert progress.advance(1) is False  # G21 G90: no motion
    assert progress.advance(2) is True
    assert progress.revealed_count == 1
    assert progress.current_point == (1.0, 0.0, 0.0)
    assert progress.advance(3) is True
    assert progress.revealed_count == 2
    assert progress.current_point == (1.0, 2.0, 0.0)
    assert progress.advance(4) is True
    assert progress.revealed_count == 3
    assert progress.current_point == (1.0, 2.0, 3.0)


def test_progress_ignores_non_motion_repeated_and_out_of_order_lines():
    progress = PathProgress(analyze(["G21 G90", "G0 X1", "G1 X2", "G1 X3"]))

    assert progress.advance(1) is False  # configuration line, no motion
    assert progress.advance(2) is True
    assert progress.revealed_count == 1
    assert progress.advance(1) is False  # out of order
    assert progress.advance(2) is False  # repeated line
    assert progress.advance(3) is True
    assert progress.revealed_count == 2
    assert progress.advance(99) is False
    assert progress.revealed_count == 2


def test_progress_reveals_one_arc_segment_with_its_end_point():
    progress = PathProgress(analyze(["G21 G90 G17", "G0 X0 Y0", "G2 X10 Y0 I5 J0"]))

    assert progress.advance(2) is True  # rapid to the arc start
    assert progress.revealed_count == 1
    assert progress.advance(3) is True  # the arc itself
    assert progress.revealed_count == 2
    assert progress.current_point == (10.0, 0.0, 0.0)


def test_empty_program_has_no_progress():
    progress = PathProgress(analyze(["", "(only a comment)"]))

    assert progress.revealed_count == 0
    assert progress.segment_count == 0
    assert progress.advance(1) is False
