"""Runtime routing contracts; missing measurements never mean zero travel."""

import unicodedata
from datetime import UTC
from typing import Annotated

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.domain.places import Coordinates
from app.domain.routing import (
    CoordinateSource,
    RouteEstimate,
    RouteLocation,
    RouteQuery,
    RouteStatus,
    RouteWarning,
    RoutingMode,
    RoutingProviderName,
    TravelMode,
)
from app.schemas.places import CoordinatesInput

LocationID = Annotated[
    str, StringConstraints(strict=True, min_length=1, max_length=256)
]
# Sanity bounds for provider normalization, not claims about route feasibility.
DistanceMeters = Annotated[int, Field(strict=True, ge=0, le=20_000_000)]
DurationSeconds = Annotated[int, Field(strict=True, ge=0, le=604_800)]


class RoutingModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, from_attributes=True, hide_input_in_errors=True
    )


class RouteLocationInput(RoutingModel):
    location_id: LocationID
    coordinates: CoordinatesInput
    coordinate_source: CoordinateSource

    @field_validator("location_id")
    @classmethod
    def opaque_id(cls, value: str) -> str:
        if any(
            char.isspace() or unicodedata.category(char) in {"Cc", "Cf", "Cs"}
            for char in value
        ):
            raise ValueError("Location IDs must be opaque and contain no whitespace")
        return value  # Do not trim or change a provider-scoped identifier.

    def to_domain(self) -> RouteLocation:
        return RouteLocation(
            location_id=self.location_id,
            coordinates=Coordinates(
                latitude=self.coordinates.latitude,
                longitude=self.coordinates.longitude,
            ),
            coordinate_source=self.coordinate_source,
        )


class RouteEstimateRequest(RoutingModel):
    origin: RouteLocationInput
    destination: RouteLocationInput
    travel_mode: TravelMode

    @model_validator(mode="after")
    def different_locations(self) -> "RouteEstimateRequest":
        if self.origin.location_id == self.destination.location_id:
            raise ValueError("Origin and destination must have different location IDs")
        if self.origin.coordinates == self.destination.coordinates:
            raise ValueError("Origin and destination must have different coordinates")
        return self

    def to_domain(self) -> RouteQuery:
        return RouteQuery(
            origin=self.origin.to_domain(),
            destination=self.destination.to_domain(),
            travel_mode=self.travel_mode,
        )


class RouteAttributionResponse(RoutingModel):
    google_maps_required: bool = Field(strict=True)


class RouteEstimateResponse(RoutingModel):
    origin_id: LocationID
    destination_id: LocationID
    travel_mode: TravelMode
    status: RouteStatus
    distance_meters: DistanceMeters | None
    duration_seconds: DurationSeconds | None
    provider: RoutingProviderName
    mode: RoutingMode
    traffic_aware: bool = Field(strict=True)
    observed_at: AwareDatetime | None
    attribution: RouteAttributionResponse
    warnings: Annotated[list[RouteWarning], Field(max_length=5)]

    @field_validator("origin_id", "destination_id")
    @classmethod
    def opaque_id(cls, value: str) -> str:
        return RouteLocationInput.opaque_id(value)

    @field_validator("observed_at")
    @classmethod
    def utc_observation(cls, value: AwareDatetime | None) -> AwareDatetime | None:
        return value.astimezone(UTC) if value is not None else None

    @model_validator(mode="after")
    def consistent_result(self) -> "RouteEstimateResponse":
        if self.origin_id == self.destination_id:
            raise ValueError("A route must reference distinct locations")
        if self.status == "available":
            if self.distance_meters is None or self.duration_seconds is None:
                raise ValueError("Available routes require both measurements")
        elif self.distance_meters is not None or self.duration_seconds is not None:
            raise ValueError("Unavailable routes must have unknown measurements")
        live = self.mode == "live"
        if (
            (self.provider == "google_routes") != live
            or self.attribution.google_maps_required != live
            or (self.observed_at is not None) != live
            or ("SIMULATED_ROUTE" in self.warnings) == live
        ):
            raise ValueError("Provider, mode, observation and attribution must agree")
        if self.traffic_aware:
            raise ValueError("Traffic-aware routing is not supported in this slice")
        required: set[RouteWarning] = {"ESTIMATE_NOT_GUARANTEE"}
        if live:
            required.add(
                "WALKING_ROUTE_BETA"
                if self.travel_mode == "walking"
                else "NO_LIVE_TRAFFIC"
            )
        if not required.issubset(self.warnings) or len(set(self.warnings)) != len(
            self.warnings
        ):
            raise ValueError("Required limitations must appear once in warnings")
        return self

    @classmethod
    def from_domain(cls, result: RouteEstimate) -> "RouteEstimateResponse":
        return cls(
            origin_id=result.origin_id,
            destination_id=result.destination_id,
            travel_mode=result.travel_mode,
            status=result.status,
            distance_meters=result.distance_meters,
            duration_seconds=result.duration_seconds,
            provider=result.provider,
            mode=result.mode,
            traffic_aware=result.traffic_aware,
            observed_at=result.observed_at,
            attribution=RouteAttributionResponse(
                google_maps_required=result.provider == "google_routes"
            ),
            warnings=list(result.warnings),
        )
