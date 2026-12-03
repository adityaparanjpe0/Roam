"""Provider choice and attempt reservation; no database or real provider I/O."""

from datetime import date
from uuid import UUID

import pytest

from app.core.places_config import PlacesConfigurationError, PlacesSettings
from app.core.places_limits import PlacesLimitExceeded, PlacesRequestLimiter
from app.domain.places import PlaceSearch, PlaceSearchResult, PlacesProviderError
from app.providers.fake_places import FakePlacesProvider
from app.schemas.places import PlacesSearchRequest
from app.services import places


def test_default_service_uses_mock_even_with_ambient_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLACES_MODE", raising=False)
    monkeypatch.delenv("PLACES_LIVE_ACCESS_APPROVED", raising=False)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "synthetic-key")
    result = places.search_places(
        UUID(int=1),
        PlacesSearchRequest(destination_label="Fictional", category="museum"),
        PlacesRequestLimiter(),
    )
    assert result.mode == "mock"
    assert result.provider == "mock"
    assert isinstance(
        places.build_places_provider(PlacesSettings()), FakePlacesProvider
    )


def test_failed_outbound_attempts_count_and_no_call_after_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("PLACES_MODE", "google_demo")
    monkeypatch.setenv("PLACES_LIVE_ACCESS_APPROVED", "true")
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "synthetic-key")
    calls: list[PlaceSearch] = []

    class FailingProvider:
        def search(self, query: PlaceSearch) -> PlaceSearchResult:
            calls.append(query)
            raise PlacesProviderError("PROVIDER_TIMEOUT")

    monkeypatch.setattr(places, "build_places_provider", lambda _: FailingProvider())
    guard = PlacesRequestLimiter(clock=lambda: 0.0, day=lambda: date(2026, 12, 3))
    data = PlacesSearchRequest(destination_label="Fictional", category="museum")
    for index in range(50):
        with pytest.raises(PlacesProviderError):
            places.search_places(UUID(int=index), data, guard)
    with pytest.raises(PlacesLimitExceeded):
        places.search_places(UUID(int=100), data, guard)
    assert len(calls) == 50


def test_configuration_failure_does_not_consume_user_allowance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("PLACES_MODE", "invalid")
    monkeypatch.setenv("PLACES_LIVE_ACCESS_APPROVED", "false")
    guard = PlacesRequestLimiter(clock=lambda: 0.0, day=lambda: date(2026, 12, 3))
    data = PlacesSearchRequest(destination_label="Fictional", category="museum")
    for _ in range(6):
        with pytest.raises(PlacesConfigurationError):
            places.search_places(UUID(int=1), data, guard)
    monkeypatch.setenv("PLACES_MODE", "mock")
    for _ in range(5):
        assert places.search_places(UUID(int=1), data, guard).mode == "mock"
