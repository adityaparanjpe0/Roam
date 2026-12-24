import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from app.providers.reviewed_destinations import ReviewedDestination
from app.providers.reviewed_places import (
    CatalogReview,
    CatalogValidation,
    CategoryMapping,
    PlaceSourceRecord,
    ReviewedCatalogError,
    canonical_bytes,
)
from app.schemas.trips import Interest
from app.services.destination_resolution import (
    DestinationResolutionError,
    DestinationResolver,
)
from app.services.reviewed_discovery import (
    InsufficientReviewedCandidates,
    discover_reviewed_candidates,
)
from tests.test_reviewed_places import (
    NOW,
    destination_fixture,
    make_review,
    provenance,
    source_row,
)
from tests.test_synthetic_discovery import snapshot_for


def catalog_fixture(
    path: Path,
    destination: ReviewedDestination,
    *rows: dict[str, object],
) -> CatalogReview:
    review = make_review(destination, *rows)
    categories = review.categories | {
        "fixture-restaurant": CategoryMapping(
            category="restaurant", interests=("food",)
        ),
        "fixture-park": CategoryMapping(category="park", interests=("outdoors",)),
    }
    review = review.model_copy(update={"categories": categories})
    validation = CatalogValidation.prepare(destination, review, NOW)
    records = tuple(
        PlaceSourceRecord.model_validate_json(json.dumps(row)) for row in rows
    )
    catalog = validation.assemble(tuple(validation.normalize(row) for row in records))
    path.write_bytes(canonical_bytes(catalog.model_dump(mode="json")))
    return review


@pytest.mark.parametrize(("days", "bound"), [(3, 18), (14, 56)])
def test_bounded_discovery_retains_validated_identity_and_provenance(
    tmp_path: Path, days: int, bound: int
) -> None:
    destination = destination_fixture()
    path = tmp_path / "fixture.json"
    review = catalog_fixture(
        path, destination, *(source_row(f"fixture-{index:02}") for index in range(60))
    )
    snapshot = replace(
        snapshot_for(days),
        destination_label="Fictional Borough",
        timezone="America/Chicago",
    )
    result = discover_reviewed_candidates(
        snapshot,
        catalog_path=path,
        review=review,
        as_of=NOW,
        resolver=DestinationResolver((destination,)),
    )
    assert (result.destination_id, result.catalog_version) == (
        "fictional-borough",
        "test-v1",
    )
    assert len(result.shortlist) == bound
    for index, selection in enumerate(result.shortlist):
        assert selection.ranking.candidate_id == selection.place.candidate_id
        assert selection.ranking.rank == index + 1
        assert selection.place.source.identity.entity_id == f"fixture-{index:02}"
        assert selection.place.source.provenance.version == "1"
        assert selection.place.source.cost is None
        assert selection.place.source.hours is None


def test_known_impossible_candidates_leave_explicit_shortage(tmp_path: Path) -> None:
    destination = destination_fixture()
    path = tmp_path / "fixture.json"
    review = catalog_fixture(
        path,
        destination,
        source_row(),
        source_row(
            "costly",
            cost={
                "amount_minor": 2000,
                "currency": "USD",
                "basis": "per_person",
                "certainty": "confirmed",
                "provenance": provenance("costly-price"),
            },
        ),
        source_row(
            "closed",
            hours={
                "provenance": provenance("closed-hours"),
                "days": [
                    {"date": day, "status": "known", "intervals": []}
                    for day in ("2027-02-28", "2027-03-01", "2027-03-02")
                ],
            },
        ),
    )
    snapshot = replace(
        snapshot_for(2),
        destination_label="Fictional Borough",
        timezone="America/Chicago",
        budget_per_person_minor=1000,
    )
    with pytest.raises(InsufficientReviewedCandidates, match="Fewer eligible"):
        discover_reviewed_candidates(
            snapshot,
            catalog_path=path,
            review=review,
            as_of=NOW,
            resolver=DestinationResolver((destination,)),
        )


def test_wrong_destination_untrusted_provenance_and_stale_coverage_fail_closed(
    tmp_path: Path,
) -> None:
    destination = destination_fixture()
    path = tmp_path / "fixture.json"
    review = catalog_fixture(path, destination, source_row())
    resolver = DestinationResolver((destination,))
    snapshot = replace(
        snapshot_for(),
        destination_label="Fictional Borough",
        timezone="America/Chicago",
    )
    other_destination = ReviewedDestination.model_validate(
        destination.model_dump()
        | {
            "destination_id": "other-city",
            "display_name": "Other City",
        }
    )
    with pytest.raises(ReviewedCatalogError, match="does not match"):
        discover_reviewed_candidates(
            replace(snapshot, destination_label="Other City"),
            catalog_path=path,
            review=review,
            as_of=NOW,
            resolver=DestinationResolver((other_destination,)),
        )
    with pytest.raises(DestinationResolutionError, match="coverage is unavailable"):
        discover_reviewed_candidates(
            snapshot,
            catalog_path=path,
            review=review,
            as_of=NOW + timedelta(days=31),
            resolver=resolver,
        )
    data = json.loads(path.read_bytes())
    data["places"][0]["source"]["provenance"]["origin"] = "google"
    path.write_bytes(canonical_bytes(data))
    with pytest.raises(ReviewedCatalogError):
        discover_reviewed_candidates(
            snapshot,
            catalog_path=path,
            review=review,
            as_of=NOW,
            resolver=resolver,
        )


def test_synthetic_demo_changes_top_pick_with_preferences(tmp_path: Path) -> None:
    """Fictional data only; not evidence about Chicago coverage or ranking."""
    destination = destination_fixture()
    path = tmp_path / "fictional.json"
    review = catalog_fixture(
        path,
        destination,
        source_row(
            "museum-free",
            name="Fixture Free Museum",
            cost={
                "amount_minor": 0,
                "currency": "USD",
                "basis": "per_person",
                "certainty": "confirmed",
                "provenance": provenance("free-museum-cost"),
            },
        ),
        source_row("museum-other", name="Fixture Other Museum"),
        source_row("cafe", name="Fixture Cafe", source_category="fixture-restaurant"),
        source_row("diner", name="Fixture Diner", source_category="fixture-restaurant"),
        source_row("park", name="Fixture Park", source_category="fixture-park"),
    )
    resolver = DestinationResolver((destination,))
    profiles: tuple[tuple[tuple[Interest, ...], str], ...] = (
        (("culture", "sightseeing"), "Fixture Free Museum"),
        (("food", "nightlife"), "Fixture Cafe"),
    )
    for tags, winner in profiles:
        snapshot = replace(
            snapshot_for(1, tags),
            destination_label="Fictional Borough",
            timezone="America/Chicago",
            budget_per_person_minor=1000,
        )
        result = discover_reviewed_candidates(
            snapshot,
            catalog_path=path,
            review=review,
            as_of=NOW,
            resolver=resolver,
        )
        assert result.shortlist[0].place.source.name == winner
        print("Synthetic profile", tags)
        for selection in result.shortlist[:5]:
            components = selection.ranking.components
            print(
                f"{selection.place.source.name}: {selection.ranking.score:.2f}; "
                f"{components}"
            )
