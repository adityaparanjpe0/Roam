"""Synthetic Google responses only: all I/O uses injected HTTPX transports."""

import gzip
import json
from collections.abc import Iterator

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.core.places_config import PlacesConfigurationError, PlacesSettings
from app.domain.places import PlaceSearch, PlacesProvider, PlacesProviderError
from app.providers import google_places
from app.providers.google_places import (
    FIELD_MASK,
    TEXT_SEARCH_URL,
    GooglePlacesProvider,
)
from app.schemas.places import PlacesSearchRequest, PlacesSearchResponse

KEY = "synthetic-key-not-a-real-credential"


def settings() -> PlacesSettings:
    return PlacesSettings(
        mode="google_demo",
        app_env="development",
        live_access_approved=True,
        google_places_api_key=SecretStr(KEY),
    )


def place(identifier: str = "synthetic-id") -> dict[str, object]:
    return {
        "id": identifier,
        "displayName": {"text": "Synthetic Museum", "languageCode": "en"},
        "formattedAddress": "Synthetic address, not retrieved data",
        "location": {"latitude": 0.0, "longitude": 0.0},
        "types": ["museum", "point_of_interest"],
        "attributions": [
            {
                "provider": "Synthetic data provider",
                "providerUri": "https://example.com",
            }
        ],
    }


def search_document(document: object, *, limit: int = 5):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=document)

    provider = GooglePlacesProvider(settings(), transport=httpx.MockTransport(handler))
    return provider.search(PlaceSearch("New York, NY, USA", "museum", limit=limit))


def test_exact_request_and_attribution_with_one_call() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.method == "POST"
        assert str(request.url) == TEXT_SEARCH_URL
        assert request.url.query == b""
        assert request.headers["X-Goog-Api-Key"] == KEY
        assert request.headers["X-Goog-FieldMask"] == (
            "places.id,places.displayName,places.formattedAddress,"
            "places.location,places.types,places.attributions"
        )
        assert json.loads(request.content) == {
            "textQuery": "Italian restaurant in Toronto, Ontario, Canada",
            "includedType": "restaurant",
            "strictTypeFiltering": True,
            "pageSize": 3,
            "languageCode": "en",
            "includePureServiceAreaBusinesses": False,
        }
        value = place()
        value["types"] = ["restaurant"]
        return httpx.Response(200, json={"places": [value], "nextPageToken": "ignored"})

    provider: PlacesProvider = GooglePlacesProvider(
        settings(), transport=httpx.MockTransport(handler)
    )
    result = provider.search(
        PlaceSearch(
            "Toronto, Ontario, Canada", "restaurant", keyword="Italian", limit=3
        )
    )
    assert len(requests) == 1
    response = PlacesSearchResponse.from_domain(result)
    assert response.mode == "live"
    assert response.provider == "google_places"
    assert response.attribution.google_maps_required is True
    assert response.warnings == ["GEOGRAPHY_UNVERIFIED"]
    assert response.places[0].external_id == "synthetic-id"
    assert str(response.places[0].attributions[0].uri) == "https://example.com/"
    assert response.places[0].latitude == 0
    assert KEY not in repr(provider)
    assert KEY not in response.model_dump_json()


def test_bounds_are_sent_as_restriction_not_bias() -> None:
    query = PlacesSearchRequest.model_validate(
        {
            "destination_label": "Fictional test region",
            "category": "museum",
            "bounds": {
                "southwest": {"latitude": -1, "longitude": -2},
                "northeast": {"latitude": 1, "longitude": 2},
            },
        }
    ).to_domain()

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["locationRestriction"] == {
            "rectangle": {
                "low": {"latitude": -1, "longitude": -2},
                "high": {"latitude": 1, "longitude": 2},
            }
        }
        assert "locationBias" not in body
        return httpx.Response(200, json={"places": [place()]})

    provider = GooglePlacesProvider(settings(), transport=httpx.MockTransport(handler))
    assert provider.search(query).warnings == ()


