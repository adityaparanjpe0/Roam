"""Pure temporal checks on M1-prepared snapshots; no overlap or overall verdict.

PR #15/M1 own schema, date coverage/order and reference validation. This module
resolves accepted minute clocks, checks elapsed duration and local daily bounds,
and guards trip-day containment. Direct dataclass construction is not validation.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from app.domain.feasibility import (
    FeasibilityIssue,
    FeasibilityPolicy,
    FeasibilitySnapshot,
    IssueCode,
    IssueDetails,
)


@dataclass(frozen=True)
class ResolvedActivity:
    """A positive, uniquely resolved interval; policy issues can still exist."""

    candidate_id: str
    day: date
    start_utc: datetime
    end_utc: datetime

    @property
    def duration_seconds(self) -> int:
        return (self.end_utc - self.start_utc) // timedelta(seconds=1)


@dataclass(frozen=True)
class TemporalValidation:
    """Temporal evidence only; empty issues do not establish trip feasibility.

    Intervals with valid instants remain available despite duration/daily-policy
    conflicts so later independent checks can report their own discoverable issues.
    Unresolvable, nonpositive or out-of-trip intervals are omitted.
    """

    activities: tuple[ResolvedActivity, ...]
    issues: tuple[FeasibilityIssue, ...]


LocalTimeProblem = Literal["nonexistent", "ambiguous", "out_of_range"]
DurationProblem = Literal["nonpositive", "too_short", "too_long"]


def duration_problem(
    seconds: float, policy: FeasibilityPolicy
) -> DurationProblem | None:
    if seconds <= 0:
        return "nonpositive"
    if seconds < policy.min_activity_seconds:
        return "too_short"
    if seconds > policy.max_activity_seconds:
        return "too_long"
    return None


def within_daily_window(start: str, end: str, policy: FeasibilityPolicy) -> bool:
    start_minute = int(start[:2]) * 60 + int(start[3:])
    end_minute = int(end[:2]) * 60 + int(end[3:])
    return (
        policy.daily_start_minute <= start_minute
        and end_minute <= policy.daily_end_minute
    )


def resolve_local_time(
    day: date, clock: str, zone: ZoneInfo
) -> datetime | LocalTimeProblem:
    """Resolve a validated HH:MM clock uniquely, shared by activity/hour checks."""
    # Syntax/range checks belong to the caller's validated input contract.
    hour, minute = (int(part) for part in clock.split(":"))
    instants: set[datetime] = set()
    for fold in (0, 1):
        local = datetime(
            day.year, day.month, day.day, hour, minute, tzinfo=zone, fold=fold
        )
        try:
            utc = local.astimezone(UTC)
            back = utc.astimezone(zone)
        except OverflowError:
            # Some valid calendar endpoints cannot be represented after UTC shift.
            return "out_of_range"
        if (back.date(), back.hour, back.minute, back.second) == (day, hour, minute, 0):
            instants.add(utc)
    if not instants:
        return "nonexistent"
    if len(instants) > 1:
        return "ambiguous"
    return instants.pop()


def _issue(
    code: IssueCode,
    day: date,
    candidate_ids: tuple[str, ...],
    message: str,
    *,
    actual_seconds: int | None = None,
    required_seconds: int | None = None,
) -> FeasibilityIssue:
    return FeasibilityIssue(
        code=code,
        category="temporal",
        severity="error",
        day=day,
        candidate_ids=candidate_ids,
        message=message,
        details=IssueDetails(
            actual_seconds=actual_seconds, required_seconds=required_seconds
        ),
    )


def validate_temporal(snapshot: FeasibilitySnapshot) -> TemporalValidation:
    """Visit each activity once; O(d+n) time and O(n) result space.

    Preconditions: snapshot came from prepare_feasibility; its timezone/policy and
    proposal clocks are valid contracts. The function preserves input traversal
    order and returns frozen UTC intervals/issues without modifying the snapshot.
    No host clock, server timezone, external evidence or provider is consulted.
    """
    zone = ZoneInfo(snapshot.trip.timezone)
    policy = snapshot.policy
    issues: list[FeasibilityIssue] = []
    activities: list[ResolvedActivity] = []
    for day in snapshot.proposal.days:
        if not snapshot.trip.start_date <= day.date <= snapshot.trip.end_date:
            issues.append(
                _issue(
                    "OUTSIDE_TRIP_DATES",
                    day.date,
                    tuple(a.candidate_id for a in day.activities),
                    "Activity day is outside the inclusive trip dates.",
                )
            )
            continue
        for activity in day.activities:
            ids = (activity.candidate_id,)
            # Daily policy bounds are wall-clock predicates, not guessed instants.
            if not within_daily_window(activity.start_time, activity.end_time, policy):
                issues.append(
                    _issue(
                        "OUTSIDE_DAILY_WINDOW",
                        day.date,
                        ids,
                        "Activity must fit within the destination-local daily window.",
                    )
                )
            start = resolve_local_time(day.date, activity.start_time, zone)
            end = resolve_local_time(day.date, activity.end_time, zone)
            for field, instant in (("Start", start), ("End", end)):
                if isinstance(instant, str):
                    messages: dict[LocalTimeProblem, str] = {
                        "nonexistent": (
                            "time does not exist in the destination timezone."
                        ),
                        "ambiguous": (
                            "time is ambiguous; the proposal has no offset or fold."
                        ),
                        "out_of_range": "time cannot be represented as a UTC instant.",
                    }
                    issues.append(
                        _issue(
                            "INVALID_LOCAL_TIME",
                            day.date,
                            ids,
                            f"{field} {messages[instant]}",
                        )
                    )
            if isinstance(start, str) or isinstance(end, str):
                continue
            interval = ResolvedActivity(activity.candidate_id, day.date, start, end)
            duration = interval.duration_seconds
            problem = duration_problem(duration, policy)
            if problem == "nonpositive":
                issues.append(
                    _issue(
                        "INVALID_TIME_RANGE",
                        day.date,
                        ids,
                        "Activity must have positive same-day duration; "
                        "overnight activities are unsupported.",
                        actual_seconds=duration,
                    )
                )
                continue
            if problem == "too_short":
                issues.append(
                    _issue(
                        "INVALID_TIME_RANGE",
                        day.date,
                        ids,
                        "Elapsed activity duration is below the policy minimum.",
                        actual_seconds=duration,
                        required_seconds=policy.min_activity_seconds,
                    )
                )
            elif problem == "too_long":
                issues.append(
                    _issue(
                        "INVALID_TIME_RANGE",
                        day.date,
                        ids,
                        "Elapsed activity duration exceeds the policy maximum.",
                        actual_seconds=duration,
                        required_seconds=policy.max_activity_seconds,
                    )
                )
            activities.append(interval)
    return TemporalValidation(tuple(activities), tuple(issues))
