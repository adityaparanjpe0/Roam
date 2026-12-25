"""All coordinates, measurements, grants and sources here are fictional."""

import json
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

import pytest

from app.domain.reviewed_sources import ReviewedUsePolicy, SourceAttribution
from app.providers.reviewed_places import (
    CatalogValidation,
    PlaceSourceRecord,
    ReviewedCatalog,
    canonical_bytes,
)
from app.providers.reviewed_routes import (
    ReviewedRouteError,
    ReviewedRoutes,
    RouteKey,
    RouteLookup,
)
from app.providers.synthetic_activity_routes import estimate_synthetic_activity_route
from app.schemas.reviewed_sources import ReviewedProvenanceInput
from tests.test_reviewed_places import (
    NOW,
    OBSERVED,
    destination_fixture,
    make_review,
    provenance,
    source_row,
)


def fixture_place(entity: str, longitude: float) -> PlaceSourceRecord:
    row = source_row(entity, coordinates={"latitude": 1.5, "longitude": longitude})
    return PlaceSourceRecord.model_validate_json(json.dumps(row))


PLACES = (
    fixture_place("a", 1.51),
    fixture_place("b", 1.52),
    fixture_place("c", 1.53),
    fixture_place("same-point", 1.51),
)
A, B, C, SAME_POINT = (place.candidate_id for place in PLACES)
AB: RouteKey = (A, B, "walking")
BA: RouteKey = (B, A, "walking")
BC: RouteKey = (B, C, "walking")
AC: RouteKey = (A, C, "walking")
EXPIRES = NOW + timedelta(days=1)


@pytest.fixture
def catalog() -> ReviewedCatalog:
    destination = destination_fixture()
    rows = [row.model_dump(mode="json") for row in PLACES]
    review = make_review(destination, *rows)
    validation = CatalogValidation.prepare(destination, review, NOW)
    return validation.assemble(tuple(validation.normalize(row) for row in PLACES))


def observation(key: RouteKey = AB, seconds: int = 360) -> dict[str, object]:
    return dict(
        origin_id=key[0],
        destination_id=key[1],
        travel_mode=key[2],
        classification="observed",
        provenance=provenance("test-walk"),
        duration_seconds=seconds,
    )


def estimate() -> dict[str, object]:
    return observation(BA, 420) | {
        "classification": "engine_estimate",
        "distance_meters": 500,
        "provenance": provenance("test-extract", "osm"),
        "build": {
            "engine": "osrm",
            "engine_version": "fixture-1",
            "profile": "foot",
            "profile_version": "fixture-1",
            "extract_sha256": "a" * 64,
            "extract_at": OBSERVED,
            "built_at": NOW.isoformat(),
            "fallback": False,
            "origin_snap": {"latitude": 1.5, "longitude": 1.52},
            "destination_snap": {"latitude": 1.5, "longitude": 1.51},
        },
    }


def grant(engine: bool = False) -> ReviewedUsePolicy:
    row = estimate() if engine else observation()
    source = ReviewedProvenanceInput.model_validate_json(
        json.dumps(row["provenance"])
    ).to_domain()
    return ReviewedUsePolicy(
        source,
        "walking_leg",
        SourceAttribution("Test only", "Test only"),
        frozenset({"planning", "persist"}),
        EXPIRES,
    )


def routes(
    path: Path,
    catalog: ReviewedCatalog,
    *legs: dict[str, object],
    grants: tuple[ReviewedUsePolicy, ...] | None = None,
    changes: dict[str, str] | None = None,
) -> ReviewedRoutes:
    data = canonical_bytes(
        {
            "schema_version": "1",
            "destination_id": catalog.destination_id,
            "catalog_version": catalog.catalog_version,
            "catalog_sha256": catalog.source_sha256,
            "legs": legs,
            **(changes or {}),
        }
    )
    path.write_bytes(data)
    if grants is None:
        grants = (grant(), grant(True))
    return ReviewedRoutes(
        path,
        catalog,
        approved_sha256=sha256(data).hexdigest(),
        policies={policy.provenance: policy for policy in grants},
    )


def test_direction_classification_and_raw_seconds(
    tmp_path: Path, catalog: ReviewedCatalog
) -> None:
    table = routes(tmp_path / "table.json", catalog, observation(), estimate())
    forward = table.lookup(AB, as_of=NOW)
    reverse = table.lookup(BA, as_of=NOW)
    assert forward.status == reverse.status == "available"
    assert forward.evidence is not None and reverse.evidence is not None
    assert forward.evidence.classification == "observed"
    assert forward.evidence.duration_seconds == 360
    assert forward.evidence.distance_meters is None
    assert reverse.evidence.classification == "engine_estimate"
    assert reverse.evidence.duration_seconds == 420
    assert reverse.evidence.distance_meters == 500
    assert table.lookup(AB, as_of=NOW) == forward
    assert table.lookup(BA, as_of=NOW - timedelta(seconds=1)) == RouteLookup("invalid")


def test_no_reverse_or_composition_and_empty_table(
    tmp_path: Path, catalog: ReviewedCatalog
) -> None:
    empty = routes(tmp_path / "empty.json", catalog)
    assert empty.lookup(AB, as_of=NOW) == RouteLookup("missing")
    assert not empty.coverage([], as_of=NOW).requested
    table = routes(tmp_path / "legs.json", catalog, observation(), observation(BC))
    assert table.lookup(BA, as_of=NOW) == RouteLookup("missing")
    assert table.lookup(AC, as_of=NOW) == RouteLookup("missing")
    complete = table.coverage([AB, BC, AB], as_of=NOW)
    assert complete.available == complete.requested == {AB, BC}


