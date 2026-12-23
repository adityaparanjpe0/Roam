"""Sparse authored routes for fictional catalog IDs; no geographic inference."""

from app.domain.places import Coordinates
from app.domain.routing import RouteEstimate, RouteLocation, RouteQuery, TravelMode
from app.providers.fake_routes import FakeRoutesProvider, mock_route_estimate

_LOOM = RouteLocation("synthetic:loomhouse", Coordinates(1.01, 1.01), "synthetic")
_CLOCK = RouteLocation("synthetic:clockward", Coordinates(1.02, 1.01), "synthetic")
_GLAZE = RouteLocation("synthetic:glazevault", Coordinates(1.02, 1.02), "synthetic")
_QUILL = RouteLocation("synthetic:quillarchive", Coordinates(1.03, 1.02), "synthetic")
_BAKE = RouteLocation("synthetic:copperbake", Coordinates(1.04, 1.02), "synthetic")
_PEAR = RouteLocation("synthetic:pearnook", Coordinates(1.04, 1.03), "synthetic")
_TEA = RouteLocation("synthetic:kettleyard", Coordinates(1.05, 1.03), "synthetic")
_PLUM = RouteLocation("synthetic:plumtable", Coordinates(1.05, 1.04), "synthetic")

_LOCATIONS = {
    location.location_id: location
    for location in (_LOOM, _CLOCK, _GLAZE, _QUILL, _BAKE, _PEAR, _TEA, _PLUM)
}
_PROVIDER = FakeRoutesProvider(
    {
        (_LOOM, _CLOCK, "walking"): (260, 240),
        (_CLOCK, _LOOM, "walking"): (340, 310),
        (_CLOCK, _GLAZE, "walking"): (390, 330),
        (_GLAZE, _QUILL, "walking"): (450, 420),
        (_BAKE, _PEAR, "walking"): (300, 240),
        (_PEAR, _TEA, "walking"): (400, 360),
        (_TEA, _PLUM, "walking"): (250, 180),
    }
)


def estimate_synthetic_activity_route(
    origin_id: str, destination_id: str, mode: TravelMode
) -> RouteEstimate:
    origin = _LOCATIONS.get(origin_id)
    destination = _LOCATIONS.get(destination_id)
    if origin is None or destination is None:
        # Do not assign made-up coordinates to otherwise unsupported locations.
        return mock_route_estimate(origin_id, destination_id, mode)
    return _PROVIDER.estimate(RouteQuery(origin, destination, mode))
