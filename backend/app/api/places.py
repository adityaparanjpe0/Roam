"""Authenticated, CSRF-protected discovery with safe HTTP error translation."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.errors import APIError
from app.api.sessions import get_current_user
from app.core.places_config import PlacesConfigurationError
from app.core.places_limits import PlacesLimitExceeded, PlacesRequestLimiter
from app.domain.places import PlacesErrorCode, PlacesProviderError
from app.domain.session import CurrentUser
from app.schemas.errors import ErrorResponse
from app.schemas.places import PlacesSearchRequest, PlacesSearchResponse
from app.services.places import search_places

router = APIRouter(
    prefix="/api/v1/places",
    tags=["places"],
    responses={
        status: {"model": ErrorResponse}
        for status in (401, 403, 422, 429, 502, 503, 504)
    },
)

_PROVIDER_ERRORS: dict[PlacesErrorCode, tuple[int, str]] = {
    "PROVIDER_CONFIGURATION": (503, "PLACES_NOT_CONFIGURED"),
    "PROVIDER_TIMEOUT": (504, "PLACES_TIMEOUT"),
    "PROVIDER_RATE_LIMITED": (429, "PLACES_RATE_LIMITED"),
    "PROVIDER_UNAVAILABLE": (503, "PLACES_UNAVAILABLE"),
    "PROVIDER_INVALID_RESPONSE": (502, "PLACES_INVALID_RESPONSE"),
}
_limiter = PlacesRequestLimiter()


def get_places_limiter() -> PlacesRequestLimiter:
    # Module initialization creates exactly one guard, even for concurrent first
    # requests. An lru_cache getter could construct more than one on a cold miss.
    return _limiter


@router.post("/search", response_model=PlacesSearchResponse)
def search(
    data: PlacesSearchRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    response: Response,
    limiter: Annotated[PlacesRequestLimiter, Depends(get_places_limiter)],
) -> PlacesSearchResponse:
    """Search consumes allowance; POST reuses the existing session CSRF checks."""
    try:
        result = search_places(user.id, data, limiter)
    except PlacesConfigurationError:
        raise APIError(
            503, "PLACES_NOT_CONFIGURED", "Place search is not configured correctly."
        ) from None
    except PlacesLimitExceeded as error:
        raise APIError(
            429,
            "PLACES_RATE_LIMITED",
            str(error),
            {"retry_after_seconds": error.retry_after_seconds},
        ) from None
    except PlacesProviderError as error:
        status, code = _PROVIDER_ERRORS[error.code]
        # Messages are fixed by the provider-neutral exception, never upstream text.
        raise APIError(status, code, str(error)) from None
    response.headers["Cache-Control"] = "no-store"
    return PlacesSearchResponse.from_domain(result)
