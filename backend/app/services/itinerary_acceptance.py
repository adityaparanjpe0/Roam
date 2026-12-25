"""Explicit acceptance and canonical reads; no planning or provider calls."""

from dataclasses import asdict
from typing import Literal
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from psycopg.errors import UniqueViolation
from pydantic import ValidationError
from sqlalchemy import and_, delete, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.core.config import DatabaseConfigurationError
from app.db.models import Activity, PlannerRun, Trip, TripDay
from app.db.planner_run_repository import (
    get_acceptance_by_key,
    get_generation,
    planner_key_used_on_another_trip,
)
from app.db.session import get_engine
from app.db.trip_repository import (
    get_owned_trip,
    has_locked_owned_activities,
    has_owned_trip_days,
)
from app.domain.feasibility import BudgetSummary
from app.domain.feasibility_temporal import resolve_local_time
from app.schemas.itineraries import AcceptItineraryRequest, SavedItinerary
from app.services.generation_admission import database_now, planner_request_hash
from app.services.generation_preview import StoredPreview
from app.services.generation_snapshot import SCHEDULING_POLICY_V1
from app.services.trips import (
    TripLockedActivity,
    TripNotFound,
    TripStorageUnavailable,
    TripVersionConflict,
)


class SavedItineraryNotFound(ValueError):
    """The owned trip has no accepted itinerary."""


class AcceptanceRejected(ValueError):
    """Safe operation failures for the future HTTP boundary."""

    def __init__(
        self,
        code: Literal[
            "IDEMPOTENCY_CONFLICT",
            "PREVIEW_EXPIRED",
            "PREVIEW_NOT_READY",
            "PREVIEW_NOT_ELIGIBLE",
            "ACKNOWLEDGEMENT_REQUIRED",
            "REPLACEMENT_REQUIRED",
        ],
    ) -> None:
        self.code = code
        super().__init__(code)


def _check_stored_schedule(trip: Trip, preview: StoredPreview) -> None:
    """Check hard invariants representable without retaining raw stage evidence."""
    if (
        preview.timezone != trip.timezone
        or preview.policy != SCHEDULING_POLICY_V1
        or preview.days[0].date != trip.start_date
        or preview.days[-1].date != trip.end_date
        or preview.budget.currency != trip.currency
    ):
        raise TripStorageUnavailable
    coverage = {item.category: item.status for item in preview.validation.coverage}
    preferences = bool(trip.free_text_constraints)
    if coverage["preferences"] != ("unverified" if preferences else "not_applicable"):
        raise TripStorageUnavailable

    zone = ZoneInfo(trip.timezone)
    policy = preview.policy
    confirmed = estimated = unknown = 0
    for day in preview.days:
        if day.id != uuid5(preview.generation_id, day.date.isoformat()):
            raise TripStorageUnavailable
        previous_end = None
        for activity in day.activities:
            local_start = activity.starts_at.astimezone(zone)
            local_end = activity.ends_at.astimezone(zone)
            if (
                local_start.hour * 60 + local_start.minute < policy.daily_start_minute
                or local_end.hour * 60 + local_end.minute > policy.daily_end_minute
                or resolve_local_time(day.date, local_start.strftime("%H:%M"), zone)
                != activity.starts_at
                or resolve_local_time(day.date, local_end.strftime("%H:%M"), zone)
                != activity.ends_at
            ):
                raise TripStorageUnavailable
            duration = (activity.ends_at - activity.starts_at).total_seconds()
            if (
                not policy.min_activity_seconds
                <= duration
                <= policy.max_activity_seconds
            ):
                raise TripStorageUnavailable
            if previous_end is not None:
                leg = activity.travel_from_previous
                if (
                    leg is None
                    or leg.duration_seconds is None
                    or (activity.starts_at - previous_end).total_seconds()
                    < leg.duration_seconds + leg.buffer_seconds
                ):
                    raise TripStorageUnavailable
            previous_end = activity.ends_at
            amount = activity.estimated_cost_minor
            if amount is None:
                unknown += 1
            else:
                group_amount = (
                    amount * trip.traveler_count
                    if activity.cost_basis == "per_person"
                    else amount
                )
                if activity.cost_certainty == "confirmed":
                    confirmed += group_amount
                else:
                    estimated += group_amount

    group_budget = (
        trip.budget_per_person_minor * trip.traveler_count
        if trip.budget_per_person_minor is not None
        else None
    )
    summary = BudgetSummary("USD", group_budget, confirmed, estimated, unknown)
    if preview.budget.model_dump() != {
        **asdict(summary),
        "known_group_minor": summary.known_group_minor,
    }:
        raise TripStorageUnavailable


