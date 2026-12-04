"""Real route/session/CSRF wiring with synthetic persistence and provider HTTP."""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.places import get_places_limiter
from app.api.sessions import get_session_settings
from app.core.places_config import load_places_settings
from app.core.places_limits import PlacesRequestLimiter
from app.core.session_security import AuthenticationRequired, token_hash, validate_csrf
from app.domain.places import PlaceSearch, PlaceSearchResult, PlacesProviderError
from app.domain.session import AuthenticatedSession, CurrentUser
from app.main import app
from app.providers.google_places import GooglePlacesProvider
from app.services import places, sessions
from app.services.sessions import SessionsUnavailable

PATH = "/api/v1/places/search"
ORIGIN = "http://127.0.0.1:5173"
BEARER = "a" * 43
CSRF = "b" * 43
USER = CurrentUser(UUID(int=1), "synthetic@example.com", "Synthetic")
DATA = {"destination_label": "Fictional destination", "category": "museum"}
HEADERS = {"Origin": ORIGIN, "X-CSRF-Token": CSRF}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    get_session_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("APP_BASE_URL", ORIGIN)
    monkeypatch.setenv("PLACES_MODE", "mock")
    monkeypatch.setenv("PLACES_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)

    def authenticate(token: str | None, **kwargs: object) -> AuthenticatedSession:
        # Only persistence is synthetic; exercise actual HTTP parsing and CSRF.
        token_hash(token)
        if token != BEARER:
            raise AuthenticationRequired
        assert kwargs["unsafe"] is True
        validate_csrf(
            token_hash(CSRF),
            kwargs.get("csrf_cookie"),
            kwargs.get("csrf_header"),
            trusted_origin=bool(kwargs.get("trusted_origin")),
        )
        return AuthenticatedSession(UUID(int=2), USER)

    monkeypatch.setattr("app.api.sessions.authenticate_session", authenticate)
    guard = PlacesRequestLimiter(clock=lambda: 0.0, day=lambda: date(2026, 12, 3))
    app.dependency_overrides[get_places_limiter] = lambda: guard
    try:
        with TestClient(app) as browser:
            browser.cookies.set("roam_session", BEARER)
            browser.cookies.set("roam_csrf", CSRF)
            yield browser
    finally:
        app.dependency_overrides.pop(get_places_limiter, None)
        get_session_settings.cache_clear()


def test_authenticated_default_returns_clear_mock_provenance(
    client: TestClient,
) -> None:
    response = client.post(PATH, json=DATA, headers=HEADERS)
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == body["provider"] == "mock"
    assert body["places"][0]["external_id"] == "mock:museum:1"
    assert body["attribution"] == {"google_maps_required": False}
    assert "SIMULATED_RESULTS" in body["warnings"]
    assert response.headers["cache-control"] == "no-store"
    assert USER.email not in response.text and BEARER not in response.text


def test_empty_search_is_success(client: TestClient) -> None:
    response = client.post(PATH, json=DATA | {"keyword": "no match"}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["places"] == []


@pytest.mark.parametrize("token", [None, "bad", "z" * 43])
def test_unauthenticated_never_builds_provider(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, token: str | None
) -> None:
    monkeypatch.setattr(
        places, "build_places_provider", lambda _: pytest.fail("Provider")
    )
    client.cookies.clear()
    if token is not None:
        client.cookies.set("roam_session", token)
    response = client.post(PATH, json=DATA, headers=HEADERS)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": ORIGIN},
        {"X-CSRF-Token": CSRF},
        {"Origin": "https://attacker.example", "X-CSRF-Token": CSRF},
        {"Origin": ORIGIN, "X-CSRF-Token": BEARER},
        [("Origin", ORIGIN), ("Origin", ORIGIN), ("X-CSRF-Token", CSRF)],
    ],
)
def test_csrf_never_builds_provider(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, headers
) -> None:
    monkeypatch.setattr(
        places, "build_places_provider", lambda _: pytest.fail("Provider")
    )
    response = client.post(PATH, json=DATA, headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_same_origin_referer_and_required_csrf_cookie(client: TestClient) -> None:
    headers = {"Referer": ORIGIN + "/", "X-CSRF-Token": CSRF}
    assert client.post(PATH, json=DATA, headers=headers).status_code == 200
    client.cookies.delete("roam_csrf")
    assert client.post(PATH, json=DATA, headers=headers).status_code == 403


@pytest.mark.parametrize(
    "override",
    [
        {"limit": 0},
        {"limit": True},
        {"keyword": "PRIVATE" * 100},
        {"category": "PRIVATE"},
        {"PRIVATE_FIELD": "PRIVATE_VALUE"},
        {"owner_id": str(UUID(int=99))},
        {"field_mask": "*"},
        {"bounds": {"southwest": {"latitude": "PRIVATE"}}},
    ],
)
def test_validation_is_safe_and_never_builds_provider(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, override: dict[str, object]
) -> None:
    monkeypatch.setattr(
        places, "build_places_provider", lambda _: pytest.fail("Provider")
    )
    response = client.post(PATH, json=DATA | override, headers=HEADERS)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"
    assert "PRIVATE" not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_invalid_json_is_safe(client: TestClient) -> None:
    response = client.post(
        PATH,
        content='{"PRIVATE_VALUE":',
        headers=HEADERS | {"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert "PRIVATE_VALUE" not in response.text


def test_validation_failures_do_not_consume_allowance(client: TestClient) -> None:
    for _ in range(6):
        assert (
            client.post(PATH, json=DATA | {"limit": 0}, headers=HEADERS).status_code
            == 422
        )
    for _ in range(5):
        assert client.post(PATH, json=DATA, headers=HEADERS).status_code == 200
    response = client.post(PATH, json=DATA, headers=HEADERS)
    assert response.status_code == 429
    assert response.json()["error"]["details"] == {"retry_after_seconds": 60}


@pytest.mark.parametrize(
    ("provider_code", "status", "public_code"),
    [
        ("PROVIDER_CONFIGURATION", 503, "PLACES_NOT_CONFIGURED"),
        ("PROVIDER_TIMEOUT", 504, "PLACES_TIMEOUT"),
        ("PROVIDER_RATE_LIMITED", 429, "PLACES_RATE_LIMITED"),
        ("PROVIDER_UNAVAILABLE", 503, "PLACES_UNAVAILABLE"),
        ("PROVIDER_INVALID_RESPONSE", 502, "PLACES_INVALID_RESPONSE"),
    ],
)
def test_safe_provider_error_mapping(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    provider_code,
    status: int,
    public_code: str,
) -> None:
    caplog.set_level(logging.INFO, logger="roam.api")

    class FailingProvider:
        def search(self, query: PlaceSearch) -> PlaceSearchResult:
            raise PlacesProviderError(provider_code)

    monkeypatch.setattr(places, "build_places_provider", lambda _: FailingProvider())
    response = client.post(
        PATH,
        json=DATA | {"destination_label": "PRIVATE_DESTINATION"},
        headers=HEADERS,
    )
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == public_code
    UUID(error["request_id"])
    assert error["request_id"] == response.headers["x-request-id"]
    assert response.headers["cache-control"] == "no-store"
    assert error["request_id"] in caplog.text
    assert not any(
        value in caplog.text + response.text
        for value in (
            "PRIVATE_DESTINATION",
            USER.email,
            BEARER,
            CSRF,
        )
    )


@pytest.mark.parametrize("mode", ["invalid", "google_demo"])
def test_invalid_or_unapproved_configuration_fails_safely(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("PLACES_MODE", mode)
    response = client.post(PATH, json=DATA, headers=HEADERS)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "PLACES_NOT_CONFIGURED"


def test_auth_database_failure_prevents_search(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(*args: object, **kwargs: object) -> None:
        raise SessionsUnavailable("PRIVATE_DATABASE_PASSWORD")

    monkeypatch.setattr("app.api.sessions.authenticate_session", unavailable)
    monkeypatch.setattr(
        places, "build_places_provider", lambda _: pytest.fail("Provider")
    )
    response = client.post(PATH, json=DATA, headers=HEADERS)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert "PRIVATE" not in response.text


def test_actual_auth_transaction_closes_before_mocked_google_http(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []
    now = datetime(2026, 12, 3, tzinfo=UTC)
    monkeypatch.setattr("app.core.session_security.utc_now", lambda: now)
    row = SimpleNamespace(
        id=UUID(int=2),
        revoked_at=None,
        created_at=now - timedelta(hours=1),
        expires_at=now + timedelta(days=1),
        last_seen_at=now,
        csrf_hash=token_hash(CSRF),
    )

    class FakeSession:
        def __init__(self, engine: object) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args: object) -> None:
            events.append("session_closed")

        @contextmanager
        def begin(self) -> Iterator[None]:
            events.append("transaction_open")
            try:
                yield
            finally:
                events.append("transaction_closed")

    monkeypatch.setattr(sessions, "Session", FakeSession)
    monkeypatch.setattr(sessions, "get_engine", object)
    monkeypatch.setattr(sessions, "locked_session", lambda db, digest: (row, USER))
    # Restore the real authentication service; only the persistence objects are fake.
    monkeypatch.setattr(
        "app.api.sessions.authenticate_session", sessions.authenticate_session
    )
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("PLACES_MODE", "google_demo")
    monkeypatch.setenv("PLACES_LIVE_ACCESS_APPROVED", "true")
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "synthetic-key")

    def handler(request: httpx.Request) -> httpx.Response:
        assert events == ["transaction_open", "transaction_closed", "session_closed"]
        assert json.loads(request.content)["includedType"] == "museum"
        events.append("provider_http")
        return httpx.Response(
            200,
            json={
                "places": [
                    {
                        "id": "synthetic-google-id",
                        "displayName": {"text": "Synthetic Museum"},
                        "location": {"latitude": 0, "longitude": 0},
                        "types": ["museum"],
                    }
                ]
            },
        )

    # Inject transport, keeping the actual adapter, service and route in the path.
    def build(settings):
        return GooglePlacesProvider(settings, transport=httpx.MockTransport(handler))

    monkeypatch.setattr(places, "build_places_provider", build)
    assert load_places_settings().mode == "google_demo"
    response = client.post(PATH, json=DATA, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["mode"] == "live"
    assert response.json()["places"][0]["external_id"] == "synthetic-google-id"
    assert events[-1] == "provider_http"


def test_post_only_and_no_cross_origin_cors(client: TestClient) -> None:
    assert client.get(PATH).status_code == 405
    response = client.options(
        PATH,
        headers={
            "Origin": "https://attacker.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 405
    assert "access-control-allow-origin" not in response.headers
    assert "access-control-allow-credentials" not in response.headers


def test_openapi_documents_bounded_input_and_safe_errors() -> None:
    document = app.openapi()
    route = document["paths"][PATH]
    assert set(route) == {"post"}
    operation = route["post"]
    assert operation["requestBody"]["required"] is True
    for status in (401, 403, 422, 429, 502, 503, 504):
        assert operation["responses"][str(status)]["content"]["application/json"][
            "schema"
        ]["$ref"].endswith("/ErrorResponse")
    schema = document["components"]["schemas"]["PlacesSearchRequest"]
    assert schema["additionalProperties"] is False
    assert schema["properties"]["limit"]["maximum"] == 10
    assert "owner_id" not in schema["properties"]
