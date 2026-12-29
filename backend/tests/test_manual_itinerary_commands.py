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
    ensure_locked_activities_preserved,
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


def lock_command(identifier: int, locked: bool):
    return {
        "type": "set_activity_lock",
        "activity_id": UUID(int=identifier),
        "locked": locked,
    }


@pytest.mark.parametrize(
    "operation",
    [
        edit(title="Gallery"),
        edit(category="food"),
        edit(location_label=None),
        edit(cost={"amount_minor": 0, "basis": "per_person"}),
        edit(cost={"amount_minor": 1200, "basis": "group"}),
        edit(cost={"amount_minor": 1200, "basis": "per_person"}),
        edit(cost=None),
        move(2, FIRST, "11:00", "12:00"),
        move(2, SECOND, "10:00", "11:00"),
        {"type": "remove_activity", "activity_id": UUID(int=2)},
    ],
)
def test_locked_activity_rejects_manual_changes_without_mutation(schedule, operation):
    locked = apply(schedule, lock_command(2, True))
    original_days = locked.days
    with pytest.raises(ManualScheduleError, match="^LOCKED_ACTIVITY$"):
        apply(locked, operation)
    assert locked.days is original_days
    assert locked.find(UUID(int=2))[1] == replace(stop(2, 10), locked=True)


def test_final_removal_confirmation_never_overrides_lock(schedule):
    day = replace(schedule.days[0], activities=(replace(stop(2, 10), locked=True),))
    locked = replace(schedule, days=(day, schedule.days[1]))
    removal = {
        "type": "remove_activity",
        "activity_id": UUID(int=2),
        "confirm_empty_itinerary": True,
    }
    with pytest.raises(ManualScheduleError, match="^LOCKED_ACTIVITY$"):
        apply(locked, removal)
    unlocked = apply(locked, lock_command(2, False))
    assert apply(unlocked, removal).days[0].activities == ()
    assert locked.days[0] is day and day.activities[0].locked


@pytest.mark.parametrize("origin", ["synthetic", "reviewed", "user_entered"])
def test_unlock_is_separate_from_edit_for_all_origins(schedule, origin):
    before = replace(
        stop(2, 10),
        origin=origin,
        candidate_id=None if origin == "user_entered" else "c_fixture123",
        cost=ActivityCost(0, "group", "user"),
    )
    day = replace(schedule.days[0], activities=(before, stop(3, 15)))
    unlocked = replace(schedule, days=(day, schedule.days[1]))
    locked = apply(unlocked, lock_command(2, True))
    with pytest.raises(ManualScheduleError, match="^NO_CHANGES$"):
        apply(locked, lock_command(2, True))
    with pytest.raises(ManualScheduleError, match="^LOCKED_ACTIVITY$"):
        apply(locked, edit(title="Gallery"))
    unlocked_again = apply(locked, lock_command(2, False))
    with pytest.raises(ManualScheduleError, match="^NO_CHANGES$"):
        apply(unlocked_again, lock_command(2, False))
    assert apply(unlocked_again, edit(title="Gallery")).find(before.id)[1] == replace(
        before, title="Gallery"
    )


@pytest.mark.parametrize(
    ("operation", "expected_order"),
    [
        (add(FIRST, "09:00", "10:00"), (NEW_STOP, UUID(int=2), UUID(int=3))),
        ({"type": "remove_activity", "activity_id": UUID(int=2)}, (UUID(int=3),)),
        (move(2, SECOND, "12:00", "13:00"), (UUID(int=3),)),
    ],
)
def test_neighbor_changes_can_change_locked_sort_position(
    schedule, operation, expected_order
):
    before = apply(schedule, lock_command(3, True))
    locked_stop = before.find(UUID(int=3))[1]
    after = apply(before, operation)
    assert tuple(stop.id for stop in after.days[0].activities) == expected_order
    assert after.find(locked_stop.id)[1] is locked_stop


@pytest.mark.parametrize(
    "changes",
    [
        {"id": NEW_STOP},
        {"starts_at": time_on(FIRST, 9)},
        {"ends_at": time_on(FIRST, 12)},
        {"title": "Gallery"},
        {"category": "food"},
        {"location_label": "Side entrance"},
        {"cost": ActivityCost(0, "per_person", "confirmed")},
        {"cost": ActivityCost(1200, "group", "confirmed")},
        {"cost": ActivityCost(1200, "per_person", "user")},
        {"notes": "Changed notes"},
        {"origin": "synthetic"},
        {"candidate_id": "c_other123"},
        {"locked": False},
    ],
)
def test_invariant_rejects_indirect_commitment_changes(schedule, changes):
    before = apply(schedule, lock_command(2, True))
    day = before.days[0]
    changed = replace(day.activities[0], **changes)
    proposed_day = replace(day, activities=(changed, day.activities[1]))
    proposed = replace(before, days=(proposed_day, before.days[1]))
    with pytest.raises(ManualScheduleError, match="^LOCKED_ACTIVITY$"):
        ensure_locked_activities_preserved(before, proposed)


@pytest.mark.parametrize("change", ["delete", "day_id", "calendar_date"])
def test_invariant_detects_lost_commitment_or_day_assignment(schedule, change):
    before = apply(schedule, lock_command(2, True))
    day, other_day = before.days
    if change == "delete":
        proposed_days = (replace(day, activities=day.activities[1:]), other_day)
    elif change == "day_id":
        proposed_days = (replace(day, id=NEW_DAY), other_day)
    else:
        proposed_days = (
            other_day,
            replace(
                day,
                date=THIRD,
                activities=tuple(
                    replace(
                        activity,
                        starts_at=activity.starts_at + timedelta(days=2),
                        ends_at=activity.ends_at + timedelta(days=2),
                    )
                    for activity in day.activities
                ),
            ),
        )
    with pytest.raises(ManualScheduleError, match="^LOCKED_ACTIVITY$"):
        ensure_locked_activities_preserved(before, replace(before, days=proposed_days))


def test_explicit_unlock_exempts_only_its_flag_and_preserves_other_locks(schedule):
    before = apply(apply(schedule, lock_command(2, True)), lock_command(3, True))
    proposed = apply(before, lock_command(2, False))
    first, second = proposed.days[0].activities
    assert not first.locked and second is before.days[0].activities[1]

    for activities in (
        (replace(first, notes="Changed along with unlock"), second),
        (first, replace(second, locked=False)),
    ):
        tampered_day = replace(proposed.days[0], activities=activities)
        with pytest.raises(ManualScheduleError, match="^LOCKED_ACTIVITY$"):
            ensure_locked_activities_preserved(
                before,
                replace(proposed, days=(tampered_day, proposed.days[1])),
                explicitly_unlocked_id=first.id,
            )
