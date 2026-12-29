"""Reconcile trusted historical facts with a proposed schedule, without I/O."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID

from app.domain.feasibility import AvailabilityDay
from app.domain.manual_schedule import (
    ActivityCost,
    ManualSchedule,
    ManualScheduleError,
    ScheduledActivity,
    ensure_locked_activities_preserved,
)
from app.domain.reviewed_sources import ReviewedProvenance
from app.domain.routing import TravelMode


def _utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ManualScheduleError("INVALID_EVIDENCE")
    return value.astimezone(UTC)


@dataclass(frozen=True)
class EvidenceWindow:
    """Scope normalized by the trusted evidence loader, never by the client."""

    observed_at: datetime
    fresh_until: datetime
    planning_allowed: bool

    def __post_init__(self) -> None:
        if _utc(self.observed_at) >= _utc(self.fresh_until):
            raise ManualScheduleError("INVALID_EVIDENCE")

    def applies_at(self, as_of: datetime) -> bool:
        return self.planning_allowed and (
            _utc(self.observed_at) <= _utc(as_of) < _utc(self.fresh_until)
        )


@dataclass(frozen=True)
class PlaceBinding:
    """Trusted opaque location ID, distinct from a stop or generation candidate ID."""

    location_id: str
    provenance: ReviewedProvenance | None = None


@dataclass(frozen=True)
class HoursEvidence:
    location_id: str
    availability: AvailabilityDay
    window: EvidenceWindow
    provenance: ReviewedProvenance | None = None


@dataclass(frozen=True)
class TravelEvidence:
    origin_id: str
    destination_id: str
    mode: TravelMode
    local_date: date
    duration_seconds: int
    classification: Literal["observed", "engine_estimate", "synthetic"]
    window: EvidenceWindow
    # None explicitly means valid for any departure on local_date.
    departure_window: tuple[datetime, datetime] | None = None
    provenance: ReviewedProvenance | None = None

    def __post_init__(self) -> None:
        if self.duration_seconds < 0 or (
            self.duration_seconds == 0 and self.classification != "synthetic"
        ):
            raise ManualScheduleError("INVALID_EVIDENCE")
        if self.departure_window is not None:
            start, end = self.departure_window
            if _utc(start) >= _utc(end):
                raise ManualScheduleError("INVALID_EVIDENCE")

    def covers_departure(self, departure: datetime) -> bool:
        if self.departure_window is None:
            return True
        start, end = self.departure_window
        return _utc(start) <= _utc(departure) < _utc(end)


@dataclass(frozen=True)
class IncomingTravel:
    previous_activity_id: UUID
    evidence: TravelEvidence | None

    @property
    def duration_seconds(self) -> int | None:
        return self.evidence.duration_seconds if self.evidence is not None else None


@dataclass(frozen=True)
class ActivityEvidence:
    activity_id: UUID
    place: PlaceBinding | None
    hours: tuple[HoursEvidence, ...]
    incoming_travel: IncomingTravel | None


@dataclass(frozen=True)
class ReconciledSchedule:
    """A proposal with applicable evidence, not a feasibility report."""

    schedule: ManualSchedule
    evidence: tuple[ActivityEvidence, ...]


def activity_evidence_identity(activity: ScheduledActivity) -> tuple[str | None, ...]:
    """Fields whose changes can invalidate evidence about the activity's place."""
    return (
        activity.origin,
        activity.candidate_id,
        activity.title,
        activity.category,
        activity.location_label,
    )


def _reconcile_identity(
    activity: ScheduledActivity, original: ScheduledActivity | None
) -> ScheduledActivity:
    if (
        original is None
        or original.origin == "user_entered"
        or activity_evidence_identity(original) == activity_evidence_identity(activity)
    ):
        return activity
    # Do not attribute replacement user text or an inherited provider cost
    # to the former place. A user-entered override does not depend on it.
    return replace(
        activity,
        origin="user_entered",
        candidate_id=None,
        cost=activity.cost if activity.cost.certainty == "user" else ActivityCost(),
    )


