import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.providers.reviewed_destinations import ReviewedDestination
from app.providers.reviewed_places import (
    CatalogReview,
    CatalogValidation,
    PlaceSourceRecord,
    ReviewedCatalogError,
    canonical_bytes,
    load_reviewed_places,
    source_fingerprint,
)
from app.services.destination_resolution import DestinationResolutionError

NOW = datetime(2027, 1, 1, tzinfo=UTC)
OBSERVED = "2026-12-24T15:00:00Z"


def provenance(entity: str, origin: str = "original_observation") -> dict[str, str]:
    return dict(
        origin=origin,
        source_id="test-fixture",
        entity_id=entity,
        version="1",
        observed_at=OBSERVED,
    )


def destination_fixture(
    destination_id: str = "fictional-borough",
) -> ReviewedDestination:
    return ReviewedDestination.model_validate_json(
        json.dumps(
            {
                "destination_id": destination_id,
                "display_name": "Fictional Borough",
                "country_code": "US",
                "region": "Test region",
                "aliases": [],
                "timezone": "America/Chicago",
                "registry_version": "1",
                "decision_reference": "Synthetic test fixture",
                "coverage": {
                    "provenance": provenance(destination_id + "-bounds"),
                    "bounds": {
                        "southwest": {"latitude": 1.0, "longitude": 1.0},
                        "northeast": {"latitude": 2.0, "longitude": 2.0},
                    },
                },
            }
        )
    )


def source_row(entity: str = "fixture-01", **changes: object) -> dict[str, object]:
    return {
        "destination_id": "fictional-borough",
        "name": f"  Fictional   Museum {entity} ",
        "source_category": "fixture-museum",
        "coordinates": {"latitude": 1.5, "longitude": 1.5},
        "provenance": provenance(entity),
        **changes,
    }


def make_review(
    destination: ReviewedDestination, *rows: dict[str, object]
) -> CatalogReview:
    records = tuple(
        PlaceSourceRecord.model_validate_json(json.dumps(row)) for row in rows
    )
    grants: dict[object, dict[str, object]] = {}
    for record in records:
        for field, evidence in record.field_provenance().items():
            grants[(evidence, field)] = review_grant(
                {
                    "origin": evidence.identity.origin,
                    "source_id": evidence.identity.source_id,
                    "entity_id": evidence.identity.entity_id,
                    "version": evidence.version,
                    "observed_at": evidence.observed_at.isoformat(),
                },
                field,
            )
    assert destination.coverage is not None
    return CatalogReview.model_validate_json(
        json.dumps(
            {
                "destination_id": destination.destination_id,
                "registry_version": destination.registry_version,
                "catalog_version": "test-v1",
                "source_sha256": source_fingerprint(records),
                "mapping_version": "1",
                "categories": {
                    "fixture-museum": {"category": "museum", "interests": ["culture"]},
                },
                "grants": [
                    review_grant(
                        destination.coverage.provenance.model_dump(mode="json"),
                        "coordinates",
                    ),
                    *grants.values(),
                ],
            }
        )
    )


def review_grant(source: dict[str, object], field: str) -> dict[str, object]:
    return {
        "provenance": source,
        "fields": [field],
        "uses": ["planning", "persist"],
        "fresh_until": "2027-02-01T00:00:00Z",
        "credit": "Synthetic fixture",
        "license_reference": "Not a real-world claim",
        "source_url": "https://example.test/fixture",
    }


def test_load_preserves_sourced_zero_estimates_and_opening_hours(
    tmp_path: Path,
) -> None:
    destination = destination_fixture()
    row = source_row(
        cost=dict(
            amount_minor=0,
            currency="USD",
            basis="per_person",
            certainty="confirmed",
            provenance=provenance("cost"),
        ),
        visit_duration=dict(
            minutes=60, provenance=provenance("visit", "application_estimate")
        ),
        hours=dict(
            provenance=provenance("hours"),
            days=[
                dict(date="2027-01-02", status="known", intervals=[]),
            ],
        ),
    )
    review = make_review(destination, row)
    validation = CatalogValidation.prepare(destination, review, NOW)
    catalog = validation.assemble(
        (validation.normalize(PlaceSourceRecord.model_validate_json(json.dumps(row))),)
    )
    path = tmp_path / "catalog.json"
    path.write_bytes(canonical_bytes(catalog.model_dump(mode="json")))
    place = load_reviewed_places(path, destination, review=review, as_of=NOW).places[0]
    assert place.category == "museum" and place.interests == ("culture",)
    assert place.source.name == "Fictional Museum fixture-01"
    assert place.source.cost is not None and place.source.cost.amount_minor == 0
    assert (
        place.source.visit_duration is not None
        and place.source.visit_duration.minutes == 60
    )
    assert place.source.hours is not None and place.source.hours.days[0].intervals == ()


@pytest.mark.parametrize(
    "change",
    ["schema_version", "catalog_version", "destination_id", "candidate_id", "name"],
)
def test_loader_rejects_incompatible_or_mutated_catalog(
    tmp_path: Path, change: str
) -> None:
    destination = destination_fixture()
    row = source_row()
    review = make_review(destination, row)
    validator = CatalogValidation.prepare(destination, review, NOW)
    place = validator.normalize(PlaceSourceRecord.model_validate_json(json.dumps(row)))
    data = validator.assemble((place,)).model_dump(mode="json")
    if change == "candidate_id":
        data["places"][0]["candidate_id"] = "c_forged01"
    elif change == "name":
        data["places"][0]["source"]["name"] = "Unapproved replacement"
    else:
        data[change] = "2"
    path = tmp_path / "tampered.json"
    path.write_bytes(canonical_bytes(data))
    with pytest.raises(ReviewedCatalogError):
        load_reviewed_places(path, destination, review=review, as_of=NOW)


def test_expired_coverage_grant_blocks_loading(tmp_path: Path) -> None:
    destination = destination_fixture()
    row = source_row()
    review = make_review(destination, row)
    validator = CatalogValidation.prepare(destination, review, NOW)
    place = validator.normalize(PlaceSourceRecord.model_validate_json(json.dumps(row)))
    path = tmp_path / "catalog.json"
    path.write_bytes(
        canonical_bytes(validator.assemble((place,)).model_dump(mode="json"))
    )
    with pytest.raises(DestinationResolutionError, match="coverage is unavailable"):
        load_reviewed_places(
            path, destination, review=review, as_of=NOW + timedelta(days=31)
        )
