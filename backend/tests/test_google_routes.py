"""Google routing contract/failure tests, exclusively synthetic HTTP responses."""

import gzip
import json
from collections.abc import Iterator
from datetime import UTC, datetime

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.core.routing_config import RoutingConfigurationError, RoutingSettings
from app.domain.routing import (
    RouteQuery,
    RoutesProvider,
    RoutingProviderError,
    TravelMode,
)
from app.providers import google_routes
from app.providers.fake_routes import FAKE_DESTINATION, FAKE_ORIGIN
from app.providers.google_routes import (
    COMPUTE_ROUTES_URL,
    FIELD_MASK,
    GoogleRoutesProvider,
)
from app.schemas.routing import RouteEstimateResponse

KEY = "synthetic-routing-key-not-a-real-credential"
OBSERVED_AT = datetime(2026, 12, 4, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fixed_observation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(google_routes, "utc_now", lambda: OBSERVED_AT)


def settings() -> RoutingSettings:
    return RoutingSettings(
        mode="google_demo",
        app_env="development",
        live_access_approved=True,
        google_routes_api_key=SecretStr(KEY),
    )


def query(mode: TravelMode = "walking") -> RouteQuery:
    return RouteQuery(FAKE_ORIGIN, FAKE_DESTINATION, mode)


def estimate(document: object, mode: TravelMode = "walking"):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=document)

    provider = GoogleRoutesProvider(settings(), transport=httpx.MockTransport(handler))
    return provider.estimate(query(mode))


@pytest.mark.parametrize("mode", ["walking", "driving"])
def test_exact_request_mask_and_live_provenance(mode: TravelMode) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert request.method == "POST" and str(request.url) == COMPUTE_ROUTES_URL
        assert request.url.query == b""
        assert request.headers["X-Goog-Api-Key"] == KEY
        assert request.headers["X-Goog-FieldMask"] == (
            "routes.distanceMeters,routes.duration,fallbackInfo"
        )
        body = json.loads(request.content)
        expected = {
            "origin": {"location": {"latLng": {"latitude": 0, "longitude": 0}}},
            "destination": {
                "location": {"latLng": {"latitude": 0.01, "longitude": 0.02}}
            },
            "travelMode": "WALK" if mode == "walking" else "DRIVE",
            "computeAlternativeRoutes": False,
        }
        if mode == "driving":
            expected["routingPreference"] = "TRAFFIC_UNAWARE"
        assert body == expected
        assert request.extensions["timeout"] == {
            "connect": 5.0,
            "read": 5.0,
            "write": 5.0,
            "pool": 5.0,
        }
        assert "mock:routing" not in request.content.decode()
        return httpx.Response(
            200, json={"routes": [{"distanceMeters": 1100, "duration": "840.1s"}]}
        )

    provider: RoutesProvider = GoogleRoutesProvider(
        settings(), transport=httpx.MockTransport(handler)
    )
    result = provider.estimate(query(mode))
    assert len(calls) == 1
    response = RouteEstimateResponse.from_domain(result)
    assert response.status == "available"
    assert response.distance_meters == 1100 and response.duration_seconds == 841
    assert response.provider == "google_routes" and response.mode == "live"
    assert response.observed_at == OBSERVED_AT
    assert response.attribution.google_maps_required is True
    assert response.traffic_aware is False
    assert (
        "WALKING_ROUTE_BETA" if mode == "walking" else "NO_LIVE_TRAFFIC"
    ) in response.warnings
    assert "SIMULATED_ROUTE" not in response.warnings
    assert KEY not in repr(provider) + response.model_dump_json()


@pytest.mark.parametrize(
    "duration,seconds",
    [
        ("0s", 0),
        ("0.000000000s", 0),
        ("0.000000001s", 1),
        ("1s", 1),
        ("1.000000001s", 2),
        ("59.999999999s", 60),
        ("604800s", 604800),
    ],
)
def test_duration_conversion_rounds_up_without_float_loss(
    duration: str, seconds: int
) -> None:
    result = estimate({"routes": [{"distanceMeters": 0, "duration": duration}]})
    assert result.status == "available"
    assert result.distance_meters == 0 and result.duration_seconds == seconds


