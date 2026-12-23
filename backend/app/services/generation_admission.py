"""Reserve or replay generation before any planning, in one short transaction."""

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from psycopg.errors import UniqueViolation
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import DatabaseConfigurationError
from app.db.models.planner_run import PlannerRun
from app.db.models.trip import Trip
from app.db.planner_run_repository import (
    generation_key_used_on_another_trip,
    get_active_generation,
    get_generation,
    get_generation_by_key,
)
from app.db.session import get_engine
from app.db.trip_repository import get_owned_trip
from app.schemas.itineraries import GenerateItineraryRequest
from app.services.trips import TripNotFound, TripStorageUnavailable, TripVersionConflict

GENERATION_LEASE = timedelta(minutes=1)
_KEY_UNIQUE = "uq_planner_runs_owner_operation_key"
_ACTIVE_UNIQUE = "uq_planner_runs_active_generation"


class GenerationKeyConflict(ValueError):
    """This owner already used the generation key for a different request."""


class GenerationInProgress(ValueError):
    """Another generation holds the trip's active slot."""


class GenerationNoLongerActive(ValueError):
    """A terminal or expired run cannot receive a completion."""


@dataclass(frozen=True, slots=True)
class GenerationTripSnapshot:
    """Planning inputs captured at the reserved version, not live ORM state."""

    trip_id: UUID
    base_version: int
    title: str
    destination_label: str
    timezone: str
    start_date: date
    end_date: date
    traveler_count: int
    currency: str
    budget_per_person_minor: int | None
    interests: tuple[str, ...]
    free_text_constraints: str | None = field(repr=False)


@dataclass(frozen=True, slots=True)
class GenerationReservation:
    """Only a newly reserved operation authorizes running the planner."""

    generation_id: UUID
    expires_at: datetime
    trip: GenerationTripSnapshot


@dataclass(frozen=True, slots=True)
class GenerationReplay:
    generation_id: UUID
    status: str
    result_snapshot: dict[str, object] | None
    error_code: str | None
    expires_at: datetime | None
    preview_expired: bool


def generation_request_hash(trip_id: UUID, request: GenerateItineraryRequest) -> bytes:
    body = {"trip_id": str(trip_id), **request.model_dump(mode="json")}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).digest()


def _lock_owned_trip(db: Session, owner_id: UUID, trip_id: UUID) -> Trip:
    trip = get_owned_trip(db, owner_id=owner_id, trip_id=trip_id, for_update=True)
    if trip is None:
        raise TripNotFound
    return trip


def _database_now(db: Session) -> datetime:
    # Transaction time could predate waiting for the parent lock.
    now: datetime = db.execute(select(func.clock_timestamp())).scalar_one()
    return now


def _expire_active(run: PlannerRun, now: datetime) -> bool:
    if run.status != "in_progress" or run.expires_at is None or run.expires_at > now:
        return False
    run.status = "expired"
    run.error_code = "GENERATION_EXPIRED"
    run.completed_at = now
    return True


def _replay(run: PlannerRun, digest: bytes, now: datetime) -> GenerationReplay:
    if run.request_hash != digest:
        raise GenerationKeyConflict
    _expire_active(run, now)
    return GenerationReplay(
        generation_id=run.id,
        status=run.status,
        result_snapshot=run.result_snapshot,
        error_code=run.error_code,
        expires_at=run.expires_at,
        preview_expired=(
            run.status == "preview_ready"
            and run.expires_at is not None
            and run.expires_at <= now
        ),
    )


def admit_generation(
    *, owner_id: UUID, trip_id: UUID, key: UUID, request: GenerateItineraryRequest
) -> GenerationReservation | GenerationReplay:
    digest = generation_request_hash(trip_id, request)
    try:
        with Session(get_engine()) as db, db.begin():
            trip = _lock_owned_trip(db, owner_id, trip_id)
            existing = get_generation_by_key(
                db, owner_id=owner_id, trip_id=trip_id, key=key
            )
            if existing is not None:
                return _replay(existing, digest, _database_now(db))
            if generation_key_used_on_another_trip(
                db, owner_id=owner_id, trip_id=trip_id, key=key
            ):
                raise GenerationKeyConflict
            if trip.version != request.base_version:
                raise TripVersionConflict(trip.version)

            now = _database_now(db)
            active = get_active_generation(db, owner_id=owner_id, trip_id=trip_id)
            if active is not None:
                if not _expire_active(active, now):
                    raise GenerationInProgress
                # Release the partial index slot before attempting the new insert.
                db.flush()

            expires_at = now + GENERATION_LEASE
            run = PlannerRun(
                trip_id=trip_id,
                owner_id=owner_id,
                operation_kind="generate",
                idempotency_key=key,
                request_hash=digest,
                base_version=request.base_version,
                replace_existing=request.replace_existing,
                status="in_progress",
                created_at=now,
                expires_at=expires_at,
            )
            try:
                with db.begin_nested():
                    db.add(run)
                    db.flush()
            except IntegrityError as error:
                if not isinstance(error.orig, UniqueViolation):
                    raise
                constraint = error.orig.diag.constraint_name
                if constraint not in {_KEY_UNIQUE, _ACTIVE_UNIQUE}:
                    raise
                # After savepoint rollback, READ COMMITTED can see the winner.
                existing = get_generation_by_key(
                    db, owner_id=owner_id, trip_id=trip_id, key=key
                )
                if existing is not None:
                    return _replay(existing, digest, _database_now(db))
                if constraint == _KEY_UNIQUE:
                    raise GenerationKeyConflict from None
                raise GenerationInProgress from None

            return GenerationReservation(
                generation_id=run.id,
                expires_at=expires_at,
                trip=GenerationTripSnapshot(
                    trip_id=trip.id,
                    base_version=trip.version,
                    title=trip.title,
                    destination_label=trip.destination_label,
                    timezone=trip.timezone,
                    start_date=trip.start_date,
                    end_date=trip.end_date,
                    traveler_count=trip.traveler_count,
                    currency=trip.currency,
                    budget_per_person_minor=trip.budget_per_person_minor,
                    interests=tuple(trip.interests),
                    free_text_constraints=trip.free_text_constraints,
                ),
            )
    except (DatabaseConfigurationError, SQLAlchemyError):
        raise TripStorageUnavailable from None


def lock_generation_for_completion(
    db: Session, *, owner_id: UUID, trip_id: UUID, run_id: UUID
) -> PlannerRun:
    """Guard a future outcome write; caller must write within this transaction."""
    trip = _lock_owned_trip(db, owner_id, trip_id)
    run = get_generation(db, owner_id=owner_id, trip_id=trip_id, run_id=run_id)
    if run is None:
        raise TripNotFound
    if (
        run.status != "in_progress"
        or run.expires_at is None
        or run.expires_at <= _database_now(db)
    ):
        raise GenerationNoLongerActive
    if run.base_version != trip.version:
        raise TripVersionConflict(trip.version)
    return run
