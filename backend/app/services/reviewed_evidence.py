"""Server-only reviewed evidence boundary. No inference, storage or provider I/O."""

from dataclasses import dataclass, replace
from datetime import datetime
from itertools import pairwise

from app.domain import feasibility as domain
from app.domain.reviewed_sources import ReviewedUsePolicy, require_reviewed_use
from app.providers.reviewed_places import (
    CatalogReview,
    CatalogValidation,
    ReviewedCatalog,
    ReviewedPlace,
)
from app.providers.reviewed_routes import ReviewedRoutes, ReviewedWalkingLeg, RouteKey
from app.schemas.itinerary_proposals import MAX_CANDIDATES, ItineraryProposalModel
from app.services.feasibility import _input_json, evaluate_snapshot
from app.services.feasibility_repair import repair_prepared
from app.services.generation_snapshot import (
    SCHEDULING_POLICY_V1,
    GenerationTripSnapshot,
)
from app.services.proposal_validation import ProposalRejected, check_proposal_references
from app.services.reviewed_discovery import ReviewedDiscovery, _ranking_input


class ReviewedEvidenceError(ValueError):
    """Safe rejection without source text or model output."""


@dataclass(frozen=True, slots=True, repr=False)
class ReviewedEvidence:
    """Immutable evaluation inputs and their private, source-specific sidecar."""

    destination_id: str
    catalog_version: str
    catalog_sha256: str
    trip: GenerationTripSnapshot
    as_of: datetime
    places: tuple[ReviewedPlace, ...]
    legs: tuple[ReviewedWalkingLeg, ...]
    policies: tuple[ReviewedUsePolicy, ...]
    proposal: ItineraryProposalModel
    snapshot: domain.FeasibilitySnapshot


def checked_reviewed_places(
    trip: GenerationTripSnapshot,
    discovery: ReviewedDiscovery,
    review: CatalogReview,
    as_of: datetime,
) -> tuple[dict[str, ReviewedPlace], CatalogValidation]:
    if not isinstance(discovery, ReviewedDiscovery) or discovery.snapshot != trip:
        raise ReviewedEvidenceError("Mismatched reviewed trip context")
    destination = discovery.destination
    if (
        destination.destination_id != discovery.destination_id
        or destination.timezone != trip.timezone
        or discovery.catalog_version != review.catalog_version
        or not 1 <= len(discovery.shortlist) <= MAX_CANDIDATES
    ):
        raise ReviewedEvidenceError("Mismatched reviewed discovery")
    validation = CatalogValidation.prepare(destination, review, as_of)
    # Recheck the source fingerprint, not just caller-supplied IDs or provenance.
    catalog = ReviewedCatalog.model_validate_json(_input_json(discovery.catalog))
    if validation.assemble(catalog.places) != catalog:
        raise ReviewedEvidenceError("Mismatched catalog revision")
    catalog_places = {place.candidate_id: place for place in catalog.places}
    shortlist: dict[str, ReviewedPlace] = {}
    for selection in discovery.shortlist:
        key = selection.ranking.candidate_id
        place = catalog_places.get(key)
        if (
            place is None
            or key in shortlist
            or selection.place != place
            or validation.normalize(place.source) != place
        ):
            raise ReviewedEvidenceError("Untrusted reviewed candidate")
        shortlist[key] = place
    return shortlist, validation


def _required_keys(proposal: ItineraryProposalModel) -> tuple[RouteKey, ...]:
    keys: dict[RouteKey, None] = {}
    for day in proposal.days:
        ordered = sorted(
            day.activities, key=lambda a: (a.start_time, a.end_time, a.candidate_id)
        )
        for origin, destination in pairwise(ordered):
            keys[(origin.candidate_id, destination.candidate_id, "walking")] = None
    return tuple(keys)