def _replace_days(db: Session, trip: Trip, preview: StoredPreview) -> None:
    # Delete first to release local-date uniqueness. The FK cascades to activities;
    # both the delete and all inserts are still in the same transaction.
    db.execute(delete(TripDay).where(TripDay.trip_id == trip.id))
    for day in preview.days:
        db.add(
            TripDay(
                id=day.id,
                trip_id=trip.id,
                local_date=day.date,
                activities=[
                    Activity(
                        id=stop.id,
                        title=stop.title,
                        category=stop.category,
                        origin="synthetic",
                        candidate_id=preview.candidate_ids[stop.id],
                        location_label=stop.location_label,
                        starts_at=stop.starts_at,
                        ends_at=stop.ends_at,
                        sort_order=index,
                        estimated_cost_minor=stop.estimated_cost_minor,
                        cost_basis=stop.cost_basis,
                        cost_confidence=stop.cost_certainty,
                        travel_mode=stop.travel_from_previous.mode
                        if stop.travel_from_previous
                        else None,
                        travel_seconds=stop.travel_from_previous.duration_seconds
                        if stop.travel_from_previous
                        else None,
                        travel_buffer_seconds=stop.travel_from_previous.buffer_seconds
                        if stop.travel_from_previous
                        else None,
                    )
                    for index, stop in enumerate(day.activities)
                ],
            )
        )


def accept_itinerary(
    *, owner_id: UUID, trip_id: UUID, key: UUID, request: AcceptItineraryRequest
) -> SavedItinerary:
    digest = planner_request_hash(trip_id, request)
    try:
        with Session(get_engine()) as db, db.begin():
            trip = get_owned_trip(
                db, owner_id=owner_id, trip_id=trip_id, for_update=True
            )
            if trip is None:
                raise TripNotFound
            previous = get_acceptance_by_key(
                db, owner_id=owner_id, trip_id=trip_id, key=key
            )
            if previous is not None:
                if previous.request_hash != digest:
                    raise AcceptanceRejected("IDEMPOTENCY_CONFLICT")
                saved = SavedItinerary.model_validate(previous.result_snapshot)
                if (
                    previous.status != "committed"
                    or saved.trip_id != trip.id
                    or saved.generation_id != request.generation_id
                    or saved.trip_version != previous.committed_version
                    or saved.saved_at != previous.completed_at
                ):
                    raise TripStorageUnavailable
                return saved
            if planner_key_used_on_another_trip(
                db, owner_id=owner_id, trip_id=trip_id, key=key, operation="accept"
            ):
                raise AcceptanceRejected("IDEMPOTENCY_CONFLICT")
            if trip.version != request.base_version:
                raise TripVersionConflict(trip.version)

            run = get_generation(
                db, owner_id=owner_id, trip_id=trip_id, run_id=request.generation_id
            )
            if run is None:
                raise TripNotFound
            if run.base_version != trip.version:
                raise TripVersionConflict(trip.version)
            if run.status != "preview_ready" or run.expires_at is None:
                raise AcceptanceRejected("PREVIEW_NOT_READY")
            now = database_now(db)
            if now >= run.expires_at:
                raise AcceptanceRejected("PREVIEW_EXPIRED")
            if (
                run.result_snapshot
                and run.result_snapshot.get("data_mode") == "reviewed"
            ):
                # Never materialize reviewed stops through the synthetic writer.
                raise AcceptanceRejected("PREVIEW_NOT_ELIGIBLE")
            preview = StoredPreview.model_validate(run.result_snapshot)
            if (
                preview.trip_id != trip.id
                or preview.generation_id != run.id
                or preview.trip_version != trip.version
                or preview.expires_at != run.expires_at
            ):
                raise TripStorageUnavailable
            if not preview.validation.save_eligible:
                raise AcceptanceRejected("PREVIEW_NOT_ELIGIBLE")
            _check_stored_schedule(trip, preview)
            if (
                preview.validation.acknowledgement_required
                and not request.acknowledge_warnings
            ):
                raise AcceptanceRejected("ACKNOWLEDGEMENT_REQUIRED")
            if trip.accepted_generation_id is not None or has_owned_trip_days(
                db, owner_id=owner_id, trip_id=trip_id
            ):
                if not run.replace_existing:
                    raise AcceptanceRejected("REPLACEMENT_REQUIRED")
                if has_locked_owned_activities(db, owner_id=owner_id, trip_id=trip_id):
                    raise TripLockedActivity

            now = database_now(db)
            if now >= run.expires_at:
                raise AcceptanceRejected("PREVIEW_EXPIRED")
            version = trip.version + 1
            saved = SavedItinerary.model_validate(
                preview.model_dump(exclude={"state", "expires_at", "candidate_ids"})
                | {"state": "saved", "saved_at": now, "trip_version": version}
            )
            db.add(
                PlannerRun(
                    trip_id=trip.id,
                    owner_id=owner_id,
                    operation_kind="accept",
                    idempotency_key=key,
                    request_hash=digest,
                    base_version=trip.version,
                    committed_version=version,
                    status="committed",
                    created_at=now,
                    completed_at=now,
                    result_snapshot=saved.model_dump(mode="json"),
                    metrics={"acknowledged_warnings": request.acknowledge_warnings},
                )
            )
            # Resolve owner-wide key races before rewriting any canonical rows.
            db.flush()
            _replace_days(db, trip, preview)
            trip.version = version
            trip.accepted_generation_id = run.id
            trip.itinerary_metadata = saved.model_dump(
                mode="json",
                exclude={
                    "state",
                    "days",
                    "timezone",
                    "trip_id",
                    "trip_version",
                    "generation_id",
                },
            )
            # Keep the generation's original preview and expiry for generation replay.
            run.status = "committed"
            run.committed_version = version
            return saved  # The transaction context commits before returning.
    except IntegrityError as error:
        if isinstance(error.orig, UniqueViolation) and (
            error.orig.diag.constraint_name == "uq_planner_runs_owner_operation_key"
        ):
            raise AcceptanceRejected("IDEMPOTENCY_CONFLICT") from None
        raise TripStorageUnavailable from None
    except (DatabaseConfigurationError, SQLAlchemyError, ValidationError):
        raise TripStorageUnavailable from None


