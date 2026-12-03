"""Discovery orchestration after authentication; no database or HTTP concerns."""

from uuid import UUID

from app.core.places_config import PlacesSettings, load_places_settings
from app.core.places_limits import PlacesRequestLimiter
from app.domain.places import PlaceSearchResult, PlacesProvider
from app.providers.fake_places import FakePlacesProvider
from app.providers.google_places import GooglePlacesProvider
from app.schemas.places import PlacesSearchRequest


def build_places_provider(settings: PlacesSettings) -> PlacesProvider:
    if settings.mode == "mock":
        return FakePlacesProvider()
    return GooglePlacesProvider(settings)


def search_places(
    user_id: UUID,
    data: PlacesSearchRequest,
    limiter: PlacesRequestLimiter,
) -> PlaceSearchResult:
    query = data.to_domain()
    settings = load_places_settings()
    provider = build_places_provider(settings)
    # Configuration/validation failures do not consume allowance. Once reserved,
    # any provider failure counts: retrying must not create free outbound attempts.
    limiter.admit(user_id, live=settings.mode == "google_demo")
    return provider.search(query)
