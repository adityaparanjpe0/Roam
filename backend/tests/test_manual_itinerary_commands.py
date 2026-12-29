"""Pure changes to M1 command inputs; no database, network or wall clock."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest

from app.domain.feasibility import TripConstraints
from app.domain.manual_schedule import (
    ActivityCost,
    ManualSchedule,
    ManualScheduleError,
    ScheduledActivity,
    ScheduleDay,
)
from app.schemas.itinerary_mutations import ManualItineraryMutationRequest
from app.services.generation_snapshot import SCHEDULING_POLICY_V1
from app.services.manual_itinerary_commands import apply_manual_operation

FIRST = date(2027, 4, 10)
SECOND = FIRST + timedelta(days=1)
THIRD = FIRST + timedelta(days=2)
NEW_STOP = UUID(int=10)
NEW_DAY = UUID(int=11)


def time_on(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=UTC)


def stop(identifier: int, hour: int) -> ScheduledActivity:
    return ScheduledActivity(
        UUID(int=identifier),
        "Museum",
        "culture",
        time_on(FIRST, hour),
        time_on(FIRST, hour + 1),
        origin="reviewed",
        candidate_id="c_fixture123",
        location_label="Museum front",
        cost=ActivityCost(1200, "per_person", "confirmed"),
        notes="Meet outside",
    )


@pytest.fixture
def schedule() -> ManualSchedule:
    return ManualSchedule(
        trip=TripConstraints(FIRST, THIRD, "UTC", 2, None, "USD", (), None),
        policy=SCHEDULING_POLICY_V1.to_domain(),
        days=(
            ScheduleDay(
                UUID(int=1), FIRST, (stop(2, 10), stop(3, 15)), summary="Day one"
            ),
            ScheduleDay(UUID(int=4), SECOND),
        ),
    )


def apply(schedule: ManualSchedule, operation: dict[str, object]) -> ManualSchedule:
    command = ManualItineraryMutationRequest.model_validate(
        {"base_version": 3, "operation": operation}
    ).operation
    return apply_manual_operation(
        schedule,
        command,
        trusted_activity_id=NEW_STOP,
        trusted_day_id=NEW_DAY,
    )


def add(day: date = FIRST, start: str = "12:00", end: str = "13:00"):
    return {
        "type": "add_activity",
        "title": "Lunch",
        "category": "food",
        "date": day.isoformat(),
        "start_time": start,
        "end_time": end,
    }


def edit(identifier: int = 2, **changes: object):
    return {
        "type": "edit_activity",
        "activity_id": UUID(int=identifier),
        "changes": changes,
    }


def move(identifier: int, day: date, start: str, end: str):
    return {
        "type": "move_activity",
        "activity_id": UUID(int=identifier),
        "date": day.isoformat(),
        "start_time": start,
        "end_time": end,
    }


@pytest.mark.parametrize("target", [FIRST, SECOND, THIRD])
def test_add_to_existing_or_missing_day(schedule, target):
    operation = add(target) | {"cost": {"amount_minor": 0, "basis": "group"}}
    result = apply(schedule, operation)
    assert result == apply(schedule, operation)
    day, added = result.find(NEW_STOP)
    assert day.date == target and added.starts_at == time_on(target, 12)
    assert added.origin == "user_entered" and not added.locked
    assert added.cost == ActivityCost(0, "group", "user")
    assert added.candidate_id is None
    if target == FIRST:
        assert [a.id for a in day.activities] == [UUID(int=2), NEW_STOP, UUID(int=3)]
        assert day.summary == "Day one"
        assert result.days[1] is schedule.days[1]
        assert day.activities[0] is schedule.days[0].activities[0]
    else:
        assert result.days[0] is schedule.days[0]
        assert day.id == (schedule.days[1].id if target == SECOND else NEW_DAY)
    assert len(schedule.days) == 2 and len(schedule.days[0].activities) == 2


def test_add_unknown_cost(schedule):
    assert apply(schedule, add()).find(NEW_STOP)[1].cost == ActivityCost()


def test_edit_fields_clearing_and_cost_override(schedule):
    original = schedule.days[0].activities[0]
    changed = apply(
        schedule, edit(title="Gallery", category="sightseeing", location_label=None)
    )
    assert changed.find(original.id)[1] == replace(
        original,
        title="Gallery",
        category="sightseeing",
        location_label=None,
    )
    overridden = apply(schedule, edit(cost={"amount_minor": 0, "basis": "group"}))
    assert overridden.find(original.id)[1] == replace(
        original,
        cost=ActivityCost(0, "group", "user"),
    )
    cleared = apply(overridden, edit(cost=None))
    assert cleared.find(original.id)[1] == replace(
        original, cost=ActivityCost(basis="group")
    )
    assert schedule.days[0].activities[0] is original


def test_move_keeps_uuids_and_derives_order(schedule):
    day = schedule.days[0]
    within = apply(schedule, move(2, FIRST, "16:00", "17:00"))
    assert [a.id for a in within.days[0].activities] == [UUID(int=3), UUID(int=2)]
    assert within.days[0].id == day.id
    assert within.days[0].activities[0] is day.activities[1]
    assert within.days[1] is schedule.days[1]
    across = apply(within, move(2, SECOND, "12:00", "13:00"))
    assert across.days[1].id == schedule.days[1].id
    assert across.days[1].activities[0] == replace(
        day.activities[0], starts_at=time_on(SECOND, 12), ends_at=time_on(SECOND, 13)
    )
    last_moved = apply(across, move(3, THIRD, "12:00", "13:00"))
    assert last_moved.days[0].activities == ()
    assert last_moved.days[0].id == day.id and last_moved.days[2].id == NEW_DAY


def test_remove_retains_empty_saved_days_and_requires_final_confirmation(schedule):
    operation = {"type": "remove_activity", "activity_id": UUID(int=2)}
    first = apply(schedule, operation)
    assert first.days[0].activities == (schedule.days[0].activities[1],)
    final = operation | {"activity_id": UUID(int=3)}
    with pytest.raises(
        ManualScheduleError, match="FINAL_REMOVAL_CONFIRMATION_REQUIRED"
    ):
        apply(first, final)
    assert len(first.days[0].activities) == 1
    empty = apply(first, final | {"confirm_empty_itinerary": True})
    assert empty.days == (replace(schedule.days[0], activities=()), schedule.days[1])


def test_lock_and_unlock_only_change_the_flag(schedule):
    command = {"type": "set_activity_lock", "activity_id": UUID(int=2), "locked": True}
    locked = apply(schedule, command)
    assert locked.find(UUID(int=2))[1] == replace(
        schedule.days[0].activities[0], locked=True
    )
    assert apply(locked, command | {"locked": False}) == schedule


@pytest.mark.parametrize(
    ("operation", "code"),
    [
        (edit(999, title="Missing"), "ACTIVITY_NOT_FOUND"),
        (move(2, date(2027, 4, 9), "10:00", "11:00"), "OUTSIDE_TRIP_DATES"),
        (add(FIRST, "10:00", "10:29"), "INVALID_TIME_RANGE"),
        (add(FIRST, "10:00", "13:01"), "INVALID_TIME_RANGE"),
        (add(FIRST, "08:30", "09:30"), "OUTSIDE_DAILY_WINDOW"),
        (move(2, FIRST, "10:00", "11:00"), "NO_CHANGES"),
        (edit(title="Museum"), "NO_CHANGES"),
        (
            {"type": "set_activity_lock", "activity_id": UUID(int=2), "locked": False},
            "NO_CHANGES",
        ),
    ],
)
def test_controlled_failures_do_not_change_input(schedule, operation, code):
    days = schedule.days
    with pytest.raises(ManualScheduleError, match=code):
        apply(schedule, operation)
    assert schedule.days is days
    assert schedule.days[0].activities == (stop(2, 10), stop(3, 15))


@pytest.mark.parametrize("operation", [add(), move(6, FIRST, "12:00", "13:00")])
def test_daily_limit_on_insert_and_move(schedule, operation):
    full_day = replace(
        schedule.days[0], activities=tuple(stop(i, 9 + i) for i in range(2, 6))
    )
    second = replace(
        schedule.days[1],
        activities=(
            replace(
                stop(6, 10), starts_at=time_on(SECOND, 10), ends_at=time_on(SECOND, 11)
            ),
        ),
    )
    full = replace(schedule, days=(full_day, second))
    with pytest.raises(ManualScheduleError, match="TRIP_LIMIT_EXCEEDED"):
        apply(full, operation)
    assert full.days == (full_day, second)


@pytest.mark.parametrize("target", [date(2027, 3, 14), date(2027, 11, 7)])
def test_dst_gap_and_fold_are_rejected(schedule, target):
    empty = replace(
        schedule,
        trip=replace(
            schedule.trip,
            start_date=target,
            end_date=target,
            timezone="America/New_York",
        ),
        policy=replace(schedule.policy, daily_start_minute=0),
        days=(),
    )
    start = "02:15" if target.month == 3 else "01:15"
    with pytest.raises(ManualScheduleError, match="INVALID_LOCAL_TIME"):
        apply(empty, add(target, start, "03:45"))
    valid = apply(empty, add(target, "09:00", "10:00"))
    utc_hour = 13 if target.month == 3 else 14
    assert valid.find(NEW_STOP)[1].starts_at == time_on(target, utc_hour)


def test_trusted_ids_required_and_unique(schedule):
    def command(day):
        return ManualItineraryMutationRequest.model_validate(
            {"base_version": 3, "operation": add(day)}
        ).operation

    with pytest.raises(ManualScheduleError, match="MISSING_NEW_ID"):
        apply_manual_operation(schedule, command(FIRST))
    with pytest.raises(ManualScheduleError, match="DUPLICATE_ACTIVITY_ID"):
        apply_manual_operation(
            schedule, command(SECOND), trusted_activity_id=UUID(int=2)
        )
    with pytest.raises(ManualScheduleError, match="MISSING_NEW_ID"):
        apply_manual_operation(schedule, command(THIRD), trusted_activity_id=NEW_STOP)
    with pytest.raises(ManualScheduleError, match="DUPLICATE_DAY_ID"):
        apply_manual_operation(
            schedule,
            command(THIRD),
            trusted_activity_id=NEW_STOP,
            trusted_day_id=UUID(int=1),
        )