def retrieve_saved_itinerary(owner_id: UUID, trip_id: UUID) -> SavedItinerary:
    try:
        with Session(get_engine()) as db, db.begin():
            # One statement sees a consistent trip/day/activity snapshot even
            # when a replacement commits concurrently under READ COMMITTED.
            row = (
                db.execute(
                    select(Trip, PlannerRun.committed_version)
                    .outerjoin(
                        PlannerRun,
                        and_(
                            PlannerRun.id == Trip.accepted_generation_id,
                            PlannerRun.trip_id == Trip.id,
                            PlannerRun.owner_id == Trip.owner_id,
                            PlannerRun.operation_kind == "generate",
                            PlannerRun.status == "committed",
                        ),
                    )
                    .options(joinedload(Trip.days).joinedload(TripDay.activities))
                    .where(Trip.id == trip_id, Trip.owner_id == owner_id)
                )
                .unique()
                .one_or_none()
            )
            if row is None:
                raise TripNotFound
            trip, committed_version = row
            if trip.accepted_generation_id is None:
                raise SavedItineraryNotFound
            if (
                trip.itinerary_metadata is None
                or committed_version is None
                or committed_version > trip.version
            ):
                raise TripStorageUnavailable
            days = []
            for day in sorted(trip.days, key=lambda row: row.local_date):
                activities = []
                for stop in sorted(
                    day.activities,
                    key=lambda row: (row.starts_at, row.sort_order, row.id),
                ):
                    if stop.origin != "synthetic":
                        raise TripStorageUnavailable
                    activities.append(
                        {
                            "id": stop.id,
                            "title": stop.title,
                            "category": stop.category,
                            "location_label": stop.location_label,
                            "starts_at": stop.starts_at,
                            "ends_at": stop.ends_at,
                            "estimated_cost_minor": stop.estimated_cost_minor,
                            "cost_certainty": stop.cost_confidence,
                            "cost_basis": stop.cost_basis,
                            "travel_from_previous": {
                                "status": "available",
                                "mode": stop.travel_mode,
                                "duration_seconds": stop.travel_seconds,
                                "buffer_seconds": stop.travel_buffer_seconds,
                            }
                            if stop.travel_seconds is not None
                            else None,
                        }
                    )
                days.append(
                    {"id": day.id, "date": day.local_date, "activities": activities}
                )
            return SavedItinerary.model_validate(
                trip.itinerary_metadata
                | {
                    "state": "saved",
                    "trip_id": trip.id,
                    "trip_version": trip.version,
                    "generation_id": trip.accepted_generation_id,
                    "timezone": trip.timezone,
                    "days": days,
                }
            )
    except (DatabaseConfigurationError, SQLAlchemyError, ValidationError):
        raise TripStorageUnavailable from None
