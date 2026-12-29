"""Planner ledger queries; callers lock the owned trip and own transactions."""

from typing import Literal
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.db.models.planner_run import PlannerRun


def _owned_generations(owner_id: UUID, trip_id: UUID) -> Select[PlannerRun]:
    return select(PlannerRun).where(
        PlannerRun.owner_id == owner_id,
        PlannerRun.trip_id == trip_id,
        PlannerRun.operation_kind == "generate",
    )


def get_generation_by_key(
    db: Session, *, owner_id: UUID, trip_id: UUID, key: UUID
) -> PlannerRun | None:
    return db.scalar(
        _owned_generations(owner_id, trip_id).where(PlannerRun.idempotency_key == key)
    )


def generation_key_used_on_another_trip(
    db: Session, *, owner_id: UUID, trip_id: UUID, key: UUID
) -> bool:
    return planner_key_used_on_another_trip(
        db, owner_id=owner_id, trip_id=trip_id, key=key, operation="generate"
    )


def planner_key_used_on_another_trip(
    db: Session,
    *,
    owner_id: UUID,
    trip_id: UUID,
    key: UUID,
    operation: Literal["accept", "generate", "manual_edit"],
) -> bool:
    # Owner-wide uniqueness spans trips. Check existence without loading another run.
    conflict = select(PlannerRun.id).where(
        PlannerRun.owner_id == owner_id,
        PlannerRun.trip_id != trip_id,
        PlannerRun.operation_kind == operation,
        PlannerRun.idempotency_key == key,
    )
    return bool(db.scalar(select(conflict.exists())))


def get_acceptance_by_key(
    db: Session, *, owner_id: UUID, trip_id: UUID, key: UUID
) -> PlannerRun | None:
    return db.scalar(
        select(PlannerRun).where(
            PlannerRun.owner_id == owner_id,
            PlannerRun.trip_id == trip_id,
            PlannerRun.operation_kind == "accept",
            PlannerRun.idempotency_key == key,
        )
    )


def get_manual_edit_by_key(
    db: Session, *, owner_id: UUID, trip_id: UUID, key: UUID
) -> PlannerRun | None:
    return db.scalar(
        select(PlannerRun).where(
            PlannerRun.owner_id == owner_id,
            PlannerRun.trip_id == trip_id,
            PlannerRun.operation_kind == "manual_edit",
            PlannerRun.idempotency_key == key,
        )
    )


def get_active_generation(
    db: Session, *, owner_id: UUID, trip_id: UUID
) -> PlannerRun | None:
    return db.scalar(
        _owned_generations(owner_id, trip_id).where(PlannerRun.status == "in_progress")
    )


def get_generation(
    db: Session, *, owner_id: UUID, trip_id: UUID, run_id: UUID
) -> PlannerRun | None:
    return db.scalar(
        _owned_generations(owner_id, trip_id)
        .where(PlannerRun.id == run_id)
        .execution_options(populate_existing=True)
    )