@pytest.mark.parametrize(
    "duration",
    [
        None,
        0,
        True,
        "",
        "1",
        "-1s",
        "NaNs",
        "Infinitys",
        "1e3s",
        "1.0000000001s",
        "1.2s ",
        "01s",
        "604800.000000001s",
        "604801s",
        "9" * 1000 + "s",
    ],
)
def test_invalid_durations_are_not_zero_or_unavailable(duration: object) -> None:
    with pytest.raises(RoutingProviderError) as error:
        estimate({"routes": [{"distanceMeters": 10, "duration": duration}]})
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


@pytest.mark.parametrize("distance", [None, -1, True, "100", 1.5, 20_000_001])
def test_invalid_distance_is_not_zero(distance: object) -> None:
    with pytest.raises(RoutingProviderError) as error:
        estimate({"routes": [{"distanceMeters": distance, "duration": "1s"}]})
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


@pytest.mark.parametrize("route", [{"duration": "1s"}, {"distanceMeters": 1}, {}, None])
def test_missing_measurements_fail_instead_of_defaulting(route: object) -> None:
    with pytest.raises(RoutingProviderError) as error:
        estimate({"routes": [route]})
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


@pytest.mark.parametrize("document", [{}, {"routes": []}])
def test_genuine_no_route_is_live_with_null_measurements(document: object) -> None:
    result = estimate(document)
    assert result.status == "unavailable"
    assert result.duration_seconds is None and result.distance_meters is None
    assert result.observed_at == OBSERVED_AT and result.mode == "live"
    RouteEstimateResponse.from_domain(result)


@pytest.mark.parametrize(
    "document",
    [
        None,
        [],
        "bad",
        {"routes": None},
        {"routes": {}},
        {"error": {}},
        {"unexpected": []},
        {"routes": [{}, {}]},
    ],
)
def test_malformed_envelopes_fail_safely(document: object) -> None:
    with pytest.raises(RoutingProviderError) as error:
        estimate(document)
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


@pytest.mark.parametrize("reason", ["SERVER_ERROR", "LATENCY_EXCEEDED"])
def test_fallback_disclosed_when_still_traffic_unaware(reason: str) -> None:
    result = estimate(
        {
            "routes": [{"distanceMeters": 1, "duration": "1s"}],
            "fallbackInfo": {
                "routingMode": "FALLBACK_TRAFFIC_UNAWARE",
                "reason": reason,
            },
        },
        "driving",
    )
    assert "PROVIDER_FALLBACK" in result.warnings
    assert result.traffic_aware is False


@pytest.mark.parametrize(
    "fallback",
    [
        None,
        {},
        "bad",
        {"routingMode": "FALLBACK_TRAFFIC_AWARE", "reason": "SERVER_ERROR"},
        {"routingMode": "FALLBACK_ROUTING_MODE_UNSPECIFIED", "reason": "SERVER_ERROR"},
        {"routingMode": "FALLBACK_TRAFFIC_UNAWARE", "reason": "unknown"},
    ],
)
def test_invalid_or_traffic_aware_fallback_is_not_mislabeled(fallback: object) -> None:
    with pytest.raises(RoutingProviderError) as error:
        estimate(
            {
                "routes": [{"distanceMeters": 1, "duration": "1s"}],
                "fallbackInfo": fallback,
            }
        )
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


def test_directions_are_independent_without_reverse_cache() -> None:
    calls: list[object] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body["origin"])
        reverse = body["origin"]["location"]["latLng"]["latitude"] != 0
        return httpx.Response(
            200,
            json={
                "routes": [
                    {
                        "distanceMeters": 1700 if reverse else 1300,
                        "duration": "240s" if reverse else "180s",
                    }
                ]
            },
        )

    provider = GoogleRoutesProvider(settings(), transport=httpx.MockTransport(handler))
    assert provider.estimate(query("driving")).duration_seconds == 180
    assert (
        provider.estimate(
            RouteQuery(FAKE_DESTINATION, FAKE_ORIGIN, "driving")
        ).duration_seconds
        == 240
    )
    assert len(calls) == 2


