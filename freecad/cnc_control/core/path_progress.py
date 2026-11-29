"""Map acknowledged G-code lines to the analysed toolpath segments.

Pure Python: no FreeCAD and no Qt. The streamer reports the source line that
received an ``ok``; this module turns that into a prefix of the path already
machined, so the 3D overlay never has to guess from controller positions.
"""

from __future__ import annotations

from freecad.cnc_control.core.gcode import GcodeAnalysis, Segment


class PathProgress:
    """Reveal path segments in source order as their lines are acknowledged."""

    def __init__(self, analysis: GcodeAnalysis) -> None:
        self._segments: tuple[Segment, ...] = tuple(analysis.segments)
        self._by_line: dict[int, tuple[int, ...]] = {
            line: tuple(indices) for line, indices in analysis.line_segments.items()
        }
        self._last_line = 0
        self.revealed_count = 0
        self.current_point: tuple[float, float, float] | None = None

    @property
    def segment_count(self) -> int:
        """Total number of analysed motion segments."""
        return len(self._segments)

    def advance(self, line: int) -> bool:
        """Reveal all segments of ``line``; return True if anything changed.

        Lines are acknowledged in source order. Repeated and out-of-order
        reports are ignored so a retransmitted response cannot move the marker
        backwards or reveal a non-contiguous part of the path.
        """
        if line <= self._last_line:
            return False
        self._last_line = line
        indices = self._by_line.get(line)
        if not indices:
            return False
        # Segments are stored in source order, so revealing the last index of
        # this line reveals every earlier segment too (a continuous prefix).
        target = max(indices) + 1
        if target <= self.revealed_count:
            return False
        self.revealed_count = target
        self.current_point = self._segments[target - 1].end
        return True