def test_partial_coverage_deduplicates_and_is_order_independent(
    tmp_path: Path,
    catalog: ReviewedCatalog,
) -> None:
    grants = (grant(), replace(grant(True), fresh_until=NOW))
    legs = (observation(), estimate())
    first = routes(tmp_path / "first.json", catalog, *legs, grants=grants)
    second = routes(tmp_path / "second.json", catalog, *reversed(legs), grants=grants)
    invalid: tuple[RouteKey, ...] = (
        (A, A, "walking"),
        (A, SAME_POINT, "walking"),
        (A, B, "driving"),
        (A, "c_unlisted", "walking"),
    )
    pairs = [AB, BA, AB, AC, *invalid]
    coverage = first.coverage(pairs, as_of=NOW)
    assert coverage == second.coverage(reversed(pairs), as_of=NOW)
    assert coverage.requested == set(pairs)
    assert coverage.available == {AB}
    assert coverage.stale == {BA}
    assert coverage.missing == {AC}
    assert coverage.invalid == set(invalid)
    assert first.lookup(BA, as_of=NOW) == RouteLookup("stale")


@pytest.mark.parametrize("duration", [0, -1, True, "60", 1.5, 604801, None])
def test_invalid_durations(
    tmp_path: Path, catalog: ReviewedCatalog, duration: object
) -> None:
    with pytest.raises(ReviewedRouteError):
        routes(
            tmp_path / "bad.json",
            catalog,
            observation() | {"duration_seconds": duration},
        )


@pytest.mark.parametrize(
    "change",
    [
        {"schema_version": "2"},
        {"destination_id": "other-city"},
        {"catalog_version": "other"},
        {"catalog_sha256": "0" * 64},
    ],
)
def test_artifact_scope(
    tmp_path: Path, catalog: ReviewedCatalog, change: dict[str, str]
) -> None:
    with pytest.raises(ReviewedRouteError):
        routes(tmp_path / "bad.json", catalog, observation(), changes=change)


@pytest.mark.parametrize(
    "change",
    [
        {"origin_id": B},
        {"destination_id": SAME_POINT},
        {"origin_id": "c_unlisted"},
        {"travel_mode": "driving"},
        {"destination_id": "not-a-candidate"},
        {"distance_meters": -1},
        {"permissions": ["planning"]},
        {"classification": "engine_estimate"},
        {"provenance": provenance("x", "synthetic")},
        {"provenance": provenance("x", "osm")},
        {"classification": "synthetic"},
    ],
)
def test_invalid_or_misclassified_leg(
    tmp_path: Path,
    catalog: ReviewedCatalog,
    change: dict[str, object],
) -> None:
    with pytest.raises(ReviewedRouteError):
        routes(tmp_path / "bad.json", catalog, observation() | change)


@pytest.mark.parametrize(
    "change",
    [
        {"fallback": True},
        {"profile": "car"},
        {"extract_at": NOW.isoformat()},
        {"destination_snap": {"latitude": 1.5, "longitude": 1.52}},
    ],
)
def test_invalid_engine_build(
    tmp_path: Path,
    catalog: ReviewedCatalog,
    change: dict[str, object],
) -> None:
    row = estimate()
    build = row["build"]
    assert isinstance(build, dict)
    build.update(change)
    with pytest.raises(ReviewedRouteError):
        routes(tmp_path / "bad.json", catalog, row)


def test_duplicate_and_tampered_evidence(
    tmp_path: Path, catalog: ReviewedCatalog
) -> None:
    path = tmp_path / "duplicate.json"
    for seconds in (360, 400):
        with pytest.raises(ReviewedRouteError, match="Duplicate"):
            routes(path, catalog, observation(), observation(seconds=seconds))
    with pytest.raises(ReviewedRouteError, match="approved revision"):
        ReviewedRoutes(path, catalog, approved_sha256="0" * 64, policies={})


def test_requires_independent_grants_and_rechecks_freshness(
    tmp_path: Path,
    catalog: ReviewedCatalog,
) -> None:
    path = tmp_path / "fixture.json"
    for grants in (
        (),
        (grant(True),),
        (replace(grant(), field="coordinates"),),
        (replace(grant(), uses=frozenset({"planning"})),),
        (replace(grant(), fresh_until=None),),
    ):
        with pytest.raises(ReviewedRouteError, match="clearance"):
            routes(path, catalog, observation(), grants=grants)
    table = routes(path, catalog, observation())
    assert (
        table.lookup(AB, as_of=EXPIRES - timedelta(microseconds=1)).status
        == "available"
    )
    assert table.lookup(AB, as_of=EXPIRES) == RouteLookup("stale")
    assert table.lookup(AB, as_of=NOW - timedelta(days=30)) == RouteLookup("invalid")
    with pytest.raises(ValueError, match="aware"):
        table.lookup(AB, as_of=NOW.replace(tzinfo=None))


def test_synthetic_routes_still_use_only_their_fixtures() -> None:
    route = estimate_synthetic_activity_route(
        "synthetic:loomhouse", "synthetic:clockward", "walking"
    )
    assert route.provider == route.mode == "mock"
    assert route.duration_seconds == 240
    assert estimate_synthetic_activity_route(A, B, "walking").status == "unavailable"
