"""Exercise the migrated admission ledger with committed, independent sessions."""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager
from datetime import UTC, date, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app.db.models import Activity, PlannerRun, Trip, TripDay, User
from app.db.planner_run_repository import generation_key_used_on_another_trip
from app.db.trip_repository import get_owned_trip
from app.schemas.itineraries import GenerateItineraryRequest
from app.services import generation_admission as admission
from app.services.generation_snapshot import SCHEDULING_POLICY_V1, InvalidGenerationTrip
from app.services.trips import TripNotFound, TripStorageUnavailable, TripVersionConflict
from tests.migration_support import migration_config

pytestmark = pytest.mark.database
REQUEST = GenerateItineraryRequest(base_version=1)
PROVENANCE: dict[str, object] = {"data_mode": "synthetic", "model_mode": "mock"}
PAST = datetime(2000, 1, 1, tzinfo=UTC)


@pytest.fixture(scope="module")
def engine(
    scratch_database: Callable[[], AbstractContextManager[URL]],
) -> Iterator[Engine]:
    with scratch_database() as url:
        engine = create_engine(
            url,
            hide_parameters=True,
            connect_args={"options": "-c statement_timeout=10000"},
        )
        try:
            with engine.connect() as connection:
                command.upgrade(migration_config(connection), "head")
            yield engine
        finally:
            engine.dispose()


