"""Exercise the review-before-save API using real sessions and scratch PostgreSQL."""

from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.llm_config import LlmConfigurationError
from app.db.models import PlannerRun
from app.main import app
from app.schemas.itineraries import (
    GenerateItineraryRequest,
    ItineraryPreview,
    SavedItinerary,
)
from app.services import (
    generation_admission,
    itinerary_acceptance,
    itinerary_generation,
)
from app.services.proposal_validation import ProposalRejected
from tests.integration.test_trip_crud_api import ORIGIN
from tests.integration.test_trip_crud_api import auth_database as auth_database
from tests.integration.test_trip_crud_api import browsers as browsers
from tests.trip_fixtures import trip_payload

pytestmark = pytest.mark.database


@pytest.fixture
def trip_url(
    browsers: tuple[TestClient, TestClient], auth_database: Engine, monkeypatch
):
    for service in (generation_admission, itinerary_generation, itinerary_acceptance):
        monkeypatch.setattr(service, "get_engine", lambda: auth_database)
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("LLM_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.delenv("LLM_MODEL", raising=False)

    def no_network(*args, **kwargs):
        pytest.fail("Unexpected network transport")

    # TestClient uses its own in-process transport.
    monkeypatch.setattr("httpx.HTTPTransport.handle_request", no_network)
    payload = trip_payload() | {
        "end_date": "2027-03-27",
        "interests": ["food"],
        "timezone": "America/New_York",
    }
    response = browsers[0].post("/api/v1/trips", json=payload)
    assert response.status_code == 201
    return response.headers["location"]


def key_header() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def expect_error(response: Response, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    assert response.headers["x-request-id"] == error["request_id"]
    assert response.headers["cache-control"] == "no-store"


def test_generate_accept_retrieve_and_replay(browsers, trip_url):
    alice, _ = browsers
    generate_headers = key_header()
    generation_body = {"base_version": 1}
    response = alice.post(
        trip_url + "/generate", headers=generate_headers, json=generation_body
    )
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    preview = ItineraryPreview.model_validate(response.json())
    assert preview.validation.acknowledgement_required
    assert preview.budget.unknown_cost_count > 0
    assert "candidate_ids" not in response.json()

    saved_url = trip_url + "/itinerary"
    accept_url = saved_url + "/accept"
    expect_error(alice.get(saved_url), 404, "ITINERARY_NOT_FOUND")
    accept_headers = key_header()
    accept_body = {"base_version": 1, "generation_id": str(preview.generation_id)}
    expect_error(
        alice.post(accept_url, headers=accept_headers, json=accept_body),
        409,
        "ACKNOWLEDGEMENT_REQUIRED",
    )
    accept_body["acknowledge_warnings"] = True
    accepted = alice.post(accept_url, headers=accept_headers, json=accept_body)
    assert accepted.status_code == 200, accepted.text
    saved = SavedItinerary.model_validate(accepted.json())
    assert saved.trip_version == 2
    assert saved.days == preview.days
    assert saved.validation == preview.validation
    assert saved.budget == preview.budget
    assert (
        alice.post(accept_url, headers=accept_headers, json=accept_body).json()
        == accepted.json()
    )
    assert (
        alice.post(
            trip_url + "/generate", headers=generate_headers, json=generation_body
        ).json()
        == response.json()
    )

    # GET does not require CSRF and does not change the itinerary/version.
    del alice.headers["x-csrf-token"]
    canonical = alice.get(saved_url)
    assert canonical.status_code == 200
    assert canonical.headers["cache-control"] == "no-store"
    assert canonical.json() == alice.get(saved_url).json() == accepted.json()


@pytest.mark.parametrize("suffix", ["/generate", "/itinerary/accept", "/itinerary"])
def test_session_and_ownership_checks(browsers, trip_url, suffix):
    alice, bob = browsers
    body = {"base_version": 999}
    if suffix.endswith("/accept"):
        body["generation_id"] = str(uuid4())
    kwargs = {"headers": key_header(), "json": body} if suffix != "/itinerary" else {}
    method = "GET" if suffix == "/itinerary" else "POST"
    with TestClient(app, base_url=ORIGIN) as guest:
        expect_error(
            guest.request(method, trip_url + suffix, **kwargs),
            401,
            "AUTHENTICATION_REQUIRED",
        )
    foreign = bob.request(method, trip_url + suffix, **kwargs)
    missing = bob.request(method, f"/api/v1/trips/{uuid4()}{suffix}", **kwargs)
    for response in (foreign, missing):
        expect_error(response, 404, "RESOURCE_NOT_FOUND")
    assert foreign.json()["error"]["message"] == missing.json()["error"]["message"]
    if method == "POST":
        alice.headers["x-csrf-token"] = "invalid"
        expect_error(
            alice.request(method, trip_url + suffix, **kwargs), 403, "CSRF_FAILED"
        )
        del alice.headers["x-csrf-token"]
        expect_error(
            alice.request(method, trip_url + suffix, **kwargs), 403, "CSRF_FAILED"
        )


@pytest.mark.parametrize("suffix", ["/generate", "/itinerary/accept"])
def test_request_validation(browsers, trip_url, suffix):
    alice, _ = browsers
    body = {"base_version": 1}
    if suffix.endswith("/accept"):
        body["generation_id"] = str(uuid4())
    url = trip_url + suffix
    for headers in (
        {},
        {"Idempotency-Key": "PRIVATE-INPUT"},
        list(key_header().items()) * 2,
    ):
        invalid = alice.post(url, headers=headers, json=body)
        expect_error(invalid, 422, "VALIDATION_FAILED")
        assert "PRIVATE-INPUT" not in invalid.text
    for invalid_body in (body | {"base_version": "1"}, body | {"PRIVATE-INPUT": []}):
        invalid = alice.post(url, headers=key_header(), json=invalid_body)
        expect_error(invalid, 422, "VALIDATION_FAILED")
        assert "PRIVATE-INPUT" not in invalid.text


def test_operation_conflicts_and_expiry(browsers, trip_url, monkeypatch):
    alice, _ = browsers
    gen_url = trip_url + "/generate"
    headers = key_header()
    body = {"base_version": 1}
    expect_error(
        alice.post(gen_url, headers=headers, json={"base_version": 2}),
        409,
        "VERSION_CONFLICT",
    )
    generated = alice.post(gen_url, headers=headers, json=body)
    assert generated.status_code == 200, generated.text
    expect_error(
        alice.post(gen_url, headers=headers, json=body | {"replace_existing": True}),
        409,
        "IDEMPOTENCY_CONFLICT",
    )
    accept_url = trip_url + "/itinerary/accept"
    accept_body = body | {
        "generation_id": generated.json()["generation_id"],
        "acknowledge_warnings": True,
    }
    accept_headers = key_header()
    expect_error(
        alice.post(
            accept_url, headers=accept_headers, json=accept_body | {"base_version": 2}
        ),
        409,
        "VERSION_CONFLICT",
    )
    expect_error(
        alice.post(
            accept_url,
            headers=accept_headers,
            json=accept_body | {"generation_id": str(uuid4())},
        ),
        404,
        "RESOURCE_NOT_FOUND",
    )
    expired = datetime.fromisoformat(generated.json()["expires_at"]) + timedelta(
        seconds=1
    )
    monkeypatch.setattr(itinerary_acceptance, "database_now", lambda db: expired)
    monkeypatch.setattr(generation_admission, "database_now", lambda db: expired)
    assert alice.post(gen_url, headers=headers, json=body).json() == generated.json()
    expect_error(
        alice.post(accept_url, headers=accept_headers, json=accept_body),
        409,
        "PREVIEW_EXPIRED",
    )


def test_active_generation_conflicts_without_restarting(
    browsers, trip_url, auth_database
):
    alice, _ = browsers
    owner_id = UUID(alice.get("/api/auth/me").json()["user"]["id"])
    key = uuid4()
    claim = generation_admission.admit_generation(
        owner_id=owner_id,
        trip_id=UUID(trip_url.rsplit("/", 1)[1]),
        key=key,
        request=GenerateItineraryRequest(base_version=1),
    )
    for headers in ({"Idempotency-Key": str(key)}, key_header()):
        expect_error(
            alice.post(
                trip_url + "/generate", headers=headers, json={"base_version": 1}
            ),
            409,
            "GENERATION_IN_PROGRESS",
        )
    with Session(auth_database) as db:
        assert db.get_one(PlannerRun, claim.generation_id).status == "in_progress"


@pytest.mark.parametrize(
    ("failure", "status", "code"),
    [
        (LlmConfigurationError, 503, "PROVIDER_CONFIGURATION"),
        (ProposalRejected, 422, "INVALID_PROPOSAL"),
        (itinerary_generation._DeadlineExceeded, 504, "GENERATION_TIMEOUT"),
        (RuntimeError, 500, "INTERNAL_ERROR"),
    ],
)
def test_failed_replacement_preserves_saved_itinerary(
    browsers,
    trip_url,
    monkeypatch,
    failure,
    status,
    code,
):
    alice, _ = browsers
    gen_url = trip_url + "/generate"
    saved_url = trip_url + "/itinerary"
    generated = alice.post(gen_url, headers=key_header(), json={"base_version": 1})
    assert generated.status_code == 200, generated.text
    body = {
        "base_version": 1,
        "generation_id": generated.json()["generation_id"],
        "acknowledge_warnings": True,
    }
    headers = key_header()
    saved = alice.post(saved_url + "/accept", headers=headers, json=body)
    assert saved.status_code == 200, saved.text
    expect_error(
        alice.post(
            saved_url + "/accept",
            headers=headers,
            json=body | {"acknowledge_warnings": False},
        ),
        409,
        "IDEMPOTENCY_CONFLICT",
    )

    def fail_proposal(*args, **kwargs):
        raise failure("PRIVATE-PROVIDER-TEXT")

    monkeypatch.setattr(itinerary_generation, "propose_from_discovery", fail_proposal)
    replacement = {"base_version": 2, "replace_existing": True}
    headers = key_header()
    for _ in range(2):
        result = alice.post(gen_url, headers=headers, json=replacement)
        expect_error(result, status, code)
        assert "PRIVATE-PROVIDER-TEXT" not in result.text
    assert alice.get(saved_url).json() == saved.json()
