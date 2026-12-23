"""Owner-scoped acceptance, replay and canonical reads against real PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from typing import Literal
from uuid import UUID, uuid4, uuid5

import pytest
from sqlalchemy import Engine, event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.models import Activity, PlannerRun, Trip, TripDay
from app.db.planner_run_repository import planner_key_used_on_another_trip
from app.db.trip_repository import get_owned_trip
from app.schemas.itineraries import (
    AcceptItineraryRequest,
    GenerateItineraryRequest,
    SavedItinerary,
)
from app.services import itinerary_acceptance as service
from app.services.generation_admission import database_now
from app.services.generation_preview import StoredPreview
from app.services.trips import (
    TripLockedActivity,
    TripNotFound,
    TripStorageUnavailable,
    TripVersionConflict,
)
from tests.integration.test_generation_admission import create_trip
from tests.integration.test_generation_admission import engine as engine
from tests.integration.test_itinerary_generation import generate, setup_trip
from tests.integration.test_itinerary_generation import offline as offline

pytestmark = pytest.mark.database


@pytest.fixture(autouse=True)
def acceptance_engine(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "get_engine", lambda: engine)


def request_preview(
    trip: tuple[UUID, UUID], *, version: int = 1, replace_existing: bool = False
) -> AcceptItineraryRequest:
    generation = generate(
        trip,
        uuid4(),
        GenerateItineraryRequest(
            base_version=version, replace_existing=replace_existing
        ),
    )
    assert generation.preview is not None
    return AcceptItineraryRequest(
        base_version=version,
        generation_id=generation.generation_id,
        acknowledge_warnings=True,
    )


def accept(
    trip: tuple[UUID, UUID], request: AcceptItineraryRequest, key: UUID | None = None
) -> SavedItinerary:
    return service.accept_itinerary(
        owner_id=trip[0], trip_id=trip[1], key=key or uuid4(), request=request
    )


def test_accept_and_retrieve_from_canonical_rows(engine: Engine) -> None:
    trip = setup_trip(engine)
    generation_key = uuid4()
    generated = generate(trip, generation_key)
    request = AcceptItineraryRequest(
        base_version=1, generation_id=generated.generation_id, acknowledge_warnings=True
    )
    key = uuid4()
    saved = accept(trip, request, key)
    assert saved.state == "saved" and saved.trip_version == 2
    assert saved.budget.unknown_cost_count == 4
    assert saved.validation.acknowledgement_required
    assert saved.data_mode == "synthetic" and saved.model_mode == "mock"
    assert service.retrieve_saved_itinerary(*trip) == saved
    assert accept(trip, request, key) == saved
    generation_replay = generate(trip, generation_key)
    assert (
        generation_replay.status == "committed"
        and generation_replay.preview == generated.preview
    )
    with Session(engine) as db, db.begin():
        generation = db.get_one(PlannerRun, request.generation_id)
        assert generation.status == "committed" and generation.committed_version == 2
        assert (
            generation.result_snapshot
            and generation.result_snapshot["state"] == "preview"
        )
        accepted = db.scalars(
            select(PlannerRun).where(PlannerRun.idempotency_key == key)
        ).one()
        assert accepted.metrics == {"acknowledged_warnings": True}
        assert db.get_one(Trip, trip[1]).accepted_generation_id == generation.id
        row = db.get_one(Activity, saved.days[0].activities[0].id)
        assert row.estimated_cost_minor is None and row.candidate_id == "c_copperbake"
        row.title = "Persisted Row"
        # A later permitted title update advances the trip version, not replay.
        db.get_one(Trip, trip[1]).version = 3
    loaded = service.retrieve_saved_itinerary(*trip)
    assert (
        loaded.days[0].activities[0].title == "Persisted Row"
        and loaded.trip_version == 3
    )
    assert accept(trip, request, key) == saved


def test_multiple_days_stable_ids_order_and_zero_cost(engine: Engine) -> None:
    trip = setup_trip(engine)
    request = request_preview(trip)
    with Session(engine) as db, db.begin():
        run = db.get_one(PlannerRun, request.generation_id)
        preview = StoredPreview.model_validate(run.result_snapshot)
        first = preview.days[0]
        extra_date = first.date + timedelta(days=1)
        extra_candidate = "c_glazevault"
        extra_id = uuid5(run.id, extra_candidate)
        free_stop = first.activities[0].model_copy(
            update={
                "id": extra_id,
                "title": "Glazefox Ceramic Vault",
                "category": "culture",
                "estimated_cost_minor": 0,
                "cost_certainty": "confirmed",
                "starts_at": first.activities[0].starts_at + timedelta(days=1),
                "ends_at": first.activities[0].ends_at + timedelta(days=1),
            }
        )
        extra = first.model_copy(
            update={
                "id": uuid5(run.id, extra_date.isoformat()),
                "date": extra_date,
                "activities": (free_stop,),
            }
        )
        # Author a second local day with an explicit hours warning and free stop.
        validation = preview.validation.model_copy(
            update={
                "issues": tuple(
                    warning.model_copy(
                        update={"activity_ids": (*warning.activity_ids, extra_id)}
                    )
                    if warning.code == "HOURS_UNKNOWN"
                    else warning
                    for warning in preview.validation.issues
                ),
            }
        )
        run.result_snapshot = preview.model_copy(
            update={
                "days": (first, extra),
                "candidate_ids": {**preview.candidate_ids, extra_id: extra_candidate},
                "validation": validation,
            }
        ).model_dump(mode="json")
        db.get_one(Trip, trip[1]).end_date = extra_date
    saved = accept(trip, request)
    assert [len(day.activities) for day in saved.days] == [4, 1]
    assert saved.days[1].activities[0].id == extra_id
    assert saved.days[1].activities[0].estimated_cost_minor == 0
    assert saved.days[0].activities[1].travel_from_previous is not None
    with Session(engine) as db, db.begin():
        for index, stop in enumerate(saved.days[0].activities):
            db.get_one(Activity, stop.id).sort_order = 3 - index
    assert service.retrieve_saved_itinerary(*trip) == saved


def test_ownership_missing_and_warning_acknowledgement(engine: Engine) -> None:
    trip, other = setup_trip(engine), setup_trip(engine)
    with pytest.raises(service.SavedItineraryNotFound):
        service.retrieve_saved_itinerary(*trip)
    with pytest.raises(TripNotFound):
        service.retrieve_saved_itinerary(other[0], trip[1])
    request = request_preview(trip)
    for pair, data in (
        ((other[0], trip[1]), request),
        (other, request),
        (trip, request.model_copy(update={"generation_id": uuid4()})),
        ((other[0], uuid4()), request),
    ):
        with pytest.raises(TripNotFound):
            accept(pair, data)
    key = uuid4()
    with pytest.raises(service.AcceptanceRejected, match="ACKNOWLEDGEMENT_REQUIRED"):
        accept(trip, request.model_copy(update={"acknowledge_warnings": False}), key)
    assert accept(trip, request, key).validation.acknowledgement_required
    with pytest.raises(service.AcceptanceRejected, match="IDEMPOTENCY_CONFLICT"):
        accept(trip, request.model_copy(update={"acknowledge_warnings": False}), key)


def test_replacement_intent_locks_and_historical_replay(engine: Engine) -> None:
    trip = setup_trip(engine)
    request, key = request_preview(trip), uuid4()
    original = accept(trip, request, key)
    with pytest.raises(service.AcceptanceRejected, match="REPLACEMENT_REQUIRED"):
        accept(trip, request_preview(trip, version=2))
    replacement = request_preview(trip, version=2, replace_existing=True)
    alternate = request_preview(trip, version=2, replace_existing=True)
    stop_id = original.days[0].activities[0].id
    with Session(engine) as db, db.begin():
        db.get_one(Activity, stop_id).locked = True
    with pytest.raises(TripLockedActivity):
        accept(trip, replacement)
    assert service.retrieve_saved_itinerary(*trip) == original
    with Session(engine) as db, db.begin():
        db.get_one(Activity, stop_id).locked = False
    new = accept(trip, replacement)
    assert new.trip_version == 3 and new.generation_id == replacement.generation_id
    assert service.retrieve_saved_itinerary(*trip) == new
    assert accept(trip, request, key) == original
    with Session(engine) as db:
        assert db.get(Activity, stop_id) is None
    with pytest.raises(TripVersionConflict):
        accept(trip, alternate)


@pytest.mark.parametrize("stale", ["request", "preview", "expired"])
def test_stale_trip_or_expired_preview_cannot_commit(
    engine: Engine, stale: str
) -> None:
    trip = setup_trip(engine)
    request = request_preview(trip)
    with Session(engine) as db, db.begin():
        if stale == "expired":
            run = db.get_one(PlannerRun, request.generation_id)
            run.expires_at = database_now(db)
        else:
            db.get_one(Trip, trip[1]).version = 2
    if stale == "expired":
        with pytest.raises(service.AcceptanceRejected, match="PREVIEW_EXPIRED"):
            accept(trip, request)
    else:
        if stale == "preview":
            request = request.model_copy(update={"base_version": 2})
        with pytest.raises(TripVersionConflict):
            accept(trip, request)
    with pytest.raises(service.SavedItineraryNotFound):
        service.retrieve_saved_itinerary(*trip)


def test_blocked_preview_cannot_be_acknowledged(engine: Engine) -> None:
    trip = setup_trip(engine, "outdoors")
    with pytest.raises(service.AcceptanceRejected, match="PREVIEW_NOT_ELIGIBLE"):
        accept(trip, request_preview(trip))


@pytest.mark.parametrize("corruption", ["schema", "identity", "travel", "budget"])
def test_invalid_or_inconsistent_stored_preview_fails_closed(
    engine: Engine, corruption: str
) -> None:
    trip = setup_trip(engine)
    request = request_preview(trip)
    with Session(engine) as db, db.begin():
        run = db.get_one(PlannerRun, request.generation_id)
        preview = StoredPreview.model_validate(run.result_snapshot)
        if corruption == "schema":
            run.result_snapshot = {"data_mode": "synthetic", "model_mode": "mock"}
        elif corruption == "identity":
            run.result_snapshot = preview.model_copy(
                update={"trip_id": uuid4()}
            ).model_dump(mode="json")
        elif corruption == "budget":
            budget = preview.budget.model_copy(
                update={"confirmed_group_minor": 1, "known_group_minor": 1}
            )
            run.result_snapshot = preview.model_copy(
                update={"budget": budget}
            ).model_dump(mode="json")
        else:
            day = preview.days[0]
            stop = day.activities[1]
            assert stop.travel_from_previous is not None
            leg = stop.travel_from_previous.model_copy(update={"duration_seconds": 600})
            day = day.model_copy(
                update={
                    "activities": (
                        day.activities[0],
                        stop.model_copy(update={"travel_from_previous": leg}),
                        *day.activities[2:],
                    )
                }
            )
            run.result_snapshot = preview.model_copy(
                update={"days": (day,)}
            ).model_dump(mode="json")
    with pytest.raises(TripStorageUnavailable):
        accept(trip, request)
    with pytest.raises(service.SavedItineraryNotFound):
        service.retrieve_saved_itinerary(*trip)


@pytest.mark.parametrize("same_key", [True, False])
def test_same_trip_concurrent_acceptance_serializes(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, same_key: bool
) -> None:
    trip = setup_trip(engine)
    request = request_preview(trip)
    first_key = uuid4()
    barrier = Barrier(2, timeout=8)

    def lock(
        db: Session, *, owner_id: UUID, trip_id: UUID, for_update: bool
    ) -> Trip | None:
        barrier.wait()
        return get_owned_trip(
            db, owner_id=owner_id, trip_id=trip_id, for_update=for_update
        )

    monkeypatch.setattr(service, "get_owned_trip", lock)
    with ThreadPoolExecutor(max_workers=2) as pool:
        writes = [
            pool.submit(accept, trip, request, key)
            for key in (first_key, first_key if same_key else uuid4())
        ]
        failures = [write.exception(timeout=12) for write in writes]
        successes = [write.result() for write in writes if write.exception() is None]
    assert successes and successes[0].trip_version == 2
    if same_key:
        assert failures == [None, None] and successes[0] == successes[1]
    else:
        assert sum(isinstance(error, TripVersionConflict) for error in failures) == 1
    with Session(engine) as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(PlannerRun)
                .where(
                    PlannerRun.trip_id == trip[1], PlannerRun.operation_kind == "accept"
                )
            )
            == 1
        )
    assert service.retrieve_saved_itinerary(*trip) == successes[0]


def test_owner_wide_key_race_rolls_back_the_other_trip(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = setup_trip(engine)
    second = create_trip(engine, first[0])
    with Session(engine) as db, db.begin():
        trip_row = db.get_one(Trip, second[1])
        trip_row.end_date = trip_row.start_date
        trip_row.interests = ["food"]
    requests = (request_preview(first), request_preview(second))
    key = uuid4()
    barrier = Barrier(2, timeout=8)

    def check_key(
        db: Session,
        *,
        owner_id: UUID,
        trip_id: UUID,
        key: UUID,
        operation: Literal["accept", "generate"],
    ) -> bool:
        used = planner_key_used_on_another_trip(
            db, owner_id=owner_id, trip_id=trip_id, key=key, operation=operation
        )
        barrier.wait()
        return used

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=2) as pool:
        patch.setattr(service, "planner_key_used_on_another_trip", check_key)
        futures = [
            pool.submit(accept, trip, request, key)
            for trip, request in zip((first, second), requests, strict=True)
        ]
        errors = [future.exception(timeout=12) for future in futures]
    (failed,) = [
        index
        for index, error in enumerate(errors)
        if isinstance(error, service.AcceptanceRejected)
    ]
    assert str(errors[failed]) == "IDEMPOTENCY_CONFLICT"
    winner = futures[1 - failed].result()
    assert service.retrieve_saved_itinerary(*(first, second)[1 - failed]) == winner
    with pytest.raises(service.SavedItineraryNotFound):
        service.retrieve_saved_itinerary(*(first, second)[failed])
    with pytest.raises(service.AcceptanceRejected, match="IDEMPOTENCY_CONFLICT"):
        accept((first, second)[failed], requests[failed], key)


@pytest.mark.parametrize("failure", ["constraint", "late_write"])
def test_replacement_rolls_back_deletes_inserts_and_ledger(
    engine: Engine, failure: str
) -> None:
    trip = setup_trip(engine)
    original = accept(trip, request_preview(trip))
    request, key = request_preview(trip, version=2, replace_existing=True), uuid4()

    def fail_after_delete(db: Session, *args: object) -> None:
        activities = [record for record in db.new if isinstance(record, Activity)]
        if activities:
            if failure == "constraint":
                activities[0].sort_order = -1
            else:
                raise OperationalError("", None, RuntimeError("test failure"))

    phase = "before_flush" if failure == "constraint" else "after_flush"
    event.listen(Session, phase, fail_after_delete)
    try:
        with pytest.raises(TripStorageUnavailable):
            accept(trip, request, key)
    finally:
        event.remove(Session, phase, fail_after_delete)
    assert service.retrieve_saved_itinerary(*trip) == original
    with Session(engine) as db:
        assert db.get_one(PlannerRun, request.generation_id).status == "preview_ready"
        assert (
            db.scalar(select(PlannerRun.id).where(PlannerRun.idempotency_key == key))
            is None
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(TripDay)
                .where(TripDay.trip_id == trip[1])
            )
            == 1
        )
    assert accept(trip, request, key).trip_version == 3
