"""Offline directed route checks; no provider calls, repair or trip certification."""

from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from typing import Literal

from app.domain.feasibility import (
    FeasibilityIssue,
    FeasibilityPolicy,
    FeasibilitySnapshot,
    IssueDetails,
    ReviewedTravel,
)
from app.domain.feasibility_schedule import chronological_activities, validate_schedule
from app.domain.feasibility_temporal import ResolvedActivity, TemporalValidation
from app.domain.routing import RouteEstimate, TravelMode

TravelLegStatus = Literal[
    "satisfied",
    "insufficient",
    "missing_location",
    "missing_route",
    "unavailable",
    "skipped_overlap",
]


@dataclass(frozen=True)
class TravelLeg:
    day: date
    candidate_ids: tuple[str, str]
    status: TravelLegStatus
    # actual_seconds is the available UTC gap; required_seconds includes buffer.
    details: IssueDetails


@dataclass(frozen=True)
class TravelValidation:
    legs: tuple[TravelLeg, ...]
    issues: tuple[FeasibilityIssue, ...]
    # Missing resolved times make chronological adjacency unsafe for these days.
    unresolved_days: tuple[date, ...]


def travel_gap_details(
    origin: ResolvedActivity,
    destination: ResolvedActivity,
    policy: FeasibilityPolicy,
    duration_seconds: int | None,
) -> IssueDetails:
    available = (destination.start_utc - origin.end_utc) // timedelta(seconds=1)
    required = (
        duration_seconds + policy.travel_buffer_seconds
        if duration_seconds is not None
        else None
    )
    return IssueDetails(
        actual_seconds=available,
        required_seconds=required,
        shortfall_seconds=max(0, required - available)
        if required is not None
        else None,
        route_duration_seconds=duration_seconds,
        travel_buffer_seconds=policy.travel_buffer_seconds,
        travel_mode=policy.travel_mode,
    )


def index_travel_evidence(
    snapshot: FeasibilitySnapshot,
) -> tuple[
    dict[str, str | None],
    dict[tuple[str, str, TravelMode], RouteEstimate | ReviewedTravel],
]:
    """Shared directed/mode index for validation and deterministic repair."""
    return (
        {item.candidate_id: item.location_id for item in snapshot.evidence},
        {(r.origin_id, r.destination_id, r.travel_mode): r for r in snapshot.routes},
    )


def validate_travel(
    snapshot: FeasibilitySnapshot, temporal: TemporalValidation
) -> TravelValidation:
    """Check same-day consecutive legs from matching M1/M2 validated inputs.

    Use expected O(1) directed/mode hash lookups. Do not bridge unresolved times
    or diagnose travel involving overlapping activities. Keep skipped/unknown
    coverage explicit; callers must retain M2/M3 issues for overall aggregation.
    """
    locations, routes = index_travel_evidence(snapshot)
    resolved_ids = {activity.candidate_id for activity in temporal.activities}
    # M1 already establishes exact chronological trip-day order.
    unresolved_days = tuple(
        day.date
        for day in snapshot.proposal.days
        if len(day.activities) > 1
        and any(
            activity.candidate_id not in resolved_ids for activity in day.activities
        )
    )
    unresolved_set = set(unresolved_days)
    # Reuse M3 witnesses, whose ID union covers all overlap participants, including
    # nested cases. No second all-pairs detector or travel errors on negative gaps.
    overlapping_ids = {
        candidate_id
        for issue in validate_schedule(temporal.activities)
        for candidate_id in issue.candidate_ids
    }
    ordered = chronological_activities(temporal.activities)
    legs: list[TravelLeg] = []
    issues: list[FeasibilityIssue] = []
    policy = snapshot.policy
    for origin, destination in pairwise(ordered):
        if origin.day != destination.day or origin.day in unresolved_set:
            continue
        ids = (origin.candidate_id, destination.candidate_id)
        details = travel_gap_details(origin, destination, policy, None)
        if any(candidate_id in overlapping_ids for candidate_id in ids):
            legs.append(TravelLeg(origin.day, ids, "skipped_overlap", details))
            continue
        origin_location = locations.get(origin.candidate_id)
        destination_location = locations.get(destination.candidate_id)
        route = (
            routes.get((origin_location, destination_location, policy.travel_mode))
            if origin_location is not None and destination_location is not None
            else None
        )
        status: TravelLegStatus
        if origin_location is None or destination_location is None:
            status = "missing_location"
            message = "Candidate location mapping is missing; travel is unverified."
        elif route is None:
            status = "missing_route"
            message = "Directed route evidence for the selected mode is missing."
        elif route.status == "unavailable":
            status = "unavailable"
            message = "Route evidence is unavailable; travel remains unverified."
        else:
            # PR #14/M1 guarantee a strict integer for an available estimate.
            assert route.duration_seconds is not None
            details = travel_gap_details(
                origin, destination, policy, route.duration_seconds
            )
            shortfall = details.shortfall_seconds
            status = "insufficient" if shortfall else "satisfied"
            if shortfall:
                issues.append(
                    FeasibilityIssue(
                        code="INSUFFICIENT_TRAVEL_TIME",
                        category="travel",
                        severity="error",
                        day=origin.day,
                        candidate_ids=ids,
                        message=("Gap is shorter than the route estimate plus buffer."),
                        details=details,
                    )
                )
            legs.append(TravelLeg(origin.day, ids, status, details))
            continue
        issues.append(
            FeasibilityIssue(
                code="ROUTE_UNVERIFIED",
                category="travel",
                severity="warning",
                day=origin.day,
                candidate_ids=ids,
                message=message,
                details=details,
            )
        )
        legs.append(TravelLeg(origin.day, ids, status, details))
    return TravelValidation(tuple(legs), tuple(issues), unresolved_days)
