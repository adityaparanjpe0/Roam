"""Synthetic directed fixtures never imply real routing or a speed model."""

from dataclasses import replace

import pytest
from pydantic import ValidationError

from app.domain.places import Coordinates
from app.domain.routing import RouteQuery, RoutesProvider, TravelMode
from app.providers.fake_routes import FAKE_DESTINATION, FAKE_ORIGIN, FakeRoutesProvider
from app.schemas.routing import RouteEstimateResponse


@pytest.mark.parametrize("mode", ["walking", "driving"])
def test_direction_and_mode_affect_explicit_fixtures(mode: TravelMode) -> None:
    provider: RoutesProvider = FakeRoutesProvider()
    query = RouteQuery(FAKE_ORIGIN, FAKE_DESTINATION, mode)
    result = provider.estimate(query)
    reverse = provider.estimate(RouteQuery(FAKE_DESTINATION, FAKE_ORIGIN, mode))
    assert result == provider.estimate(query)
    assert result.duration_seconds != reverse.duration_seconds
    assert result.distance_meters != reverse.distance_meters
    response = RouteEstimateResponse.from_domain(result).model_dump(mode="json")
    assert response["status"] == "available"
    assert response["provider"] == response["mode"] == "mock"
    assert response["observed_at"] is None
    assert response["attribution"] == {"google_maps_required": False}
    assert "SIMULATED_ROUTE" in response["warnings"]


def test_walking_is_not_driving() -> None:
    provider = FakeRoutesProvider()
    walking = provider.estimate(RouteQuery(FAKE_ORIGIN, FAKE_DESTINATION, "walking"))
    driving = provider.estimate(RouteQuery(FAKE_ORIGIN, FAKE_DESTINATION, "driving"))
    assert walking.duration_seconds == 700
    assert driving.duration_seconds == 180


@pytest.mark.parametrize(
    "destination",
    [
        replace(FAKE_DESTINATION, location_id="unknown"),
        replace(FAKE_DESTINATION, coordinates=Coordinates(0.02, 0.03)),
        replace(FAKE_DESTINATION, coordinate_source="user_provided"),
    ],
)
def test_unknown_identity_coordinates_or_source_never_invents_measurements(
    destination,
) -> None:
    result = FakeRoutesProvider().estimate(
        RouteQuery(FAKE_ORIGIN, destination, "walking")
    )
    response = RouteEstimateResponse.from_domain(result)
    assert response.status == "unavailable"
    assert response.duration_seconds is None and response.distance_meters is None


def test_ambient_google_key_does_not_change_fake(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_ROUTES_API_KEY", "not-a-real-key")
    assert (
        FakeRoutesProvider()
        .estimate(RouteQuery(FAKE_ORIGIN, FAKE_DESTINATION, "walking"))
        .provider
        == "mock"
    )


def test_identical_endpoints_rejected_even_for_direct_internal_call() -> None:
    with pytest.raises(ValidationError):
        FakeRoutesProvider().estimate(RouteQuery(FAKE_ORIGIN, FAKE_ORIGIN, "walking"))
