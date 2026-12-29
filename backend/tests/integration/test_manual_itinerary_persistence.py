"""Canonical manual writes and receipts on a migrated, disposable PostgreSQL DB."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.models import Activity, PlannerRun, TripDay
from app.domain.feasibility import AvailabilityDay, OpeningInterval
from app.domain.manual_evidence import EvidenceWindow, HoursEvidence, TravelEvidence
from app.domain.manual_schedule import ManualScheduleError
from app.domain.reviewed_sources import ReviewedProvenance, SourceIdentity
from app.schemas.itineraries import GenerateItineraryRequest
from app.schemas.itinerary_mutations import ManualItineraryMutationRequest
from app.services import itinerary_acceptance as reader
from app.services import itinerary_generation as generation
from app.services import manual_itinerary_persistence as service
from app.services.feasibility import CHECK_ORDER
from app.services.generation_snapshot import SCHEDULING_POLICY_V1
from app.services.synthetic_discovery import discover_synthetic_candidates
from app.services.trips import TripNotFound, TripStorageUnavailable, TripVersionConflict
from tests.integration.test_edited_itinerary_read import persisted
from tests.integration.test_generation_admission import engine as engine
from tests.integration.test_itinerary_acceptance import accept, request_preview
from tests.integration.test_itinerary_generation import generate, setup_trip
from tests.integration.test_itinerary_generation import offline as offline
from tests.integration.test_planner_storage import (
    LEG,
    NOW,
    PROVENANCE,
    REVIEWED,
    SOURCE,
    new_trip,
    run_for,
)

pytestmark = pytest.mark.database

A, B = "c_00000001", "c_00000002"
WINDOW = EvidenceWindow(NOW, NOW + timedelta(days=2), True)


@pytest.fixture(autouse=True)
def isolated_engine(engine, monkeypatch):
    monkeypatch.setattr(service, "get_engine", lambda: engine)
    monkeypatch.setattr(reader, "get_engine", lambda: engine)
    monkeypatch.setattr(service, "database_now", lambda db: NOW + timedelta(hours=1))


def seed(engine, *, reviewed=False, two=True, locked=False, owner_id=None):
    with Session(engine) as db, db.begin():
        trip = new_trip(db)
        if owner_id is not None:
            trip.owner_id = owner_id
            db.flush()
        trip.budget_per_person_minor = 2000
        run = run_for(trip)
        historical = REVIEWED if reviewed else PROVENANCE
        run.status, run.completed_at, run.committed_version = "committed", NOW, 2
        run.result_snapshot = historical | {"state": "preview"}
        day = TripDay(trip=trip, local_date=trip.start_date, summary="Keep me")
        db.add_all([day, run])
        stops = []
        for index, candidate in enumerate((A, B) if two else (A,)):
            start = datetime.combine(
                day.local_date, datetime.min.time(), tzinfo=UTC
            ) + timedelta(hours=10 + 3 * index)
            stop = Activity(
                day=day,
                candidate_id=candidate,
                title=f"Place {index}",
                category="culture",
                origin="reviewed" if reviewed else "synthetic",
                location_label="Fixture",
                starts_at=start,
                ends_at=start + timedelta(hours=1),
                sort_order=index,
                estimated_cost_minor=100 if index else 200,
                cost_confidence="confirmed",
                cost_basis="group" if index else "per_person",
                locked=locked and index == 0,
                notes="Keep this",
                travel_mode="walking" if index else None,
                travel_seconds=300 if index else None,
                travel_buffer_seconds=900 if index else None,
            )
            if reviewed:
                stop.reviewed_source = SOURCE | (LEG if index else {})
            db.add(stop)
            stops.append(stop)
        db.flush()
        trip.accepted_generation_id = run.id
        trip.version = 2
        trip.itinerary_metadata = historical | {
            "saved_at": NOW.isoformat(),
            "policy": SCHEDULING_POLICY_V1.model_dump(mode="json"),
            "budget": {
                "currency": "USD",
                "group_budget_minor": 4000,
                "unknown_cost_count": 0,
                "known_group_minor": 500 if two else 400,
                "confirmed_group_minor": 500 if two else 400,
                "estimated_group_minor": 0,
            },
            "validation": {
                "status": "UNVERIFIED" if not reviewed else "FEASIBLE",
                "coverage": [
                    {
                        "category": check,
                        "status": "unverified"
                        if check == "hours" and not reviewed
                        else "not_applicable"
                        if check == "preferences"
                        or (not two and check in ("travel", "overlap"))
                        else "passed",
                    }
                    for check in CHECK_ORDER
                ],
                "issues": [
                    {
                        "code": "HOURS_UNKNOWN",
                        "severity": "warning",
                        "message": "Unknown.",
                        "activity_ids": [str(stop.id) for stop in stops],
                    }
                ]
                if not reviewed
                else [],
                "repair_outcome": "ALREADY_FEASIBLE" if reviewed else "UNVERIFIED",
                "save_eligible": True,
                "acknowledgement_required": not reviewed,
            },
        }
        if reviewed:
            trip.itinerary_metadata = trip.itinerary_metadata | {
                "evidence_as_of": NOW.isoformat(),
                "evidence_fresh_until": WINDOW.fresh_until.isoformat(),
                "activity_history": {
                    str(stop.id): {
                        "observed_at": NOW.isoformat(),
                        "hours_status": "verified",
                        "travel_observed_at": NOW.isoformat() if index else None,
                    }
                    for index, stop in enumerate(stops)
                },
            }
        return (
            (trip.owner_id, trip.id),
            day.id,
            day.local_date,
            tuple(s.id for s in stops),
        )


def snapshot(engine):
    with Session(engine) as db:
        return persisted(db)


def mutate(owned, operation, *, version=2, token=None, key=None, **evidence):
    return service.persist_manual_itinerary(
        owner_id=owned[0],
        trip_id=owned[1],
        key=key or uuid4(),
        request=ManualItineraryMutationRequest.model_validate(
            {
                "base_version": version,
                "operation": operation,
                "acknowledgement_token": token,
            }
        ),
        **evidence,
    )


def apply(owned, operation, **options):
    return mutate(owned, operation, **options).itinerary


def manual_receipt_ids(engine, owner_id):
    with Session(engine) as db:
        return db.scalars(
            select(PlannerRun.idempotency_key).where(
                PlannerRun.operation_kind == "manual_edit",
                PlannerRun.owner_id == owner_id,
            )
        ).all()


def edit(activity, **changes):
    return {"type": "edit_activity", "activity_id": activity, "changes": changes}


def set_lock(activity, locked):
    return {"type": "set_activity_lock", "activity_id": activity, "locked": locked}


def historical_facts(day):
    hours = tuple(
        HoursEvidence(candidate, AvailabilityDay(anchor, "known", intervals), WINDOW)
        for candidate in (A, B)
        for anchor, intervals in (
            (day - timedelta(days=1), ()),
            (day, (OpeningInterval(9 * 60, 18 * 60),)),
        )
    )
    route = TravelEvidence(
        A,
        B,
        "walking",
        day,
        300,
        "engine_estimate",
        WINDOW,
        provenance=ReviewedProvenance(
            SourceIdentity("application_estimate", "fixture", "leg-1"),
            "routes-v1",
            NOW,
        ),
    )
    return {"hours": hours, "routes": (route,)}


def test_reviewed_cost_override_commits_once_and_preserves_valid_evidence(engine):
    owned, day_id, day, (first, second) = seed(engine, reviewed=True, locked=True)
    original = reader.retrieve_saved_itinerary(*owned)
    before = snapshot(engine)
    commits = []

    def committed(connection):
        commits.append(connection)

    event.listen(engine, "commit", committed)
    try:
        saved = apply(
            owned,
            edit(second, cost={"amount_minor": 300, "basis": "per_person"}),
            **historical_facts(day),
        )
    finally:
        event.remove(engine, "commit", committed)
    assert len(commits) == 1
    assert saved.trip_version == 3 and saved.generation_id == original.generation_id
    assert saved.historical_generation.saved_at == original.saved_at
    assert saved.days[0].id == day_id
    a, b = saved.days[0].activities
    assert a.id == first and a.locked and a.hours_status == "verified"
    assert b.id == second and b.origin == "reviewed" and b.hours_status == "verified"
    assert b.travel_from_previous.duration_seconds == 300
    assert b.cost_certainty == "user"
    assert (
        saved.budget.known_group_minor == 1000 and saved.budget.user_group_minor == 600
    )
    after = snapshot(engine)
    assert after[1] == before[1] and all(row in after[3] for row in before[3])
    assert len(manual_receipt_ids(engine, owned[0])) == 1
    assert next(r for r in after[2] if first in r) == next(
        r for r in before[2] if first in r
    )
    assert reader.retrieve_saved_itinerary(*owned) == saved


def test_identity_change_removes_active_provenance_only_after_ack(engine):
    owned, _, day, (first, second) = seed(engine, reviewed=True)
    original = snapshot(engine)
    command = edit(second, title="My stop")
    evidence = historical_facts(day)
    with pytest.raises(service.ManualAcknowledgementRequired) as rejected:
        apply(owned, command, **evidence)
    assert snapshot(engine) == original
    key = uuid4()
    token = rejected.value.details.acknowledgement_token
    saved = apply(owned, command, token=token, key=key, **evidence)
    assert mutate(owned, command, token=token, key=key).itinerary == saved
    with pytest.raises(service.ManualIdempotencyConflict):
        apply(owned, command, key=key)
    a, b = saved.days[0].activities
    assert a.id == first and a.hours_status == "verified"
    assert b.id == second and b.origin == "user_entered"
    assert (
        b.source is None
        and b.hours_status == "unknown"
        and b.cost_certainty == "unknown"
    )
    assert b.travel_from_previous.duration_seconds is None
    with Session(engine) as db:
        row = db.get_one(Activity, second)
        assert row.candidate_id is row.reviewed_source is row.travel_mode is None
        assert row.notes == "Keep this"
    assert all(row in snapshot(engine)[3] for row in original[3])
    assert reader.retrieve_saved_itinerary(*owned) == saved


def test_move_keeps_uuid_creates_day_and_clears_unscoped_legacy_travel(engine):
    owned, day_id, day, (first, second) = seed(engine)
    target = (day + timedelta(days=1)).isoformat()
    move = {
        "type": "move_activity",
        "activity_id": second,
        "date": target,
        "start_time": "10:00",
        "end_time": "11:00",
    }
    with pytest.raises(service.ManualAcknowledgementRequired) as acknowledgement:
        apply(owned, move)
    saved = apply(
        owned, move, token=acknowledgement.value.details.acknowledgement_token
    )
    original, new = saved.days
    assert original.id == day_id and new.id != day_id
    assert original.activities[0].id == first and new.activities[0].id == second
    assert new.activities[0].travel_from_previous is None
    with Session(engine) as db:
        row = db.get_one(Activity, second)
        assert row.trip_day_id == new.id and row.travel_seconds is None
        assert db.get_one(TripDay, day_id).summary == "Keep me"
    assert reader.retrieve_saved_itinerary(*owned) == saved


def test_owner_lock_and_known_conflict_rejections_make_no_writes(engine):
    owned, _, _, (first, second) = seed(engine, locked=True)
    foreign, _, _, _ = seed(engine, two=False)
    with Session(engine) as db, db.begin():
        draft = new_trip(db)
        unsaved = draft.owner_id, draft.id
    before = snapshot(engine)
    with pytest.raises(TripNotFound):
        apply((foreign[0], owned[1]), set_lock(first, False))
    with pytest.raises(reader.SavedItineraryNotFound):
        apply(unsaved, set_lock(first, False), version=1)
    with pytest.raises(ManualScheduleError, match="LOCKED_ACTIVITY"):
        apply(owned, edit(first, title="Not allowed"))
    with pytest.raises(ManualScheduleError, match="NO_CHANGES"):
        apply(owned, set_lock(first, True))
    with pytest.raises(service.ManualItineraryInfeasible) as conflict:
        apply(owned, edit(second, cost={"amount_minor": 4001, "basis": "group"}))
    assert [i.code for i in conflict.value.conflicts] == ["BUDGET_EXCEEDED"]
    assert snapshot(engine) == before
    unlocked = apply(owned, set_lock(first, False))
    assert not unlocked.days[0].activities[0].locked
    assert unlocked.days[0].activities[1].travel_from_previous.duration_seconds is None


def test_remove_last_then_add_into_empty_saved_itinerary(engine):
    owned, day_id, day, (first,) = seed(engine, two=False)
    remove = {"type": "remove_activity", "activity_id": first}
    with pytest.raises(
        ManualScheduleError, match="FINAL_REMOVAL_CONFIRMATION_REQUIRED"
    ):
        apply(owned, remove)
    key = uuid4()
    saved = apply(owned, remove | {"confirm_empty_itinerary": True}, key=key)
    with pytest.raises(service.ManualIdempotencyConflict):
        apply(owned, remove, key=key)
    assert saved.days[0].id == day_id and saved.days[0].activities == ()
    assert saved.budget.known_group_minor == 0
    assert reader.retrieve_saved_itinerary(*owned) == saved
    add = {
        "type": "add_activity",
        "date": day.isoformat(),
        "title": "New stop",
        "category": "food",
        "start_time": "10:00",
        "end_time": "11:00",
        "cost": {"amount_minor": 0, "basis": "group"},
    }
    with pytest.raises(service.ManualAcknowledgementRequired) as acknowledgement:
        apply(owned, add, version=3)
    result = apply(
        owned,
        add,
        version=3,
        token=acknowledgement.value.details.acknowledgement_token,
    )
    (added,) = result.days[0].activities
    assert added.id != first and result.days[0].id == day_id
    assert result.budget.unknown_cost_count == 0 and added.cost_certainty == "user"


def test_failure_after_flush_rolls_back_rows_metadata_and_version(engine, monkeypatch):
    owned, _, day, (_, second) = seed(engine)
    before = snapshot(engine)
    target = day + timedelta(days=1)
    command = {
        "type": "move_activity",
        "activity_id": second,
        "date": target.isoformat(),
        "start_time": "10:00",
        "end_time": "11:00",
    }
    with pytest.raises(service.ManualAcknowledgementRequired) as acknowledgement:
        apply(owned, command)
    project = service.canonical_saved_itinerary
    reached_flushed_state = []

    def fail_after_flush(trip, generation_version, days):
        if trip.version == 3:
            inserted = next(row for row in days if row.local_date == target)
            assert [row.id for row in inserted.activities] == [second]
            assert trip.itinerary_metadata["manually_edited"]
            reached_flushed_state.append(True)
            raise OperationalError(None, None, RuntimeError("test fault"))
        return project(trip, generation_version, days)

    monkeypatch.setattr(service, "canonical_saved_itinerary", fail_after_flush)
    key = uuid4()
    token = acknowledgement.value.details.acknowledgement_token
    with pytest.raises(TripStorageUnavailable):
        apply(owned, command, token=token, key=key)
    assert reached_flushed_state == [True]
    assert snapshot(engine) == before
    monkeypatch.setattr(service, "canonical_saved_itinerary", project)
    assert mutate(owned, command, token=token, key=key).applied_version == 3


def test_lost_response_replay_keeps_applied_version_and_reads_current_schedule(engine):
    owned, _, _, (first,) = seed(engine, two=False)
    key = uuid4()
    command = edit(first, cost={"amount_minor": 50, "basis": "group"})
    applied = mutate(owned, command, key=key)
    assert applied.applied_version == applied.itinerary.trip_version == 3
    assert not applied.replayed
    with Session(engine) as db:
        receipt = db.scalars(
            select(PlannerRun).where(PlannerRun.idempotency_key == key)
        ).one()
        assert receipt.result_snapshot is receipt.expires_at is None
        assert receipt.metrics == {"command": "edit_activity"}
    latest = apply(owned, set_lock(first, True), version=3)
    before = snapshot(engine)
    normalized = {
        "changes": {"cost": {"basis": "group", "amount_minor": 50}},
        "activity_id": str(first).upper(),
        "type": "edit_activity",
    }
    retry = mutate(owned, normalized, key=key)
    assert retry.replayed and retry.applied_version == 3
    assert retry.itinerary == latest and retry.itinerary.trip_version == 4
    with pytest.raises(service.ManualIdempotencyConflict):
        apply(
            owned,
            edit(
                first, cost={"amount_minor": 50, "basis": "group"}, location_label=None
            ),
            key=key,
        )
    with pytest.raises(service.ManualIdempotencyConflict):
        apply(owned, command, version=4, key=key)
    with pytest.raises(TripVersionConflict) as stale:
        apply(owned, command)
    assert stale.value.current_version == 4
    assert snapshot(engine) == before


@pytest.mark.parametrize("same_key", [True, False])
def test_concurrent_same_trip_manual_edits_advance_once(engine, monkeypatch, same_key):
    owned, _, _, (first,) = seed(engine, two=False)
    command = set_lock(first, True)
    key = uuid4()
    lock = service.get_owned_trip
    ready = Barrier(2, timeout=8)

    def competing_lock(*args, **kwargs):
        ready.wait()
        return lock(*args, **kwargs)

    monkeypatch.setattr(service, "get_owned_trip", competing_lock)
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [
            pool.submit(mutate, owned, command, key=k)
            for k in (key, key if same_key else uuid4())
        ]
        errors = [item.exception(timeout=12) for item in attempts]
        completed = [
            item.result()
            for item, error in zip(attempts, errors, strict=True)
            if error is None
        ]
    if same_key:
        assert len(completed) == 2
        assert sorted(result.replayed for result in completed) == [False, True]
        assert completed[0].itinerary == completed[1].itinerary
    else:
        assert len(completed) == 1 and not completed[0].replayed
        assert sum(isinstance(error, TripVersionConflict) for error in errors) == 1
    assert all(
        result.applied_version == result.itinerary.trip_version == 3
        for result in completed
    )
    assert len(manual_receipt_ids(engine, owned[0])) == 1
    assert reader.retrieve_saved_itinerary(*owned) == completed[0].itinerary


def test_owner_wide_manual_key_race_rolls_back_other_trip(engine, monkeypatch):
    first, _, _, (first_id,) = seed(engine, two=False)
    second, _, _, (second_id,) = seed(engine, two=False, owner_id=first[0])
    foreign, _, _, (foreign_id,) = seed(engine, two=False)
    trips, activities = (first, second), (first_id, second_id)
    initial = [reader.retrieve_saved_itinerary(*trip) for trip in trips]
    key = uuid4()
    ready = Barrier(2, timeout=8)
    check_key = service.planner_key_used_on_another_trip

    def competing_check(*args, **kwargs):
        used = check_key(*args, **kwargs)
        ready.wait()
        return used

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=2) as pool:
        patch.setattr(service, "planner_key_used_on_another_trip", competing_check)
        attempts = [
            pool.submit(mutate, owned, set_lock(activity, True), key=key)
            for owned, activity in zip(trips, activities, strict=True)
        ]
        errors = [item.exception(timeout=12) for item in attempts]
    (loser,) = [
        index
        for index, error in enumerate(errors)
        if isinstance(error, service.ManualIdempotencyConflict)
    ]
    winner = 1 - loser
    assert reader.retrieve_saved_itinerary(*trips[loser]) == initial[loser]
    assert (
        reader.retrieve_saved_itinerary(*trips[winner])
        == attempts[winner].result().itinerary
    )
    assert manual_receipt_ids(engine, first[0]) == [key]
    with pytest.raises(service.ManualIdempotencyConflict):
        apply(trips[loser], set_lock(activities[loser], True), key=key)
    with pytest.raises(TripNotFound):
        apply(
            (foreign[0], trips[winner][1]), set_lock(activities[winner], True), key=key
        )
    assert apply(foreign, set_lock(foreign_id, True), key=key).trip_version == 3


def test_inflight_generation_cannot_publish_after_manual_commit(engine, monkeypatch):
    owned = setup_trip(engine)
    original = accept(owned, request_preview(owned))
    activity = original.days[0].activities[0].id
    started, finish = Event(), Event()
    key = uuid4()

    def paused(snapshot):
        started.set()
        assert finish.wait(10)
        return discover_synthetic_candidates(snapshot)

    monkeypatch.setattr(generation, "discover_synthetic_candidates", paused)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(
            generate,
            owned,
            key,
            GenerateItineraryRequest(base_version=2, replace_existing=True),
        )
        try:
            assert started.wait(10)
            edited = apply(owned, set_lock(activity, True), key=key)
        finally:
            finish.set()
        rejected = pending.result(timeout=12)
    assert rejected.error_code == "VERSION_CONFLICT" and rejected.preview is None
    assert reader.retrieve_saved_itinerary(*owned) == edited


def test_manual_edit_and_acceptance_share_version_fence(engine, monkeypatch):
    owned = setup_trip(engine)
    original = accept(owned, request_preview(owned))
    preview = request_preview(owned, version=2, replace_existing=True)
    activity = original.days[0].activities[0].id
    ready = Barrier(2, timeout=8)
    lock = service.get_owned_trip

    def competing_lock(*args, **kwargs):
        ready.wait()
        return lock(*args, **kwargs)

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=2) as pool:
        patch.setattr(service, "get_owned_trip", competing_lock)
        patch.setattr(reader, "get_owned_trip", competing_lock)
        manual = pool.submit(mutate, owned, set_lock(activity, True))
        acceptance = pool.submit(accept, owned, preview)
        errors = [item.exception(timeout=12) for item in (manual, acceptance)]
    assert sum(isinstance(error, TripVersionConflict) for error in errors) == 1
    current = reader.retrieve_saved_itinerary(*owned)
    if errors[0] is None:
        assert current == manual.result().itinerary
        assert len(manual_receipt_ids(engine, owned[0])) == 1
    else:
        assert current == acceptance.result()
        assert manual_receipt_ids(engine, owned[0]) == []
    assert current.trip_version == 3


def test_old_manual_receipt_replays_a_later_generated_replacement(engine):
    owned = setup_trip(engine)
    original = accept(owned, request_preview(owned))
    key = uuid4()
    command = edit(
        original.days[0].activities[0].id, cost={"amount_minor": 25, "basis": "group"}
    )
    assert mutate(owned, command, key=key).applied_version == 3
    replacement = accept(
        owned, request_preview(owned, version=3, replace_existing=True), key=key
    )
    before = snapshot(engine)
    replay = mutate(owned, command, key=key)
    assert replay.replayed and replay.applied_version == 3
    assert replay.itinerary == replacement and replacement.trip_version == 4
    assert snapshot(engine) == before
