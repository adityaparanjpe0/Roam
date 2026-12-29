"""Evaluate a reconciled saved schedule without generation, I/O, or repair."""

from dataclasses import dataclass
from datetime import date, datetime
from itertools import pairwise
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from app.domain.feasibility import BudgetSummary, IssueCode, IssueDetails
from app.domain.feasibility_availability import (
    AvailabilityWindows,
    contains_operating_interval,
    normalize_availability,
)
from app.domain.feasibility_budget import budget_overrun, group_cost_minor
from app.domain.feasibility_schedule import validate_schedule
from app.domain.feasibility_temporal import ResolvedActivity
from app.domain.feasibility_travel import travel_gap_details
from app.domain.manual_evidence import ReconciledSchedule
from app.domain.manual_schedule import (
    ManualSchedule,
    ManualScheduleError,
    ScheduledActivity,
)


@dataclass(frozen=True)
class ManualIssue:
    code: IssueCode
    severity: Literal["error", "warning"]
    day: date | None
    activity_ids: tuple[UUID, ...]
    details: IssueDetails = IssueDetails()
    # Keep the evidence behind an hours warning for scoped acknowledgement.
    hours: AvailabilityWindows | None = None


@dataclass(frozen=True)
class ManualFeasibility:
    issues: tuple[ManualIssue, ...]
    budget: BudgetSummary
    # A subset of confirmed_group_minor for budget math, not provider confirmation.
    user_group_minor: int

    @property
    def has_conflicts(self) -> bool:
        return any(issue.severity == "error" for issue in self.issues)


def _local_clock(instant: datetime, day: date, zone: ZoneInfo) -> str:
    if instant.utcoffset() is None:
        raise ManualScheduleError("INVALID_LOCAL_TIME")
    local = instant.astimezone(zone)
    if local.date() != day or local.second or local.microsecond:
        raise ManualScheduleError("INVALID_LOCAL_TIME")
    return f"{local.hour:02}:{local.minute:02}"


def _resolve_stop(
    schedule: ManualSchedule, day: date, stop: ScheduledActivity, zone: ZoneInfo
) -> ResolvedActivity:
    start, end = schedule.resolve_interval(
        day,
        _local_clock(stop.starts_at, day, zone),
        _local_clock(stop.ends_at, day, zone),
    )
    return ResolvedActivity(str(stop.id), day, start, end)


def _budget(
    schedule: ManualSchedule,
) -> tuple[BudgetSummary, int, tuple[ManualIssue, ...]]:
    confirmed = estimated = user = 0
    unknown_ids: list[UUID] = []
    estimated_ids: list[UUID] = []
    fixed_ids: list[UUID] = []
    positive_estimates: list[UUID] = []
    trip = schedule.trip
    for day in schedule.days:
        for stop in day.activities:
            cost = stop.cost
            amount = group_cost_minor(
                cost.amount_minor, cost.basis, trip.traveler_count
            )
            if amount is None or cost.certainty == "unknown":
                unknown_ids.append(stop.id)
            elif cost.certainty == "estimated":
                estimated += amount
                estimated_ids.append(stop.id)
                if amount > 0:
                    positive_estimates.append(stop.id)
            else:
                confirmed += amount
                if cost.certainty == "user":
                    user += amount
                if amount > 0:
                    fixed_ids.append(stop.id)
    summary = BudgetSummary(
        trip.currency,
        group_cost_minor(
            trip.budget_per_person_minor, "per_person", trip.traveler_count
        ),
        confirmed,
        estimated,
        len(unknown_ids),
    )
    issues: list[ManualIssue] = []
    excess = budget_overrun(summary)
    if excess is not None:
        code, amount_over = excess
        contributors = (
            fixed_ids if code == "BUDGET_EXCEEDED" else fixed_ids + positive_estimates
        )
        issues.append(
            ManualIssue(
                code,
                "error",
                None,
                tuple(contributors),
                IssueDetails(
                    confirmed_minor=confirmed,
                    estimated_minor=estimated,
                    budget_minor=summary.group_budget_minor,
                    excess_minor=amount_over,
                ),
            )
        )
    if summary.group_budget_minor is None:
        issues.append(ManualIssue("BUDGET_UNKNOWN", "warning", None, ()))
    if unknown_ids:
        issues.append(ManualIssue("COST_UNKNOWN", "warning", None, tuple(unknown_ids)))
    if estimated_ids:
        issues.append(
            ManualIssue("COST_ESTIMATED", "warning", None, tuple(estimated_ids))
        )
    return summary, user, tuple(issues)


