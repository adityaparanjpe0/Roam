"""Actual route/CSRF wiring with fake persistence and zero live provider traffic."""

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
from app.api.routing import get_routing_limiter
from app.api.sessions import get_session_settings
from app.core.places_limits import PlacesRequestLimiter
from app.core.session_security import AuthenticationRequired, token_hash, validate_csrf
from app.domain.routing import RouteEstimate, RouteQuery, RoutingProviderError
from app.domain.session import AuthenticatedSession, CurrentUser
from app.main import app
from app.providers.fake_routes import FAKE_DESTINATION, FAKE_ORIGIN
from app.providers.google_routes import GoogleRoutesProvider
from app.schemas.routing import RouteEstimateRequest
from app.services import routing, sessions
from app.services.sessions import SessionsUnavailable

PATH = "/api/v1/routes/estimate"
ORIGIN = "http://127.0.0.1:5173"
BEARER = "a" * 43
OTHER_BEARER = "c" * 43
CSRF = "b" * 43
USER = CurrentUser(UUID(int=1), "synthetic@example.com", "Synthetic")
OTHER_USER = CurrentUser(UUID(int=2), "other@example.com", "Other")
HEADERS = {"Origin": ORIGIN, "X-CSRF-Token": CSRF}


def payload() -> dict[str, object]:
    return RouteEstimateRequest.model_validate(
        RouteQuery(FAKE_ORIGIN, FAKE_DESTINATION, "walking")
    ).model_dump(mode="json")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    get_session_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("APP_BASE_URL", ORIGIN)
    monkeypatch.setenv("ROUTING_MODE", "mock")
    monkeypatch.setenv("ROUTING_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.delenv("GOOGLE_ROUTES_API_KEY", raising=False)

    def authenticate(token: str | None, **kwargs: object) -> AuthenticatedSession:
        token_hash(token)
        if token not in {BEARER, OTHER_BEARER}:
            raise AuthenticationRequired
        assert kwargs["unsafe"] is True
        validate_csrf(
            token_hash(CSRF),
            kwargs.get("csrf_cookie"),
            kwargs.get("csrf_header"),
            trusted_origin=bool(kwargs.get("trusted_origin")),
        )
        return AuthenticatedSession(
            UUID(int=3), USER if token == BEARER else OTHER_USER
        )

    monkeypatch.setattr("app.api.sessions.authenticate_session", authenticate)
    guard = PlacesRequestLimiter(clock=lambda: 0.0, day=lambda: date(2026, 12, 4))
    app.dependency_overrides[get_routing_limiter] = lambda: guard
    try:
        with TestClient(app) as browser:
            browser.cookies.set("roam_session", BEARER)
            browser.cookies.set("roam_csrf", CSRF)
            yield browser
    finally:
        app.dependency_overrides.pop(get_routing_limiter, None)
        get_session_settings.cache_clear()


def test_authenticated_offline_estimate(client: TestClient) -> None:
    response = client.post(PATH, json=payload(), headers=HEADERS)
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == body["provider"] == "mock"
    assert body["origin_id"] == FAKE_ORIGIN.location_id
    assert body["duration_seconds"] == 700 and body["distance_meters"] == 900
    assert body["observed_at"] is None
    assert body["attribution"] == {"google_maps_required": False}
    assert "SIMULATED_ROUTE" in body["warnings"]
    assert response.headers["cache-control"] == "no-store"
    assert USER.email not in response.text and BEARER not in response.text


def test_unknown_pair_is_unavailable_not_zero(client: TestClient) -> None:
    data = payload()
    data["destination"] = {
        "location_id": "unknown",
        "coordinates": {"latitude": 1, "longitude": 2},
        "coordinate_source": "synthetic",
    }
    response = client.post(PATH, json=data, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["status"] == "unavailable"
    assert response.json()["duration_seconds"] is None
    assert response.json()["distance_meters"] is None


@pytest.mark.parametrize("token", [None, "bad", "z" * 43])
def test_auth_rejected_before_provider(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, token: str | None
) -> None:
    monkeypatch.setattr(
        routing, "build_routes_provider", lambda _: pytest.fail("Provider")
    )
    client.cookies.clear()
    if token is not None:
        client.cookies.set("roam_session", token)
    response = client.post(PATH, json=payload(), headers=HEADERS)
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
        [("Origin", ORIGIN), ("X-CSRF-Token", CSRF), ("X-CSRF-Token", CSRF)],
    ],
)
def test_csrf_rejected_before_provider(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, headers
) -> None:
    monkeypatch.setattr(
        routing, "build_routes_provider", lambda _: pytest.fail("Provider")
    )
    response = client.post(PATH, json=payload(), headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_csrf_cookie_required_and_referer_fallback(client: TestClient) -> None:
    headers = {"Referer": ORIGIN + "/", "X-CSRF-Token": CSRF}
    assert client.post(PATH, json=payload(), headers=headers).status_code == 200
    client.cookies.delete("roam_csrf")
    assert client.post(PATH, json=payload(), headers=headers).status_code == 403


@pytest.mark.parametrize(
    "override",
    [
        {"travel_mode": "transit"},
        {"owner_id": "PRIVATE_OWNER"},
        {"departure_time": "PRIVATE_TIME"},
        {"url": "https://PRIVATE.example"},
        {"field_mask": "*"},
        {"PRIVATE_KEY": "PRIVATE_VALUE"},
        {"origin": {"coordinates": {"latitude": "PRIVATE_VALUE"}}},
        {"destination": None},
    ],
)
def test_invalid_input_is_safe_and_never_builds_provider(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, override: dict[str, object]
) -> None:
    monkeypatch.setattr(
        routing, "build_routes_provider", lambda _: pytest.fail("Provider")
    )
    response = client.post(PATH, json=payload() | override, headers=HEADERS)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"
    assert "PRIVATE" not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_identical_points_and_invalid_json_never_consume_allowance(
    client: TestClient,
) -> None:
    data = payload()
    data["destination"] = data["origin"]
    for _ in range(6):
        assert client.post(PATH, json=data, headers=HEADERS).status_code == 422
    bad_json = client.post(
        PATH,
        content='{"PRIVATE":',
        headers=HEADERS | {"Content-Type": "application/json"},
    )
    assert bad_json.status_code == 422 and "PRIVATE" not in bad_json.text
    for _ in range(5):
        assert client.post(PATH, json=payload(), headers=HEADERS).status_code == 200
    response = client.post(PATH, json=payload(), headers=HEADERS)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "ROUTES_RATE_LIMITED"
    assert response.json()["error"]["details"] == {"retry_after_seconds": 60}
    assert "Place search" not in response.text


def test_quota_uses_verified_user_not_location_id(client: TestClient) -> None:
    for _ in range(5):
        assert client.post(PATH, json=payload(), headers=HEADERS).status_code == 200
    data = payload()
    data["origin"] = {
        "location_id": "new-id",
        "coordinates": {"latitude": 0, "longitude": 0},
        "coordinate_source": "synthetic",
    }
    assert client.post(PATH, json=data, headers=HEADERS).status_code == 429
    client.cookies.set("roam_session", OTHER_BEARER)
    assert client.post(PATH, json=payload(), headers=HEADERS).status_code == 200


@pytest.mark.parametrize(
    "provider_code,status,public_code",
    [
        ("PROVIDER_CONFIGURATION", 503, "ROUTES_NOT_CONFIGURED"),
        ("PROVIDER_TIMEOUT", 504, "ROUTES_TIMEOUT"),
        ("PROVIDER_RATE_LIMITED", 429, "ROUTES_RATE_LIMITED"),
        ("PROVIDER_UNAVAILABLE", 503, "ROUTES_UNAVAILABLE"),
        ("PROVIDER_INVALID_RESPONSE", 502, "ROUTES_INVALID_RESPONSE"),
    ],
)
def test_provider_errors_are_safe_and_correlated(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    provider_code,
    status: int,
    public_code: str,
) -> None:
    caplog.set_level(logging.INFO, logger="roam.api")

    class FailingProvider:
        def estimate(self, query: RouteQuery) -> RouteEstimate:
            raise RoutingProviderError(provider_code)

    monkeypatch.setattr(routing, "build_routes_provider", lambda _: FailingProvider())
    data = payload()
    data["origin"] = {
        "location_id": "PRIVATE_ORIGIN",
        "coordinates": {"latitude": 0, "longitude": 0},
        "coordinate_source": "synthetic",
    }
    response = client.post(PATH, json=data, headers=HEADERS)
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == public_code
    UUID(error["request_id"])
    assert response.headers["x-request-id"] == error["request_id"]
    assert response.headers["cache-control"] == "no-store"
    assert error["request_id"] in caplog.text
    assert not any(
        value in response.text + caplog.text
        for value in (
            "PRIVATE_ORIGIN",
            USER.email,
            BEARER,
            CSRF,
        )
    )


@pytest.mark.parametrize("mode", ["invalid", "google_demo"])
def test_invalid_or_unapproved_config_is_safe(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("ROUTING_MODE", mode)
    response = client.post(PATH, json=payload(), headers=HEADERS)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ROUTES_NOT_CONFIGURED"


def test_auth_database_failure_never_reaches_provider(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise SessionsUnavailable("PRIVATE_SQL_PASSWORD")

    monkeypatch.setattr("app.api.sessions.authenticate_session", fail)
    monkeypatch.setattr(
        routing, "build_routes_provider", lambda _: pytest.fail("Provider")
    )
    response = client.post(PATH, json=payload(), headers=HEADERS)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert "PRIVATE_SQL_PASSWORD" not in response.text


def test_auth_transaction_closes_before_actual_adapter_mock_http(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    now = datetime(2026, 12, 4, tzinfo=UTC)
    monkeypatch.setattr("app.core.session_security.utc_now", lambda: now)
    row = SimpleNamespace(
        id=UUID(int=3),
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
    monkeypatch.setattr(
        "app.api.sessions.authenticate_session", sessions.authenticate_session
    )
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ROUTING_MODE", "google_demo")
    monkeypatch.setenv("ROUTING_LIVE_ACCESS_APPROVED", "true")
    monkeypatch.setenv("GOOGLE_ROUTES_API_KEY", "synthetic-key")
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        assert events == ["transaction_open", "transaction_closed", "session_closed"]
        assert json.loads(request.content)["travelMode"] == "WALK"
        events.append("provider_http")
        return httpx.Response(
            200, json={"routes": [{"distanceMeters": 1100, "duration": "840.1s"}]}
        )

    monkeypatch.setattr(
        routing,
        "build_routes_provider",
        lambda settings: GoogleRoutesProvider(
            settings, transport=httpx.MockTransport(handler)
        ),
    )
    response = client.post(PATH, json=payload(), headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["mode"] == "live"
    assert response.json()["duration_seconds"] == 841
    assert events[-1] == "provider_http"


def test_routing_guard_is_singleton_and_independent_of_places() -> None:
    assert get_routing_limiter() is get_routing_limiter()
    assert get_routing_limiter() is not get_places_limiter()


def test_post_only_without_cors_relaxation(client: TestClient) -> None:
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


def test_openapi_exposes_exact_bounded_contract_and_safe_errors() -> None:
    document = app.openapi()
    path = document["paths"][PATH]
    assert set(path) == {"post"}
    for status in (401, 403, 422, 429, 502, 503, 504):
        assert path["post"]["responses"][str(status)]["content"]["application/json"][
            "schema"
        ]["$ref"].endswith("/ErrorResponse")
    schemas = document["components"]["schemas"]
    request = schemas["RouteEstimateRequest"]
    assert request["additionalProperties"] is False
    assert set(request["properties"]) == {"origin", "destination", "travel_mode"}
    assert request["properties"]["travel_mode"]["enum"] == ["walking", "driving"]
    assert schemas["CoordinatesInput"]["properties"]["latitude"]["maximum"] == 90
