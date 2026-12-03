"""Tiny fictional dataset: deterministic offline discovery, never Google data."""

from app.domain.places import Place, PlaceSearch, PlaceSearchResult

_FIXTURES = (
    Place(
        "mock:restaurant:1",
        "Fictional Sample Restaurant",
        None,
        0.0,
        0.0,
        ("restaurant",),
    ),
    Place("mock:museum:1", "Fictional Sample Museum", None, 0.0, 0.0, ("museum",)),
    Place(
        "mock:tourist_attraction:1",
        "Fictional Sample Landmark",
        None,
        0.0,
        0.0,
        ("tourist_attraction",),
    ),
    Place("mock:park:1", "Fictional Sample Park", None, 0.0, 0.0, ("park",)),
)


class FakePlacesProvider:
    """Fixed samples do not resolve destinations or model geographic relevance."""

    def search(self, query: PlaceSearch) -> PlaceSearchResult:
        places = tuple(
            place
            for place in _FIXTURES
            if query.category in place.categories
            and (
                query.keyword is None
                or query.keyword.casefold() in place.name.casefold()
            )
            and (
                query.bounds is None
                or (
                    query.bounds.southwest.latitude
                    <= place.latitude
                    <= query.bounds.northeast.latitude
                    and query.bounds.southwest.longitude
                    <= place.longitude
                    <= query.bounds.northeast.longitude
                )
            )
        )[: query.limit]
        return PlaceSearchResult(
            mode="mock",
            provider="mock",
            places=places,
            warnings=("SIMULATED_RESULTS", "GEOGRAPHY_UNVERIFIED"),
        )
