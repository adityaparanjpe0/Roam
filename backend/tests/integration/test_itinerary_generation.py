"""Real PostgreSQL admission, offline planning and atomic ledger finalization."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from typing import Never
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import Engine, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool

from app.db.models import PlannerRun, Trip
from app.domain.routing import RouteEstimate, RouteQuery
from app.providers.fake_llm import FakeLlmProvider
from app.providers.fake_routes import FakeRoutesProvider
from app.schemas.feasibility import FeasibilityPolicyInput
from app.schemas.itineraries import GenerateItineraryRequest
from app.schemas.itinerary_proposals import PlanningContext, ProposalResult
from app.services import generation_admission as admission
from app.services import itinerary_generation as workflow
from app.services.generation_preview import StoredPreview
from app.services.generation_snapshot import GenerationTripSnapshot
from app.services.proposal_validation import ProposalRejected
from app.services.synthetic_discovery import (
    InsufficientSyntheticCandidates,
    SyntheticDiscovery,
    discover_synthetic_candidates,
)
from app.services.synthetic_evidence import SyntheticEvidenceError
from app.services.trips import TripNotFound, TripStorageUnavailable, TripVersionConflict
from tests.integration.test_generation_admission import (
    REQUEST,
    create_trip,
    expire_lease,
)
from tests.integration.test_generation_admission import (
    engine as engine,
)

pytestmark = pytest.mark.database


@pytest.fixture(autouse=True)
def offline(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(admission, "get_engine", lambda: engine)
    monkeypatch.setattr(workflow, "get_engine", lambda: engine)
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("LLM_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.delenv("LLM_MODEL", raising=False)

    def no_http(*args: object, **kwargs: object) -> Never:
        pytest.fail("Unexpected external request")

    monkeypatch.setattr(httpx.Client, "send", no_http)


def setup_trip(engine: Engine, interest: str = "food") -> tuple[UUID, UUID]:
    owner, trip_id = create_trip(engine)
    with Session(engine) as db, db.begin():
        trip = db.get_one(Trip, trip_id)
        trip.end_date = trip.start_date
        trip.interests = [interest]
        trip.free_text_constraints = "PRIVATE TEST NOTE"
        trip.timezone = "America/New_York"
    return owner, trip_id


def generate(
    trip: tuple[UUID, UUID], key: UUID, request: GenerateItineraryRequest = REQUEST
) -> workflow.GenerationResult:
    return workflow.generate_itinerary(
        owner_id=trip[0], trip_id=trip[1], key=key, request=request
    )


def test_preview_replay_and_sanitized_metrics(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    trip = setup_trip(engine)
    key = uuid4()
    result = generate(trip, key)
    preview = result.preview
    assert result.status == "preview_ready" and preview is not None
    assert (
        preview.validation.save_eligible and preview.validation.acknowledgement_required
    )
    assert preview.validation.repair_outcome == "UNVERIFIED"
    assert preview.budget.unknown_cost_count == 4
    assert preview.days[0].activities[0].starts_at.hour == 14
    assert preview.days[0].activities[1].starts_at.minute == 4
    assert (preview.data_mode, preview.model_mode) == ("synthetic", "mock")
    with Session(engine) as db, db.begin():
        run = db.get_one(PlannerRun, result.generation_id)
        stored = StoredPreview.model_validate(run.result_snapshot)
        assert stored.public_preview() == preview
        assert len(stored.candidate_ids) == 4
        assert run.completed_at and preview.expires_at == run.completed_at + timedelta(
            minutes=30
        )
        assert run.metrics["candidates"] == 6 and run.metrics["activities"] == 4
        assert run.metrics["mock_legs"] == 3 and run.metrics["external_requests"] == 0
        assert run.metrics["shifts"] == 3 and run.metrics["outcome"] == "preview_ready"
        stages = run.metrics["stage_ms"]
        assert isinstance(stages, dict)
        assert set(stages) == {
            "admission",
            "discovery",
            "proposal",
            "evidence",
            "review",
            "preview",
        }
        assert "PRIVATE TEST NOTE" not in json.dumps([run.metrics, run.result_snapshot])
        assert "tokens" not in run.metrics
        db.get_one(Trip, trip[1]).version = 2

    def no_repeat(*args: object) -> Never:
        pytest.fail("Replay must not execute another proposal")

    monkeypatch.setattr(workflow, "propose_from_discovery", no_repeat)
    assert generate(trip, key) == result
    with pytest.raises(admission.GenerationKeyConflict):
        generate(trip, key, GenerateItineraryRequest(base_version=2))
    with pytest.raises(TripVersionConflict):
        generate(trip, uuid4())
    with pytest.raises(TripNotFound):
        generate((uuid4(), trip[1]), key)


def test_expired_preview_cannot_be_renewed_or_replaced_by_replay(
    engine: Engine,
) -> None:
    trip, key = setup_trip(engine), uuid4()
    result = generate(trip, key)
    with Session(engine) as db, db.begin():
        run = db.get_one(PlannerRun, result.generation_id)
        expire_lease(run)
        assert run.expires_at is not None and run.result_snapshot
        run.completed_at = run.created_at
        run.result_snapshot = {
            **run.result_snapshot,
            "expires_at": run.expires_at.isoformat(),
        }
    replay = generate(trip, key)
    assert replay.preview_expired and replay.generation_id == result.generation_id
    with Session(engine) as db, db.begin():
        run = db.get_one(PlannerRun, result.generation_id)
        run.result_snapshot = {"data_mode": "synthetic", "model_mode": "mock"}
    with pytest.raises(TripStorageUnavailable):
        generate(trip, key)


def test_concurrent_generation_and_unlocked_trip_edit(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    trip, key = setup_trip(engine), uuid4()
    started, release = Event(), Event()

    def paused(snapshot: GenerationTripSnapshot) -> SyntheticDiscovery:
        started.set()
        assert release.wait(10)
        return discover_synthetic_candidates(snapshot)

    monkeypatch.setattr(workflow, "discover_synthetic_candidates", paused)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(generate, trip, key)
        try:
            assert started.wait(10)
            for other_key in (key, uuid4()):
                with pytest.raises(admission.GenerationInProgress):
                    generate(trip, other_key)
            with Session(engine) as db, db.begin():
                stored = db.scalars(
                    select(Trip).where(Trip.id == trip[1]).with_for_update(nowait=True)
                ).one()
                stored.version += 1
        finally:
            release.set()
        rejected = pending.result(timeout=10)
    assert rejected.error_code == "VERSION_CONFLICT" and rejected.preview is None
    assert generate(trip, key) == rejected


def test_late_completion_cannot_replace_new_claim(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    trip, key = setup_trip(engine), uuid4()

    def supersede(snapshot: GenerationTripSnapshot) -> SyntheticDiscovery:
        with Session(engine) as db, db.begin():
            expire_lease(
                db.scalars(
                    select(PlannerRun).where(PlannerRun.trip_id == trip[1])
                ).one()
            )
        admission.admit_generation(
            owner_id=trip[0], trip_id=trip[1], key=uuid4(), request=REQUEST
        )
        return discover_synthetic_candidates(snapshot)

    monkeypatch.setattr(workflow, "discover_synthetic_candidates", supersede)
    with pytest.raises(admission.GenerationNoLongerActive):
        generate(trip, key)
    assert generate(trip, key).status == "expired"
    with Session(engine) as db:
        assert sorted(
            db.scalars(select(PlannerRun.status).where(PlannerRun.trip_id == trip[1]))
        ) == ["expired", "in_progress"]


def test_deadline_stops_before_next_stage(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    trip, key = setup_trip(engine), uuid4()
    now = 0.0

    def slow_discovery(snapshot: GenerationTripSnapshot) -> SyntheticDiscovery:
        nonlocal now
        now = 61.0
        return discover_synthetic_candidates(snapshot)

    def no_generation(*args: object) -> Never:
        pytest.fail("No work after the deadline")

    monkeypatch.setattr(workflow, "discover_synthetic_candidates", slow_discovery)
    monkeypatch.setattr(workflow, "propose_from_discovery", no_generation)
    result = workflow.generate_itinerary(
        owner_id=trip[0], trip_id=trip[1], key=key, request=REQUEST, clock=lambda: now
    )
    assert result.error_code == "GENERATION_TIMEOUT" and result.preview is None
    assert generate(trip, key) == result


@pytest.mark.parametrize(
    ("stage", "failure", "code"),
    [
        (
            "discover_synthetic_candidates",
            InsufficientSyntheticCandidates(),
            "INSUFFICIENT_CANDIDATES",
        ),
        (
            "propose_from_discovery",
            ProposalRejected("INVALID_SCHEMA"),
            "INVALID_PROPOSAL",
        ),
        ("resolve_synthetic_evidence", SyntheticEvidenceError(), "INVALID_EVIDENCE"),
        (
            "review_synthetic_proposal",
            RuntimeError("PRIVATE TEST NOTE"),
            "GENERATION_FAILED",
        ),
    ],
)
def test_stage_failure_is_terminal_and_safe(
    engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    failure: Exception,
    code: str,
) -> None:
    trip, key = setup_trip(engine), uuid4()

    def fail(*args: object) -> Never:
        raise failure

    monkeypatch.setattr(workflow, stage, fail)
    if isinstance(failure, RuntimeError):
        with pytest.raises(RuntimeError):
            generate(trip, key)
    else:
        assert generate(trip, key).error_code == code
    replay = generate(trip, key)
    assert replay.error_code == code and replay.preview is None
    with Session(engine) as db:
        run = db.get_one(PlannerRun, replay.generation_id)
        assert run.completed_at and run.result_snapshot is None
        assert "PRIVATE TEST NOTE" not in json.dumps(run.metrics)


def test_actual_providers_run_after_admission_releases_connection(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    trip = setup_trip(engine)
    pool = engine.pool
    assert isinstance(pool, QueuePool)
    propose = FakeLlmProvider.propose
    estimate = FakeRoutesProvider.estimate
    calls: list[str] = []

    def checked_proposal(
        self: FakeLlmProvider,
        context: PlanningContext,
        *,
        fixture_policy: FeasibilityPolicyInput | None = None,
    ) -> ProposalResult:
        assert pool.checkedout() == 0
        calls.append("proposal")
        return propose(self, context, fixture_policy=fixture_policy)

    def checked_route(self: FakeRoutesProvider, query: RouteQuery) -> RouteEstimate:
        assert pool.checkedout() == 0
        calls.append("route")
        return estimate(self, query)

    monkeypatch.setattr(FakeLlmProvider, "propose", checked_proposal)
    monkeypatch.setattr(FakeRoutesProvider, "estimate", checked_route)
    assert generate(trip, uuid4()).status == "preview_ready"
    assert calls == ["proposal", "route", "route", "route"]


def test_deadline_crossed_during_flush_discards_preview(engine: Engine) -> None:
    trip, key = setup_trip(engine), uuid4()
    now = 0.0

    def advance_after_write(db: Session, *args: object) -> None:
        nonlocal now
        if any(
            isinstance(row, PlannerRun) and row.status == "preview_ready"
            for row in db.dirty
        ):
            now = 60.0

    event.listen(Session, "after_flush", advance_after_write)
    try:
        result = workflow.generate_itinerary(
            owner_id=trip[0],
            trip_id=trip[1],
            key=key,
            request=REQUEST,
            clock=lambda: now,
        )
    finally:
        event.remove(Session, "after_flush", advance_after_write)
    assert result.error_code == "GENERATION_TIMEOUT" and result.preview is None
    assert generate(trip, key) == result
    with Session(engine) as db:
        run = db.get_one(PlannerRun, result.generation_id)
        assert run.result_snapshot is None and run.metrics["outcome"] == "failed"


def test_hard_failure_and_missing_leg_are_distinct(engine: Engine) -> None:
    rejected = generate(setup_trip(engine, "culture"), uuid4())
    assert rejected.status == "rejected" and rejected.error_code == "MISSING_EVIDENCE"
    blocked = generate(setup_trip(engine, "outdoors"), uuid4())
    assert blocked.preview is not None and not blocked.preview.validation.save_eligible
    assert "ROUTE_UNVERIFIED" in {
        issue.code for issue in blocked.preview.validation.issues
    }


def test_regeneration_preserves_accepted_trip_even_when_final_write_fails(
    engine: Engine,
) -> None:
    trip = setup_trip(engine)
    original = generate(trip, uuid4())
    with Session(engine) as db, db.begin():
        stored = db.get_one(Trip, trip[1])
        stored.version = 2
        stored.accepted_generation_id = original.generation_id
        stored.itinerary_metadata = {"data_mode": "synthetic", "model_mode": "mock"}
        accepted = db.get_one(PlannerRun, original.generation_id)
        accepted.status = "committed"
        accepted.committed_version = 2
    request = GenerateItineraryRequest(base_version=2, replace_existing=True)
    key = uuid4()

    def fail_write(db: Session, *args: object) -> None:
        if any(
            isinstance(row, PlannerRun) and row.status == "preview_ready"
            for row in db.dirty
        ):
            raise OperationalError("", None, RuntimeError("write failed"))

    event.listen(Session, "before_flush", fail_write)
    try:
        with pytest.raises(TripStorageUnavailable):
            generate(trip, key, request)
    finally:
        event.remove(Session, "before_flush", fail_write)
    with Session(engine) as db, db.begin():
        failed = db.scalars(
            select(PlannerRun).where(PlannerRun.idempotency_key == key)
        ).one()
        assert failed.status == "in_progress" and failed.result_snapshot is None
        expire_lease(failed)
    assert generate(trip, key, request).status == "expired"
    assert generate(trip, uuid4(), request).preview is not None
    with Session(engine) as db:
        stored = db.get_one(Trip, trip[1])
        assert (stored.version, stored.accepted_generation_id) == (
            2,
            original.generation_id,
        )
