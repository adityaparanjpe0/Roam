"""Exercise Vite → FastAPI → PostgreSQL only inside the disposable smoke stack."""

import os
import re
import sys
from hashlib import sha256
from time import monotonic
from uuid import UUID, uuid4

import httpx
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.llm_config import load_llm_settings
from app.core.places_config import load_places_settings
from app.core.routing_config import load_routing_settings
from app.db.models import PlannerRun
from app.db.session import get_engine
from app.domain.identity import VerifiedIdentity
from app.schemas.edited_itineraries import EditedSavedItinerary
from app.schemas.itineraries import ItineraryPreview, SavedItinerary
from app.schemas.itinerary_mutations import ManualItineraryMutationResponse
from app.services.auth import create_login_session
from scripts.compose_dev import ALEMBIC_INI, compose_database_settings
from tests.trip_fixtures import trip_payload


def check_environment() -> None:
    # Compose exec sees the original host URL, not the running server's environment.
    settings = compose_database_settings()
    url = settings.sqlalchemy_url()
    if (
        os.environ.get("APP_ENV") != "test"
        or not re.fullmatch(r"roam_smoke_[a-f0-9]{16}", url.database or "")
        or url.username != "roam_smoke"
    ):
        raise SystemExit("Refusing to run outside the disposable smoke database.")

    forbidden = (
        "TEST_DATABASE_ADMIN_URL",
        "GOOGLE_OIDC_CLIENT_ID",
        "GOOGLE_OIDC_CLIENT_SECRET",
        "GOOGLE_PLACES_API_KEY",
        "GOOGLE_ROUTES_API_KEY",
        "GROQ_API_KEY",
    )
    if any(os.environ.get(key) for key in forbidden):
        raise SystemExit("Unexpected credentials in the smoke backend.")
    modes = (load_places_settings(), load_routing_settings(), load_llm_settings())
    if any(provider.mode != "mock" for provider in modes):
        raise SystemExit("Smoke verification requires offline providers.")
    os.environ["DATABASE_URL"] = settings.database_url.get_secret_value()


def expect_error(response: httpx.Response, status: int, code: str) -> None:
    assert response.status_code == status, f"Expected {status} {code}"
    assert response.json()["error"]["code"] == code


def create_itinerary(client: httpx.Client, trip_path: str) -> SavedItinerary:
    generate = f"{trip_path}/generate"
    itinerary = f"{trip_path}/itinerary"
    accept = f"{itinerary}/accept"
    generation_headers = {"Idempotency-Key": str(uuid4())}
    generation = {"base_version": 1}

    expect_error(client.get(itinerary), 404, "ITINERARY_NOT_FOUND")
    started = monotonic()
    response = client.post(
        generate, json=generation, headers=generation_headers, timeout=80
    )
    generation_ms = round((monotonic() - started) * 1000)
    preview = ItineraryPreview.model_validate(response.raise_for_status().json())
    assert (
        preview.validation.save_eligible and preview.validation.acknowledgement_required
    )
    assert preview.validation.issues and preview.budget.unknown_cost_count > 0
    assert preview.data_mode == "synthetic" and preview.model_mode == "mock"
    assert "candidate_ids" not in response.json()
    expect_error(client.get(itinerary), 404, "ITINERARY_NOT_FOUND")

    acceptance_headers = {"Idempotency-Key": str(uuid4())}
    acceptance = {"base_version": 1, "generation_id": str(preview.generation_id)}
    expect_error(
        client.post(accept, json=acceptance, headers=acceptance_headers),
        409,
        "ACKNOWLEDGEMENT_REQUIRED",
    )
    acceptance["acknowledge_warnings"] = True
    response = client.post(accept, json=acceptance, headers=acceptance_headers)
    saved = SavedItinerary.model_validate(response.raise_for_status().json())
    assert saved.trip_version == 2 and saved.generation_id == preview.generation_id
    assert saved.days == preview.days
    assert saved.validation == preview.validation and saved.budget == preview.budget

    # Both successful requests replay even though base version 1 is now stale.
    replay = client.post(accept, json=acceptance, headers=acceptance_headers)
    assert SavedItinerary.model_validate(replay.raise_for_status().json()) == saved
    replay = client.post(generate, json=generation, headers=generation_headers)
    assert ItineraryPreview.model_validate(replay.raise_for_status().json()) == preview
    expect_error(
        client.post(
            generate,
            json={"base_version": 1, "replace_existing": True},
            headers={"Idempotency-Key": str(uuid4())},
        ),
        409,
        "VERSION_CONFLICT",
    )
    with Session(get_engine()) as db:
        metrics = db.get_one(PlannerRun, saved.generation_id).metrics
        assert metrics["external_requests"] == 0
        print(
            f"Synthetic generation n=1: HTTP {generation_ms} ms, "
            f"{metrics['candidates']} candidates, {metrics['activities']} activities, "
            f"{metrics['mock_legs']} directed legs, {metrics['original_status']} → "
            f"{metrics['final_status']} ({metrics['repair_outcome']}, "
            f"{metrics['shifts']} proposed shifts), "
            f"{saved.budget.unknown_cost_count} unknown costs, "
            "0 external provider requests; both replays matched.",
            file=sys.stderr,
        )
    return saved


