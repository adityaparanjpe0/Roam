"""One bounded Compute Routes call; no retries, matrix, cache or persistence."""

import json
import re
from datetime import UTC, datetime
from decimal import ROUND_CEILING, Decimal
from time import monotonic
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from app.core.routing_config import RoutingConfigurationError, RoutingSettings
from app.domain.routing import (
    RouteEstimate,
    RouteQuery,
    RouteWarning,
    RoutingProviderError,
)
from app.schemas.routing import RouteEstimateRequest, RouteEstimateResponse

COMPUTE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
FIELD_MASK = "routes.distanceMeters,routes.duration,fallbackInfo"
TIMEOUT_SECONDS = 5.0
MAX_RESPONSE_BYTES = 65_536


def utc_now() -> datetime:
    return datetime.now(UTC)


def _duration_seconds(value: object) -> int:
    """Bound protobuf seconds first, then round up without floating-point loss."""
    if (
        not isinstance(value, str)
        or re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,9})?s", value) is None
    ):
        raise ValueError("Invalid duration")
    seconds = Decimal(value[:-1])
    if seconds > 604_800:
        raise ValueError("Duration exceeds the routing bound")
    return int(seconds.to_integral_value(rounding=ROUND_CEILING))


class _FallbackInfo(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)
    # Do not label a traffic-aware or unspecified fallback as traffic-unaware.
    routingMode: Literal["FALLBACK_TRAFFIC_UNAWARE"]
    reason: Literal["SERVER_ERROR", "LATENCY_EXCEEDED"]


def _normalize_result(document: object, query: RouteQuery) -> RouteEstimate:
    if not isinstance(document, dict) or "error" in document:
        raise ValueError("Invalid response envelope")
    if "routes" not in document and set(document) - {"fallbackInfo"}:
        raise ValueError("Missing routes field")
    routes = document.get("routes", [])
    # Alternatives are disabled. Do not silently choose from unexpected results.
    if not isinstance(routes, list) or len(routes) > 1:
        raise ValueError("Invalid routes list")
    warnings: list[RouteWarning] = [
        "ESTIMATE_NOT_GUARANTEE",
        "WALKING_ROUTE_BETA" if query.travel_mode == "walking" else "NO_LIVE_TRAFFIC",
    ]
    if "fallbackInfo" in document:
        _FallbackInfo.model_validate(document["fallbackInfo"])
        warnings.append("PROVIDER_FALLBACK")
    distance: object = None
    duration: int | None = None
    if routes:
        route = routes[0]
        if not isinstance(route, dict):
            raise ValueError("Invalid route object")
        # An omitted protobuf zero is not an explicit measurement in our contract.
        distance = route.get("distanceMeters")
        duration = _duration_seconds(route.get("duration"))
    observed_at = utc_now()
    result = RouteEstimateResponse.model_validate(
        {
            "origin_id": query.origin.location_id,
            "destination_id": query.destination.location_id,
            "travel_mode": query.travel_mode,
            "status": "available" if routes else "unavailable",
            "distance_meters": distance,
            "duration_seconds": duration,
            "provider": "google_routes",
            "mode": "live",
            "traffic_aware": False,
            "observed_at": observed_at,
            "attribution": {"google_maps_required": True},
            "warnings": warnings,
        }
    )
    return RouteEstimate(
        origin_id=result.origin_id,
        destination_id=result.destination_id,
        travel_mode=result.travel_mode,
        status=result.status,
        distance_meters=result.distance_meters,
        duration_seconds=result.duration_seconds,
        provider="google_routes",
        mode="live",
        traffic_aware=False,
        observed_at=observed_at,
        warnings=tuple(warnings),
    )


class GoogleRoutesProvider:
    """Explicit Demo configuration; inject a transport for network-free tests."""

    def __init__(
        self,
        settings: RoutingSettings,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if (
            settings.mode != "google_demo"
            or settings.app_env != "development"
            or not settings.live_access_approved
            or settings.google_routes_api_key is None
        ):
            raise RoutingConfigurationError(
                "Google routing requires approved Demo mode."
            )
        self._key = settings.google_routes_api_key
        self._transport = transport

    def estimate(self, query: RouteQuery) -> RouteEstimate:
        query = RouteEstimateRequest.model_validate(query).to_domain()
        payload: dict[str, object] = {
            "origin": {
                "location": {
                    "latLng": {
                        "latitude": query.origin.coordinates.latitude,
                        "longitude": query.origin.coordinates.longitude,
                    }
                }
            },
            "destination": {
                "location": {
                    "latLng": {
                        "latitude": query.destination.coordinates.latitude,
                        "longitude": query.destination.coordinates.longitude,
                    }
                }
            },
            "travelMode": "WALK" if query.travel_mode == "walking" else "DRIVE",
            "computeAlternativeRoutes": False,
        }
        if query.travel_mode == "driving":
            payload["routingPreference"] = "TRAFFIC_UNAWARE"
        body = self._request(payload)
        try:
            return _normalize_result(json.loads(body), query)
        except (ValueError, TypeError, UnicodeError, RecursionError, ValidationError):
            raise RoutingProviderError("PROVIDER_INVALID_RESPONSE") from None

    def _request(self, payload: dict[str, object]) -> bytes:
        deadline = monotonic() + TIMEOUT_SECONDS
        try:
            with httpx.Client(
                timeout=TIMEOUT_SECONDS,
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
            ) as client:
                with client.stream(
                    "POST",
                    COMPUTE_ROUTES_URL,
                    headers={
                        "X-Goog-Api-Key": self._key.get_secret_value(),
                        "X-Goog-FieldMask": FIELD_MASK,
                        "Accept": "application/json",
                    },
                    json=payload,
                ) as response:
                    # Ignore upstream error bodies, redirect targets and retry hints.
                    status = response.status_code
                    if status in {400, 401, 403}:
                        raise RoutingProviderError("PROVIDER_CONFIGURATION")
                    if status == 429:
                        raise RoutingProviderError("PROVIDER_RATE_LIMITED")
                    if status >= 500:
                        raise RoutingProviderError("PROVIDER_UNAVAILABLE")
                    if status != 200:
                        raise RoutingProviderError("PROVIDER_INVALID_RESPONSE")
                    content_type = response.headers.get("content-type", "")
                    if content_type.split(";")[0].strip().lower() != "application/json":
                        raise RoutingProviderError("PROVIDER_INVALID_RESPONSE")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        if monotonic() > deadline:
                            raise RoutingProviderError("PROVIDER_TIMEOUT")
                        if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                            raise RoutingProviderError("PROVIDER_INVALID_RESPONSE")
                        body.extend(chunk)
                    if monotonic() > deadline:
                        raise RoutingProviderError("PROVIDER_TIMEOUT")
                    return bytes(body)
        except httpx.TimeoutException:
            raise RoutingProviderError("PROVIDER_TIMEOUT") from None
        except httpx.DecodingError:
            raise RoutingProviderError("PROVIDER_INVALID_RESPONSE") from None
        except httpx.HTTPError:
            raise RoutingProviderError("PROVIDER_UNAVAILABLE") from None
