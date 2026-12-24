"""Persistence invariants only. No generation service or real provider calls."""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Activity, PlannerRun, Trip, TripDay, User

pytestmark = pytest.mark.database
NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)
PROVENANCE: dict[str, object] = {"data_mode": "synthetic", "model_mode": "mock"}


def new_trip(db: Session) -> Trip:
    owner = User(
        oidc_issuer="https://issuer.invalid",
        oidc_subject=str(uuid4()),
        email="planner@example.invalid",
    )
    trip = Trip(
        owner=owner,
        title="Test",
        destination_label="Fixture",
        timezone="UTC",
        start_date=date(2027, 1, 1),
        end_date=date(2027, 1, 2),
        traveler_count=2,
        currency="USD",
    )
    db.add(trip)
    db.flush()
    return trip


def run_for(trip: Trip) -> PlannerRun:
    return PlannerRun(
        trip_id=trip.id,
        owner_id=trip.owner_id,
        operation_kind="generate",
        idempotency_key=uuid4(),
        request_hash=b"x" * 32,
        base_version=1,
        status="in_progress",
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=1),
    )


def stop_for(trip: Trip) -> Activity:
    return Activity(
        day=TripDay(trip=trip, local_date=trip.start_date),
        title="Fictional museum",
        category="culture",
        origin="synthetic",
        candidate_id="c_00000001",
        cost_basis="per_person",
        starts_at=datetime(2027, 1, 1, 9, tzinfo=UTC),
        ends_at=datetime(2027, 1, 1, 10, tzinfo=UTC),
    )


def test_accepted_trip_round_trip_and_cascade(model_session: Session) -> None:
    db = model_session
    trip = new_trip(db)
    run = run_for(trip)
    run.status = "committed"
    run.completed_at = NOW
    run.committed_version = 2
    run.result_snapshot = {**PROVENANCE, "state": "preview"}
    first = stop_for(trip)
    second = Activity(
        day=first.day,
        title="Fictional park",
        category="outdoors",
        origin="synthetic",
        candidate_id="c_00000002",
        location_label="Test district",
        cost_basis="group",
        estimated_cost_minor=0,
        cost_confidence="estimated",
        starts_at=first.ends_at + timedelta(hours=1),
        ends_at=first.ends_at + timedelta(hours=2),
        sort_order=1,
        travel_mode="walking",
        travel_seconds=600,
        travel_buffer_seconds=900,
    )
    db.add_all([run, first, second])
    db.flush()
    trip.accepted_generation_id = run.id
    trip.itinerary_metadata = {**PROVENANCE, "validation": {"status": "UNVERIFIED"}}
    trip.version = 2
    db.commit()
    db.expire_all()
    assert trip.accepted_generation_id == run.id
    assert trip.itinerary_metadata is not None
    assert trip.itinerary_metadata["validation"] == {"status": "UNVERIFIED"}
    assert run.metrics == {} and not run.replace_existing
    assert first.estimated_cost_minor is None and first.travel_seconds is None
    assert second.estimated_cost_minor == 0 and second.cost_confidence == "estimated"
    assert second.travel_seconds == 600 and not second.locked
    trip_id, day_id = trip.id, first.trip_day_id
    db.execute(delete(Trip).where(Trip.id == trip_id))
    assert db.scalar(select(func.count()).where(PlannerRun.trip_id == trip_id)) == 0
    assert db.scalar(select(func.count()).where(Activity.trip_day_id == day_id)) == 0


@pytest.mark.parametrize(
    "metadata",
    [
        None,
        {"data_mode": "live", "model_mode": "mock"},
        {**PROVENANCE, "padding": "x" * 524288},
    ],
    ids=["missing", "live", "oversized"],
)
def test_accepted_metadata_must_be_bounded_and_synthetic(
    model_session: Session, metadata: dict[str, object] | None
) -> None:
    trip = new_trip(model_session)
    run = run_for(trip)
    model_session.add(run)
    model_session.flush()
    trip.accepted_generation_id = run.id
    trip.itinerary_metadata = metadata
    with pytest.raises(IntegrityError, match="ck_trips_itinerary"):
        model_session.flush()


