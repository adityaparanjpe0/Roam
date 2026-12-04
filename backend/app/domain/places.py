"""Provider-neutral discovery values; no HTTP, persistence, or vendor SDKs."""

from dataclasses import dataclass
from typing import Literal, Protocol

PlaceCategory = Literal["restaurant", "museum", "tourist_attraction", "park"]
PlacesMode = Literal["mock", "live"]
PlacesProviderName = Literal["mock", "google_places"]
PlacesWarning = Literal[
    "SIMULATED_RESULTS",
    "GEOGRAPHY_UNVERIFIED",
    "INCOMPLETE_RESULTS",
    "DUPLICATE_RESULTS_REMOVED",
]
PlacesErrorCode = Literal[
    "PROVIDER_CONFIGURATION",
    "PROVIDER_TIMEOUT",
    "PROVIDER_RATE_LIMITED",
    "PROVIDER_UNAVAILABLE",
    "PROVIDER_INVALID_RESPONSE",
]


class PlacesProviderError(Exception):
    """Provider-neutral failure with fixed messages, never upstream content."""

    def __init__(self, code: PlacesErrorCode) -> None:
        self.code = code
        messages = {
            "PROVIDER_CONFIGURATION": "Place search is not configured correctly.",
            "PROVIDER_TIMEOUT": "Place search timed out. Try again later.",
            "PROVIDER_RATE_LIMITED": "Place search allowance is exhausted.",
            "PROVIDER_UNAVAILABLE": "Place search is temporarily unavailable.",
            "PROVIDER_INVALID_RESPONSE": "Place search returned an unusable response.",
        }
        super().__init__(messages[code])


@dataclass(frozen=True)
class Coordinates:
    latitude: float
    longitude: float


@dataclass(frozen=True)
class SearchBounds:
    southwest: Coordinates
    northeast: Coordinates


@dataclass(frozen=True)
class PlaceSearch:
    destination_label: str
    category: PlaceCategory
    keyword: str | None = None
    limit: int = 5
    bounds: SearchBounds | None = None


@dataclass(frozen=True)
class PlaceAttribution:
    provider: str
    uri: str | None


@dataclass(frozen=True)
class Place:
    # External IDs are provider-scoped strings, never Roam database UUIDs.
    external_id: str
    name: str
    address: str | None
    latitude: float
    longitude: float
    categories: tuple[str, ...]
    attributions: tuple[PlaceAttribution, ...] = ()


@dataclass(frozen=True)
class PlaceSearchResult:
    mode: PlacesMode
    provider: PlacesProviderName
    places: tuple[Place, ...]
    warnings: tuple[PlacesWarning, ...] = ()


class PlacesProvider(Protocol):
    """A bounded discovery call; does not promise storage or export rights."""

    def search(self, query: PlaceSearch) -> PlaceSearchResult: ...
