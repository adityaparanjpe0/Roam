"""Adapt M1 commands to a protected, otherwise unvalidated schedule proposal."""

from dataclasses import replace
from typing import assert_never
from uuid import UUID

from app.domain.manual_schedule import (
    ActivityCost,
    ManualSchedule,
    ManualScheduleError,
    ScheduledActivity,
    ensure_locked_activities_preserved,
    insert_activity,
    remove_activity,
    update_activity,
)
from app.schemas.itinerary_mutations import (
    AddActivity,
    EditActivity,
    ManualOperation,
    MoveActivity,
    RemoveActivity,
    SetActivityLock,
)


def apply_manual_operation(
    schedule: ManualSchedule,
    operation: ManualOperation,
    *,
    trusted_activity_id: UUID | None = None,
    trusted_day_id: UUID | None = None,
) -> ManualSchedule:
    """Apply one owner-authorized command without making an evidence verdict."""
    proposed = _apply_operation(
        schedule,
        operation,
        trusted_activity_id=trusted_activity_id,
        trusted_day_id=trusted_day_id,
    )
    explicitly_unlocked_id = (
        operation.activity_id
        if isinstance(operation, SetActivityLock) and not operation.locked
        else None
    )
    ensure_locked_activities_preserved(
        schedule, proposed, explicitly_unlocked_id=explicitly_unlocked_id
    )
    return proposed


def _apply_operation(
    schedule: ManualSchedule,
    operation: ManualOperation,
    *,
    trusted_activity_id: UUID | None,
    trusted_day_id: UUID | None,
) -> ManualSchedule:
    if isinstance(operation, AddActivity):
        if trusted_activity_id is None:
            raise ManualScheduleError("MISSING_NEW_ID")
        starts_at, ends_at = schedule.resolve_interval(
            operation.date, operation.start_time, operation.end_time
        )
        cost = operation.cost
        return insert_activity(
            schedule,
            operation.date,
            ScheduledActivity(
                id=trusted_activity_id,
                title=operation.title,
                category=operation.category,
                starts_at=starts_at,
                ends_at=ends_at,
                location_label=operation.location_label,
                cost=(
                    ActivityCost(cost.amount_minor, cost.basis, "user")
                    if cost is not None
                    else ActivityCost()
                ),
            ),
            trusted_day_id,
        )

    source, before = schedule.find(operation.activity_id)
    if before.locked and not isinstance(operation, SetActivityLock):
        raise ManualScheduleError("LOCKED_ACTIVITY")
    if isinstance(operation, RemoveActivity):
        return remove_activity(
            schedule,
            source,
            before.id,
            confirm_empty_itinerary=operation.confirm_empty_itinerary,
        )

    target = source.date
    if isinstance(operation, EditActivity):
        changes = operation.changes
        cost_fields = before.cost
        if "cost" in changes:
            cost = changes["cost"]
            if cost is not None:
                cost_fields = ActivityCost(cost.amount_minor, cost.basis, "user")
            else:
                # A generated row still requires a basis for an unknown amount.
                basis = None if before.origin == "user_entered" else before.cost.basis
                cost_fields = ActivityCost(basis=basis)
        after = replace(
            before,
            title=changes.get("title", before.title),
            category=changes.get("category", before.category),
            location_label=changes.get("location_label", before.location_label),
            cost=cost_fields,
        )
    elif isinstance(operation, MoveActivity):
        target = operation.date
        starts_at, ends_at = schedule.resolve_interval(
            target, operation.start_time, operation.end_time
        )
        after = replace(before, starts_at=starts_at, ends_at=ends_at)
    elif isinstance(operation, SetActivityLock):
        after = replace(before, locked=operation.locked)
    else:
        assert_never(operation)
    return update_activity(schedule, source, before, after, target, trusted_day_id)
