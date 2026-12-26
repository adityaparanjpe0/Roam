"""Persistence invariants only. No generation service or real provider calls."""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import DataError, IntegrityError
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


def stop_for(trip: Trip, *, day: TripDay | None = None) -> Activity:
    return Activity(
        day=day if day is not None else TripDay(trip=trip, local_date=trip.start_date),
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


# Fictional records exercise storage only, never a provider.
REVIEWED: dict[str, object] = {
    "data_mode": "reviewed",
    "model_mode": "mock",
    "provider": "mock",
    "model": None,
    "destination_id": "test-city",
    "catalog_version": "test-v1",
    "attribution": "Test fixture, revision 1",
}
LIVE = REVIEWED | {
    "model_mode": "live",
    "provider": "groq",
    "model": "openai/gpt-oss-20b",
}
SOURCE: dict[str, object] = {
    "origin": "original_observation",
    "source_id": "fixture",
    "entity_id": "museum-1",
    "version": "test-v1",
}
LEG = {"travel_classification": "engine_estimate", "travel_version": "routes-v1"}


@pytest.mark.parametrize("metadata", [REVIEWED, LIVE])
def test_reviewed_storage_round_trip(
    model_session: Session, metadata: dict[str, object]
) -> None:
    db = model_session
    trip = new_trip(db)
    run = run_for(trip)
    run.status, run.completed_at, run.committed_version = "committed", NOW, 2
    run.result_snapshot = metadata | {"state": "preview"}
    first = stop_for(trip)
    first.origin, first.reviewed_source = "reviewed", SOURCE
    first.estimated_cost_minor, first.cost_confidence = 0, "confirmed"
    second = Activity(
        day=first.day,
        origin="reviewed",
        candidate_id="c_00000002",
        reviewed_source=SOURCE | LEG | {"entity_id": "museum-2"},
        starts_at=first.ends_at + timedelta(hours=1),
        ends_at=first.ends_at + timedelta(hours=2),
        title="Other fixture",
        category="culture",
        cost_basis="group",
        sort_order=1,
        travel_mode="walking",
        travel_seconds=300,
        travel_buffer_seconds=900,
    )
    db.add_all([run, first, second])
    db.flush()
    trip.accepted_generation_id, trip.itinerary_metadata, trip.version = (
        run.id,
        metadata,
        2,
    )
    db.commit()
    db.expire_all()
    assert trip.itinerary_metadata == metadata
    assert run.result_snapshot == metadata | {"state": "preview"}
    assert first.estimated_cost_minor == 0 and first.reviewed_source == SOURCE
    assert second.travel_seconds == 300 and second.travel_buffer_seconds == 900
    assert second.estimated_cost_minor is None and second.cost_confidence == "unknown"
    assert second.reviewed_source == SOURCE | LEG | {"entity_id": "museum-2"}


@pytest.mark.parametrize(
    "metadata",
    [
        {},
        [],
        "reviewed",
        {"data_mode": "reviewed", "model_mode": "mock"},
        PROVENANCE | {"provider": "groq"},
        PROVENANCE | {"model_mode": "live"},
        REVIEWED | {"provider": None},
        REVIEWED | {"model": "other"},
        LIVE | {"model": None},
        LIVE | {"provider": "mock"},
        LIVE | {"model": "other"},
        LIVE | {"catalog_version": None},
        LIVE | {"catalog_version": 1},
        LIVE | {"attribution": "   "},
        LIVE | {"destination_id": []},
        {k: v for k, v in REVIEWED.items() if k != "model"},
        {k: v for k, v in LIVE.items() if k != "destination_id"},
        {k: v for k, v in LIVE.items() if k != "attribution"},
    ],
)
def test_invalid_provenance_in_both_envelopes(
    model_session: Session, metadata: object
) -> None:
    db = model_session
    trip = new_trip(db)
    run = run_for(trip)
    db.add(run)
    db.flush()
    with (
        pytest.raises(IntegrityError, match="ck_planner_runs_snapshot"),
        db.begin_nested(),
    ):
        run.status, run.completed_at = "preview_ready", NOW
        setattr(run, "result_snapshot", metadata)
        db.flush()
    with pytest.raises(IntegrityError, match="ck_trips_itinerary"), db.begin_nested():
        trip.accepted_generation_id = run.id
        setattr(trip, "itinerary_metadata", metadata)
        db.flush()


@pytest.mark.parametrize(
    "changes",
    [
        {"reviewed_source": None},
        {"reviewed_source": {}},
        {"reviewed_source": SOURCE | {"version": None}},
        {"reviewed_source": SOURCE | {"origin": "google"}},
        {"reviewed_source": SOURCE | {"origin": "wikidata"}},
        {"reviewed_source": SOURCE | {"entity_id": 3}},
        {"reviewed_source": SOURCE | {"raw_response": {}}},
        {"reviewed_source": SOURCE | LEG},
        {"origin": "synthetic"},
        {"origin": "vendor"},
        {"candidate_id": None},
        {"cost_basis": None},
        {"cost_confidence": "confirmed"},
        {"travel_mode": "walking", "travel_seconds": 60, "travel_buffer_seconds": 900},
        {
            "travel_mode": "walking",
            "travel_seconds": 0,
            "travel_buffer_seconds": 900,
            "reviewed_source": SOURCE | LEG,
        },
        {
            "travel_mode": "driving",
            "travel_seconds": 60,
            "travel_buffer_seconds": 900,
            "reviewed_source": SOURCE | LEG,
        },
        {
            "travel_mode": "walking",
            "travel_seconds": 60,
            "travel_buffer_seconds": 900,
            "reviewed_source": SOURCE | LEG | {"travel_classification": None},
        },
    ],
)
def test_invalid_reviewed_activity(
    model_session: Session, changes: dict[str, object]
) -> None:
    stop = stop_for(new_trip(model_session))
    stop.origin, stop.reviewed_source = "reviewed", SOURCE
    for key, value in changes.items():
        setattr(stop, key, value)
    model_session.add(stop)
    with pytest.raises(IntegrityError, match="ck_activities_"):
        model_session.flush()


@pytest.mark.parametrize("column", ["trip", "run"])
def test_reviewed_size_limit_and_json_null(model_session: Session, column: str) -> None:
    from sqlalchemy import JSON

    db = model_session
    trip = new_trip(db)
    run = run_for(trip)
    db.add(run)
    db.flush()
    for invalid in (
        JSON.NULL,
        LIVE | {"padding": "x" * (524288 if column == "trip" else 1048576)},
    ):
        with pytest.raises(IntegrityError), db.begin_nested():
            if column == "trip":
                trip.accepted_generation_id = run.id
                setattr(trip, "itinerary_metadata", invalid)
            else:
                run.status, run.completed_at = "preview_ready", NOW
                setattr(run, "result_snapshot", invalid)
            db.flush()


def test_migrated_provenance_checks_match_model_sql(model_session: Session) -> None:
    """Alembic autogenerate alone does not compare CHECK expressions."""
    from sqlalchemy import CheckConstraint, text

    from app.db.base import Base

    db = model_session
    for table_name, suffixes in (
        ("activities", ("origin", "cost_confidence", "source", "reviewed_source")),
        ("trips", ("itinerary", "manual_itinerary_marker")),
        ("planner_runs", ("operation", "snapshot", "manual_receipt")),
    ):
        table = Base.metadata.tables[table_name]
        # Fixed identifiers and ORM expressions only. Ask PostgreSQL to normalize
        # both definitions so formatting differences do not affect comparison.
        temp = f"expected_{table_name}"
        db.execute(text(f"CREATE TEMP TABLE {temp} (LIKE {table_name}) ON COMMIT DROP"))
        for suffix in suffixes:
            name = f"ck_{table_name}_{suffix}"
            constraint = next(
                c
                for c in table.constraints
                if isinstance(c, CheckConstraint) and c.name == name
            )
            db.execute(
                text(
                    f"ALTER TABLE {temp} ADD CONSTRAINT {name} "
                    f"CHECK ({constraint.sqltext})"
                )
            )
            query = text(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conrelid = CAST(:relation AS regclass) AND conname = :name"
            )
            actual = db.scalar(query, {"relation": table_name, "name": name})
            expected = db.scalar(query, {"relation": temp, "name": name})
            assert actual is not None and actual == expected


def manual_receipt(trip: Trip) -> PlannerRun:
    run = run_for(trip)
    run.operation_kind = "manual_edit"
    run.status = "committed"
    run.base_version = trip.version
    run.committed_version = trip.version + 1
    run.completed_at = NOW
    run.expires_at = None
    run.metrics = {"command": "edit_activity"}
    return run


@pytest.mark.parametrize("origin", ["synthetic", "reviewed"])
def test_manual_cost_override_keeps_source(model_session: Session, origin: str) -> None:
    db = model_session
    trip = new_trip(db)
    stop = stop_for(trip)
    stop.origin = origin
    if origin == "reviewed":
        stop.reviewed_source = SOURCE | LEG
    stop.travel_mode = "walking"
    stop.travel_seconds = 300
    stop.travel_buffer_seconds = 900
    # Place, route and lock values are independent of the effective cost.
    stop.locked = True
    db.add(stop)
    db.flush()
    stop_id = stop.id
    stop.estimated_cost_minor = 0
    stop.cost_confidence = "user"
    stop.cost_basis = "group"
    db.flush()
    db.refresh(stop)
    assert stop.id == stop_id and stop.locked
    assert stop.origin == origin and stop.candidate_id == "c_00000001"
    assert stop.travel_seconds == 300 and stop.cost_confidence == "user"
    assert stop.estimated_cost_minor == 0 and stop.cost_basis == "group"
    assert stop.reviewed_source == (SOURCE | LEG if origin == "reviewed" else None)
    stop.estimated_cost_minor = None
    stop.cost_confidence = "unknown"
    db.flush()
    db.refresh(stop)
    assert stop.estimated_cost_minor is None


@pytest.mark.parametrize(
    "changes",
    [
        {"location_label": "\t "},
        {"estimated_cost_minor": None, "cost_confidence": "unknown"},
        {"cost_basis": "invalid"},
        {"cost_confidence": "confirmed"},
        {"candidate_id": "c_00000001"},
        {"reviewed_source": SOURCE},
        {"travel_mode": "walking", "travel_seconds": 300, "travel_buffer_seconds": 900},
    ],
)
def test_manual_activity_constraints(
    model_session: Session, changes: dict[str, object]
) -> None:
    stop = stop_for(new_trip(model_session))
    stop.origin = "user_entered"
    stop.candidate_id = None
    stop.location_label = "Meet at the north entrance"
    stop.estimated_cost_minor = 0
    stop.cost_confidence = "user"
    stop.cost_basis = "per_person"
    model_session.add(stop)
    model_session.flush()
    with pytest.raises(IntegrityError), model_session.begin_nested():
        for key, value in changes.items():
            setattr(stop, key, value)
        model_session.flush()


def test_manual_location_uses_existing_length_bound(model_session: Session) -> None:
    stop = stop_for(new_trip(model_session))
    stop.origin, stop.candidate_id, stop.cost_basis = "user_entered", None, None
    stop.location_label = "x" * 200
    model_session.add(stop)
    model_session.flush()
    with pytest.raises(DataError, match=r"character varying\(200\)"):
        stop.location_label += "x"
        model_session.flush()


def test_manual_empty_save_and_receipt_do_not_replace_generation(
    model_session: Session,
) -> None:
    db = model_session
    trip = new_trip(db)
    generation = run_for(trip)
    generation.status = "committed"
    generation.completed_at = NOW
    generation.committed_version = 2
    generation.result_snapshot = REVIEWED
    db.add(generation)
    db.flush()
    trip.version = 2
    trip.accepted_generation_id = generation.id
    trip.itinerary_metadata = REVIEWED | {"manually_edited": True}
    receipt = manual_receipt(trip)
    # Idempotency keys remain independent between operations.
    receipt.idempotency_key = generation.idempotency_key
    db.add(receipt)
    trip.version = 3
    db.flush()
    db.expire_all()
    assert trip.days == [] and trip.accepted_generation_id == generation.id
    assert trip.itinerary_metadata == REVIEWED | {"manually_edited": True}
    assert generation.result_snapshot == REVIEWED and receipt.result_snapshot is None
    assert (receipt.base_version, receipt.committed_version) == (2, 3)
    with (
        pytest.raises(IntegrityError, match="uq_planner_runs_owner_operation_key"),
        db.begin_nested(),
    ):
        duplicate = manual_receipt(trip)
        duplicate.idempotency_key = receipt.idempotency_key
        db.add(duplicate)
        db.flush()


def test_reject_false_manual_marker(model_session: Session) -> None:
    trip = new_trip(model_session)
    generation = run_for(trip)
    model_session.add(generation)
    model_session.flush()
    trip.accepted_generation_id = generation.id
    trip.itinerary_metadata = PROVENANCE | {"manually_edited": False}
    with pytest.raises(IntegrityError, match="ck_trips_manual_itinerary_marker"):
        model_session.flush()


@pytest.mark.parametrize(
    "changes",
    [
        {"metrics": {}},
        {"metrics": {"command": "accept"}},
        {"metrics": {"command": "edit_activity", "payload": {}}},
        {"result_snapshot": PROVENANCE},
        {"expires_at": NOW + timedelta(minutes=1)},
        {"replace_existing": True},
        {"committed_version": 9},
        {
            "status": "in_progress",
            "completed_at": None,
            "committed_version": None,
            "expires_at": NOW + timedelta(minutes=1),
        },
    ],
)
def test_manual_receipt_rejects_invalid_state(
    model_session: Session, changes: dict[str, object]
) -> None:
    receipt = manual_receipt(new_trip(model_session))
    for key, value in changes.items():
        setattr(receipt, key, value)
    model_session.add(receipt)
    with pytest.raises(
        IntegrityError, match="ck_planner_runs_(manual_receipt|versions)"
    ):
        model_session.flush()
