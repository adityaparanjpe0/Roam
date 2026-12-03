"""Discovery wire contracts, kept separate from database and vendor models."""

import unicodedata
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.domain.places import (
    Coordinates,
    PlaceCategory,
    PlaceSearch,
    PlaceSearchResult,
    PlacesMode,
    PlacesProviderName,
    PlacesWarning,
    SearchBounds,
)

Destination = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, min_length=2, max_length=200),
]
Keyword = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=80),
]
Latitude = Annotated[float, Field(strict=True, ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(strict=True, ge=-180, le=180, allow_inf_nan=False)]


class PlacesModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, from_attributes=True, hide_input_in_errors=True
    )


class CoordinatesInput(PlacesModel):
    latitude: Latitude
    longitude: Longitude


class BoundsInput(PlacesModel):
    southwest: CoordinatesInput
    northeast: CoordinatesInput

    @model_validator(mode="after")
    def valid_rectangle(self) -> "BoundsInput":
        # Start with ordinary city rectangles; antimeridian support is deferred.
        if (
            self.southwest.latitude >= self.northeast.latitude
            or self.southwest.longitude >= self.northeast.longitude
        ):
            raise ValueError("Use a nonempty rectangle that does not cross 180 degrees")
        return self


class PlacesSearchRequest(PlacesModel):
    destination_label: Destination
    category: PlaceCategory
    keyword: Keyword | None = None
    limit: Annotated[int, Field(strict=True, ge=1, le=10)] = 5
    bounds: BoundsInput | None = None

    @field_validator("destination_label", "keyword", mode="before")
    @classmethod
    def reject_controls(cls, value: object) -> object:
        # Validate before trimming so tabs/newlines are not silently accepted.
        if isinstance(value, str) and any(
            unicodedata.category(char) in {"Cc", "Cf", "Cs"} for char in value
        ):
            raise ValueError("Search text must not contain control characters")
        return value

    def to_domain(self) -> PlaceSearch:
        bounds = None
        if self.bounds is not None:
            bounds = SearchBounds(
                southwest=Coordinates(**self.bounds.southwest.model_dump()),
                northeast=Coordinates(**self.bounds.northeast.model_dump()),
            )
        return PlaceSearch(
            destination_label=self.destination_label,
            category=self.category,
            keyword=self.keyword,
            limit=self.limit,
            bounds=bounds,
        )


class PlaceAttributionResponse(PlacesModel):
    provider: Annotated[str, Field(min_length=1, max_length=500)]
    uri: HttpUrl | None

    @field_validator("uri")
    @classmethod
    def secure_link(cls, value: HttpUrl | None) -> HttpUrl | None:
        if value is not None and (
            value.scheme != "https" or value.username or value.password
        ):
            raise ValueError("Attribution links must use HTTPS without credentials")
        return value


class PlaceResponse(PlacesModel):
    external_id: Annotated[str, Field(min_length=1, max_length=500)]
    name: Annotated[str, Field(min_length=1, max_length=500)]
    address: Annotated[str, Field(min_length=1, max_length=2000)] | None
    latitude: Latitude
    longitude: Longitude
    categories: Annotated[list[str], Field(max_length=100)]
    attributions: Annotated[list[PlaceAttributionResponse], Field(max_length=100)]


class SearchAttributionResponse(PlacesModel):
    google_maps_required: bool


class PlacesSearchResponse(PlacesModel):
    mode: PlacesMode
    provider: PlacesProviderName
    places: Annotated[list[PlaceResponse], Field(max_length=10)]
    attribution: SearchAttributionResponse
    warnings: list[PlacesWarning]

    @model_validator(mode="after")
    def consistent_provenance(self) -> "PlacesSearchResponse":
        live = self.mode == "live"
        if (
            (self.provider == "google_places") != live
            or self.attribution.google_maps_required != live
            or ("SIMULATED_RESULTS" in self.warnings) == live
        ):
            raise ValueError("Mode, provider, attribution and simulation must agree")
        if not live and any(
            not place.external_id.startswith("mock:") or place.attributions
            for place in self.places
        ):
            raise ValueError("Mock places must have mock IDs and no vendor attribution")
        return self

    @classmethod
    def from_domain(cls, result: PlaceSearchResult) -> "PlacesSearchResponse":
        return cls(
            mode=result.mode,
            provider=result.provider,
            places=[PlaceResponse.model_validate(place) for place in result.places],
            attribution=SearchAttributionResponse(
                google_maps_required=result.provider == "google_places"
            ),
            warnings=list(result.warnings),
        )
