"""Routing selection and reservation are independent of auth/SQL/live HTTP."""

from datetime import date
from uuid import UUID

import pytest

from app.core.places_limits import PlacesLimitExceeded, PlacesRequestLimiter
from app.core.routing_config import RoutingConfigurationError, RoutingSettings
from app.domain.routing import RouteEstimate, RouteQuery, RoutingProviderError
from app.providers.fake_routes import FAKE_DESTINATION, FAKE_ORIGIN, FakeRoutesProvider
from app.schemas.routing import RouteEstimateRequest
from app.services import routing


def request() -> RouteEstimateRequest:
    return RouteEstimateRequest.model_validate(
        RouteQuery(FAKE_ORIGIN, FAKE_DESTINATION, "walking")
    )


def limiter() -> PlacesRequestLimiter:
    return PlacesRequestLimiter(clock=lambda: 0.0, day=lambda: date(2026, 12, 4))


def test_default_is_offline_even_with_ambient_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("ROUTING_MODE", raising=False)
    monkeypatch.delenv("ROUTING_LIVE_ACCESS_APPROVED", raising=False)
    monkeypatch.setenv("GOOGLE_ROUTES_API_KEY", "synthetic-key")
    result = routing.estimate_route(UUID(int=1), request(), limiter())
    assert result.provider == result.mode == "mock"
    assert result.duration_seconds == 700
    assert isinstance(
        routing.build_routes_provider(RoutingSettings()), FakeRoutesProvider
    )


def test_failed_live_attempts_count_and_stop_before_outbound_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ROUTING_MODE", "google_demo")
    monkeypatch.setenv("ROUTING_LIVE_ACCESS_APPROVED", "true")
    monkeypatch.setenv("GOOGLE_ROUTES_API_KEY", "synthetic-key")
    calls: list[RouteQuery] = []

    class FailingProvider:
        def estimate(self, query: RouteQuery) -> RouteEstimate:
            calls.append(query)
            raise RoutingProviderError("PROVIDER_TIMEOUT")

    monkeypatch.setattr(routing, "build_routes_provider", lambda _: FailingProvider())
    guard = limiter()
    for index in range(50):
        with pytest.raises(RoutingProviderError):
            routing.estimate_route(UUID(int=index), request(), guard)
    with pytest.raises(PlacesLimitExceeded):
        routing.estimate_route(UUID(int=100), request(), guard)
    assert len(calls) == 50
    # Explicit offline selection still works; failures never caused this switch.
    monkeypatch.setenv("ROUTING_MODE", "mock")
    monkeypatch.setattr(
        routing, "build_routes_provider", lambda _: FakeRoutesProvider()
    )
    assert routing.estimate_route(UUID(int=100), request(), guard).mode == "mock"


def test_invalid_config_does_not_reserve_allowance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ROUTING_MODE", "invalid")
    monkeypatch.setenv("ROUTING_LIVE_ACCESS_APPROVED", "false")
    guard = limiter()
    for _ in range(6):
        with pytest.raises(RoutingConfigurationError):
            routing.estimate_route(UUID(int=1), request(), guard)
    monkeypatch.setenv("ROUTING_MODE", "mock")
    for _ in range(5):
        assert routing.estimate_route(UUID(int=1), request(), guard).mode == "mock"


def test_user_rejection_never_calls_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ROUTING_MODE", "mock")
    monkeypatch.setenv("ROUTING_LIVE_ACCESS_APPROVED", "false")
    calls: list[RouteQuery] = []

    class RecordingFake:
        def estimate(self, query: RouteQuery) -> RouteEstimate:
            calls.append(query)
            return FakeRoutesProvider().estimate(query)

    monkeypatch.setattr(routing, "build_routes_provider", lambda _: RecordingFake())
    guard = limiter()
    for _ in range(5):
        routing.estimate_route(UUID(int=1), request(), guard)
    with pytest.raises(PlacesLimitExceeded):
        routing.estimate_route(UUID(int=1), request(), guard)
    routing.estimate_route(UUID(int=2), request(), guard)
    assert len(calls) == 6