def check_stack(phase: str) -> None:
    check_environment()
    head = ScriptDirectory.from_config(Config(ALEMBIC_INI)).get_current_head()
    with get_engine().connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version"))
        assert revision.scalar_one() == head, "Database not at Alembic head"

    headers = {"Host": "127.0.0.1:5173", "Origin": "http://127.0.0.1:5173"}
    with httpx.Client(
        base_url="http://frontend:5173", headers=headers, timeout=5, trust_env=False
    ) as client:
        assert 'id="root"' in client.get("/").raise_for_status().text
        assert client.get("/health").raise_for_status().json() == {"status": "ok"}
        assert client.get("/api/auth/me").status_code == 401
        assert client.get("/auth/google/start").status_code == 503
        callback = client.get("/auth/google/callback?code=ROAM_SMOKE_CALLBACK")
        assert callback.status_code == 503

        # Same synthetic identity across both lifetimes. No Google exchange or
        # test-only login endpoint; all HTTP requests still use real session checks.
        identity = VerifiedIdentity(
            "https://accounts.google.com", "smoke", "smoke@example.invalid", "Smoke"
        )
        session = create_login_session(identity, None)
        client.cookies.set("roam_session", session.token)
        client.cookies.set("roam_csrf", session.csrf_token)
        assert client.get("/api/auth/me").status_code == 200
        trips = "/api/v1/trips"
        payload = trip_payload()
        payload.update(end_date=payload["start_date"], interests=["food"])
        assert client.post(trips, json=payload).status_code == 403
        client.headers["X-CSRF-Token"] = session.csrf_token
        if phase == "create":
            created = client.post(trips, json=payload)
            assert created.status_code == 201
        items = client.get(trips).raise_for_status().json()["items"]
        assert len(items) == 1, "Expected exactly one persisted trip"
        trip_id = UUID(items[0]["id"])
        trip_path = f"{trips}/{trip_id}"
        edited = edit_itinerary(client, trip_path) if phase == "create" else None
        trip = client.get(trip_path).raise_for_status().json()
        assert trip["destination_label"] == payload["destination_label"]
        saved = EditedSavedItinerary.model_validate(
            client.get(f"{trip_path}/itinerary").raise_for_status().json()
        )
        assert saved.trip_id == trip_id and saved.trip_version == trip["version"] == 3
        if edited is not None:
            assert saved == edited
        assert client.post("/api/auth/logout").status_code == 204
        assert client.get("/api/auth/me").status_code == 401
    print(
        f"Smoke {phase}: schema, proxy, session, CSRF and edited itinerary OK.",
        file=sys.stderr,
    )
    # Compare the entire typed canonical response across stack lifetimes,
    # without printing trip data or requiring another write.
    print(sha256(saved.model_dump_json().encode()).hexdigest())


def edit_itinerary(client: httpx.Client, trip_path: str) -> EditedSavedItinerary:
    accepted = create_itinerary(client, trip_path)
    stop = accepted.days[0].activities[0]
    path = f"{trip_path}/itinerary"
    payload = {
        "base_version": accepted.trip_version,
        "operation": {
            "type": "edit_activity",
            "activity_id": str(stop.id),
            "changes": {"cost": {"amount_minor": 0, "basis": "group"}},
        },
    }
    headers = {"Idempotency-Key": str(uuid4())}
    result = ManualItineraryMutationResponse.model_validate(
        client.patch(path, json=payload, headers=headers).raise_for_status().json()
    )
    assert result.applied_version == accepted.trip_version + 1 and not result.replayed
    edited = result.itinerary
    assert isinstance(edited, EditedSavedItinerary)
    edited_stop = edited.days[0].activities[0]
    assert edited.generation_id == accepted.generation_id
    assert edited_stop.id == stop.id and edited_stop.title == stop.title
    assert (
        edited_stop.estimated_cost_minor == 0 and edited_stop.cost_certainty == "user"
    )
    assert edited_stop.cost_basis == "group" and edited_stop.origin == "synthetic"
    replay = ManualItineraryMutationResponse.model_validate(
        client.patch(path, json=payload, headers=headers).raise_for_status().json()
    )
    assert replay.applied_version == result.applied_version and replay.replayed
    assert replay.itinerary == edited
    return edited


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in (["create"], ["retrieve"]):
        raise SystemExit("Run scripts/verify-compose.sh smoke with assertions enabled.")
    check_stack(sys.argv[1])