@pytest.fixture(autouse=True)
def use_scratch_engine(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(admission, "get_engine", lambda: engine)


def create_trip(engine: Engine, owner_id: UUID | None = None) -> tuple[UUID, UUID]:
    with Session(engine) as db, db.begin():
        if owner_id is None:
            owner = User(
                oidc_issuer="https://issuer.invalid",
                oidc_subject=str(uuid4()),
                email="planner@example.invalid",
            )
            db.add(owner)
            db.flush()
            owner_id = owner.id
        trip = Trip(
            owner_id=owner_id,
            title="Test trip",
            destination_label="Fixture",
            timezone="UTC",
            start_date=date(2027, 1, 1),
            end_date=date(2027, 1, 2),
            traveler_count=2,
            currency="USD",
            interests=["culture"],
        )
        db.add(trip)
        db.flush()
        return owner_id, trip.id


def admit(
    trip: tuple[UUID, UUID], key: UUID, request: GenerateItineraryRequest = REQUEST
) -> admission.GenerationReservation | admission.GenerationReplay:
    owner_id, trip_id = trip
    return admission.admit_generation(
        owner_id=owner_id, trip_id=trip_id, key=key, request=request
    )


def reserve(trip: tuple[UUID, UUID], key: UUID) -> admission.GenerationReservation:
    result = admit(trip, key)
    assert isinstance(result, admission.GenerationReservation)
    return result


def expire_lease(run: PlannerRun) -> None:
    run.created_at = PAST
    run.expires_at = PAST + timedelta(minutes=1)


def test_reservation_keeps_the_locked_version_after_edit(engine: Engine) -> None:
    trip = create_trip(engine)
    first = reserve(trip, uuid4())
    with Session(engine) as db, db.begin():
        stored = db.get_one(Trip, trip[1])
        stored.version = 2
        stored.interests = ["outdoors"]
    assert first.policy == SCHEDULING_POLICY_V1
    assert first.trip.base_version == 1
    assert first.trip.to_proposal_preferences().interests == ["culture"]


def test_invalid_snapshot_does_not_consume_key_or_active_slot(engine: Engine) -> None:
    trip = create_trip(engine)
    key = uuid4()
    with Session(engine) as db, db.begin():
        db.get_one(Trip, trip[1]).interests = []
    with pytest.raises(InvalidGenerationTrip):
        admit(trip, key)
    with Session(engine) as db, db.begin():
        db.get_one(Trip, trip[1]).interests = ["culture"]
    assert reserve(trip, key).trip.interests == ("culture",)


def test_owner_scope_and_normalized_replay(engine: Engine) -> None:
    trip = create_trip(engine)
    other = create_trip(engine)
    key = uuid4()
    first = reserve(trip, key)
    assert first.trip.interests == ("culture",)
    assert admission.generation_request_hash(trip[1], REQUEST) != (
        admission.generation_request_hash(other[1], REQUEST)
    )
    replay = admit(
        trip, key, GenerateItineraryRequest(replace_existing=False, base_version=1)
    )
    assert isinstance(replay, admission.GenerationReplay)
    assert (replay.generation_id, replay.status, replay.expires_at) == (
        first.generation_id,
        "in_progress",
        first.expires_at,
    )
    for missing_or_foreign in ((other[0], trip[1]), (other[0], uuid4())):
        with pytest.raises(TripNotFound):
            admit(missing_or_foreign, key)
    assert reserve(other, key).generation_id != first.generation_id
    with pytest.raises(admission.GenerationKeyConflict):
        admit(
            trip, key, GenerateItineraryRequest(base_version=1, replace_existing=True)
        )
    with pytest.raises(admission.GenerationKeyConflict):
        admit(trip, key, GenerateItineraryRequest(base_version=2))
    with pytest.raises(admission.GenerationKeyConflict):
        admit(create_trip(engine, trip[0]), key)
    with pytest.raises(admission.GenerationInProgress):
        admit(trip, uuid4())


@pytest.mark.parametrize("status", ["preview_ready", "failed", "rejected"])
def test_replay_precedes_version_check_and_does_not_extend_preview(
    engine: Engine, status: str
) -> None:
    trip = create_trip(engine)
    key = uuid4()
    first = reserve(trip, key)
    snapshot = {**PROVENANCE, "state": "preview"} if status == "preview_ready" else None
    error_code = None if snapshot is not None else "NO_FEASIBLE_SCHEDULE"
    with Session(engine) as db, db.begin():
        row = db.get_one(PlannerRun, first.generation_id)
        expire_lease(row)
        row.completed_at = PAST
        row.status = status
        row.result_snapshot = snapshot
        row.error_code = error_code
        db.get_one(Trip, trip[1]).version = 2
    replay = admit(trip, key)
    assert isinstance(replay, admission.GenerationReplay)
    assert (replay.status, replay.result_snapshot, replay.error_code) == (
        status,
        snapshot,
        error_code,
    )
    assert replay.expires_at == PAST + timedelta(minutes=1)
    assert replay.preview_expired == (status == "preview_ready")
    with pytest.raises(TripVersionConflict) as conflict:
        admit(trip, uuid4())
    assert conflict.value.current_version == 2
    with Session(engine) as db:
        assert db.scalars(
            select(PlannerRun.id).where(PlannerRun.trip_id == trip[1])
        ).all() == [first.generation_id]


@pytest.mark.parametrize("replay_first", [False, True])
def test_interruption_expires_under_lock_and_never_restarts_the_key(
    engine: Engine, replay_first: bool
) -> None:
    owner_id, trip_id = trip = create_trip(engine)
    key = uuid4()
    first = reserve(trip, key)
    with Session(engine) as db, db.begin():
        expire_lease(db.get_one(PlannerRun, first.generation_id))
    # Even before another request cleans up the row, late completion is fenced.
    with (
        Session(engine) as db,
        db.begin(),
        pytest.raises(admission.GenerationNoLongerActive),
    ):
        admission.lock_generation_for_completion(
            db, owner_id=owner_id, trip_id=trip_id, run_id=first.generation_id
        )
    if replay_first:
        replay = admit(trip, key)
        assert (
            isinstance(replay, admission.GenerationReplay)
            and replay.status == "expired"
        )
    replacement = reserve(trip, uuid4())
    assert replacement.generation_id != first.generation_id
    replay = admit(trip, key)
    assert isinstance(replay, admission.GenerationReplay)
    assert (replay.generation_id, replay.status, replay.error_code) == (
        first.generation_id,
        "expired",
        "GENERATION_EXPIRED",
    )
    with Session(engine) as db, db.begin():
        assert db.get_one(PlannerRun, first.generation_id).completed_at is not None
        for run_id, error in (
            (first.generation_id, admission.GenerationNoLongerActive),
            (uuid4(), TripNotFound),
        ):
            with pytest.raises(error):
                admission.lock_generation_for_completion(
                    db, owner_id=owner_id, trip_id=trip_id, run_id=run_id
                )
        assert (
            admission.lock_generation_for_completion(
                db, owner_id=owner_id, trip_id=trip_id, run_id=replacement.generation_id
            ).id
            == replacement.generation_id
        )


def test_completion_rechecks_version_even_with_cached_trip(engine: Engine) -> None:
    owner_id, trip_id = trip = create_trip(engine)
    first = reserve(trip, uuid4())
    with Session(engine) as db, db.begin():
        cached = db.get_one(Trip, trip_id)
        with Session(engine) as writer, writer.begin():
            writer.get_one(Trip, trip_id).version = 2
        assert cached.version == 1
        with pytest.raises(TripVersionConflict):
            admission.lock_generation_for_completion(
                db, owner_id=owner_id, trip_id=trip_id, run_id=first.generation_id
            )


def test_generation_does_not_change_accepted_or_locked_records(engine: Engine) -> None:
    trip = create_trip(engine)
    accepted = reserve(trip, uuid4())
    with Session(engine) as db, db.begin():
        stored = db.get_one(Trip, trip[1])
        run = db.get_one(PlannerRun, accepted.generation_id)
        run.status = "committed"
        run.committed_version = 2
        run.completed_at = run.created_at
        stored.accepted_generation_id = run.id
        stored.itinerary_metadata = PROVENANCE
        stored.version = 2
        day = TripDay(trip=stored, local_date=stored.start_date)
        activity = Activity(
            day=day,
            title="Locked stop",
            category="culture",
            locked=True,
            starts_at=datetime(2027, 1, 1, 9, tzinfo=UTC),
            ends_at=datetime(2027, 1, 1, 10, tzinfo=UTC),
        )
        db.add(activity)
        db.flush()
        activity_id = activity.id
    result = admit(
        trip, uuid4(), GenerateItineraryRequest(base_version=2, replace_existing=True)
    )
    assert isinstance(result, admission.GenerationReservation)
    with Session(engine) as db:
        stored = db.get_one(Trip, trip[1])
        assert (
            stored.version,
            stored.accepted_generation_id,
            stored.itinerary_metadata,
        ) == (2, accepted.generation_id, PROVENANCE)
        assert db.get_one(Activity, activity_id).locked
        assert db.get_one(PlannerRun, result.generation_id).replace_existing


@pytest.mark.parametrize("same_key", [True, False])
def test_concurrent_same_trip_admits_only_one(
    engine: Engine, same_key: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    trip = create_trip(engine)
    key = uuid4()
    barrier = Barrier(2, timeout=5)

    def lock_together(
        db: Session, *, owner_id: UUID, trip_id: UUID, for_update: bool
    ) -> Trip | None:
        db.connection()  # Ensure both independent connections are open before locking.
        barrier.wait()
        return get_owned_trip(
            db, owner_id=owner_id, trip_id=trip_id, for_update=for_update
        )

    monkeypatch.setattr(admission, "get_owned_trip", lock_together)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(admit, trip, chosen)
            for chosen in (key, key if same_key else uuid4())
        ]
        errors = [future.exception(timeout=12) for future in futures]
        results = [
            future.result()
            for future, error in zip(futures, errors, strict=True)
            if error is None
        ]
    reservations = [
        result
        for result in results
        if isinstance(result, admission.GenerationReservation)
    ]
    assert len(reservations) == 1
    if same_key:
        replays = [
            result
            for result in results
            if isinstance(result, admission.GenerationReplay)
        ]
        assert (
            len(replays) == 1
            and replays[0].generation_id == reservations[0].generation_id
        )
    else:
        assert (
            sum(isinstance(error, admission.GenerationInProgress) for error in errors)
            == 1
        )
    with Session(engine) as db:
        assert db.scalars(
            select(PlannerRun.id).where(PlannerRun.trip_id == trip[1])
        ).all() == [reservations[0].generation_id]


def test_concurrent_cross_trip_key_collision_rolls_back_expiration(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = create_trip(engine)
    second = create_trip(engine, first[0])
    expired = [reserve(trip, uuid4()) for trip in (first, second)]
    with Session(engine) as db, db.begin():
        for reservation in expired:
            expire_lease(db.get_one(PlannerRun, reservation.generation_id))

    barrier = Barrier(2, timeout=5)

    def check_together(
        db: Session, *, owner_id: UUID, trip_id: UUID, key: UUID
    ) -> bool:
        used = generation_key_used_on_another_trip(
            db, owner_id=owner_id, trip_id=trip_id, key=key
        )
        barrier.wait()  # Both transactions really miss the key before either inserts.
        return used

    key = uuid4()
    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=2) as pool:
        patch.setattr(admission, "generation_key_used_on_another_trip", check_together)
        futures = [pool.submit(admit, trip, key) for trip in (first, second)]
        (winner,) = [
            i
            for i, future in enumerate(futures)
            if future.exception(timeout=12) is None
        ]
        assert isinstance(
            futures[1 - winner].exception(), admission.GenerationKeyConflict
        )
    with Session(engine) as db:
        assert db.get_one(PlannerRun, expired[winner].generation_id).status == "expired"
        assert (
            db.get_one(PlannerRun, expired[1 - winner].generation_id).status
            == "in_progress"
        )
    assert isinstance(
        admit((first, second)[1 - winner], uuid4()), admission.GenerationReservation
    )


def test_active_index_conflict_has_safe_outcome(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    trip = create_trip(engine)
    first = reserve(trip, uuid4())
    # Force the PostgreSQL backstop instead of the ordinary pre-insert check.
    monkeypatch.setattr(
        admission, "get_active_generation", lambda *args, **kwargs: None
    )
    with pytest.raises(admission.GenerationInProgress):
        admit(trip, uuid4())
    with Session(engine) as db:
        assert db.scalars(
            select(PlannerRun.id).where(PlannerRun.trip_id == trip[1])
        ).all() == [first.generation_id]


def test_unexpected_integrity_error_is_not_a_conflict(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    trip = create_trip(engine)
    first = reserve(trip, uuid4())
    with Session(engine) as db, db.begin():
        expire_lease(db.get_one(PlannerRun, first.generation_id))
    with monkeypatch.context() as patch:
        patch.setattr(
            admission, "generation_request_hash", lambda *args: b"invalid digest"
        )
        with pytest.raises(TripStorageUnavailable):
            admit(trip, uuid4())
    with Session(engine) as db:
        assert db.get_one(PlannerRun, first.generation_id).status == "in_progress"
    reserve(trip, uuid4())
