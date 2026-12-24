from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.domain.reviewed_sources import ReviewedUsePolicy, SourceAttribution
from app.providers.reviewed_destinations import (
    REVIEWED_DESTINATIONS,
    ReviewedDestination,
    ReviewedDestinationCoverage,
)
from app.services.destination_resolution import (
    DestinationResolutionError,
    DestinationResolver,
    require_reviewed_coverage,
    reviewed_destination_resolver,
)


@pytest.mark.parametrize(
    "label",
    [
        "Chicago, Illinois, USA",
        "Chicago",
        "Chicago, IL",
        "Chicago, Illinois",
        "Chicago IL",
        "Chicago Illinois",
        "Chicago Illinois USA",
        " \tchICaGo  ,\t iLLinOis , uSA  ",
        "Chicago,IL",
        "  Chicago    Illinois ",
    ],
)
def test_approved_aliases_resolve_to_same_record(label: str) -> None:
    first = reviewed_destination_resolver.resolve(label, "America/Chicago")
    assert first is reviewed_destination_resolver.resolve(label, "America/Chicago")
    assert (first.destination_id, first.country_code, first.region) == (
        "chicago-us-il",
        "US",
        "Illinois",
    )
    zone = ZoneInfo(first.timezone)
    assert datetime(2027, 1, 1, tzinfo=zone).utcoffset() == timedelta(hours=-6)
    assert datetime(2027, 7, 1, tzinfo=zone).utcoffset() == timedelta(hours=-5)


@pytest.mark.parametrize("label", ["", "   ", None, 42, "Chicago\x00", "x" * 201, ","])
def test_malformed_destinations_fail(label: object) -> None:
    with pytest.raises(DestinationResolutionError) as caught:
        reviewed_destination_resolver.resolve(label, "America/Chicago")
    assert caught.value.code == "DESTINATION_INVALID"


@pytest.mark.parametrize(
    "label", ["Boston", "Chicgo", "West Chicago", "Chicago, Ohio", "Chicago.IL"]
)
def test_unsupported_input_does_not_become_a_match(label: str) -> None:
    with pytest.raises(DestinationResolutionError) as caught:
        reviewed_destination_resolver.resolve(label, "America/Chicago")
    assert caught.value.code == "DESTINATION_UNSUPPORTED"


@pytest.mark.parametrize("zone", ["America/New_York", "-06:00", "US/Central"])
def test_reviewed_resolution_requires_configured_iana_zone(zone: str) -> None:
    with pytest.raises(DestinationResolutionError) as caught:
        reviewed_destination_resolver.resolve("Chicago", zone)
    assert caught.value.code == "DESTINATION_TIMEZONE_MISMATCH"


def fixture_destination(destination_id: str = "other-example") -> ReviewedDestination:
    return ReviewedDestination(
        destination_id=destination_id,
        display_name="Example City, New York, USA",
        country_code="US",
        region="New York",
        aliases=("Example City", " EXAMPLE  CITY ", " Chicago "),
        timezone="America/New_York",
        registry_version="1",
        decision_reference="Test fixture",
    )


def test_new_destination_and_ambiguous_aliases_are_order_independent() -> None:
    chicago = REVIEWED_DESTINATIONS[0]
    additional = fixture_destination()
    for records in ((chicago, additional), (additional, chicago)):
        resolver = DestinationResolver(records)
        assert resolver.resolve("example city", "America/New_York") is additional
        assert resolver.resolve("Chicago, IL", "America/Chicago") is chicago
        for zone in ("America/Chicago", "America/New_York"):
            with pytest.raises(DestinationResolutionError) as caught:
                resolver.resolve("Chicago", zone)
            assert caught.value.code == "DESTINATION_AMBIGUOUS"


def test_conflicting_destination_ids_are_configuration_errors() -> None:
    chicago = REVIEWED_DESTINATIONS[0]
    for duplicate in (chicago, fixture_destination(chicago.destination_id)):
        with pytest.raises(ValueError, match="IDs must be unique"):
            DestinationResolver((chicago, duplicate))


def test_registry_rejects_non_iana_timezone() -> None:
    record = fixture_destination().model_dump() | {"timezone": "-05:00"}
    with pytest.raises(ValidationError, match="supported IANA timezone"):
        ReviewedDestination.model_validate(record)


def test_chicago_identity_does_not_authorize_geographic_work() -> None:
    chicago = reviewed_destination_resolver.resolve("Chicago", "America/Chicago")
    assert chicago.coverage is None
    with pytest.raises(DestinationResolutionError) as caught:
        require_reviewed_coverage(
            chicago, policy=None, as_of=datetime(2027, 1, 1, tzinfo=UTC)
        )
    assert caught.value.code == "DESTINATION_COVERAGE_UNAVAILABLE"


def test_fixture_coverage_needs_separate_fresh_clearance() -> None:
    now = datetime(2027, 1, 1, tzinfo=UTC)
    coverage = ReviewedDestinationCoverage.model_validate(
        {
            "bounds": {
                "southwest": {"latitude": 1.0, "longitude": 1.0},
                "northeast": {"latitude": 2.0, "longitude": 2.0},
            },
            "provenance": {
                "origin": "original_observation",
                "source_id": "test",
                "entity_id": "test-rectangle",
                "version": "1",
                "observed_at": now,
            },
        }
    )
    record = ReviewedDestination.model_validate(
        fixture_destination().model_dump() | {"coverage": coverage}
    )
    expiry = now + timedelta(days=1)
    grant = ReviewedUsePolicy(
        coverage.provenance.to_domain(),
        "coordinates",
        SourceAttribution("Test", "Test"),
        frozenset({"planning"}),
        expiry,
    )
    assert require_reviewed_coverage(record, policy=grant, as_of=now) is coverage
    for policy, as_of in ((None, now), (grant, expiry)):
        with pytest.raises(DestinationResolutionError) as caught:
            require_reviewed_coverage(record, policy=policy, as_of=as_of)
        assert caught.value.code == "DESTINATION_COVERAGE_UNAVAILABLE"