@pytest.mark.parametrize("document", [{}, {"places": []}])
def test_genuine_empty_results(document: object) -> None:
    assert search_document(document).places == ()


def test_missing_optional_data_is_not_fabricated() -> None:
    value = place()
    for key in ("formattedAddress", "types", "attributions"):
        del value[key]
    result = search_document({"places": [value]})
    assert result.places[0].address is None
    assert result.places[0].categories == ()
    assert result.places[0].attributions == ()
    assert "INCOMPLETE_RESULTS" in result.warnings


def test_duplicates_preserve_first_seen_order_and_limit() -> None:
    result = search_document(
        {"places": [place("a"), place("a"), place("b"), place("c")]}, limit=2
    )
    assert [item.external_id for item in result.places] == ["a", "b"]
    assert "DUPLICATE_RESULTS_REMOVED" in result.warnings


@pytest.mark.parametrize(
    "override",
    [
        {"id": None},
        {"id": "mock:fake"},
        {"id": ""},
        {"id": 12},
        {"displayName": None},
        {"displayName": {"text": " "}},
        {"displayName": {"text": "Bad\x00name"}},
        {"location": {}},
        {"location": {"latitude": True, "longitude": 0}},
        {"location": {"latitude": "0", "longitude": 0}},
        {"location": {"latitude": 91, "longitude": 0}},
        {"location": {"latitude": float("nan"), "longitude": 0}},
        {"types": None},
        {"types": [12]},
        {"types": ["park"]},
        {"attributions": None},
        {"attributions": ["bad"]},
        {"attributions": [{"providerUri": "https://example.com"}]},
        {
            "attributions": [
                {"provider": "Synthetic", "providerUri": "http://example.com"}
            ]
        },
    ],
)
def test_bad_candidates_are_omitted_but_all_bad_is_failure(
    override: dict[str, object],
) -> None:
    bad = place()
    bad.update(override)

    # Use raw JSON encoding so NaN can exercise hostile nonstandard provider JSON.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=json.dumps({"places": [bad, place("good")]}),
            headers={"content-type": "application/json"},
        )

    provider = GooglePlacesProvider(settings(), transport=httpx.MockTransport(handler))
    result = provider.search(PlaceSearch("Synthetic destination", "museum"))
    assert [item.external_id for item in result.places] == ["good"]
    assert "INCOMPLETE_RESULTS" in result.warnings

    def all_bad(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=json.dumps({"places": [bad]}),
            headers={"content-type": "application/json"},
        )

    provider = GooglePlacesProvider(settings(), transport=httpx.MockTransport(all_bad))
    with pytest.raises(PlacesProviderError) as error:
        provider.search(PlaceSearch("Synthetic destination", "museum"))
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


