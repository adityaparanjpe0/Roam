"""Fictional discovery works deterministically with no network or credentials."""

import pytest

from app.domain.places import PlacesProvider
from app.providers.fake_places import FakePlacesProvider
from app.schemas.places import PlacesSearchRequest, PlacesSearchResponse


@pytest.mark.parametrize(
    "category", ["restaurant", "museum", "tourist_attraction", "park"]
)
def test_offline_search_matches_category_and_serializes(category: str) -> None:
    provider: PlacesProvider = FakePlacesProvider()
    query = PlacesSearchRequest.model_validate(
        {"destination_label": "Fictional test destination", "category": category}
    ).to_domain()
    result = provider.search(query)
    assert result == provider.search(query)
    response = PlacesSearchResponse.from_domain(result).model_dump(mode="json")
    assert response["mode"] == response["provider"] == "mock"
    assert response["warnings"] == ["SIMULATED_RESULTS", "GEOGRAPHY_UNVERIFIED"]
    assert response["attribution"] == {"google_maps_required": False}
    assert len(response["places"]) == 1
    place = response["places"][0]
    assert place["categories"] == [category]
    assert place["external_id"].startswith("mock:")
    assert place["name"].startswith("Fictional Sample")
    assert place["address"] is None
    assert place["attributions"] == []


def test_mock_ignores_ambient_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "not-a-real-key")
    query = PlacesSearchRequest(destination_label="Fictional", category="museum")
    assert FakePlacesProvider().search(query.to_domain()).provider == "mock"


def test_keyword_without_match_is_genuinely_empty() -> None:
    query = PlacesSearchRequest(
        destination_label="Fictional", category="restaurant", keyword="no match"
    )
    assert FakePlacesProvider().search(query.to_domain()).places == ()


def test_keyword_is_case_insensitive_and_result_is_bounded() -> None:
    query = PlacesSearchRequest(
        destination_label="Fictional", category="museum", keyword="SAMPLE", limit=1
    )
    assert len(FakePlacesProvider().search(query.to_domain()).places) == 1


def test_bounds_outside_fixture_coordinates_return_empty() -> None:
    query = PlacesSearchRequest.model_validate(
        {
            "destination_label": "Fictional",
            "category": "museum",
            "bounds": {
                "southwest": {"latitude": 1, "longitude": 1},
                "northeast": {"latitude": 2, "longitude": 2},
            },
        }
    )
    assert FakePlacesProvider().search(query.to_domain()).places == ()
