"""Timing and modal state for post-processed G-code.

The virtual controller and the panel use this module so the displayed total
time, the active parameters and the pace of the fake machine agree. The model
is deliberately simple: feed and rapid moves use distance / rate, arcs use
their real arc length, and ``G4`` dwells are added as-is. Acceleration, feed
overrides and machine-specific interpolation are not modelled.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from freecad.cnc_control.core.gcode import (
    _PLANE_AXES,
    _arc_geometry,
    _linear_target,
    _strip_comments,
    _words,
)

DEFAULT_RAPID_MM_MIN = 500.0  # matches the fake GRBL's $110-$112 settings
DEFAULT_SAMPLE_INTERVAL = 0.02  # 50 interpolated position updates per second


def format_duration(seconds: float) -> str:
    """Format a duration as ``H:MM:SS`` (tenths under 10 s) for the panel."""
    value = max(seconds, 0.0)
    if value < 10.0:
        # Keep short programs readable: rounding 0.6 s to 1 s would hide
        # progress and break elapsed + remaining == total in the display.
        return f"0:00:{value:04.1f}"
    total = round(value)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}"


@dataclass(frozen=True)
class ModalState:
    """Active G-code modal values after one line, in millimetres."""

    motion: str = "G0"
    units: str = "mm"
    distance: str = "absolute"
    plane: int = 17
    feed: float | None = None
    spindle: float | None = None
    tool: int | None = None
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)

    def label(self) -> str:
        """Compact text for the panel's active-parameter display."""
        feed = "-" if self.feed is None else f"{self.feed:.0f}"
        spindle = "-" if self.spindle is None else f"{self.spindle:.0f}"
        tool = "-" if self.tool is None else str(self.tool)
        plane = {17: "XY", 18: "ZX", 19: "YZ"}.get(self.plane, str(self.plane))
        return (
            f"{self.motion} | {self.units} | {self.distance} | {plane} | "
            f"F{feed} | S{spindle} | T{tool}"
        )


@dataclass(frozen=True)
class FeedMove:
    """One interpolated move with its simulated duration."""

    start: tuple[float, float, float]
    end: tuple[float, float, float]
    duration: float


@dataclass(frozen=True)
class TimedLine:
    """Duration and modal state associated with one source line."""

    number: int
    seconds: float
    state: ModalState
    elapsed_before: float


@dataclass
class JobEstimate:
    """Total simulated duration and per-line states of one program."""

    total_seconds: float
    lines: list[TimedLine]
    rapid_mm_min: float


class JobClock:
    """Walk lines in order, returning each simulated duration."""

    def __init__(
        self,
        rapid_mm_min: float = DEFAULT_RAPID_MM_MIN,
        minimum: float = 0.0,
        sample_interval: float = DEFAULT_SAMPLE_INTERVAL,
    ) -> None:
        self.rapid = rapid_mm_min
        self.minimum = minimum
        self.sample_interval = sample_interval
        self.state = ModalState()
        self.last_move: FeedMove | None = None
        self.elapsed = 0.0

    def reset(self) -> None:
        """Return to GRBL's post-reset modal state and clear pending motion."""
        self.state = ModalState()
        self.last_move = None
        self.elapsed = 0.0

    @staticmethod
    def _as_text(data: bytes | str) -> str:
        return data.decode(errors="replace") if isinstance(data, bytes) else str(data)

    def seconds_for(self, data: bytes | str) -> float:
        """Return the simulated duration of one G-code line."""
        code, _operation = _strip_comments(self._as_text(data))
        g_codes, words = _words(code)
        self.last_move = None

        state = self.state
        motion = state.motion
        units = state.units
        distance = state.distance
        plane = state.plane
        scale = 25.4 if units == "in" else 1.0
        for value in g_codes:
            integer = int(value) if value.is_integer() else None
            if integer in (0, 1, 2, 3):
                motion = f"G{integer}"
            elif integer == 20:
                units, scale = "in", 25.4
            elif integer == 21:
                units, scale = "mm", 1.0
            elif integer == 90:
                distance = "absolute"
            elif integer == 91:
                distance = "relative"
            elif integer in _PLANE_AXES:
                plane = integer

        feed = words["F"] * scale if "F" in words else state.feed
        spindle = words.get("S", state.spindle)
        tool = int(words["T"]) if "T" in words else state.tool
        axes = {
            letter: value * scale
            for letter, value in words.items()
            if letter in "XYZIJKR"
        }
        start = state.position
        target = _linear_target(start, axes, distance == "absolute")

        length = 0.0
        # Full circles are written with centre offsets only ("G2 I5 J0") and
        # have no endpoint word; they still take time and must be paced.
        has_arc_centre = motion in ("G2", "G3") and any(
            letter in axes for letter in "IJK"
        )
        if any(letter in axes for letter in "XYZ") or has_arc_centre:
            length = self._motion_length(start, target, axes, motion, plane)

        seconds = self.minimum
        if length > 0:
            rate = self.rapid if motion == "G0" else (feed or self.rapid)
            if rate > 0:
                seconds = max(self.minimum, length / rate * 60.0)
                self.last_move = FeedMove(start, target, seconds)
        elif 4 in {int(value) for value in g_codes if value.is_integer()}:
            dwell = words.get("P")
            if dwell is None and "S" in words:
                dwell = words["S"] / 1000.0
            if dwell is not None:
                seconds = max(self.minimum, dwell)

        self.state = ModalState(
            motion=motion,
            units=units,
            distance=distance,
            plane=plane,
            feed=feed,
            spindle=spindle,
            tool=tool,
            position=target,
        )
        self.elapsed += seconds
        return seconds

    def _motion_length(
        self,
        start: tuple[float, float, float],
        end: tuple[float, float, float],
        axes: dict[str, float],
        motion: str,
        plane: int,
    ) -> float:
        if motion not in ("G2", "G3"):
            return math.dist(start, end)
        geometry = _arc_geometry(start, end, axes, plane, motion == "G2")
        if geometry is None:
            return math.dist(start, end)
        first, second = _PLANE_AXES[plane]
        normal = 3 - first - second
        off_plane = abs(end[normal] - start[normal])
        return math.hypot(geometry.radius * abs(geometry.sweep), off_plane)

    def take_move(self) -> FeedMove | None:
        """Return and clear the motion recorded by the last line."""
        move, self.last_move = self.last_move, None
        return move

    def slices(self, move: FeedMove):
        """Yield ``(delay, position)`` samples covering one complete move."""
        count = max(1, math.ceil(move.duration / self.sample_interval))
        delay = move.duration / count
        for index in range(1, count + 1):
            fraction = index / count
            position = tuple(
                beginning + (ending - beginning) * fraction
                for beginning, ending in zip(move.start, move.end)
            )
            yield delay, position


def estimate_program(
    lines: Iterable[str],
    rapid_mm_min: float = DEFAULT_RAPID_MM_MIN,
    minimum: float = 0.0,
) -> JobEstimate:
    """Estimate one program with the same clock used by the fake controller."""
    clock = JobClock(rapid_mm_min=rapid_mm_min, minimum=minimum)
    timed: list[TimedLine] = []
    for number, line in enumerate(lines, start=1):
        elapsed_before = clock.elapsed
        seconds = clock.seconds_for(line)
        timed.append(TimedLine(number, seconds, clock.state, elapsed_before))
    return JobEstimate(sum(item.seconds for item in timed), timed, rapid_mm_min)
