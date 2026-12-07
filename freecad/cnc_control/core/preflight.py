"""Pre-job safety checks for GRBL programs.

Pure Python: no FreeCAD, no Qt. The checks use the machine travel reported by
``$$`` ($130/$131/$132), the current work offset from the status report, and
the G-code analysis from core/gcode.py.

Program coordinates are shifted by the work offset before being compared with
machine travel. If the controller does not report WCO or WPos/MPos, the check
refuses the job rather than guessing.

A preflight result never starts a job: the GUI must ask for explicit
confirmation and may offer GRBL check mode ($C) first.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from freecad.cnc_control.core.gcode import (
    GRBL_MAX_LINE_CHARS,
    GcodeAnalysis,
    sanitize_line,
)

_MAX_TRAVEL_CODES = ("130", "131", "132")
_TOLERANCE_MM = 1e-6
_FORBIDDEN_LINE_CHARS = frozenset("$!~?")


@dataclass(frozen=True)
class MachineLimits:
    """Maximum travel per axis, in millimetres, from GRBL settings."""

    travel: tuple[float, float, float]
    soft_limits_enabled: bool = False
    homing_enabled: bool = False  # $22: machine position is referenced

    @classmethod
    def from_settings(cls, settings: dict[str, float]) -> MachineLimits | None:
        """Build limits from ``$$`` values; None when an axis is missing."""
        values = []
        for code in _MAX_TRAVEL_CODES:
            value = settings.get(code)
            if value is None:
                return None
            try:
                number = float(value)
            except (TypeError, ValueError):
                return None
            if number <= 0:
                return None
            values.append(number)
        return cls(
            tuple(values),
            float(settings.get("20", 0.0)) != 0.0,
            float(settings.get("22", 0.0)) != 0.0,
        )

    def as_dict(self) -> dict[str, object]:
        """JSON-ready summary for worker events."""
        return {
            "travel": list(self.travel),
            "soft_limits_enabled": self.soft_limits_enabled,
            "homing_enabled": self.homing_enabled,
        }


@dataclass
class PreflightResult:
    """Outcome of a pre-job check; accepted does not mean confirmed."""

    accepted: bool
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    requires_confirmation: bool = False
    suggest_check_mode: bool = False
    analysis: GcodeAnalysis | None = None
    limits: MachineLimits | None = None
    work_offset: tuple[float, float, float] | None = None

    def as_dict(self) -> dict[str, object]:
        """JSON-ready summary, without the full segment list."""
        bounds = self.analysis.bounds if self.analysis is not None else None
        return {
            "accepted": self.accepted,
            "reasons": list(self.reasons),
            "warnings": list(self.warnings),
            "requires_confirmation": self.requires_confirmation,
            "suggest_check_mode": self.suggest_check_mode,
            "bounds": bounds.as_dict() if bounds is not None else None,
            "segments": len(self.analysis.segments) if self.analysis else 0,
            "operations": list(self.analysis.operations) if self.analysis else [],
            "limits": self.limits.as_dict() if self.limits is not None else None,
            "work_offset": list(self.work_offset) if self.work_offset is not None else None,
        }


def validate_job_lines(lines: Iterable[str], clean: bool = False) -> list[str]:
    """Refuse lines that could bypass preflight or inject real-time bytes.

    GRBL interprets ``$`` commands and single real-time bytes anywhere in the
    incoming stream, including inside a job line. Such lines must never reach
    the character-counting streamer. Length is checked against the text that
    will actually be sent: sanitised text when ``clean`` is enabled, raw text
    otherwise.
    """
    reasons: list[str] = []
    for number, line in enumerate(lines, start=1):
        if not isinstance(line, str):
            reasons.append(f"line {number}: not a text line")
            continue
        if any(ord(char) < 0x20 or ord(char) > 0x7E for char in line):
            reasons.append(f"line {number}: control or non-ASCII byte")
            continue
        forbidden = sorted(_FORBIDDEN_LINE_CHARS.intersection(line))
        if forbidden:
            reasons.append(
                f"line {number}: forbidden command byte(s) {''.join(forbidden)}"
            )
            continue
        useful = sanitize_line(line)
        if len(useful) > GRBL_MAX_LINE_CHARS:
            reasons.append(
                f"line {number}: longer than {GRBL_MAX_LINE_CHARS} characters"
                " (GRBL error:11)"
            )
            continue
        if not clean and len(line) + 1 > 127:
            reasons.append(
                f"line {number}: too long for the serial buffer"
            )
    return reasons


def _offset_for_wcs(
    wcs: str,
    work_offset: tuple[float, float, float] | None,
    wcs_offsets: dict[str, tuple[float, float, float]] | None,
) -> tuple[float, float, float] | None:
    if wcs_offsets is not None:
        return wcs_offsets.get(wcs)
    # Legacy path: a single reported offset is only known to match G54.
    if wcs == "G54":
        return work_offset
    return None


def _check_extent(
    reasons: list[str],
    label: str,
    minimum: float,
    maximum: float,
    travel: float,
    homed: bool,
    axis: str,
) -> None:
    if homed:
        if minimum < -travel - _TOLERANCE_MM or maximum > _TOLERANCE_MM:
            reasons.append(
                f"{axis} machine position {minimum:.3f}..{maximum:.3f} mm "
                f"is outside the homed range -{travel:.3f}..0 mm{label}"
            )
    else:
        extent = max(abs(minimum), abs(maximum))
        if extent > travel + _TOLERANCE_MM:
            reasons.append(
                f"{axis} travel {extent:.3f} mm exceeds {travel:.3f} mm{label}"
            )


def check_job(
    analysis: GcodeAnalysis,
    limits: MachineLimits | None,
    require_confirmation: bool = True,
    work_offset: tuple[float, float, float] | None = None,
    wcs_offsets: dict[str, tuple[float, float, float]] | None = None,
) -> PreflightResult:
    """Refuse unsafe programs; never authorise a real run by itself."""
    reasons: list[str] = []
    warnings = list(analysis.warnings)

    if analysis.bounds is None:
        reasons.append("the program contains no analysed motion")
    if analysis.unsupported_motion:
        reasons.append("the program contains unanalysed motion-changing commands")
    if limits is None:
        reasons.append("machine travel is unavailable ($$ $130..$132)")

    # Determine which offsets we need.
    needed_wcs = sorted({seg.wcs for seg in analysis.segments} or {analysis.start_wcs})
    missing_wcs = [
        name for name in needed_wcs
        if _offset_for_wcs(name, work_offset, wcs_offsets) is None
    ]
    if missing_wcs:
        if wcs_offsets is None and any(name != "G54" for name in missing_wcs):
            reasons.append(
                "work offset is unavailable for "
                + ", ".join(missing_wcs)
                + " (read $# offsets before using non-G54 work systems)"
            )
        else:
            reasons.append(
                "work offset is unavailable for " + ", ".join(missing_wcs)
            )

    if analysis.segments and limits is not None and not missing_wcs:
        # Check each segment's extent in machine space using its own WCS offset.
        by_wcs: dict[str, list] = {}
        for seg in analysis.segments:
            by_wcs.setdefault(seg.wcs, []).append(seg)
        for wcs_name in sorted(by_wcs):
            offset = _offset_for_wcs(wcs_name, work_offset, wcs_offsets)
            assert offset is not None
            label = f" in {wcs_name}" if len(by_wcs) > 1 or wcs_name != "G54" else ""
            mins = [float("inf")] * 3
            maxs = [float("-inf")] * 3
            for seg in by_wcs[wcs_name]:
                for point in seg.points:
                    for i, value in enumerate(point):
                        mins[i] = min(mins[i], value)
                        maxs[i] = max(maxs[i], value)
            for index, axis in enumerate("XYZ"):
                minimum = mins[index] + offset[index]
                maximum = maxs[index] + offset[index]
                _check_extent(reasons, label, minimum, maximum,
                              limits.travel[index], limits.homing_enabled, axis)
        if not limits.homing_enabled:
            warnings.append(
                "homing is disabled ($22=0): the machine position is not "
                "referenced, so the travel check is only approximate"
            )

    accepted = not reasons
    reported_offset = work_offset
    if wcs_offsets:
        reported_offset = wcs_offsets.get(analysis.start_wcs, work_offset)
    return PreflightResult(
        accepted=accepted,
        reasons=reasons,
        warnings=warnings,
        requires_confirmation=accepted and require_confirmation,
        suggest_check_mode=accepted,
        analysis=analysis,
        limits=limits,
        work_offset=reported_offset,
    )
