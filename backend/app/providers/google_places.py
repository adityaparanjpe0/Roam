"""One bounded Text Search (New) request; no retries, cache or persistence."""

import json
import unicodedata
from time import monotonic

import httpx
from pydantic import ValidationError

from app.core.places_config import PlacesConfigurationError, PlacesSettings
from app.domain.places import (
    Place,
    PlaceAttribution,
    PlaceSearch,
    PlaceSearchResult,
    PlacesProviderError,
    PlacesWarning,
)
from app.schemas.places import PlaceResponse, PlacesSearchRequest

TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = (
    "places.id,places.displayName,places.formattedAddress,"
    "places.location,places.types,places.attributions"
)
TIMEOUT_SECONDS = 5.0
MAX_RESPONSE_BYTES = 65_536
MAX_PROVIDER_RESULTS = 20


def _normalize_place(value: object) -> Place:
    """Validate only requested fields; preserve missing data and attribution."""
    if not isinstance(value, dict):
        raise ValueError("Expected a place object")
    display_name = value.get("displayName")
    location = value.get("location")
    if not isinstance(display_name, dict) or not isinstance(location, dict):
        raise ValueError("Missing name or coordinates")
    attributions = value.get("attributions", [])
    if not isinstance(attributions, list) or any(
        not isinstance(item, dict) for item in attributions
    ):
        raise ValueError("Malformed attribution")
    # Do not replace absent coordinates with protobuf/default zero values.
    place = PlaceResponse.model_validate(
        {
            "external_id": value.get("id"),
            "name": display_name.get("text"),
            "address": value.get("formattedAddress"),
            "latitude": location.get("latitude"),
            "longitude": location.get("longitude"),
            "categories": value.get("types", []),
            "attributions": [
                {"provider": item.get("provider"), "uri": item.get("providerUri")}
                for item in attributions
            ],
        }
    )
    for text in (place.external_id, place.name, place.address, *place.categories):
        if text is not None and (
            not text.strip()
            or any(unicodedata.category(char) in {"Cc", "Cf", "Cs"} for char in text)
        ):
            raise ValueError("Invalid place text")
    if place.external_id.startswith("mock:"):
        raise ValueError("Live place must not use a mock ID")
    return Place(
        external_id=place.external_id,
        name=place.name,
        address=place.address,
        latitude=place.latitude,
        longitude=place.longitude,
        categories=tuple(place.categories),
        attributions=tuple(
            PlaceAttribution(
                provider=attribution.provider,
                uri=str(attribution.uri) if attribution.uri is not None else None,
            )
            for attribution in place.attributions
        ),
    )


def _normalize_results(document: object, query: PlaceSearch) -> PlaceSearchResult:
    if not isinstance(document, dict) or "error" in document:
        raise PlacesProviderError("PROVIDER_INVALID_RESPONSE")
    # Google's protobuf JSON may omit an empty places list, returning {}.
    if "places" not in document and document:
        raise PlacesProviderError("PROVIDER_INVALID_RESPONSE")
    values = document.get("places", [])
    if not isinstance(values, list) or len(values) > MAX_PROVIDER_RESULTS:
        raise PlacesProviderError("PROVIDER_INVALID_RESPONSE")
    warnings: list[PlacesWarning] = []
    if query.bounds is None:
        warnings.append("GEOGRAPHY_UNVERIFIED")
    places: list[Place] = []
    seen: set[str] = set()
    for value in values:
        try:
            place = _normalize_place(value)
            if place.categories and query.category not in place.categories:
                raise ValueError("Provider ignored the requested category")
        except (ValidationError, ValueError, TypeError):
            if "INCOMPLETE_RESULTS" not in warnings:
                warnings.append("INCOMPLETE_RESULTS")
            continue
        if place.address is None or not place.categories:
            if "INCOMPLETE_RESULTS" not in warnings:
                warnings.append("INCOMPLETE_RESULTS")
        if place.external_id in seen:
            if "DUPLICATE_RESULTS_REMOVED" not in warnings:
                warnings.append("DUPLICATE_RESULTS_REMOVED")
            continue
        seen.add(place.external_id)
        places.append(place)
    if values and not places:
        raise PlacesProviderError("PROVIDER_INVALID_RESPONSE")
    return PlaceSearchResult(
        mode="live",
        provider="google_places",
        places=tuple(places[: query.limit]),
        warnings=tuple(warnings),
    )


