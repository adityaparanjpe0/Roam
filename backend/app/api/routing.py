"""Session/CSRF-protected point-to-point routing; no owner or vendor options."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.errors import APIError
from app.api.sessions import get_current_user
from app.core.places_limits import PlacesLimitExceeded, PlacesRequestLimiter
from app.core.routing_config import RoutingConfigurationError
from app.domain.routing import RoutingErrorCode, RoutingProviderError
from app.domain.session import CurrentUser
from app.schemas.errors import ErrorResponse
from app.schemas.routing import RouteEstimateRequest, RouteEstimateResponse
from app.services.routing import estimate_route

router = APIRouter(
    prefix="/api/v1/routes",
    tags=["routing"],
    responses={
        status: {"model": ErrorResponse}
        for status in (401, 403, 422, 429, 502, 503, 504)
    },
)
_PROVIDER_ERRORS: dict[RoutingErrorCode, tuple[int, str]] = {
    "PROVIDER_CONFIGURATION": (503, "ROUTES_NOT_CONFIGURED"),
    "PROVIDER_TIMEOUT": (504, "ROUTES_TIMEOUT"),
    "PROVIDER_RATE_LIMITED": (429, "ROUTES_RATE_LIMITED"),
    "PROVIDER_UNAVAILABLE": (503, "ROUTES_UNAVAILABLE"),
    "PROVIDER_INVALID_RESPONSE": (502, "ROUTES_INVALID_RESPONSE"),
}
# One instance initialized at import, not competing lazy first-request instances.
# Its state is deliberately separate from Places; no quota framework/refactor.
_limiter = PlacesRequestLimiter()


def get_routing_limiter() -> PlacesRequestLimiter:
    return _limiter


@router.post("/estimate", response_model=RouteEstimateResponse)
def estimate(
    data: RouteEstimateRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    response: Response,
    limiter: Annotated[PlacesRequestLimiter, Depends(get_routing_limiter)],
) -> RouteEstimateResponse:
    """POST consumes allowance and therefore reuses unsafe-method CSRF checks."""
    try:
        result = estimate_route(user.id, data, limiter)
    except RoutingConfigurationError:
        raise APIError(
            503,
            "ROUTES_NOT_CONFIGURED",
            "Route estimation is not configured correctly.",
        ) from None
    except PlacesLimitExceeded as error:
        raise APIError(
            429,
            "ROUTES_RATE_LIMITED",
            "Route estimation limit reached. Try again later.",
            {"retry_after_seconds": error.retry_after_seconds},
        ) from None
    except RoutingProviderError as error:
        status, code = _PROVIDER_ERRORS[error.code]
        raise APIError(status, code, str(error)) from None
    response.headers["Cache-Control"] = "no-store"
    return RouteEstimateResponse.from_domain(result)
