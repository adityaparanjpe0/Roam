"""Real sessions and disposable PostgreSQL; fictional data and offline inference."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool

from app.core.llm_limits import GenerationLimitError
from app.db.models import PlannerRun, Trip
from app.main import app
from app.providers.fake_llm import FakeLlmProvider
from app.providers.groq_llm import LlmProviderError
from app.schemas.itineraries import ReviewedItineraryPreview
from app.services import (
    generation_admission,
    itinerary_acceptance,
    itinerary_generation,
)
from app.services.generation_preview import StoredReviewedPreview
from app.services.itinerary_generation import ReviewedProfile
from app.services.proposal_context import PreparedReviewedProposal
from tests import test_reviewed_places, test_reviewed_routes
from tests.integration.test_generation_admission import expire_lease
from tests.integration.test_itinerary_api import expect_error, key_header
from tests.integration.test_trip_crud_api import ORIGIN
from tests.integration.test_trip_crud_api import auth_database as auth_database
from tests.integration.test_trip_crud_api import browsers as browsers
from tests.test_itinerary_generation import profile_for
from tests.trip_fixtures import trip_payload

pytestmark = pytest.mark.database
BODY = {"base_version": 1}


@pytest.fixture
def reviewed(
    tmp_path: Path, auth_database: Engine, monkeypatch: pytest.MonkeyPatch
) -> ReviewedProfile:
    for service in (generation_admission, itinerary_generation, itinerary_acceptance):
        monkeypatch.setattr(service, "get_engine", lambda: auth_database)
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("LLM_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    # Fixed broad fixture validity; the actual reservation uses PostgreSQL time.
    monkeypatch.setattr(test_reviewed_places, "OBSERVED", "2000-01-01T00:00:00Z")
    monkeypatch.setattr(
        test_reviewed_routes, "EXPIRES", datetime(2099, 1, 1, tzinfo=UTC)
    )
    _, profile = profile_for(tmp_path, days=1, count=3)
    review = profile.review.model_copy(
        update={
            "grants": tuple(
                grant.model_copy(
                    update={"fresh_until": datetime(2099, 1, 1, tzinfo=UTC)}
                )
                for grant in profile.review.grants
            )
        }
    )
    profile = replace(profile, review=review)
    monkeypatch.setattr(app.state, "reviewed_profile", profile, raising=False)
    return profile


def create(
    client: httpx.Client,
    label: str = "Fictional Borough",
    *,
    interests: tuple[str, ...] = ("culture", "sightseeing"),
) -> str:
    payload = trip_payload() | {
        "destination_label": label,
        "timezone": "America/Chicago",
        "start_date": "2027-03-01",
        "end_date": "2027-03-01",
        "free_text_constraints": None,
        "interests": list(interests),
        "budget_per_person_minor": 40000,
    }
    result = client.post("/api/v1/trips", json=payload)
    assert result.status_code == 201, result.text
    return result.headers["location"]


def post(client: httpx.Client, url: str, headers: dict[str, str]) -> httpx.Response:
    return client.post(url + "/generate", headers=headers, json=BODY)


def test_authenticated_preview_replay_and_owner_scope(
    browsers: tuple[TestClient, TestClient],
    reviewed: ReviewedProfile,
    auth_database: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alice, bob = browsers
    url, other, key = create(alice), create(bob), key_header()
    with Session(auth_database) as db:
        cap = generation_admission.database_now(db) + timedelta(minutes=5)
    review = reviewed.review.model_copy(
        update={
            "grants": tuple(
                g.model_copy(update={"fresh_until": cap})
                for g in reviewed.review.grants
            )
        }
    )
    app.state.reviewed_profile = replace(reviewed, review=review)
    original = FakeLlmProvider.propose_reviewed
    calls = 0

    def checked(self: FakeLlmProvider, context: PreparedReviewedProposal) -> str:
        nonlocal calls
        pool = auth_database.pool
        assert isinstance(pool, QueuePool) and pool.checkedout() == 0
        calls += 1
        return original(self, context)

    monkeypatch.setattr(FakeLlmProvider, "propose_reviewed", checked)
    with TestClient(app, base_url=ORIGIN) as guest:
        expect_error(post(guest, url, key), 401, "AUTHENTICATION_REQUIRED")
    expect_error(post(bob, url, key), 404, "RESOURCE_NOT_FOUND")
    token = alice.headers.pop("x-csrf-token")
    expect_error(post(alice, url, key), 403, "CSRF_FAILED")
    alice.headers["x-csrf-token"] = token
    expect_error(
        alice.post(url + "/generate", headers=key, json=BODY | {"provider": "groq"}),
        422,
        "VALIDATION_FAILED",
    )
    expect_error(
        post(alice, create(alice, "Unsupported City"), key_header()),
        422,
        "DESTINATION_UNSUPPORTED",
    )
    assert calls == 0
    response = post(alice, url, key)
    assert response.status_code == 200, response.text
    preview = ReviewedItineraryPreview.model_validate(response.json())
    assert preview.expires_at == cap and preview.provider == "mock"
    assert (
        preview.validation.save_eligible and preview.validation.acknowledgement_required
    )
    assert (
        "candidate_ids" not in response.json() and "source_refs" not in response.json()
    )
    assert response.headers["cache-control"] == "no-store"
    with Session(auth_database) as db:
        run = db.get_one(PlannerRun, preview.generation_id)
        assert run.status == "preview_ready" and run.expires_at == cap
        assert (
            StoredReviewedPreview.model_validate(run.result_snapshot).public_preview()
            == preview
        )
        metrics = run.metrics
        assert (
            metrics["profile"] == "reviewed_mock"
            and metrics["catalog_version"] == "test-v1"
        )
        assert metrics["inference_attempts"] == metrics["mock_attempts"] == 1
        assert metrics["external_requests"] == metrics["repair_attempts"] == 0
        assert (
            metrics["required_legs"]
            == metrics["route_lookups"]
            == metrics["available_legs"]
            == 2
        )
        assert (
            metrics["shortlisted"]
            == metrics["context_candidates"]
            == metrics["candidates"]
            == 3
        )
        assert metrics["final_status"] == "UNVERIFIED"
        assert "prompt_tokens" not in metrics and "Fictional Borough" not in str(
            metrics
        )
    expect_error(post(bob, url, key), 404, "RESOURCE_NOT_FOUND")
    expect_error(
        alice.post(
            url + "/generate", headers=key, json=BODY | {"replace_existing": True}
        ),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    assert calls == 1
    assert post(bob, other, key).json()["generation_id"] != str(preview.generation_id)
    assert calls == 2
    # Replay must not consult current configuration or load the catalog.
    app.state.reviewed_profile = replace(
        reviewed, model="groq", catalog_path=Path("missing")
    )
    assert post(alice, url, key).json() == response.json()
    assert calls == 2
    expect_error(
        alice.post(
            url + "/itinerary/accept",
            headers=key_header(),
            json=BODY
            | {
                "generation_id": str(preview.generation_id),
                "acknowledge_warnings": True,
            },
        ),
        409,
        "PREVIEW_NOT_ELIGIBLE",
    )
    expect_error(alice.get(url + "/itinerary"), 404, "ITINERARY_NOT_FOUND")


@pytest.mark.parametrize("supersede", [False, True])
def test_simultaneous_requests_and_late_completion(
    browsers: tuple[TestClient, TestClient],
    reviewed: ReviewedProfile,
    auth_database: Engine,
    monkeypatch: pytest.MonkeyPatch,
    supersede: bool,
) -> None:
    alice, _ = browsers
    url, other = create(alice), create(alice)
    key = key_header()
    started, release = Event(), Event()
    propose = FakeLlmProvider.propose_reviewed
    calls = 0

    def pause(self: FakeLlmProvider, context: PreparedReviewedProposal) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            started.set()
            assert release.wait(30)
        return propose(self, context)

    monkeypatch.setattr(FakeLlmProvider, "propose_reviewed", pause)
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(post, alice, url, key)
        try:
            assert started.wait(15)
            for headers in (key, key_header()):
                expect_error(post(alice, url, headers), 409, "GENERATION_IN_PROGRESS")
            assert calls == 1 and post(alice, other, key_header()).status_code == 200
            with Session(auth_database) as db, db.begin():
                trip = db.scalars(
                    select(Trip)
                    .where(Trip.id == UUID(url.split("/")[-1]))
                    .with_for_update(nowait=True)
                ).one()
                if supersede:
                    expire_lease(
                        db.scalars(
                            select(PlannerRun).where(PlannerRun.trip_id == trip.id)
                        ).one()
                    )
                else:
                    trip.version += 1
            if supersede:
                winner = post(alice, url, key_header())
                assert winner.status_code == 200
        finally:
            release.set()
        late = pending.result(timeout=15)
    if supersede:
        expect_error(late, 504, "GENERATION_EXPIRED")
        expect_error(post(alice, url, key), 504, "GENERATION_EXPIRED")
        with Session(auth_database) as db:
            run = db.get_one(PlannerRun, UUID(winner.json()["generation_id"]))
            assert run.status == "preview_ready" and run.result_snapshot
    else:
        expect_error(late, 409, "VERSION_CONFLICT")
        expect_error(post(alice, url, key), 409, "VERSION_CONFLICT")
    assert calls == (3 if supersede else 2)


@pytest.mark.parametrize(
    ("failure", "status", "code"),
    [
        (LlmProviderError("TIMEOUT"), 504, "PROVIDER_TIMEOUT"),
        (GenerationLimitError("ALLOWANCE_EXHAUSTED"), 429, "ALLOWANCE_EXHAUSTED"),
        (LlmProviderError("INVALID_RESPONSE"), 502, "PROVIDER_INVALID_RESPONSE"),
    ],
)
def test_failed_attempt_replay_and_recovery(
    browsers: tuple[TestClient, TestClient],
    reviewed: ReviewedProfile,
    auth_database: Engine,
    monkeypatch: pytest.MonkeyPatch,
    failure: Exception,
    status: int,
    code: str,
) -> None:
    alice, _ = browsers
    url, key = create(alice), key_header()
    original = FakeLlmProvider.propose_reviewed

    def fail(self: FakeLlmProvider, context: PreparedReviewedProposal) -> str:
        raise failure

    monkeypatch.setattr(FakeLlmProvider, "propose_reviewed", fail)
    expect_error(post(alice, url, key), status, code)
    monkeypatch.setattr(FakeLlmProvider, "propose_reviewed", original)
    expect_error(post(alice, url, key), status, code)
    with Session(auth_database) as db:
        run = db.scalars(
            select(PlannerRun).where(
                PlannerRun.idempotency_key == UUID(key["Idempotency-Key"])
            )
        ).one()
        assert (
            run.status == "failed" and run.error_code == run.metrics["failure"] == code
        )
        assert run.metrics["external_requests"] == 0 and run.result_snapshot is None
    assert post(alice, url, key_header()).status_code == 200


def test_rollback_and_recovery_leave_saved_trip_unchanged(
    browsers: tuple[TestClient, TestClient],
    reviewed: ReviewedProfile,
    auth_database: Engine,
) -> None:
    alice, _ = browsers
    # The existing synthetic food fixture has complete directed walking legs.
    url = create(alice, interests=("food",))
    app.state.reviewed_profile = None
    generated = post(alice, url, key_header())
    assert generated.status_code == 200
    saved = alice.post(
        url + "/itinerary/accept",
        headers=key_header(),
        json=BODY
        | {
            "generation_id": generated.json()["generation_id"],
            "acknowledge_warnings": True,
        },
    )
    assert saved.status_code == 200, saved.text
    app.state.reviewed_profile = reviewed
    key = key_header()
    body = {"base_version": 2, "replace_existing": True}

    def deny_flush(db: Session, *args: object) -> None:
        if any(
            isinstance(row, PlannerRun) and row.status == "preview_ready"
            for row in db.dirty
        ):
            raise OperationalError("", None, RuntimeError("fixture failure"))

    event.listen(Session, "before_flush", deny_flush)
    try:
        expect_error(
            alice.post(url + "/generate", headers=key, json=body),
            503,
            "DATABASE_UNAVAILABLE",
        )
    finally:
        event.remove(Session, "before_flush", deny_flush)
    with Session(auth_database) as db, db.begin():
        run = db.scalars(
            select(PlannerRun).where(
                PlannerRun.idempotency_key == UUID(key["Idempotency-Key"])
            )
        ).one()
        assert run.status == "in_progress" and run.result_snapshot is None
        expire_lease(run)
    expect_error(
        alice.post(url + "/generate", headers=key, json=body), 504, "GENERATION_EXPIRED"
    )
    assert (
        alice.post(url + "/generate", headers=key_header(), json=body).status_code
        == 200
    )
    assert alice.get(url + "/itinerary").json() == saved.json()


def test_expired_blocked_preview_replays_without_renewal(
    browsers: tuple[TestClient, TestClient],
    reviewed: ReviewedProfile,
    auth_database: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alice, _ = browsers
    url, key = create(alice), key_header()
    app.state.reviewed_profile = replace(reviewed, routes=None)
    first = post(alice, url, key)
    assert first.status_code == 200
    preview = ReviewedItineraryPreview.model_validate(first.json())
    assert not preview.validation.save_eligible
    assert any(issue.code == "ROUTE_UNVERIFIED" for issue in preview.validation.issues)
    with Session(auth_database) as db, db.begin():
        run = db.get_one(PlannerRun, preview.generation_id)
        assert run.metrics["route_lookups"] == 0 and run.metrics["required_legs"] == 2
        assert run.result_snapshot is not None
        expiry = preview.evidence_as_of + timedelta(microseconds=1)
        assert expiry < generation_admission.database_now(db)
        run.expires_at = expiry
        run.result_snapshot = {**run.result_snapshot, "expires_at": expiry.isoformat()}
    monkeypatch.setattr(
        itinerary_generation, "_plan", lambda *a, **kw: pytest.fail("replanned")
    )
    replay = ReviewedItineraryPreview.model_validate(post(alice, url, key).json())
    assert replay == preview.model_copy(update={"expires_at": expiry})


def test_config_rejection_records_no_attempt(
    browsers: tuple[TestClient, TestClient],
    reviewed: ReviewedProfile,
    auth_database: Engine,
) -> None:
    alice, _ = browsers
    url, key = create(alice), key_header()
    app.state.reviewed_profile = replace(reviewed, model="groq")
    expect_error(post(alice, url, key), 503, "PROVIDER_CONFIGURATION")
    with Session(auth_database) as db:
        run = db.scalars(
            select(PlannerRun).where(
                PlannerRun.idempotency_key == UUID(key["Idempotency-Key"])
            )
        ).one()
        assert run.metrics["profile"] == "reviewed_groq"
        assert (
            run.metrics["inference_attempts"] == run.metrics["external_requests"] == 0
        )
        assert "reserved_units" not in run.metrics
    app.state.reviewed_profile = reviewed
    expect_error(post(alice, url, key), 503, "PROVIDER_CONFIGURATION")
    assert post(alice, url, key_header()).status_code == 200