def resolve_reviewed_evidence(
    proposal: ItineraryProposalModel,
    trip: GenerationTripSnapshot,
    discovery: ReviewedDiscovery,
    *,
    review: CatalogReview,
    routes: ReviewedRoutes | None,
    as_of: datetime,
    measurements: dict[str, int | str] | None = None,
) -> ReviewedEvidence:
    """Resolve only selected stops and same-day legs at one explicit instant.

    A missing leg stays absent for ROUTE_UNVERIFIED (not waivable). A stale,
    malformed or unauthorized record invalidates the input, not the schedule.
    """
    try:
        trip.to_proposal_preferences()
        shortlist, validation = checked_reviewed_places(trip, discovery, review, as_of)
        proposal = ItineraryProposalModel.model_validate_json(_input_json(proposal))
        check_proposal_references(
            proposal, trip.start_date, trip.end_date, set(shortlist)
        )
        if routes is not None and (
            not isinstance(routes, ReviewedRoutes)
            or not routes.matches_catalog(discovery.catalog)
        ):
            raise ReviewedEvidenceError("Mismatched walking catalog")
        places = tuple(
            shortlist[activity.candidate_id]
            for day in proposal.days
            for activity in day.activities
        )
        facts: list[domain.CandidateFacts] = []
        evidence: list[domain.CandidateEvidence] = []
        coverage = validation.destination.coverage
        assert coverage is not None  # CatalogValidation has already required it.
        policies = [
            validation.policies[(coverage.provenance.to_domain(), "coordinates")]
        ]
        for place in places:
            source = place.source
            resolved = _ranking_input(place)
            cost = resolved.cost
            amount = domain.CostFact(
                cost.amount_minor if cost else None,
                trip.currency,
                cost.basis if cost else "per_person",
                cost.certainty if cost else "unknown",
                "reviewed",
            )
            duration = source.visit_duration.minutes if source.visit_duration else None
            facts.append(domain.CandidateFacts(place.candidate_id, duration, amount))
            evidence.append(
                domain.CandidateEvidence(
                    place.candidate_id,
                    place.candidate_id,
                    resolved.availability,
                    amount,
                )
            )
            policies.extend(
                validation.policies[(provenance, field)]
                for field, provenance in source.field_provenance().items()
            )

        legs: list[ReviewedWalkingLeg] = []
        required = _required_keys(proposal)
        if measurements is not None:
            measurements["required_legs"] = len(required)
        for index, key in enumerate(required, start=1):
            if routes is None:
                continue
            if measurements is not None:
                measurements["route_lookups"] = index
            result = routes.lookup(key, as_of=as_of)
            if result.status == "missing" and result.evidence is None:
                continue
            leg = result.evidence
            if (
                result.status != "available"
                or not isinstance(leg, ReviewedWalkingLeg)
                or leg.key != key
            ):
                raise ReviewedEvidenceError(
                    "Invalid or stale directed walking evidence"
                )
            policy = routes.policy_for(leg)
            require_reviewed_use(
                leg.provenance.to_domain(),
                "walking_leg",
                "planning",
                policy=policy,
                as_of=as_of,
            )
            policies.append(policy)
            legs.append(leg)
        if measurements is not None:
            measurements["available_legs"] = len(legs)
    except ReviewedEvidenceError:
        raise
    except (ValueError, TypeError, PermissionError, ProposalRejected, KeyError):
        raise ReviewedEvidenceError("Invalid reviewed proposal or evidence") from None

    snapshot = domain.FeasibilitySnapshot(
        proposal=proposal.to_domain(),
        trip=domain.TripConstraints(
            trip.start_date,
            trip.end_date,
            trip.timezone,
            trip.traveler_count,
            trip.budget_per_person_minor,
            trip.currency,
            trip.interests,
            trip.free_text_constraints,
        ),
        candidates=tuple(facts),
        evidence=tuple(evidence),
        routes=tuple(
            domain.ReviewedTravel(
                leg.origin_id,
                leg.destination_id,
                leg.duration_seconds,
                leg.classification,
            )
            for leg in legs
        ),
        shared_expenses=(),
        policy=SCHEDULING_POLICY_V1.to_domain(),
        schema_version="reviewed-v1",
    )
    return ReviewedEvidence(
        discovery.destination_id,
        discovery.catalog_version,
        discovery.catalog.source_sha256,
        trip,
        as_of,
        places,
        tuple(legs),
        tuple(policies),
        proposal,
        snapshot,
    )


def repair_reviewed_schedule(
    evidence: ReviewedEvidence, *, fixed_candidate_ids: frozenset[str] = frozenset()
) -> domain.RepairResult | domain.InvalidFeasibilityInput:
    """Revalidate a shift using the same immutable facts, never obsolete adjacency."""
    snapshot = evidence.snapshot
    proposal = evidence.proposal
    if (
        snapshot.schema_version != "reviewed-v1"
        or snapshot.proposal != proposal.to_domain()
    ):
        return domain.InvalidFeasibilityInput("INVALID_EVIDENCE")
    required = _required_keys(proposal)

    def validate(
        item: ItineraryProposalModel,
    ) -> domain.FeasibilityReport | domain.InvalidFeasibilityInput:
        if _required_keys(item) != required:
            return domain.InvalidFeasibilityInput("INVALID_EVIDENCE")
        return evaluate_snapshot(replace(snapshot, proposal=item.to_domain()))

    return repair_prepared(
        snapshot, proposal, validate, fixed_candidate_ids=fixed_candidate_ids
    )
