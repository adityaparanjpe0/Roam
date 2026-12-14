"""One bounded forward pass over proven windows; no I/O or success certification."""

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.domain.feasibility import (
    FeasibilitySnapshot,
    RepairFailureCode,
    RepairReason,
    ScheduleChange,
)
from app.domain.feasibility_availability import (
    contains_operating_interval,
    normalize_availability,
)
from app.domain.feasibility_schedule import chronological_activities
from app.domain.feasibility_temporal import (
    ResolvedActivity,
    resolve_local_time,
    validate_temporal,
)
from app.domain.feasibility_travel import index_travel_evidence
from app.domain.itinerary_proposals import (
    ActivityProposal,
    DayProposal,
    ItineraryProposal,
)


@dataclass(frozen=True)
class RepairDraft:
    proposal: ItineraryProposal | None
    changes: tuple[ScheduleChange, ...]
    failure_code: RepairFailureCode | None
    blocked_candidate_id: str | None
    activities_considered: int
    windows_considered: int


def _bound(day: date, minute: int, zone: ZoneInfo) -> datetime | str:
    # PR #15's last representable end is 23:59, even with policy end=1440.
    hour, remainder = divmod(min(minute, 1439), 60)
    return resolve_local_time(day, f"{hour:02}:{remainder:02}", zone)


def _ceil_minute(instant: datetime, zone: ZoneInfo) -> datetime:
    local = instant.astimezone(zone)
    if local.second or local.microsecond:
        instant += timedelta(seconds=60 - local.second, microseconds=-local.microsecond)
    return instant


def _representable(
    original: ResolvedActivity, start: datetime, end: datetime, zone: ZoneInfo
) -> bool:
    left, right = start.astimezone(zone), end.astimezone(zone)
    old_left, old_right = (
        original.start_utc.astimezone(zone),
        original.end_utc.astimezone(zone),
    )
    return (
        left.date() == right.date() == original.day
        and left.second == right.second == left.microsecond == right.microsecond == 0
        and resolve_local_time(original.day, left.strftime("%H:%M"), zone) == start
        and resolve_local_time(original.day, right.strftime("%H:%M"), zone) == end
        and (right.hour * 60 + right.minute - left.hour * 60 - left.minute)
        == (
            old_right.hour * 60
            + old_right.minute
            - old_left.hour * 60
            - old_left.minute
        )
    )


