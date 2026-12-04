"""Directed routing values; no HTTP, database, vendor SDK or scheduling rules."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from app.domain.places import Coordinates

TravelMode = Literal["walking", "driving"]
CoordinateSource = Literal["google_places", "user_provided", "synthetic"]
RouteStatus = Literal["available", "unavailable"]
RoutingProviderName = Literal["mock", "google_routes"]
RoutingMode = Literal["mock", "live"]
RouteWarning = Literal[
    "SIMULATED_ROUTE",
    "ESTIMATE_NOT_GUARANTEE",
    "WALKING_ROUTE_BETA",
    "NO_LIVE_TRAFFIC",
    "PROVIDER_FALLBACK",
]


@dataclass(frozen=True)
class RouteLocation:
    location_id: str
    coordinates: Coordinates
    # Declared source is provenance metadata, not proof of ownership or a license.
    coordinate_source: CoordinateSource


@dataclass(frozen=True)
class RouteQuery:
    origin: RouteLocation
    destination: RouteLocation
    travel_mode: TravelMode


@dataclass(frozen=True)
class RouteEstimate:
    origin_id: str
    destination_id: str
    travel_mode: TravelMode
    status: RouteStatus
    distance_meters: int | None
    duration_seconds: int | None
    provider: RoutingProviderName
    mode: RoutingMode
    traffic_aware: bool
    observed_at: datetime | None
    warnings: tuple[RouteWarning, ...]


class RoutesProvider(Protocol):
    """Estimate one directed leg; no promises about persistence/export rights."""

    def estimate(self, query: RouteQuery) -> RouteEstimate: ...