@pytest.mark.parametrize(
    "status,code",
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
def test_status_mapping_no_retry_redirect_or_secret_leak(
    status: int, code: str
) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(
            status,
            text=f"PRIVATE {KEY}",
            headers={
                "Location": "https://attacker.example",
                "Retry-After": "99999",
            },
        )

    provider = GoogleRoutesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(RoutingProviderError) as error:
        provider.estimate(query())
    assert error.value.code == code and len(calls) == 1
    assert KEY not in str(error.value) and "PRIVATE" not in str(error.value)


@pytest.mark.parametrize(
    "failure,code",
    [
        (httpx.ConnectTimeout, "PROVIDER_TIMEOUT"),
        (httpx.ReadTimeout, "PROVIDER_TIMEOUT"),
        (httpx.ConnectError, "PROVIDER_UNAVAILABLE"),
        (httpx.RemoteProtocolError, "PROVIDER_UNAVAILABLE"),
        (httpx.DecodingError, "PROVIDER_INVALID_RESPONSE"),
    ],
)
def test_network_failures_are_safe_and_not_retried(failure, code: str) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise failure(f"PRIVATE {KEY}", request=request)

    provider = GoogleRoutesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(RoutingProviderError) as error:
        provider.estimate(query())
    assert error.value.code == code
    assert KEY not in str(error.value) and error.value.__suppress_context__
    assert len(calls) == 1


@pytest.mark.parametrize(
    "body,content_type",
    [
        (b"not JSON", "application/json"),
        (b"\xff", "application/json"),
        (b"{}", "text/html"),
        (b"{}", ""),
        (b"[" * 2000 + b"]" * 2000, "application/json"),
        (b" " * 65_537, "application/json"),
    ],
)
def test_invalid_or_oversized_body(body: bytes, content_type: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body, headers={"content-type": content_type})

    provider = GoogleRoutesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(RoutingProviderError) as error:
        provider.estimate(query())
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


def test_decompressed_body_limit() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=gzip.compress(b" " * 65_537),
            headers={
                "content-type": "application/json",
                "content-encoding": "gzip",
            },
        )

    provider = GoogleRoutesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(RoutingProviderError) as error:
        provider.estimate(query())
    assert error.value.code == "PROVIDER_INVALID_RESPONSE"


def test_cumulative_deadline_closes_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    closed: list[bool] = []

    class SlowStream(httpx.SyncByteStream):
        def __iter__(self) -> Iterator[bytes]:
            yield b"{"
            yield b"}"

        def close(self) -> None:
            closed.append(True)

    ticks = iter([0.0, 1.0, 6.0])
    monkeypatch.setattr(google_routes, "monotonic", lambda: next(ticks))

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, stream=SlowStream(), headers={"content-type": "application/json"}
        )

    provider = GoogleRoutesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(RoutingProviderError) as error:
        provider.estimate(query())
    assert error.value.code == "PROVIDER_TIMEOUT" and closed == [True]


def test_offline_settings_cannot_construct_google_adapter() -> None:
    with pytest.raises(RoutingConfigurationError):
        GoogleRoutesProvider(RoutingSettings())


def test_invalid_internal_query_never_reaches_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        pytest.fail("Invalid input must not consume provider I/O")

    provider = GoogleRoutesProvider(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ValidationError):
        provider.estimate(RouteQuery(FAKE_ORIGIN, FAKE_ORIGIN, "walking"))


def test_proxy_and_certificate_environment_not_inherited(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "unsupported-scheme://private-proxy")
    monkeypatch.setenv("SSL_CERT_FILE", "/nonexistent/certificate.pem")
    assert estimate({}).status == "unavailable"


def test_mask_excludes_geometry_and_expensive_options() -> None:
    assert set(FIELD_MASK.split(",")) == {
        "routes.distanceMeters",
        "routes.duration",
        "fallbackInfo",
    }