class GooglePlacesProvider:
    """Explicitly configured Demo access; transport injection is for offline tests."""

    def __init__(
        self,
        settings: PlacesSettings,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if (
            settings.mode != "google_demo"
            or settings.app_env != "development"
            or not settings.live_access_approved
            or settings.google_places_api_key is None
        ):
            raise PlacesConfigurationError("Google Places requires approved demo mode.")
        self._key = settings.google_places_api_key
        self._transport = transport

    def search(self, query: PlaceSearch) -> PlaceSearchResult:
        # Internal callers also pass through validation before consuming quota.
        query = PlacesSearchRequest.model_validate(query).to_domain()
        term = query.category.replace("_", " ")
        if query.keyword is not None:
            term = f"{query.keyword} {term}"
        payload: dict[str, object] = {
            "textQuery": f"{term} in {query.destination_label}",
            "includedType": query.category,
            "strictTypeFiltering": True,
            "pageSize": query.limit,
            "languageCode": "en",
            "includePureServiceAreaBusinesses": False,
        }
        if query.bounds is not None:
            payload["locationRestriction"] = {
                "rectangle": {
                    "low": {
                        "latitude": query.bounds.southwest.latitude,
                        "longitude": query.bounds.southwest.longitude,
                    },
                    "high": {
                        "latitude": query.bounds.northeast.latitude,
                        "longitude": query.bounds.northeast.longitude,
                    },
                }
            }
        body = self._request(payload)
        try:
            document = json.loads(body)
        except (ValueError, UnicodeError, RecursionError):
            raise PlacesProviderError("PROVIDER_INVALID_RESPONSE") from None
        return _normalize_results(document, query)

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
                    TEXT_SEARCH_URL,
                    headers={
                        "X-Goog-Api-Key": self._key.get_secret_value(),
                        "X-Goog-FieldMask": FIELD_MASK,
                        "Accept": "application/json",
                    },
                    json=payload,
                ) as response:
                    # Never expose or parse provider error bodies/headers.
                    status = response.status_code
                    if status in {400, 401, 403}:
                        raise PlacesProviderError("PROVIDER_CONFIGURATION")
                    if status == 429:
                        raise PlacesProviderError("PROVIDER_RATE_LIMITED")
                    if status >= 500:
                        raise PlacesProviderError("PROVIDER_UNAVAILABLE")
                    if status != 200:
                        raise PlacesProviderError("PROVIDER_INVALID_RESPONSE")
                    content_type = response.headers.get("content-type", "")
                    if content_type.split(";")[0].strip().lower() != "application/json":
                        raise PlacesProviderError("PROVIDER_INVALID_RESPONSE")
                    body = bytearray()
                    # iter_bytes bounds decompressed content, not just wire bytes.
                    for chunk in response.iter_bytes():
                        if monotonic() > deadline:
                            raise PlacesProviderError("PROVIDER_TIMEOUT")
                        if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                            raise PlacesProviderError("PROVIDER_INVALID_RESPONSE")
                        body.extend(chunk)
                    if monotonic() > deadline:
                        raise PlacesProviderError("PROVIDER_TIMEOUT")
                    return bytes(body)
        except httpx.TimeoutException:
            raise PlacesProviderError("PROVIDER_TIMEOUT") from None
        except httpx.HTTPError:
            raise PlacesProviderError("PROVIDER_UNAVAILABLE") from None