def evaluate_manual_schedule(projected: ReconciledSchedule) -> ManualFeasibility:
    """Validate all saved days, including empty ones, using projected evidence only."""
    schedule = projected.schedule
    zone = ZoneInfo(schedule.trip.timezone)
    evidence = {row.activity_id: row for row in projected.evidence}
    issues: list[ManualIssue] = []
    for day in schedule.days:
        resolved: dict[UUID, ResolvedActivity] = {}
        for stop in day.activities:
            try:
                interval = _resolve_stop(schedule, day.date, stop, zone)
            except ManualScheduleError as error:
                code = error.code
                if code not in (
                    "INVALID_LOCAL_TIME",
                    "INVALID_TIME_RANGE",
                    "OUTSIDE_DAILY_WINDOW",
                ):
                    raise
                issues.append(ManualIssue(code, "error", day.date, (stop.id,)))
                continue
            resolved[stop.id] = interval
            windows = normalize_availability(
                day.date,
                schedule.trip.timezone,
                tuple(fact.availability for fact in evidence[stop.id].hours),
            )
            if contains_operating_interval(
                windows.intervals, interval.start_utc, interval.end_utc
            ):
                continue
            if windows.complete:
                issues.append(
                    ManualIssue("PLACE_CLOSED", "error", day.date, (stop.id,))
                )
            else:
                issues.append(
                    ManualIssue(
                        "HOURS_UNKNOWN", "warning", day.date, (stop.id,), hours=windows
                    )
                )

        # M4 derives order from the start instant and stable ID, not from end time.
        ordering = tuple(
            (interval.start_utc, ident) for ident, interval in resolved.items()
        )
        if ordering != tuple(sorted(ordering)):
            raise ManualScheduleError("INVALID_ACTIVITY_ORDER")
        overlaps = validate_schedule(tuple(resolved.values()))
        overlapping_ids: set[UUID] = set()
        for issue in overlaps:
            ids = tuple(UUID(ident) for ident in issue.candidate_ids)
            overlapping_ids.update(ids)
            issues.append(
                ManualIssue(issue.code, "error", day.date, ids, issue.details)
            )
        for origin, destination in pairwise(day.activities):
            ids = (origin.id, destination.id)
            if any(ident not in resolved or ident in overlapping_ids for ident in ids):
                continue
            incoming = evidence[destination.id].incoming_travel
            if incoming is None or incoming.previous_activity_id != origin.id:
                raise ManualScheduleError("INVALID_EVIDENCE")
            details = travel_gap_details(
                resolved[origin.id],
                resolved[destination.id],
                schedule.policy,
                incoming.duration_seconds,
            )
            gap = details.actual_seconds
            assert gap is not None
            # The buffer is a known lower bound even if the full duration is unknown.
            if details.shortfall_seconds or gap < schedule.policy.travel_buffer_seconds:
                issues.append(
                    ManualIssue(
                        "INSUFFICIENT_TRAVEL_TIME", "error", day.date, ids, details
                    )
                )
            elif incoming.duration_seconds is None:
                issues.append(
                    ManualIssue("ROUTE_UNVERIFIED", "warning", day.date, ids, details)
                )
    budget, user_total, budget_issues = _budget(schedule)
    return ManualFeasibility(tuple(issues) + budget_issues, budget, user_total)