def _retained_hours(
    index: Mapping[tuple[str, date], HoursEvidence],
    place: PlaceBinding | None,
    day: date,
) -> tuple[HoursEvidence, ...]:
    if place is None:
        return ()
    # The existing availability rules may need an overnight window
    # anchored on the previous date, as well as on the activity date.
    days = (day,) if day == date.min else (day - timedelta(days=1), day)
    return tuple(
        fact
        for anchor in days
        if (fact := index.get((place.location_id, anchor))) is not None
    )


def _retained_travel(
    index: Mapping[tuple[str, str, TravelMode, date], list[TravelEvidence]],
    start: PlaceBinding | None,
    end: PlaceBinding | None,
    mode: TravelMode,
    day: date,
    departure: datetime,
) -> TravelEvidence | None:
    if start is None or end is None:
        return None
    applicable: TravelEvidence | None = None
    for fact in index.get((start.location_id, end.location_id, mode, day), []):
        if not fact.covers_departure(departure):
            continue
        if applicable is not None and applicable != fact:
            # Do not hide conflicting facts by downgrading a leg to unknown.
            raise ManualScheduleError("INVALID_EVIDENCE")
        applicable = fact
    return applicable


def reconcile_manual_evidence(
    before: ManualSchedule,
    proposed: ManualSchedule,
    *,
    places: Mapping[UUID, PlaceBinding],
    hours: tuple[HoursEvidence, ...],
    routes: tuple[TravelEvidence, ...],
    as_of: datetime,
    explicitly_unlocked_id: UUID | None = None,
) -> ReconciledSchedule:
    """Facts are pre-normalized for the original trip timezone by a trusted caller.

    The optional unlock ID comes only from a dedicated unlock command.
    All absent or inapplicable facts remain unknown; the first stop of each
    day has no incoming leg. No validation, evidence lookup or repair runs here.
    """
    as_of = _utc(as_of)
    if before.trip.timezone != proposed.trip.timezone:
        raise ManualScheduleError("INVALID_EVIDENCE")
    originals = {stop.id: stop for day in before.days for stop in day.activities}
    hours_by_place_day: dict[tuple[str, date], HoursEvidence] = {}
    for fact in hours:
        if fact.availability.status != "known" or not fact.window.applies_at(as_of):
            continue
        hours_key = (fact.location_id, fact.availability.date)
        if hours_key in hours_by_place_day and hours_by_place_day[hours_key] != fact:
            raise ManualScheduleError("INVALID_EVIDENCE")
        hours_by_place_day[hours_key] = fact
    routes_by_scope: dict[tuple[str, str, TravelMode, date], list[TravelEvidence]] = {}
    for route in routes:
        if route.window.applies_at(as_of):
            route_key = (
                route.origin_id,
                route.destination_id,
                route.mode,
                route.local_date,
            )
            routes_by_scope.setdefault(route_key, []).append(route)

    days = []
    evidence = []
    for day in proposed.days:
        stops: list[ScheduledActivity] = []
        previous_place = None
        for stop in day.activities:
            original = originals.get(stop.id)
            current = _reconcile_identity(stop, original)
            place = (
                places.get(stop.id)
                if original is not None
                and original.origin != "user_entered"
                and activity_evidence_identity(original)
                == activity_evidence_identity(current)
                else None
            )
            incoming = None
            if stops:
                previous = stops[-1]
                incoming = IncomingTravel(
                    previous.id,
                    _retained_travel(
                        routes_by_scope,
                        previous_place,
                        place,
                        proposed.policy.travel_mode,
                        day.date,
                        previous.ends_at,
                    ),
                )
            evidence.append(
                ActivityEvidence(
                    current.id,
                    place,
                    _retained_hours(hours_by_place_day, place, day.date),
                    incoming,
                )
            )
            stops.append(current)
            previous_place = place
        updated = tuple(stops)
        days.append(
            day if updated == day.activities else replace(day, activities=updated)
        )
    reconciled = replace(proposed, days=tuple(days))
    ensure_locked_activities_preserved(
        before, reconciled, explicitly_unlocked_id=explicitly_unlocked_id
    )
    return ReconciledSchedule(reconciled, tuple(evidence))
