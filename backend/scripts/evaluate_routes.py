"""At most five routing probes; synthetic by default, live only by opt-in."""

import argparse
import json
import os
from time import perf_counter
from uuid import UUID

from pydantic import ValidationError

from app.core.places_limits import PlacesLimitExceeded, PlacesRequestLimiter
from app.core.routing_config import RoutingConfigurationError, load_routing_settings
from app.domain.places import Coordinates
from app.domain.routing import (
    RouteLocation,
    RouteQuery,
    RoutesProvider,
    RoutingProviderError,
)
from app.providers.fake_routes import FAKE_DESTINATION, FAKE_ORIGIN, FakeRoutesProvider
from app.providers.google_routes import GoogleRoutesProvider
from app.schemas.routing import RouteEstimateResponse

MAX_EVALUATION_CALLS = 5


def evaluation_cases(*, live: bool) -> tuple[RouteQuery, ...]:
    if not live:
        unknown = RouteLocation(
            "mock:routing:unknown", Coordinates(0.02, 0.03), "synthetic"
        )
        return (
            RouteQuery(FAKE_ORIGIN, FAKE_DESTINATION, "walking"),
            RouteQuery(FAKE_ORIGIN, FAKE_DESTINATION, "driving"),
            RouteQuery(FAKE_DESTINATION, FAKE_ORIGIN, "walking"),
            RouteQuery(FAKE_DESTINATION, FAKE_ORIGIN, "driving"),
            RouteQuery(FAKE_ORIGIN, unknown, "driving"),
        )
    # Developer-selected approximate public coordinates, not retrieved Google
    # content. Verify endpoints locally before approving the five live calls.
    a = RouteLocation("public:a", Coordinates(40.7794, -73.9632), "user_provided")
    b = RouteLocation("public:b", Coordinates(40.7812, -73.9665), "user_provided")
    philadelphia = RouteLocation(
        "public:c", Coordinates(39.9526, -75.1652), "user_provided"
    )
    honolulu = RouteLocation(
        "public:d", Coordinates(21.3069, -157.8583), "user_provided"
    )
    return (
        RouteQuery(a, b, "walking"),
        RouteQuery(a, b, "driving"),
        RouteQuery(b, a, "driving"),
        RouteQuery(a, philadelphia, "driving"),
        RouteQuery(honolulu, a, "driving"),
    )


def evaluate(provider: RoutesProvider, *, live: bool) -> dict[str, object]:
    """Metadata only; review live measurements in memory, never dump vendor data."""
    rows: list[dict[str, object]] = []
    attempts = available = unavailable = 0
    completed = True
    guard = PlacesRequestLimiter()
    for index, query in enumerate(
        evaluation_cases(live=live)[:MAX_EVALUATION_CALLS], 1
    ):
        started = perf_counter()
        try:
            guard.admit(UUID(int=0), live=live)
            attempts += 1
            result = provider.estimate(query)
            elapsed_ms = round((perf_counter() - started) * 1000, 2)
            if (result.mode, result.provider) != (
                ("live", "google_routes") if live else ("mock", "mock")
            ):
                raise RoutingProviderError("PROVIDER_INVALID_RESPONSE")
            RouteEstimateResponse.from_domain(result)
        except (RoutingProviderError, PlacesLimitExceeded, ValidationError) as error:
            code = (
                error.code
                if isinstance(error, RoutingProviderError)
                else "LOCAL_LIMIT_EXCEEDED"
                if isinstance(error, PlacesLimitExceeded)
                else "PROVIDER_INVALID_RESPONSE"
            )
            rows.append(
                {
                    "case": index,
                    "error_code": code,
                    "latency_ms": round((perf_counter() - started) * 1000, 2),
                }
            )
            completed = False
            break  # No retries, fallback, or continuing after an upstream failure.
        available += result.status == "available"
        unavailable += result.status == "unavailable"
        # Capture latency before pausing here for optional in-memory human review.
        rows.append(
            {
                "case": index,
                "travel_mode": query.travel_mode,
                "latency_ms": elapsed_ms,
                "status": result.status,
                "mode_and_measurement_review": "manual_review_pending",
                "provider_fallback": "PROVIDER_FALLBACK" in result.warnings,
            }
        )
    return {
        "mode": "live" if live else "mock",
        "estimate_attempts": attempts,
        "outbound_attempts": attempts if live else 0,
        # Upper bound, not proof Google received/charged a request. No matrix.
        "request_units_upper_bound": attempts if live else 0,
        "actual_provider_usage": "manual_verification_pending"
        if live
        else "no_external_calls",
        "billing_impact": "manual_verification_pending"
        if live
        else "no_external_calls",
        "all_queries_completed": completed,
        "available_route_count": available,
        "unavailable_route_count": unavailable,
        "route_retrieval_rate": round(available / attempts, 3) if attempts else None,
        "cases": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-demo", action="store_true")
    parser.add_argument("--confirm-five-calls", action="store_true")
    parser.add_argument("--confirm-unbilled-demo", action="store_true")
    args = parser.parse_args(argv)
    provider: RoutesProvider
    if args.live_demo:
        if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
            parser.error("Live evaluation is forbidden in CI.")
        if not (args.confirm_five_calls and args.confirm_unbilled_demo):
            parser.error("Live mode requires approval and both confirmation flags.")
        try:
            settings = load_routing_settings()
            if settings.mode != "google_demo":
                raise RoutingConfigurationError("Demo mode is required.")
            provider = GoogleRoutesProvider(settings)
        except RoutingConfigurationError:
            parser.error("Approved development Demo settings are required.")
    else:
        if args.confirm_five_calls or args.confirm_unbilled_demo:
            parser.error("Confirmation flags require --live-demo.")
        provider = FakeRoutesProvider()  # Ignore all ambient live mode/key values.
    report = evaluate(provider, live=args.live_demo)
    print(json.dumps(report, indent=2))
    # Unavailable is a valid outcome, not an outage or a failed parser.
    return 0 if report["all_queries_completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
