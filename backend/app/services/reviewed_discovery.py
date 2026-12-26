"""Offline reviewed discovery, not wired into the generation coordinator."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.domain.candidate_ranking import (
    RankedCandidate,
    RankingCandidate,
    rank_candidates,
)
from app.domain.feasibility import AvailabilityDay, OpeningInterval, TripConstraints
from app.domain.places import Coordinates
from app.providers.reviewed_destinations import ReviewedDestination
from app.providers.reviewed_places import (
    CatalogReview,
    ReviewedCatalog,
    ReviewedPlace,
    load_reviewed_places,
)
from app.schemas.itinerary_proposals import MAX_CANDIDATES
from app.services.destination_resolution import (
    DestinationResolver,
    reviewed_destination_resolver,
)
from app.services.generation_snapshot import (
    SCHEDULING_POLICY_V1,
    GenerationTripSnapshot,
)


class InsufficientReviewedCandidates(ValueError):
    def __init__(self) -> None:
        super().__init__("Fewer eligible reviewed candidates than inclusive trip days")


@dataclass(frozen=True)
class ReviewedSelection:
    place: ReviewedPlace
    ranking: RankedCandidate


@dataclass(frozen=True)
class ReviewedDiscovery:
    destination_id: str
    catalog_version: str
    shortlist: tuple[ReviewedSelection, ...]
    # Server-only bindings, never part of a model projection.
    snapshot: GenerationTripSnapshot = field(repr=False)
    destination: ReviewedDestination = field(repr=False)
    catalog: ReviewedCatalog = field(repr=False)


def _ranking_input(place: ReviewedPlace) -> RankingCandidate:
    source = place.source
    availability = (
        tuple(
            AvailabilityDay(
                day.date,
                day.status,
                tuple(
                    OpeningInterval(i.start_minute, i.end_minute) for i in day.intervals
                ),
            )
            for day in source.hours.days
        )
        if source.hours is not None
        else ()
    )
    return RankingCandidate(
        place.candidate_id,
        source.identity,
        place.category,
        frozenset(place.interests),
        Coordinates(source.coordinates.latitude, source.coordinates.longitude),
        source.cost.to_domain() if source.cost is not None else None,
        availability,
    )


def discover_reviewed_candidates(
    snapshot: GenerationTripSnapshot,
    *,
    catalog_path: Path,
    review: CatalogReview,
    as_of: datetime,
    resolver: DestinationResolver = reviewed_destination_resolver,
) -> ReviewedDiscovery:
    """Return local planning values, not an inference, display or export projection."""
    destination = resolver.resolve(snapshot.destination_label, snapshot.timezone)
    catalog = load_reviewed_places(
        catalog_path, destination, review=review, as_of=as_of
    )
    trip = TripConstraints(
        snapshot.start_date,
        snapshot.end_date,
        snapshot.timezone,
        snapshot.traveler_count,
        snapshot.budget_per_person_minor,
        snapshot.currency,
        snapshot.interests,
        snapshot.free_text_constraints,
    )
    days = (trip.end_date - trip.start_date).days + 1
    ranking = rank_candidates(
        tuple(_ranking_input(place) for place in catalog.places),
        trip,
        SCHEDULING_POLICY_V1.to_domain(),
        limit=min(6 * days, MAX_CANDIDATES),
    )
    if len(ranking) < days:
        raise InsufficientReviewedCandidates
    by_id = {place.candidate_id: place for place in catalog.places}
    return ReviewedDiscovery(
        catalog.destination_id,
        catalog.catalog_version,
        tuple(ReviewedSelection(by_id[item.candidate_id], item) for item in ranking),
        snapshot,
        destination,
        catalog,
    )
