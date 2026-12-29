"""Owner-scoped transaction for a single manual itinerary edit."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.config import DatabaseConfigurationError
from app.db.models import Activity, Trip, TripDay
from app.db.planner_run_repository import get_generation
from app.db.session import get_engine
from app.db.trip_repository import get_owned_trip
from app.domain.feasibility import TripConstraints
from app.domain.manual_evidence import HoursEvidence, PlaceBinding, TravelEvidence
from app.domain.manual_feasibility import ManualIssue
from app.domain.manual_schedule import (
    ActivityCost,
    ManualSchedule,
    ScheduledActivity,
    ScheduleDay,
)
from app.schemas.edited_itineraries import (
    CanonicalSavedItineraryResponse,
    EditedItineraryActivity,
    EditedSavedItinerary,
)
from app.schemas.itineraries import (
    WARNING_CHECK,
    ItineraryFindings,
    ItineraryWarning,
    ReviewedItineraryActivity,
)
from app.schemas.itinerary_mutations import (
    ManualAcknowledgementDetails,
    ManualItineraryMutationRequest,
)
from app.services.feasibility import CHECK_ORDER
from app.services.generation_admission import database_now
from app.services.itinerary_acceptance import (
    SavedItineraryNotFound,
    canonical_saved_itinerary,
)
from app.services.manual_itinerary_validation import (
    ManualMutationValidation,
    validate_manual_mutation,
)
from app.services.trips import TripNotFound, TripStorageUnavailable, TripVersionConflict


class ManualAcknowledgementRequired(ValueError):
    def __init__(self, details: ManualAcknowledgementDetails) -> None:
        self.details = details
        super().__init__("ACKNOWLEDGEMENT_REQUIRED")


class ManualItineraryInfeasible(ValueError):
    def __init__(self, conflicts: tuple[ManualIssue, ...]) -> None:
        self.conflicts = conflicts
        super().__init__("ITINERARY_INFEASIBLE")


def _load_days(db: Session, trip: Trip) -> Sequence[TripDay]:
    return db.scalars(
        select(TripDay)
        .where(TripDay.trip_id == trip.id)
        .options(selectinload(TripDay.activities))
        .execution_options(populate_existing=True)
    ).all()


def _working_schedule(
    trip: Trip,
    saved: CanonicalSavedItineraryResponse,
    days: Sequence[TripDay],
    rows: Mapping[UUID, Activity],
) -> ManualSchedule:
    if trip.currency != "USD":
        raise TripStorageUnavailable
    summaries = {day.id: day.summary for day in days}
    return ManualSchedule(
        TripConstraints(
            trip.start_date,
            trip.end_date,
            trip.timezone,
            trip.traveler_count,
            trip.budget_per_person_minor,
            "USD",
            tuple(trip.interests),
            trip.free_text_constraints,
        ),
        saved.policy.to_domain(),
        tuple(
            ScheduleDay(
                day.id,
                day.date,
                tuple(
                    ScheduledActivity(
                        stop.id,
                        stop.title,
                        stop.category,
                        stop.starts_at,
                        stop.ends_at,
                        origin=(
                            stop.origin
                            if isinstance(stop, EditedItineraryActivity)
                            else "reviewed"
                            if isinstance(stop, ReviewedItineraryActivity)
                            else "synthetic"
                        ),
                        candidate_id=rows[stop.id].candidate_id,
                        location_label=stop.location_label,
                        cost=ActivityCost(
                            stop.estimated_cost_minor,
                            stop.cost_basis,
                            stop.cost_certainty,
                        ),
                        locked=rows[stop.id].locked,
                        notes=rows[stop.id].notes,
                    )
                    for stop in day.activities
                ),
                summaries[day.id],
            )
            for day in saved.days
        ),
    )


_WARNING_MESSAGES = {
    "HOURS_UNKNOWN": "Opening hours could not be verified.",
    "ROUTE_UNVERIFIED": "Travel duration could not be verified.",
    "COST_UNKNOWN": "Some group costs are unknown.",
    "COST_ESTIMATED": "Some costs are estimates.",
    "BUDGET_UNKNOWN": "No numeric budget was supplied.",
    "PREFERENCES_NOT_VERIFIED": "Free-text preferences were not mechanically verified.",
}


def _current_findings(result: ManualMutationValidation) -> ItineraryFindings:
    """Convert validation warnings to the existing canonical read format."""
    schedule = result.projected.schedule
    warnings = [
        ItineraryWarning.model_validate(
            {
                "code": issue.code,
                "activity_ids": (
                    issue.activity_ids[-1:]
                    if issue.code == "ROUTE_UNVERIFIED"
                    else issue.activity_ids
                ),
                "message": _WARNING_MESSAGES[issue.code],
                "severity": "warning",
            }
        )
        for issue in result.feasibility.issues
    ]
    if schedule.trip.free_text_constraints is not None:
        warnings.append(
            ItineraryWarning.model_validate(
                {
                    "code": "PREFERENCES_NOT_VERIFIED",
                    "activity_ids": (),
                    "message": _WARNING_MESSAGES["PREFERENCES_NOT_VERIFIED"],
                    "severity": "warning",
                }
            )
        )
    unverified = {WARNING_CHECK[warning.code] for warning in warnings}
    applicable = {"budget"}
    if any(day.activities for day in schedule.days):
        applicable.update(("temporal", "hours"))
    if any(len(day.activities) > 1 for day in schedule.days):
        applicable.update(("overlap", "travel"))
    return ItineraryFindings.model_validate(
        {
            "status": "UNVERIFIED" if warnings else "FEASIBLE",
            "issues": warnings,
            "coverage": [
                {
                    "category": category,
                    "status": (
                        "unverified"
                        if category in unverified
                        else "passed"
                        if category in applicable
                        else "not_applicable"
                    ),
                }
                for category in CHECK_ORDER
            ],
        }
    )


def _set_travel(
    row: Activity,
    route: TravelEvidence | None,
    buffer_seconds: int,
) -> None:
    row.travel_seconds = route.duration_seconds if route else None
    row.travel_mode = route.mode if route else None
    row.travel_buffer_seconds = buffer_seconds if route else None
    if row.origin != "reviewed":
        row.reviewed_source = None
        return
    if row.reviewed_source is None:
        raise TripStorageUnavailable
    source = dict(row.reviewed_source)
    source.pop("travel_classification", None)
    source.pop("travel_version", None)
    if route is not None:
        if route.provenance is None or route.classification == "synthetic":
            raise TripStorageUnavailable
        source.update(
            travel_classification=route.classification,
            travel_version=route.provenance.version,
        )
    row.reviewed_source = source


def _apply_schedule(
    db: Session,
    trip: Trip,
    saved: CanonicalSavedItineraryResponse,
    days: Sequence[TripDay],
    rows: dict[UUID, Activity],
    result: ManualMutationValidation,
) -> None:
    historical_observations: dict[UUID, datetime] = {
        stop.id: stop.source.observed_at
        for day in saved.days
        for stop in day.activities
        if isinstance(stop, (ReviewedItineraryActivity, EditedItineraryActivity))
        and stop.source is not None
    }
    existing_days = {day.id for day in days}
    evidence = {item.activity_id: item for item in result.projected.evidence}
    findings = _current_findings(result)
    unverified_hours = {
        ident
        for issue in findings.issues
        if issue.code == "HOURS_UNKNOWN"
        for ident in issue.activity_ids
    }
    history: dict[str, object] = {}
    for day in result.projected.schedule.days:
        if day.id not in existing_days:
            db.add(
                TripDay(
                    id=day.id, trip_id=trip.id, local_date=day.date, summary=day.summary
                )
            )
        for index, stop in enumerate(day.activities):
            row = rows.pop(stop.id, None)
            if row is None:
                row = Activity(id=stop.id)
                db.add(row)
            row.trip_day_id, row.sort_order = day.id, index
            row.title, row.category = stop.title, stop.category
            row.starts_at, row.ends_at = stop.starts_at, stop.ends_at
            row.origin, row.candidate_id = stop.origin, stop.candidate_id
            row.location_label, row.notes, row.locked = (
                stop.location_label,
                stop.notes,
                stop.locked,
            )
            row.estimated_cost_minor = stop.cost.amount_minor
            row.cost_basis, row.cost_confidence = stop.cost.basis, stop.cost.certainty
            incoming = evidence[stop.id].incoming_travel
            route = incoming.evidence if incoming else None
            _set_travel(
                row, route, result.projected.schedule.policy.travel_buffer_seconds
            )
            if stop.origin == "reviewed":
                history[str(stop.id)] = {
                    "observed_at": historical_observations[stop.id].isoformat(),
                    "hours_status": "unknown"
                    if stop.id in unverified_hours
                    else "verified",
                    "travel_observed_at": route.window.observed_at.isoformat()
                    if route
                    else None,
                }
    for removed in rows.values():
        db.delete(removed)

    assert trip.itinerary_metadata is not None
    metadata = dict(trip.itinerary_metadata)
    metadata.pop("budget", None)  # The canonical read totals current relational costs.
    if metadata["data_mode"] == "reviewed":
        metadata["activity_history"] = history
    metadata["validation"] = findings.model_dump(mode="json")
    metadata["manually_edited"] = True
    trip.itinerary_metadata = metadata
    trip.version += 1


def persist_manual_itinerary(
    *,
    owner_id: UUID,
    trip_id: UUID,
    request: ManualItineraryMutationRequest,
    hours: tuple[HoursEvidence, ...] = (),
    routes: tuple[TravelEvidence, ...] = (),
) -> EditedSavedItinerary:
    """Apply one edit; evidence is server-only, preloaded, and retention-cleared.

    Facts use the accepted generation's candidate IDs for location keys. Legacy
    rows lack reproducible windows/route scope and are not an evidence source.
    """
    try:
        with Session(get_engine()) as db, db.begin():
            trip = get_owned_trip(
                db, owner_id=owner_id, trip_id=trip_id, for_update=True
            )
            if trip is None:
                raise TripNotFound
            if trip.accepted_generation_id is None:
                raise SavedItineraryNotFound
            if trip.version != request.base_version:
                raise TripVersionConflict(trip.version)
            generation = get_generation(
                db,
                owner_id=owner_id,
                trip_id=trip_id,
                run_id=trip.accepted_generation_id,
            )
            if generation is None or generation.status != "committed":
                raise TripStorageUnavailable
            days = _load_days(db, trip)
            saved = canonical_saved_itinerary(trip, generation.committed_version, days)
            rows = {stop.id: stop for day in days for stop in day.activities}
            before = _working_schedule(trip, saved, days, rows)
            result = validate_manual_mutation(
                before,
                request,
                owner_id=owner_id,
                trip_id=trip_id,
                places={
                    row.id: PlaceBinding(row.candidate_id)
                    for row in rows.values()
                    if row.candidate_id is not None
                },
                hours=hours
                if any(row.origin == "reviewed" for row in rows.values())
                else (),
                routes=routes,
                as_of=database_now(db),
                trusted_activity_id=uuid4(),
                trusted_day_id=uuid4(),
            )
            conflicts = tuple(
                issue
                for issue in result.feasibility.issues
                if issue.severity == "error"
            )
            if conflicts:
                raise ManualItineraryInfeasible(conflicts)
            if result.acknowledgement_required is not None:
                raise ManualAcknowledgementRequired(result.acknowledgement_required)
            _apply_schedule(db, trip, saved, days, rows, result)
            db.flush()
            edited = canonical_saved_itinerary(
                trip, generation.committed_version, _load_days(db, trip)
            )
            if not isinstance(edited, EditedSavedItinerary):
                raise TripStorageUnavailable
            return edited
    except (DatabaseConfigurationError, SQLAlchemyError, ValidationError):
        raise TripStorageUnavailable from None
