"""Resolve accepted mock proposals into PR #16 input, not a feasibility verdict."""

from datetime import date, timedelta
from itertools import pairwise

from pydantic import ValidationError

from app.domain.routing import TravelMode
from app.providers.synthetic_activity_catalog import (
    SYNTHETIC_ACTIVITIES,
    SyntheticActivity,
)
from app.providers.synthetic_activity_routes import estimate_synthetic_activity_route
from app.schemas.feasibility import (
    AvailabilityDayInput,
    CandidateEvidenceInput,
    FeasibilityEvidence,
    FeasibilityPolicyInput,
)
from app.schemas.itinerary_proposals import PlanningContext
from app.schemas.routing import RouteEstimateResponse
from app.services.proposal_validation import ProposalRejected, accept_proposal
from app.services.synthetic_proposals import SyntheticProposal


class SyntheticEvidenceError(ValueError):
    """A proposal reference or trusted fixture could not be normalized."""


def _availability(
    activity: SyntheticActivity, local_date: date
) -> tuple[AvailabilityDayInput, ...]:
    if activity.daily_hours is None:
        return ()  # No date record means unknown, not a confirmed closure.
    days = (
        (local_date - timedelta(days=1), local_date)
        if local_date > date.min
        else (local_date,)
    )
    # Both dates are destination-local; PR #16 owns UTC conversion and DST checks.
    return tuple(
        AvailabilityDayInput.model_validate(
            {
                "date": day.isoformat(),
                "status": "known",
                "intervals": (activity.daily_hours,),
            }
        )
        for day in days
    )


def resolve_synthetic_evidence(generated: SyntheticProposal) -> FeasibilityEvidence:
    """Resolve every stop, then look up at most 42 unique directed local legs."""
    result = generated.generation.result
    if result.mode != "mock" or result.provider != "mock":
        raise SyntheticEvidenceError(
            "Only mock proposals can resolve synthetic evidence"
        )

    try:
        context = PlanningContext.model_validate_json(
            generated.discovery.context.model_dump_json()
        )
        proposal = accept_proposal(result.proposal.model_dump_json(), context)
        policy = FeasibilityPolicyInput.model_validate_json(
            generated.policy.model_dump_json()
        )
        shortlist = {item.candidate_id: item for item in context.candidates}
        catalog = {f"c_{item.key}": item for item in SYNTHETIC_ACTIVITIES}
        candidates: list[CandidateEvidenceInput] = []
        day_locations: list[list[str]] = []
        for day in proposal.days:
            locations: list[str] = []
            # Match valid PR #16 ordering without resolving/checking schedule times.
            for stop in sorted(
                day.activities,
                key=lambda item: (item.start_time, item.end_time, item.candidate_id),
            ):
                candidate_id = stop.candidate_id
                fixture = catalog.get(candidate_id)
                reference = generated.discovery.evidence_by_candidate_id.get(
                    candidate_id
                )
                if (
                    fixture is None
                    or reference is None
                    or reference.candidate_id != candidate_id
                    or reference.location_id != fixture.location_id
                    or shortlist[candidate_id] != fixture.to_context()
                ):
                    raise SyntheticEvidenceError(
                        "Candidate does not match the permitted catalog"
                    )
                candidates.append(
                    CandidateEvidenceInput(
                        candidate_id=candidate_id,
                        location_id=fixture.location_id,
                        availability=_availability(fixture, day.date),
                        cost=fixture.cost,
                    )
                )
                locations.append(fixture.location_id)
            day_locations.append(locations)

        routes: dict[tuple[str, str, TravelMode], RouteEstimateResponse] = {}
        for locations in day_locations:
            for origin, destination in pairwise(locations):
                key = (origin, destination, policy.travel_mode)
                if key in routes:
                    continue
                route = RouteEstimateResponse.from_domain(
                    estimate_synthetic_activity_route(*key)
                )
                if (route.origin_id, route.destination_id, route.travel_mode) != key:
                    raise SyntheticEvidenceError(
                        "Route does not match the requested leg"
                    )
                routes[key] = route
        return FeasibilityEvidence(
            candidates=tuple(candidates), routes=tuple(routes.values())
        )
    except (ValidationError, ProposalRejected):
        # Do not leak model output or catalog detail through future HTTP errors.
        raise SyntheticEvidenceError("Invalid synthetic proposal or evidence") from None