def test_run_key_and_active_scope(model_session: Session) -> None:
    db = model_session
    trip = new_trip(db)
    first = run_for(trip)
    db.add(first)
    db.flush()
    with (
        pytest.raises(IntegrityError, match="uq_planner_runs_active_generation"),
        db.begin_nested(),
    ):
        db.add(run_for(trip))
        db.flush()
    first.status = "preview_ready"
    first.result_snapshot = {**PROVENANCE, "state": "preview"}
    first.completed_at = NOW
    db.flush()
    with (
        pytest.raises(IntegrityError, match="uq_planner_runs_owner_operation_key"),
        db.begin_nested(),
    ):
        duplicate = run_for(trip)
        duplicate.idempotency_key = first.idempotency_key
        db.add(duplicate)
        db.flush()
    accept = run_for(trip)
    accept.operation_kind = "accept"
    accept.idempotency_key = first.idempotency_key
    other = run_for(new_trip(db))
    other.idempotency_key = first.idempotency_key
    db.add_all([accept, other, run_for(trip)])
    db.flush()


def test_cross_owner_run_and_cross_trip_reference_blocked(
    model_session: Session,
) -> None:
    db = model_session
    a, b = new_trip(db), new_trip(db)
    with (
        pytest.raises(IntegrityError, match="fk_planner_runs_owned_trip"),
        db.begin_nested(),
    ):
        wrong = run_for(a)
        wrong.owner_id = b.owner_id
        db.add(wrong)
        db.flush()
    run = run_for(a)
    db.add(run)
    db.flush()
    b.accepted_generation_id = run.id
    b.itinerary_metadata = PROVENANCE
    with pytest.raises(IntegrityError, match="fk_trips_accepted_generation"):
        db.flush()


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"request_hash": b"x"}, "request_hash_length"),
        ({"status": "unknown", "completed_at": NOW}, "status"),
        ({"operation_kind": "replan"}, "operation"),
        ({"base_version": 0}, "versions"),
        ({"committed_version": 2}, "versions"),
        ({"expires_at": None}, "lifecycle"),
        ({"status": "failed", "completed_at": NOW}, "error_code"),
        ({"metrics": {"too_large": "x" * 8192}}, "metrics"),
        (
            {
                "status": "preview_ready",
                "completed_at": NOW,
                "result_snapshot": {"data_mode": "live", "model_mode": "mock"},
            },
            "snapshot",
        ),
        ({"status": "preview_ready", "completed_at": NOW}, "snapshot"),
    ],
)
def test_run_checks(
    model_session: Session, changes: dict[str, object], constraint: str
) -> None:
    run = run_for(new_trip(model_session))
    for key, value in changes.items():
        setattr(run, key, value)
    model_session.add(run)
    with pytest.raises(IntegrityError, match="ck_planner_runs_" + constraint):
        model_session.flush()


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"candidate_id": None}, "source"),
        ({"candidate_id": "google:123"}, "source"),
        ({"cost_basis": None}, "source"),
        ({"cost_confidence": "confirmed"}, "cost_confidence"),
        ({"cost_confidence": "user", "estimated_cost_minor": 0}, "cost_confidence"),
        ({"travel_mode": "walking"}, "travel"),
        (
            {
                "travel_seconds": -1,
                "travel_mode": "walking",
                "travel_buffer_seconds": 900,
            },
            "travel",
        ),
    ],
)
def test_synthetic_activity_checks(
    model_session: Session, changes: dict[str, object], constraint: str
) -> None:
    stop = stop_for(new_trip(model_session))
    for key, value in changes.items():
        setattr(stop, key, value)
    model_session.add(stop)
    with pytest.raises(IntegrityError, match="ck_activities_" + constraint):
        model_session.flush()
