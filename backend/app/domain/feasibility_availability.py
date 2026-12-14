"""Synthetic operating-hour unions and containment; no repair or trip verdict."""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from app.domain.feasibility import (
    AvailabilityDay,
    FeasibilityIssue,
    FeasibilitySnapshot,
)
from app.domain.feasibility_schedule import chronological_activities
from app.domain.feasibility_temporal import TemporalValidation, resolve_local_time


@dataclass(frozen=True)
class OperatingWindow:
    """A positive, uniquely resolved half-open UTC interval."""

    start_utc: datetime
    end_utc: datetime


@dataclass(frozen=True)
class AvailabilityWindows:
    day: date
    intervals: tuple[OperatingWindow, ...]
    complete: bool
    unknown_reasons: tuple[
        Literal["current_hours_unknown", "previous_hours_unknown", "unresolved_window"],
        ...,
    ]


@dataclass(frozen=True)
class AvailabilityCheck:
    candidate_id: str
    day: date
    status: Literal["available", "closed", "unknown"]
    windows: AvailabilityWindows


@dataclass(frozen=True)
class AvailabilityValidation:
    checks: tuple[AvailabilityCheck, ...]
    issues: tuple[FeasibilityIssue, ...]
    unresolved_candidate_ids: tuple[str, ...]


def merge_opening_windows(
    windows: tuple[OperatingWindow, ...],
) -> tuple[OperatingWindow, ...]:
    """Union positive UTC windows without filling gaps; O(h log h) time/O(h) space."""
    merged: list[OperatingWindow] = []
    for window in sorted(windows, key=lambda w: (w.start_utc, w.end_utc)):
        if not merged or window.start_utc > merged[-1].end_utc:
            merged.append(window)
        elif window.end_utc > merged[-1].end_utc:
            merged[-1] = OperatingWindow(merged[-1].start_utc, window.end_utc)
    return tuple(merged)


def contains_operating_interval(
    windows: tuple[OperatingWindow, ...], start_utc: datetime, end_utc: datetime
) -> bool:
    """Full containment in a normalized union; O(log h) time/O(1) extra space.

    Reusable for future repair queries; this function neither moves activities
    nor treats unknown portions of the schedule as available.
    """
    if start_utc >= end_utc:
        return False
    index = bisect_right(windows, start_utc, key=lambda w: w.start_utc) - 1
    return index >= 0 and end_utc <= windows[index].end_utc


def normalize_availability(
    day: date, timezone: str, availability: tuple[AvailabilityDay, ...]
) -> AvailabilityWindows:
    """Resolve today's openings plus previous-day carry, then normalize their union.

    Records are M1-validated anchor-date schedules, not recurring weekly rules.
    Known empty means no openings anchored there; a previous overnight opening
    can still cover this day. A negative conclusion requires both anchors known.
    """
    zone = ZoneInfo(timezone)
    records = {record.date: record for record in availability}
    windows: list[OperatingWindow] = []
    reasons: list[
        Literal["current_hours_unknown", "previous_hours_unknown", "unresolved_window"]
    ] = []
    anchors = [day]
    if day > date.min:
        anchors.append(day - timedelta(days=1))
    else:
        reasons.append("previous_hours_unknown")
    for anchor in anchors:
        record = records.get(anchor)
        if record is None or record.status == "unknown":
            reasons.append(
                "current_hours_unknown" if anchor == day else "previous_hours_unknown"
            )
            continue
        for interval in record.intervals:
            if anchor != day and interval.end_minute <= 1440:
                continue  # This previous-day opening cannot reach the target day.
            end_offset, end_minute = divmod(interval.end_minute, 1440)
            try:
                end_day = anchor + timedelta(days=end_offset)
            except OverflowError:
                reasons.append("unresolved_window")
                continue
            hour, minute = divmod(interval.start_minute, 60)
            start = resolve_local_time(anchor, f"{hour:02}:{minute:02}", zone)
            hour, minute = divmod(end_minute, 60)
            end = resolve_local_time(end_day, f"{hour:02}:{minute:02}", zone)
            if isinstance(start, str) or isinstance(end, str) or start >= end:
                reasons.append("unresolved_window")
                continue
            windows.append(OperatingWindow(start, end))
    # Fixed order, no duplicated reasons; do not expose provider/user text.
    unique_reasons = tuple(dict.fromkeys(reasons))
    return AvailabilityWindows(
        day, merge_opening_windows(tuple(windows)), not reasons, unique_reasons
    )


def validate_availability(
    snapshot: FeasibilitySnapshot, temporal: TemporalValidation
) -> AvailabilityValidation:
    """Check resolved activity containment; preserve separate M2 temporal errors."""
    evidence = {candidate.candidate_id: candidate for candidate in snapshot.evidence}
    resolved_ids = {activity.candidate_id for activity in temporal.activities}
    unresolved = tuple(
        activity.candidate_id
        for day in snapshot.proposal.days
        for activity in day.activities
        if activity.candidate_id not in resolved_ids
    )
    checks: list[AvailabilityCheck] = []
    issues: list[FeasibilityIssue] = []
    for activity in chronological_activities(temporal.activities):
        candidate = evidence.get(activity.candidate_id)
        windows = normalize_availability(
            activity.day,
            snapshot.trip.timezone,
            candidate.availability if candidate is not None else (),
        )
        status: Literal["available", "closed", "unknown"]
        if contains_operating_interval(
            windows.intervals, activity.start_utc, activity.end_utc
        ):
            status = "available"
        elif windows.complete:
            status = "closed"
            issues.append(
                FeasibilityIssue(
                    code="PLACE_CLOSED",
                    category="hours",
                    severity="error",
                    day=activity.day,
                    candidate_ids=(activity.candidate_id,),
                    message="Activity does not fit wholly within known hours.",
                )
            )
        else:
            status = "unknown"
            issues.append(
                FeasibilityIssue(
                    code="HOURS_UNKNOWN",
                    category="hours",
                    severity="warning",
                    day=activity.day,
                    candidate_ids=(activity.candidate_id,),
                    message="Incomplete hours cannot verify this activity.",
                )
            )
        checks.append(
            AvailabilityCheck(activity.candidate_id, activity.day, status, windows)
        )
    return AvailabilityValidation(tuple(checks), tuple(issues), unresolved)
