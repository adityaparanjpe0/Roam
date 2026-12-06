"""One directed estimate after authentication; no database or scheduling work."""

from uuid import UUID

from app.core.places_limits import PlacesRequestLimiter
from app.core.routing_config import RoutingSettings, load_routing_settings
from app.domain.routing import RouteEstimate, RoutesProvider
from app.providers.fake_routes import FakeRoutesProvider
from app.providers.google_routes import GoogleRoutesProvider
from app.schemas.routing import RouteEstimateRequest


def build_routes_provider(settings: RoutingSettings) -> RoutesProvider:
    if settings.mode == "mock":
        return FakeRoutesProvider()
    return GoogleRoutesProvider(settings)


def estimate_route(
    user_id: UUID,
    data: RouteEstimateRequest,
    limiter: PlacesRequestLimiter,
) -> RouteEstimate:
    query = data.to_domain()
    settings = load_routing_settings()
    provider = build_routes_provider(settings)
    # Reuse the existing guard implementation with independent routing state.
    # One pair = one provider request/unit; failed attempts are not refunded.
    limiter.admit(user_id, live=settings.mode == "google_demo")
    return provider.estimate(query)