def forward_shift(
    snapshot: FeasibilitySnapshot, fixed_candidate_ids: frozenset[str]
) -> RepairDraft:
    """One candidate per opening window, never earlier than the original start.

    Preconditions: M1 snapshot, complete M2 resolution, M7-supported hard errors.
    Failure discards the partial proposal; changes then describe attempted work.
    """
    temporal = validate_temporal(snapshot)
    ordered = chronological_activities(temporal.activities)
    original = {a.candidate_id: a for d in snapshot.proposal.days for a in d.activities}
    evidence = {c.candidate_id: c for c in snapshot.evidence}
    locations, routes = index_travel_evidence(snapshot)
    zone = ZoneInfo(snapshot.trip.timezone)
    moved: dict[str, ActivityProposal] = {}
    changes: list[ScheduleChange] = []
    previous: ResolvedActivity | None = None
    considered = windows_considered = 0

    def failure(code: RepairFailureCode, candidate_id: str) -> RepairDraft:
        return RepairDraft(
            None, tuple(changes), code, candidate_id, considered, windows_considered
        )

    for activity in ordered:
        considered += 1
        source = original[activity.candidate_id]
        day_start = _bound(activity.day, snapshot.policy.daily_start_minute, zone)
        day_end = _bound(activity.day, snapshot.policy.daily_end_minute, zone)
        if isinstance(day_start, str) or isinstance(day_end, str):
            return failure("UNSUPPORTED_LOCAL_TIME", activity.candidate_id)
        earliest = max(activity.start_utc, day_start)
        reasons: list[RepairReason] = []
        if earliest > activity.start_utc:
            reasons.append("DAILY_BOUNDARY")
        if previous is not None and previous.day == activity.day:
            origin, destination = (
                locations.get(previous.candidate_id),
                locations.get(activity.candidate_id),
            )
            route = (
                routes.get((origin, destination, snapshot.policy.travel_mode))
                if origin is not None and destination is not None
                else None
            )
            if route is None or route.status == "unavailable":
                return failure("MISSING_EVIDENCE", activity.candidate_id)
            assert route.duration_seconds is not None
            try:
                arrival = previous.end_utc + timedelta(
                    seconds=route.duration_seconds
                    + snapshot.policy.travel_buffer_seconds
                )
            except OverflowError:
                return failure("NO_FITTING_WINDOW", activity.candidate_id)
            if previous.end_utc > activity.start_utc:
                reasons.append("PREVIOUS_ACTIVITY")
            if arrival > max(activity.start_utc, previous.end_utc):
                reasons.append("TRAVEL_GAP")
            earliest = max(earliest, arrival)
        candidate_evidence = evidence.get(activity.candidate_id)
        hours = normalize_availability(
            activity.day,
            snapshot.trip.timezone,
            candidate_evidence.availability if candidate_evidence is not None else (),
        )
        original_open = contains_operating_interval(
            hours.intervals, activity.start_utc, activity.end_utc
        )
        original_fits = earliest <= activity.start_utc and activity.end_utc <= day_end
        if activity.candidate_id in fixed_candidate_ids:
            if not original_fits or (not original_open and hours.complete):
                return failure("FIXED_ACTIVITY_CONFLICT", activity.candidate_id)
            # Unchanged unknown hours remain unknown in final validation.
            chosen = activity
        elif original_fits and (original_open or not hours.complete):
            chosen = activity
        else:
            chosen = None
            for window in hours.intervals:
                windows_considered += 1
                try:
                    start = _ceil_minute(max(earliest, window.start_utc), zone)
                    end = start + timedelta(seconds=activity.duration_seconds)
                except OverflowError:
                    return failure("UNSUPPORTED_LOCAL_TIME", activity.candidate_id)
                if end > min(window.end_utc, day_end):
                    continue
                if not _representable(activity, start, end, zone):
                    return failure("UNSUPPORTED_LOCAL_TIME", activity.candidate_id)
                chosen = ResolvedActivity(
                    activity.candidate_id, activity.day, start, end
                )
                if not original_open or start > _ceil_minute(earliest, zone):
                    reasons.append("OPENING_HOURS")
                break
            if chosen is None:
                return failure(
                    "NO_FITTING_WINDOW" if hours.complete else "MISSING_EVIDENCE",
                    activity.candidate_id,
                )
        assert chosen is not None
        start_clock = chosen.start_utc.astimezone(zone).strftime("%H:%M")
        end_clock = chosen.end_utc.astimezone(zone).strftime("%H:%M")
        moved[activity.candidate_id] = ActivityProposal(
            activity.candidate_id, start_clock, end_clock
        )
        if chosen.start_utc != activity.start_utc:
            changes.append(
                ScheduleChange(
                    activity.candidate_id,
                    activity.day,
                    source.start_time,
                    source.end_time,
                    start_clock,
                    end_clock,
                    (chosen.start_utc - activity.start_utc) // timedelta(seconds=1),
                    tuple(dict.fromkeys(reasons)),
                )
            )
        previous = chosen
    proposal = ItineraryProposal(
        tuple(
            DayProposal(day.date, tuple(moved[a.candidate_id] for a in day.activities))
            for day in snapshot.proposal.days
        )
    )
    return RepairDraft(
        proposal, tuple(changes), None, None, considered, windows_considered
    )


def preserves_repair_invariants(
    snapshot: FeasibilitySnapshot,
    proposal: ItineraryProposal,
    fixed_ids: frozenset[str],
) -> bool:
    """Independent preservation guard; M7 additionally rechecks all constraints."""
    if tuple(d.date for d in proposal.days) != tuple(
        d.date for d in snapshot.proposal.days
    ):
        return False
    for old, new in zip(snapshot.proposal.days, proposal.days, strict=True):
        if tuple(a.candidate_id for a in old.activities) != tuple(
            a.candidate_id for a in new.activities
        ):
            return False
        if any(
            left != right
            for left, right in zip(old.activities, new.activities, strict=True)
            if left.candidate_id in fixed_ids
        ):
            return False
    before = chronological_activities(validate_temporal(snapshot).activities)
    after = chronological_activities(
        validate_temporal(replace(snapshot, proposal=proposal)).activities
    )
    if len(before) != len(after) or len(after) != sum(
        len(d.activities) for d in proposal.days
    ):
        return False
    zone = ZoneInfo(snapshot.trip.timezone)
    return all(
        left.candidate_id == right.candidate_id
        and left.duration_seconds == right.duration_seconds
        and right.start_utc >= left.start_utc
        and _representable(left, right.start_utc, right.end_utc, zone)
        for left, right in zip(before, after, strict=True)
    )
