"""Reviewed saves with fictional sources, real sessions and disposable PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from threading import Event
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.models import Activity, PlannerRun, Trip, TripDay
from app.db.trip_repository import get_owned_trip
from app.main import app
from app.schemas.itineraries import ReviewedItineraryPreview, ReviewedSavedItinerary
from app.services import itinerary_acceptance, itinerary_generation
from app.services.itinerary_generation import ReviewedProfile
from app.services.itinerary_proposals import generate_reviewed_proposal
from tests.integration.test_itinerary_api import expect_error, key_header
from tests.integration.test_reviewed_generation import create
from tests.integration.test_reviewed_generation import reviewed as reviewed
from tests.integration.test_trip_crud_api import ORIGIN
from tests.integration.test_trip_crud_api import auth_database as auth_database
from tests.integration.test_trip_crud_api import browsers as browsers

pytestmark = pytest.mark.database


def generate(
    client: httpx.Client, url: str, version: int = 1
) -> ReviewedItineraryPreview:
    response = client.post(
        url + "/generate",
        headers=key_header(),
        json={
            "base_version": version,
            "replace_existing": version > 1,
        },
    )
    assert response.status_code == 200, response.text
    return ReviewedItineraryPreview.model_validate(response.json())


def accept(
    client: httpx.Client,
    url: str,
    key: dict[str, str],
    preview: ReviewedItineraryPreview,
    **changes: object,
) -> httpx.Response:
    return client.post(
        url + "/itinerary/accept",
        headers=key,
        json={
            "base_version": preview.trip_version,
            "generation_id": str(preview.generation_id),
            "acknowledge_warnings": True,
            **changes,
        },
    )


@pytest.mark.parametrize("live_provenance", [False, True])
def test_reviewed_round_trip_and_replay(
    browsers: tuple[TestClient, TestClient],
    auth_database: Engine,
    reviewed: ReviewedProfile,
    monkeypatch: pytest.MonkeyPatch,
    live_provenance: bool,
) -> None:
    alice, bob = browsers
    url, foreign = create(alice), create(bob)
    if live_provenance:
        app.state.reviewed_profile = replace(reviewed, model="groq")
        propose = generate_reviewed_proposal

        def simulated(*args: Any, **kwargs: Any) -> Any:
            result = propose(*args, **(kwargs | {"mode": "mock"}))
            return replace(
                result,
                result=result.result.model_copy(
                    update={
                        "mode": "live",
                        "provider": "groq",
                        "model": "openai/gpt-oss-20b",
                    }
                ),
            )

        monkeypatch.setattr(
            itinerary_generation, "generate_reviewed_proposal", simulated
        )

    preview = generate(alice, url)
    assert preview.provider == ("groq" if live_provenance else "mock")
    assert preview.validation.acknowledgement_required
    key = key_header()
    monkeypatch.setattr(
        itinerary_generation, "_plan", lambda *a, **kw: pytest.fail("replanned")
    )
    with TestClient(app, base_url=ORIGIN) as guest:
        expect_error(accept(guest, url, key, preview), 401, "AUTHENTICATION_REQUIRED")
    expect_error(accept(bob, url, key, preview), 404, "RESOURCE_NOT_FOUND")
    expect_error(accept(bob, foreign, key, preview), 404, "RESOURCE_NOT_FOUND")
    token = alice.headers.pop("x-csrf-token")
    expect_error(accept(alice, url, key, preview), 403, "CSRF_FAILED")
    alice.headers["x-csrf-token"] = token
    expect_error(accept(alice, url, key, preview, days=[]), 422, "VALIDATION_FAILED")
    expect_error(
        accept(alice, url, key, preview, acknowledge_warnings=False),
        409,
        "ACKNOWLEDGEMENT_REQUIRED",
    )
    response = accept(alice, url, key, preview)
    assert response.status_code == 200, response.text
    saved = ReviewedSavedItinerary.model_validate(response.json())
    assert saved.days == preview.days and saved.validation == preview.validation
    assert saved.budget == preview.budget and saved.attribution == preview.attribution
    assert saved.evidence_fresh_until == preview.evidence_fresh_until
    assert saved.provider == preview.provider and saved.model == preview.model
    assert saved.trip_version == 2
    assert accept(alice, url, key, preview).json() == response.json()
    expect_error(
        accept(alice, url, key, preview, acknowledge_warnings=False),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    expect_error(accept(alice, url, key_header(), preview), 409, "VERSION_CONFLICT")

    with Session(auth_database) as db:
        trip = db.get_one(Trip, saved.trip_id)
        run = db.get_one(PlannerRun, saved.generation_id)
        assert run.committed_version == 2 and run.status == "committed"
        assert trip.version == 2 and trip.accepted_generation_id == saved.generation_id
        stops = db.scalars(
            select(Activity)
            .join(TripDay)
            .where(TripDay.trip_id == trip.id)
            .order_by(Activity.sort_order)
        ).all()
        assert [stop.id for stop in stops] == [
            stop.id for stop in saved.days[0].activities
        ]
        assert all(
            stop.origin == "reviewed" and stop.candidate_id and stop.reviewed_source
            for stop in stops
        )
        assert {0, None}.issubset({stop.estimated_cost_minor for stop in stops})
        assert stops[1].travel_seconds == 300 and stops[1].travel_buffer_seconds == 900
        assert (
            stops[1].reviewed_source
            and stops[1].reviewed_source["travel_classification"] == "observed"
        )
        acceptance = db.scalars(
            select(PlannerRun).where(
                PlannerRun.trip_id == trip.id, PlannerRun.operation_kind == "accept"
            )
        ).one()
        assert acceptance.metrics["acknowledged_warnings"] is True
    app.state.reviewed_profile = replace(
        reviewed, catalog_path=Path("not-present"), routes=None
    )
    auth_database.dispose()
    with TestClient(app, base_url=ORIGIN, cookies=alice.cookies) as refreshed:
        retrieved = refreshed.get(url + "/itinerary")
    assert retrieved.status_code == 200 and retrieved.json() == response.json()
    for private in (
        "source_refs",
        "candidate_ids",
        "activity_history",
        "persistence_approved",
        "entity_id",
    ):
        assert private not in retrieved.text
    expect_error(bob.get(url + "/itinerary"), 404, "RESOURCE_NOT_FOUND")
    assert alice.delete(url, headers={"If-Match": '"2"'}).status_code == 204
    expect_error(accept(alice, url, key, preview), 404, "RESOURCE_NOT_FOUND")


@pytest.mark.parametrize("case", ["blocked", "expired", "no_attestation", "stale"])
def test_reviewed_preview_cannot_bypass_eligibility(
    browsers: tuple[TestClient, TestClient],
    auth_database: Engine,
    reviewed: ReviewedProfile,
    case: str,
) -> None:
    alice, _ = browsers
    url = create(alice)
    if case == "blocked":
        app.state.reviewed_profile = replace(reviewed, routes=None)
    preview = generate(alice, url)
    code = "PREVIEW_NOT_ELIGIBLE"
    with Session(auth_database) as db, db.begin():
        run = db.get_one(PlannerRun, preview.generation_id)
        assert run.result_snapshot is not None
        if case == "expired":
            expiry = preview.evidence_as_of + timedelta(microseconds=1)
            run.expires_at = expiry
            run.result_snapshot = run.result_snapshot | {
                "expires_at": expiry.isoformat()
            }
            code = "PREVIEW_EXPIRED"
        elif case == "no_attestation":
            run.result_snapshot = {
                k: v
                for k, v in run.result_snapshot.items()
                if k != "persistence_approved"
            }
        elif case == "stale":
            db.get_one(Trip, preview.trip_id).version += 1
            code = "VERSION_CONFLICT"
    expect_error(accept(alice, url, key_header(), preview), 409, code)
    expect_error(alice.get(url + "/itinerary"), 404, "ITINERARY_NOT_FOUND")


@pytest.mark.parametrize("competing", [False, True])
def test_reviewed_acceptance_serializes_competing_requests(
    browsers: tuple[TestClient, TestClient],
    auth_database: Engine,
    reviewed: ReviewedProfile,
    monkeypatch: pytest.MonkeyPatch,
    competing: bool,
) -> None:
    alice, _ = browsers
    url = create(alice)
    first = generate(alice, url)
    second = generate(alice, url) if competing else first
    key = key_header()
    written, release, locking = Event(), Event(), Event()
    rewrite = itinerary_acceptance._replace_days

    def paused(*args: Any, **kwargs: Any) -> None:
        rewrite(*args, **kwargs)
        written.set()
        assert release.wait(15)

    def observe(*args: Any, **kwargs: Any) -> Any:
        if written.is_set():
            locking.set()
        return get_owned_trip(*args, **kwargs)

    monkeypatch.setattr(itinerary_acceptance, "_replace_days", paused)
    monkeypatch.setattr(itinerary_acceptance, "get_owned_trip", observe)
    with ThreadPoolExecutor(max_workers=2) as pool:
        winner = pool.submit(accept, alice, url, key, first)
        try:
            assert written.wait(10)
            contender = pool.submit(
                accept, alice, url, key_header() if competing else key, second
            )
            assert locking.wait(10)
        finally:
            release.set()
        response = winner.result(timeout=10)
        other = contender.result(timeout=10)
    assert response.status_code == 200, response.text
    if competing:
        expect_error(other, 409, "VERSION_CONFLICT")
    else:
        assert other.status_code == 200 and other.json() == response.json()
    with Session(auth_database) as db:
        assert db.get_one(Trip, first.trip_id).version == 2
        assert (
            db.scalar(
                select(func.count())
                .select_from(PlannerRun)
                .where(
                    PlannerRun.trip_id == first.trip_id,
                    PlannerRun.operation_kind == "accept",
                )
            )
            == 1
        )
        assert db.scalar(
            select(func.count())
            .select_from(Activity)
            .join(TripDay)
            .where(TripDay.trip_id == first.trip_id)
        ) == len(first.days[0].activities)


def test_missing_walk_cannot_replace_a_saved_itinerary(
    browsers: tuple[TestClient, TestClient], reviewed: ReviewedProfile
) -> None:
    alice, _ = browsers
    url = create(alice)
    saved = accept(alice, url, key_header(), generate(alice, url))
    assert saved.status_code == 200

    app.state.reviewed_profile = replace(reviewed, routes=None)
    blocked = generate(alice, url, version=2)
    assert not blocked.validation.save_eligible
    assert any(issue.code == "ROUTE_UNVERIFIED" for issue in blocked.validation.issues)
    expect_error(accept(alice, url, key_header(), blocked), 409, "PREVIEW_NOT_ELIGIBLE")
    assert alice.get(url + "/itinerary").json() == saved.json()
    assert alice.get(url).json()["version"] == 2


def test_reviewed_replacement_rolls_back_after_delete(
    browsers: tuple[TestClient, TestClient],
    auth_database: Engine,
    reviewed: ReviewedProfile,
    caplog: pytest.LogCaptureFixture,
) -> None:
    alice, _ = browsers
    url = create(alice)
    first = generate(alice, url)
    first_key = key_header()
    before = accept(alice, url, first_key, first)
    assert before.status_code == 200, before.text
    second = generate(alice, url, version=2)
    assert first.days[0].activities[0].id != second.days[0].activities[0].id
    second_key = key_header()
    seen_delete = False

    def fail_insert(db: Session, *_: object) -> None:
        nonlocal seen_delete
        if any(isinstance(row, Activity) for row in db.new):
            assert (
                db.connection().scalar(
                    select(func.count())
                    .select_from(TripDay)
                    .where(TripDay.trip_id == first.trip_id)
                )
                == 0
            )
            seen_delete = True
            raise OperationalError("", None, RuntimeError("fixture failure"))

    event.listen(Session, "before_flush", fail_insert)
    try:
        failure = accept(alice, url, second_key, second)
        expect_error(failure, 503, "DATABASE_UNAVAILABLE")
        assert (
            f"request_id={failure.headers['x-request-id']} diagnostic=ACCEPT_DATABASE"
            in caplog.text
        )
        assert "fixture failure" not in caplog.text + failure.text
        assert "ACCEPT_DATABASE" not in failure.text
    finally:
        event.remove(Session, "before_flush", fail_insert)
    assert seen_delete and alice.get(url + "/itinerary").json() == before.json()
    with Session(auth_database) as db:
        trip = db.get_one(Trip, first.trip_id)
        assert trip.version == 2 and trip.accepted_generation_id == first.generation_id
        assert db.get_one(PlannerRun, second.generation_id).status == "preview_ready"
        assert not db.scalar(
            select(PlannerRun.id).where(
                PlannerRun.idempotency_key == UUID(second_key["Idempotency-Key"])
            )
        )
    after = accept(alice, url, second_key, second)
    assert after.status_code == 200 and after.json()["trip_version"] == 3
    assert alice.get(url + "/itinerary").json() == after.json()
    assert accept(alice, url, first_key, first).json() == before.json()


def test_reviewed_acceptance_invalid_snapshot_is_distinguishable_in_logs(
    browsers: tuple[TestClient, TestClient],
    auth_database: Engine,
    reviewed: ReviewedProfile,
    caplog: pytest.LogCaptureFixture,
) -> None:
    alice, _ = browsers
    url = create(alice)
    preview = generate(alice, url)
    with Session(auth_database) as db, db.begin():
        run = db.get_one(PlannerRun, preview.generation_id)
        run.result_snapshot = run.result_snapshot | {"timezone": "private-fixture"}

    failure = accept(alice, url, key_header(), preview)
    expect_error(failure, 503, "DATABASE_UNAVAILABLE")
    assert (
        f"request_id={failure.headers['x-request-id']} diagnostic=ACCEPT_SNAPSHOT"
        in caplog.text
    )
    assert "private-fixture" not in caplog.text + failure.text
    assert "ACCEPT_SNAPSHOT" not in failure.text
    with Session(auth_database) as db:
        assert db.get_one(Trip, preview.trip_id).version == 1
        assert db.get_one(PlannerRun, preview.generation_id).status == "preview_ready"
        assert not db.scalar(
            select(PlannerRun.id).where(PlannerRun.operation_kind == "accept")
        )
