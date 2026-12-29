"""Immutable working schedule; it contains no claims about current evidence."""

from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from app.domain.feasibility import (
    CostBasis,
    CostCertainty,
    FeasibilityPolicy,
    TripConstraints,
)
from app.domain.feasibility_temporal import (
    duration_problem,
    resolve_local_time,
    within_daily_window,
)
from app.domain.itinerary_proposals import MAX_ACTIVITIES_PER_DAY

MutationCode = Literal[
    "ACTIVITY_NOT_FOUND",
    "LOCKED_ACTIVITY",
    "DUPLICATE_ACTIVITY_ID",
    "DUPLICATE_DAY_ID",
    "INVALID_DAY_ORDER",
    "INVALID_ACTIVITY_ORDER",
    "INVALID_EVIDENCE",
    "INVALID_LOCAL_TIME",
    "INVALID_TIME_RANGE",
    "OUTSIDE_DAILY_WINDOW",
    "OUTSIDE_TRIP_DATES",
    "TRIP_LIMIT_EXCEEDED",
    "FINAL_REMOVAL_CONFIRMATION_REQUIRED",
    "NO_CHANGES",
    "MISSING_NEW_ID",
]


class ManualScheduleError(ValueError):
    def __init__(self, code: MutationCode) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class ActivityCost:
    amount_minor: int | None = None
    basis: CostBasis | None = None
    certainty: CostCertainty | Literal["user"] = "unknown"


@dataclass(frozen=True)
class ScheduledActivity:
    id: UUID
    title: str
    category: str
    starts_at: datetime
    ends_at: datetime
    origin: Literal["user_entered", "reviewed", "synthetic"] = "user_entered"
    candidate_id: str | None = None
    location_label: str | None = None
    cost: ActivityCost = ActivityCost()
    locked: bool = False
    notes: str | None = None


@dataclass(frozen=True)
class ScheduleDay:
    id: UUID
    date: date
    # Position in the tuple is the derived zero-based sort order.
    activities: tuple[ScheduledActivity, ...] = ()
    summary: str | None = None


@dataclass(frozen=True)
class ManualSchedule:
    """Detached saved fields or an unvalidated proposal using the same shape.

    Keep the original authorized evidence separately for later reconciliation.
    An existing origin/candidate ID is retained as a prior binding, not proof
    that evidence still applies to changed fields or adjacent activities.
    """

    trip: TripConstraints
    policy: FeasibilityPolicy
    days: tuple[ScheduleDay, ...]

    def __post_init__(self) -> None:
        day_ids: set[UUID] = set()
        activity_ids: set[UUID] = set()
        previous_date = None
        for day in self.days:
            self.check_date(day.date)
            if previous_date is not None and day.date <= previous_date:
                raise ManualScheduleError("INVALID_DAY_ORDER")
            previous_date = day.date
            if day.id in day_ids:
                raise ManualScheduleError("DUPLICATE_DAY_ID")
            day_ids.add(day.id)
            if len(day.activities) > MAX_ACTIVITIES_PER_DAY:
                raise ManualScheduleError("TRIP_LIMIT_EXCEEDED")
            for activity in day.activities:
                if activity.id in activity_ids:
                    raise ManualScheduleError("DUPLICATE_ACTIVITY_ID")
                activity_ids.add(activity.id)

    def check_date(self, target: date) -> None:
        if not self.trip.start_date <= target <= self.trip.end_date:
            raise ManualScheduleError("OUTSIDE_TRIP_DATES")

    def resolve_interval(
        self, target: date, start: str, end: str
    ) -> tuple[datetime, datetime]:
        self.check_date(target)
        zone = ZoneInfo(self.trip.timezone)
        begins = resolve_local_time(target, start, zone)
        finishes = resolve_local_time(target, end, zone)
        if isinstance(begins, str) or isinstance(finishes, str):
            raise ManualScheduleError("INVALID_LOCAL_TIME")
        if start >= end or duration_problem(
            (finishes - begins).total_seconds(), self.policy
        ):
            raise ManualScheduleError("INVALID_TIME_RANGE")
        if not within_daily_window(start, end, self.policy):
            raise ManualScheduleError("OUTSIDE_DAILY_WINDOW")
        return begins, finishes

    def find(self, activity_id: UUID) -> tuple[ScheduleDay, ScheduledActivity]:
        for day in self.days:
            for activity in day.activities:
                if activity.id == activity_id:
                    return day, activity
        raise ManualScheduleError("ACTIVITY_NOT_FOUND")


