"""Input bounds and response provenance are runtime contracts, not type hints."""

import math

import pytest
from pydantic import ValidationError

from app.schemas.places import PlacesSearchRequest, PlacesSearchResponse


def test_normalized_request_maps_to_domain_without_trip_private_fields() -> None:
    request = PlacesSearchRequest.model_validate(
        {
            "destination_label": " Toronto, Ontario, Canada ",
            "category": "restaurant",
            "keyword": " Italian ",
        }
    )
    query = request.to_domain()
    assert query.destination_label == "Toronto, Ontario, Canada"
    assert query.category == "restaurant"
    assert query.keyword == "Italian"
    assert query.limit == 5
    assert query.bounds is None


@pytest.mark.parametrize(
    "override",
    [
        {"destination_label": ""},
        {"destination_label": " x "},
        {"destination_label": "x" * 201},
        {"destination_label": 12},
        {"destination_label": "Tokyo\x00"},
        {"destination_label": "Tokyo\n"},
        {"destination_label": "New\tYork"},
        {"destination_label": "Tokyo\u202e"},
        {"category": "hotel"},
        {"category": ["museum", "park"]},
        {"keyword": " "},
        {"keyword": "x" * 81},
        {"keyword": "Italian\r\n"},
        {"limit": True},
        {"limit": "5"},
        {"limit": 5.0},
        {"limit": 0},
        {"limit": 11},
        {"owner_id": "client-supplied"},
        {"url": "https://attacker.example"},
        {"field_mask": "*"},
        {"free_text_constraints": "Private preferences"},
        {"interests": ["culture"]},
    ],
)
def test_invalid_search_inputs(override: dict[str, object]) -> None:
    data: dict[str, object] = {"destination_label": "New York", "category": "museum"}
    data.update(override)
    with pytest.raises(ValidationError):
        PlacesSearchRequest.model_validate(data)


@pytest.mark.parametrize("missing", ["destination_label", "category"])
def test_required_fields(missing: str) -> None:
    data = {"destination_label": "New York", "category": "museum"}
    del data[missing]
    with pytest.raises(ValidationError):
        PlacesSearchRequest.model_validate(data)


def test_coordinates_include_zero_and_map_to_domain() -> None:
    request = PlacesSearchRequest.model_validate(
        {
            "destination_label": "Fictional test region",
            "category": "park",
            "bounds": {
                "southwest": {"latitude": 0, "longitude": -1},
                "northeast": {"latitude": 1, "longitude": 0},
            },
        }
    )
    bounds = request.to_domain().bounds
    assert bounds is not None
    assert bounds.southwest.latitude == 0.0
    assert bounds.northeast.longitude == 0.0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("latitude", -91),
        ("latitude", 91),
        ("longitude", -181),
        ("longitude", 181),
        ("latitude", math.nan),
        ("longitude", math.inf),
        ("latitude", True),
        ("longitude", "0"),
    ],
)
def test_invalid_coordinates(field: str, value: object) -> None:
    low: dict[str, object] = {"latitude": -1, "longitude": -1}
    low[field] = value
    with pytest.raises(ValidationError):
        PlacesSearchRequest.model_validate(
            {
                "destination_label": "Fictional test region",
                "category": "park",
                "bounds": {
                    "southwest": low,
                    "northeast": {"latitude": 1, "longitude": 1},
                },
            }
        )


@pytest.mark.parametrize(
    "high",
    [
        {"latitude": -2, "longitude": 1},
        {"latitude": -1, "longitude": 1},
        {"latitude": 1, "longitude": -2},
        {"latitude": 1, "longitude": -1},
    ],
)
def test_empty_inverted_and_crossing_rectangles(high: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        PlacesSearchRequest.model_validate(
            {
                "destination_label": "Fictional test region",
                "category": "park",
                "bounds": {
                    "southwest": {"latitude": -1, "longitude": -1},
                    "northeast": high,
                },
            }
        )


def live_response() -> dict[str, object]:
    return {
        "mode": "live",
        "provider": "google_places",
        "places": [
            {
                "external_id": "synthetic-place-id",
                "name": "Synthetic example, not retrieved data",
                "address": None,
                "latitude": 0,
                "longitude": 0,
                "categories": [],
                "attributions": [
                    {"provider": "Synthetic attribution", "uri": "https://example.com"}
                ],
            }
        ],
        "attribution": {"google_maps_required": True},
        "warnings": ["GEOGRAPHY_UNVERIFIED"],
    }


def test_response_preserves_missing_data_ids_and_attribution() -> None:
    response = PlacesSearchResponse.model_validate(live_response())
    place = response.places[0]
    assert place.external_id == "synthetic-place-id"
    assert place.address is None
    assert place.latitude == 0
    assert place.categories == []
    assert place.attributions[0].provider == "Synthetic attribution"
    assert response.attribution.google_maps_required is True


@pytest.mark.parametrize(
    "override",
    [
        {"mode": "mock"},
        {"provider": "mock"},
        {"attribution": {"google_maps_required": False}},
        {"warnings": ["SIMULATED_RESULTS"]},
        {"places": [live_response()["places"][0]] * 11},
    ],
)
def test_reject_misleading_or_unbounded_response(override: dict[str, object]) -> None:
    data = live_response()
    data.update(override)
    with pytest.raises(ValidationError):
        PlacesSearchResponse.model_validate(data)


@pytest.mark.parametrize(
    "uri",
    ["http://example.com", "javascript:alert(1)", "https://user:pass@example.com"],
)
def test_unsafe_attribution_links(uri: str) -> None:
    from app.schemas.places import PlaceAttributionResponse

    with pytest.raises(ValidationError):
        PlaceAttributionResponse(provider="Synthetic", uri=uri)
