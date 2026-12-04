"""Routing boundary validation and explicit measurement/provenance semantics."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.schemas.routing import RouteEstimateRequest, RouteEstimateResponse


def request() -> dict[str, object]:
    return {
        "origin": {
            "location_id": "a",
            "coordinates": {"latitude": 0, "longitude": 0},
            "coordinate_source": "synthetic",
        },
        "destination": {
            "location_id": "b",
            "coordinates": {"latitude": 1, "longitude": 2},
            "coordinate_source": "synthetic",
        },
        "travel_mode": "walking",
    }


def response() -> dict[str, object]:
    return {
        "origin_id": "a",
        "destination_id": "b",
        "travel_mode": "walking",
        "status": "available",
        "distance_meters": 0,
        "duration_seconds": 0,
        "provider": "mock",
        "mode": "mock",
        "traffic_aware": False,
        "observed_at": None,
        "attribution": {"google_maps_required": False},
        "warnings": ["SIMULATED_ROUTE", "ESTIMATE_NOT_GUARANTEE"],
    }


def test_request_maps_to_existing_coordinates_and_stable_ids() -> None:
    data = RouteEstimateRequest.model_validate(request()).to_domain()
    assert data.origin.location_id == "a"
    assert data.origin.coordinates.latitude == 0.0
    assert data.destination.coordinates.longitude == 2.0
    assert data.travel_mode == "walking"


@pytest.mark.parametrize("mode", ["cycling", "transit", "WALK", "", None])
def test_unsupported_or_implicit_modes_rejected(mode: object) -> None:
    with pytest.raises(ValidationError):
        RouteEstimateRequest.model_validate(request() | {"travel_mode": mode})


@pytest.mark.parametrize(
    "extra", ["owner_id", "departure_time", "url", "field_mask", "api_key"]
)
def test_unapproved_fields_rejected(extra: str) -> None:
    with pytest.raises(ValidationError):
        RouteEstimateRequest.model_validate(request() | {extra: "untrusted"})


@pytest.mark.parametrize("missing", ["origin", "destination", "travel_mode"])
def test_required_fields(missing: str) -> None:
    data = request()
    del data[missing]
    with pytest.raises(ValidationError):
        RouteEstimateRequest.model_validate(data)


@pytest.mark.parametrize(
    "coordinates",
    [
        {"latitude": 91, "longitude": 0},
        {"latitude": 0, "longitude": 181},
        {"latitude": float("nan"), "longitude": 0},
        {"latitude": 0, "longitude": float("inf")},
        {"latitude": True, "longitude": 0},
        {"latitude": "0", "longitude": 0},
        {"longitude": 0},
        {"latitude": 0, "longitude": 0, "altitude": 1},
    ],
)
def test_coordinates_reuse_strict_places_validation(coordinates: object) -> None:
    data = request()
    data["origin"] = {
        "location_id": "a",
        "coordinates": coordinates,
        "coordinate_source": "synthetic",
    }
    with pytest.raises(ValidationError):
        RouteEstimateRequest.model_validate(data)


@pytest.mark.parametrize(
    "identifier", ["", " a", "a b", "a\n", "a\u202e", "x" * 257, 12]
)
def test_invalid_location_ids(identifier: object) -> None:
    data = request()
    data["origin"] = {
        "location_id": identifier,
        "coordinates": {"latitude": 0, "longitude": 0},
        "coordinate_source": "synthetic",
    }
    with pytest.raises(ValidationError):
        RouteEstimateRequest.model_validate(data)


@pytest.mark.parametrize("same_coordinates", [True, False])
def test_identical_points_or_conflicting_identity_rejected(
    same_coordinates: bool,
) -> None:
    data = request()
    data["destination"] = {
        "location_id": "b" if same_coordinates else "a",
        "coordinates": {"latitude": 0, "longitude": 0}
        if same_coordinates
        else {"latitude": 1, "longitude": 2},
        "coordinate_source": "synthetic",
    }
    with pytest.raises(ValidationError):
        RouteEstimateRequest.model_validate(data)


def test_explicit_zero_is_valid_and_not_an_unavailable_route() -> None:
    result = RouteEstimateResponse.model_validate(response())
    assert result.status == "available"
    assert result.duration_seconds == result.distance_meters == 0


@pytest.mark.parametrize("field", ["distance_meters", "duration_seconds"])
def test_missing_or_null_measurement_is_not_defaulted_to_zero(field: str) -> None:
    data = response()
    del data[field]
    with pytest.raises(ValidationError):
        RouteEstimateResponse.model_validate(data)
    data[field] = None
    with pytest.raises(ValidationError):
        RouteEstimateResponse.model_validate(data)


def test_unavailable_has_null_measurements() -> None:
    data = response() | {
        "status": "unavailable",
        "distance_meters": None,
        "duration_seconds": None,
    }
    assert RouteEstimateResponse.model_validate(data).duration_seconds is None
    with pytest.raises(ValidationError):
        RouteEstimateResponse.model_validate(data | {"duration_seconds": 0})


@pytest.mark.parametrize(
    "override",
    [
        {"duration_seconds": -1},
        {"distance_meters": -1},
        {"duration_seconds": True},
        {"duration_seconds": "1"},
        {"duration_seconds": 1.5},
        {"duration_seconds": 604801},
        {"distance_meters": 20000001},
        {"traffic_aware": True},
        {"provider": "google_routes"},
        {"mode": "live"},
        {"attribution": {"google_maps_required": True}},
        {"observed_at": "2026-12-04T00:00:00Z"},
        {"warnings": []},
        {"warnings": ["ESTIMATE_NOT_GUARANTEE"]},
        {"warnings": ["SIMULATED_ROUTE", "ESTIMATE_NOT_GUARANTEE", "SIMULATED_ROUTE"]},
    ],
)
def test_invalid_measurements_or_provenance(override: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RouteEstimateResponse.model_validate(response() | override)


def test_live_result_requires_attribution_observation_and_mode_warning() -> None:
    data = response() | {
        "mode": "live",
        "provider": "google_routes",
        "observed_at": "2026-12-04T02:00:00+02:00",
        "attribution": {"google_maps_required": True},
        "warnings": ["ESTIMATE_NOT_GUARANTEE", "WALKING_ROUTE_BETA"],
    }
    result = RouteEstimateResponse.model_validate(data)
    assert result.observed_at == datetime(2026, 12, 4, tzinfo=UTC)
    with pytest.raises(ValidationError):
        RouteEstimateResponse.model_validate(
            data | {"observed_at": "2026-12-04T00:00:00"}
        )
    with pytest.raises(ValidationError):
        RouteEstimateResponse.model_validate(
            data | {"warnings": ["ESTIMATE_NOT_GUARANTEE"]}
        )
    with pytest.raises(ValidationError):
        RouteEstimateResponse.model_validate(data | {"travel_mode": "driving"})
    driving = data | {
        "travel_mode": "driving",
        "warnings": ["ESTIMATE_NOT_GUARANTEE", "NO_LIVE_TRAFFIC"],
    }
    assert RouteEstimateResponse.model_validate(driving).travel_mode == "driving"