def ensure_locked_activities_preserved(
    before: ManualSchedule,
    proposed: ManualSchedule,
    *,
    explicitly_unlocked_id: UUID | None = None,
) -> None:
    """Protect all prior locks; only an authorized unlock can change its flag.

    Pass the optional ID only for a dedicated unlock command. Even that
    commitment must retain its identity, day and all other activity fields.
    Ordering and evidence outside the activity record are deliberately ignored.
    """
    protected = {
        activity.id: (
            day.id,
            day.date,
            replace(activity, locked=False)
            if activity.id == explicitly_unlocked_id
            else activity,
        )
        for day in before.days
        for activity in day.activities
        if activity.locked
    }
    if not protected:
        return
    for day in proposed.days:
        for activity in day.activities:
            expected = protected.pop(activity.id, None)
            if expected is not None and expected != (day.id, day.date, activity):
                raise ManualScheduleError("LOCKED_ACTIVITY")
    if protected:
        raise ManualScheduleError("LOCKED_ACTIVITY")


def _replace_days(schedule: ManualSchedule, *changed: ScheduleDay) -> ManualSchedule:
    by_date = {day.date: day for day in schedule.days}
    by_date.update((day.date, day) for day in changed)
    return replace(schedule, days=tuple(by_date[day] for day in sorted(by_date)))


def _with_activity(day: ScheduleDay, activity: ScheduledActivity) -> ScheduleDay:
    others = tuple(stop for stop in day.activities if stop.id != activity.id)
    return replace(
        day,
        activities=tuple(
            sorted((*others, activity), key=lambda stop: (stop.starts_at, stop.id))
        ),
    )


def _without_activity(day: ScheduleDay, activity_id: UUID) -> ScheduleDay:
    return replace(
        day, activities=tuple(stop for stop in day.activities if stop.id != activity_id)
    )


def _destination(
    schedule: ManualSchedule, target: date, trusted_day_id: UUID | None
) -> ScheduleDay:
    schedule.check_date(target)
    for day in schedule.days:
        if day.date == target:
            return day
    if trusted_day_id is None:
        raise ManualScheduleError("MISSING_NEW_ID")
    return ScheduleDay(trusted_day_id, target)


def insert_activity(
    schedule: ManualSchedule,
    target: date,
    activity: ScheduledActivity,
    trusted_day_id: UUID | None,
) -> ManualSchedule:
    if any(stop.id == activity.id for day in schedule.days for stop in day.activities):
        raise ManualScheduleError("DUPLICATE_ACTIVITY_ID")
    return _replace_days(
        schedule,
        _with_activity(_destination(schedule, target, trusted_day_id), activity),
    )


def update_activity(
    schedule: ManualSchedule,
    source: ScheduleDay,
    before: ScheduledActivity,
    after: ScheduledActivity,
    target: date,
    trusted_day_id: UUID | None,
) -> ManualSchedule:
    if source.date == target:
        if before == after:
            raise ManualScheduleError("NO_CHANGES")
        return _replace_days(schedule, _with_activity(source, after))
    destination = _destination(schedule, target, trusted_day_id)
    return _replace_days(
        schedule,
        _without_activity(source, before.id),
        _with_activity(destination, after),
    )


def remove_activity(
    schedule: ManualSchedule,
    source: ScheduleDay,
    activity_id: UUID,
    *,
    confirm_empty_itinerary: bool,
) -> ManualSchedule:
    if (
        not confirm_empty_itinerary
        and sum(len(day.activities) for day in schedule.days) == 1
    ):
        raise ManualScheduleError("FINAL_REMOVAL_CONFIRMATION_REQUIRED")
    return _replace_days(schedule, _without_activity(source, activity_id))
