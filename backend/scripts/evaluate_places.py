"""Four-case manual smoke tool; offline unless all live gates are satisfied."""

import argparse
import json
import os
from time import perf_counter
from uuid import UUID

from app.core.places_config import PlacesConfigurationError, load_places_settings
from app.core.places_limits import PlacesLimitExceeded, PlacesRequestLimiter
from app.domain.places import PlacesProvider, PlacesProviderError
from app.providers.fake_places import FakePlacesProvider
from app.providers.google_places import GooglePlacesProvider
from app.schemas.places import PlacesSearchRequest

CASES = (
    PlacesSearchRequest(destination_label="New York City, NY, USA", category="museum"),
    PlacesSearchRequest(
        destination_label="Toronto, Ontario, Canada",
        category="restaurant",
        keyword="Italian",
    ),
    PlacesSearchRequest(
        destination_label="Washington, DC, USA", category="tourist_attraction"
    ),
    PlacesSearchRequest(destination_label="San Francisco, CA, USA", category="park"),
)


def evaluate(provider: PlacesProvider, *, live: bool) -> dict[str, object]:
    """Aggregate measurements only; no raw vendor data, secrets or false claims."""
    rows: list[dict[str, object]] = []
    attempts = 0
    guard = PlacesRequestLimiter()
    succeeded = True
    for index, data in enumerate(CASES, start=1):
        started = perf_counter()
        try:
            guard.admit(UUID(int=0), live=live)
            attempts += 1
            result = provider.search(data.to_domain())
            elapsed_ms = round((perf_counter() - started) * 1000, 2)
            if (result.mode, result.provider) != (
                ("live", "google_places") if live else ("mock", "mock")
            ):
                raise PlacesProviderError("PROVIDER_INVALID_RESPONSE")
        except (PlacesProviderError, PlacesLimitExceeded) as error:
            code = (
                error.code
                if isinstance(error, PlacesProviderError)
                else "LOCAL_LIMIT_EXCEEDED"
            )
            rows.append(
                {
                    "case": index,
                    "error_code": code,
                    "latency_ms": round((perf_counter() - started) * 1000, 2),
                }
            )
            succeeded = False
            break  # No retries, fallback, or continuing after a failed call.
        rows.append(
            {
                "case": index,
                "destination": data.destination_label,
                "category": data.category,
                "latency_ms": elapsed_ms,
                "returned_count": len(result.places),
                "missing_address_count": sum(p.address is None for p in result.places),
                "missing_categories_count": sum(
                    not p.categories for p in result.places
                ),
                "incomplete_results": "INCOMPLETE_RESULTS" in result.warnings,
                "duplicates_removed": "DUPLICATE_RESULTS_REMOVED" in result.warnings,
                "geographic_correctness": "manual_review_pending",
                "category_relevance": "manual_review_pending",
            }
        )
    return {
        "mode": "live" if live else "mock",
        "search_attempts": attempts,
        # Counts adapter invocations, not proof Google received/billed a request.
        "outbound_attempts": attempts if live else 0,
        "all_searches_succeeded": succeeded,
        "billing_impact": "manual_verification_pending"
        if live
        else "no_external_calls",
        "cases": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-demo", action="store_true")
    parser.add_argument("--confirm-four-calls", action="store_true")
    parser.add_argument("--confirm-unbilled-demo", action="store_true")
    args = parser.parse_args(argv)
    provider: PlacesProvider
    if args.live_demo:
        if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
            parser.error("Live evaluation is forbidden in CI.")
        if not (args.confirm_four_calls and args.confirm_unbilled_demo):
            parser.error("Live mode requires approval and both confirmation flags.")
        try:
            settings = load_places_settings()
            if settings.mode != "google_demo":
                raise PlacesConfigurationError("Demo mode is required.")
            provider = GooglePlacesProvider(settings)
        except PlacesConfigurationError:
            parser.error("Approved development Demo settings are required.")
    else:
        if args.confirm_four_calls or args.confirm_unbilled_demo:
            parser.error("Confirmation flags require --live-demo.")
        # Ignore ambient live mode/keys: the default command always stays offline.
        provider = FakePlacesProvider()
    report = evaluate(provider, live=args.live_demo)
    print(json.dumps(report, indent=2))
    return 0 if report["all_searches_succeeded"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