@pytest.mark.parametrize(
    "document",
    [
        None,
        [],
        "bad",
        {"places": None},
        {"places": {}},
        {"unexpected": []},
        {"error": {}},
        {"places": [place()] * 21},
    ],
)
def test_invalid_envelopes_fail_safely(document: object) -> None:
    with pytest.raises(PlacesProviderError) as error:
        search_document(document)
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "PROVIDER_CONFIGURATION"),
        (401, "PROVIDER_CONFIGURATION"),
        (403, "PROVIDER_CONFIGURATION"),
        (429, "PROVIDER_RATE_LIMITED"),
        (500, "PROVIDER_UNAVAILABLE"),
        (503, "PROVIDER_UNAVAILABLE"),
        (302, "PROVIDER_INVALID_RESPONSE"),
        (204, "PROVIDER_INVALID_RESPONSE"),
    ],
)
def test_http_failures_no_retry_redirect_or_leak(status: int, code: str) -> None:
    count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal count
        count += 1
        return httpx.Response(
            status,
            text=f"PRIVATE_UPSTREAM {KEY}",
            headers={"Location": "https://attacker.example", "Retry-After": "99999"},
        )

    provider = GooglePlacesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(PlacesProviderError) as error:
        provider.search(PlaceSearch("Private destination", "museum"))
    assert count == 1
    assert error.value.code == code
    assert not any(
        value in str(error.value) for value in (KEY, "PRIVATE_UPSTREAM", "attacker")
    )
    assert error.value.__suppress_context__ or error.value.__context__ is None


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (httpx.ConnectTimeout, "PROVIDER_TIMEOUT"),
        (httpx.ReadTimeout, "PROVIDER_TIMEOUT"),
        (httpx.ConnectError, "PROVIDER_UNAVAILABLE"),
        (httpx.RemoteProtocolError, "PROVIDER_UNAVAILABLE"),
    ],
)
def test_network_failures_are_safe(failure, code: str) -> None:
    count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal count
        count += 1
        raise failure(f"PRIVATE {KEY}", request=request)

    provider = GooglePlacesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(PlacesProviderError) as error:
        provider.search(PlaceSearch("Synthetic", "museum"))
    assert error.value.code == code
    assert KEY not in str(error.value)
    assert error.value.__suppress_context__ is True
    assert count == 1


@pytest.mark.parametrize(
    ("body", "content_type"),
    [
        (b"not json", "application/json"),
        (b"\xff", "application/json"),
        (b"{}", "text/html"),
        (b"{}", ""),
        (b" " * 65_537, "application/json"),
    ],
)
def test_invalid_or_oversized_body(body: bytes, content_type: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body, headers={"content-type": content_type})

    provider = GooglePlacesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(PlacesProviderError) as error:
        provider.search(PlaceSearch("Synthetic", "museum"))
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


def test_compressed_body_is_bounded_after_decoding() -> None:
    compressed = gzip.compress(b" " * 65_537)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=compressed,
            headers={"content-type": "application/json", "content-encoding": "gzip"},
        )

    provider = GooglePlacesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(PlacesProviderError) as error:
        provider.search(PlaceSearch("Synthetic", "museum"))
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


def test_cumulative_stream_deadline_and_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    closed: list[bool] = []

    class SlowStream(httpx.SyncByteStream):
        def __iter__(self) -> Iterator[bytes]:
            yield b"{"
            yield b"}"

        def close(self) -> None:
            closed.append(True)

    ticks = iter([0.0, 1.0, 6.0])
    monkeypatch.setattr(google_places, "monotonic", lambda: next(ticks))

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.extensions["timeout"] == {
            "connect": 5.0,
            "read": 5.0,
            "write": 5.0,
            "pool": 5.0,
        }
        return httpx.Response(
            200, stream=SlowStream(), headers={"content-type": "application/json"}
        )

    provider = GooglePlacesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(PlacesProviderError) as error:
        provider.search(PlaceSearch("Synthetic", "museum"))
    assert error.value.code == "PROVIDER_TIMEOUT"
    assert closed == [True]


def test_mock_settings_cannot_construct_google_adapter() -> None:
    with pytest.raises(PlacesConfigurationError):
        GooglePlacesProvider(PlacesSettings())


def test_bad_internal_query_is_rejected_before_io() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        pytest.fail("Invalid input must not consume a provider call")

    provider = GooglePlacesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ValidationError):
        provider.search(PlaceSearch("Synthetic", "museum", limit=100))


def test_proxy_inheritance_is_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    # An invalid environment proxy would fail before reaching the injected transport
    # if the adapter inherited proxy configuration.
    monkeypatch.setenv("HTTPS_PROXY", "unsupported-scheme://private-proxy")
    monkeypatch.setenv("SSL_CERT_FILE", "/nonexistent/private-certificate.pem")
    assert search_document({}).places == ()


def test_mask_cannot_request_enterprise_or_unnecessary_fields() -> None:
    assert set(FIELD_MASK.split(",")) == {
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.location",
        "places.types",
        "places.attributions",
    }
