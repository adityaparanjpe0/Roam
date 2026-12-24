"""Explicit directed synthetic fixtures, not distances converted into durations."""

from collections.abc import Mapping

from app.domain.places import Coordinates
from app.domain.routing import RouteEstimate, RouteLocation, RouteQuery, TravelMode
from app.schemas.routing import RouteEstimateRequest

FAKE_ORIGIN = RouteLocation("mock:routing:a", Coordinates(0.0, 0.0), "synthetic")
FAKE_DESTINATION = RouteLocation("mock:routing:b", Coordinates(0.01, 0.02), "synthetic")

# Keys include location identity, exact coordinates/source, direction and mode.
# Values are fictional (meters, seconds); no real-world claim or speed model.
_FIXTURES: dict[tuple[RouteLocation, RouteLocation, TravelMode], tuple[int, int]] = {
    (FAKE_ORIGIN, FAKE_DESTINATION, "walking"): (900, 700),
    (FAKE_DESTINATION, FAKE_ORIGIN, "walking"): (950, 760),
    (FAKE_ORIGIN, FAKE_DESTINATION, "driving"): (1300, 180),
    (FAKE_DESTINATION, FAKE_ORIGIN, "driving"): (1700, 240),
}


class FakeRoutesProvider:
    def __init__(
        self,
        fixtures: Mapping[
            tuple[RouteLocation, RouteLocation, TravelMode], tuple[int, int]
        ]
        | None = None,
    ) -> None:
        self._fixtures = _FIXTURES if fixtures is None else fixtures

    def estimate(self, query: RouteQuery) -> RouteEstimate:
        query = RouteEstimateRequest.model_validate(query).to_domain()
        measurements = self._fixtures.get(
            (query.origin, query.destination, query.travel_mode)
        )
        return mock_route_estimate(
            query.origin.location_id,
            query.destination.location_id,
            query.travel_mode,
            measurements,
        )


def mock_route_estimate(
    origin_id: str,
    destination_id: str,
    travel_mode: TravelMode,
    measurements: tuple[int, int] | None = None,
) -> RouteEstimate:
    return RouteEstimate(
        origin_id=origin_id,
        destination_id=destination_id,
        travel_mode=travel_mode,
        status="available" if measurements is not None else "unavailable",
        distance_meters=measurements[0] if measurements is not None else None,
        duration_seconds=measurements[1] if measurements is not None else None,
        provider="mock",
        mode="mock",
        traffic_aware=False,
        observed_at=None,
        warnings=("SIMULATED_ROUTE", "ESTIMATE_NOT_GUARANTEE"),
    )
