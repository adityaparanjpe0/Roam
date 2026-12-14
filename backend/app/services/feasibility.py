"""Validated input boundary; independent domain validators consume its snapshot."""

import json
from datetime import date, timedelta

from pydantic import BaseModel

from app.domain import feasibility as domain
from app.domain.routing import RouteEstimate
from app.schemas.feasibility import FeasibilityEvidence, FeasibilityPolicyInput
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext
from app.services.proposal_validation import ProposalRejected, accept_proposal


def _input_values(value: object) -> object:
    """Preserve runtime values before validation, including bool in integer fields.

    A schema-driven JSON serializer can turn a bypassed True integer into 1.
    Read model storage instead; dates alone need conversion for PR #15's parser.
    Include model_copy's unknown keys so extra=forbid can reject them again.
    """
    if isinstance(value, BaseModel):
        return {key: _input_values(item) for key, item in value.__dict__.items()}
    if isinstance(value, dict):
        return {key: _input_values(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_input_values(item) for item in value]
    if isinstance(value, date):
        return value.isoformat()
    return value


def _input_json(value: BaseModel) -> str:
    return json.dumps(_input_values(value), ensure_ascii=False, allow_nan=False)


def prepare_feasibility(
    proposal: ItineraryProposalModel,
    context: PlanningContext,
    evidence: FeasibilityEvidence,
    policy: FeasibilityPolicyInput,
) -> domain.FeasibilitySnapshot | domain.InvalidFeasibilityInput:
    """Revalidate even model_construct/model_copy values; retain no mutable inputs.

    Invalid contracts are distinct from future infeasible/unverified reports.
    Reuse PR #15's exact date/reference/schema checks rather than duplicating them.
    """
    try:
        context = PlanningContext.model_validate_json(_input_json(context))
    except (ValueError, TypeError, UnicodeError):
        return domain.InvalidFeasibilityInput("INVALID_CONTEXT")
    try:
        proposal = accept_proposal(_input_json(proposal), context)
    except ProposalRejected as error:
        return domain.InvalidFeasibilityInput("INVALID_PROPOSAL", error.code)
    except (ValueError, TypeError, UnicodeError):
        return domain.InvalidFeasibilityInput("INVALID_PROPOSAL")
    try:
        evidence = FeasibilityEvidence.model_validate_json(_input_json(evidence))
    except (ValueError, TypeError, UnicodeError):
        return domain.InvalidFeasibilityInput("INVALID_EVIDENCE")
    try:
        policy = FeasibilityPolicyInput.model_validate_json(_input_json(policy))
    except (ValueError, TypeError, UnicodeError):
        return domain.InvalidFeasibilityInput("INVALID_POLICY")

    candidates = {c.candidate_id: c for c in context.candidates}
    locations = {
        c.location_id for c in evidence.candidates if c.location_id is not None
    }
    start_date = context.preferences.start_date
    first_date = start_date - timedelta(days=1) if start_date > date.min else date.min
    if (
        any(
            item.candidate_id not in candidates
            or any(
                not first_date <= hours.date <= context.preferences.end_date
                for hours in item.availability
            )
            for item in evidence.candidates
        )
        or any(
            r.origin_id not in locations or r.destination_id not in locations
            for r in evidence.routes
        )
        or any(expense.expense_id in candidates for expense in evidence.shared_expenses)
    ):
        return domain.InvalidFeasibilityInput("INVALID_EVIDENCE")

    by_id = {item.candidate_id: item for item in evidence.candidates}
    facts = []
    for candidate in sorted(context.candidates, key=lambda c: c.candidate_id):
        extra = by_id.get(candidate.candidate_id)
        # A context estimate remains estimated even when cost_source is "user".
        cost = (
            extra.cost.to_domain()
            if extra is not None and extra.cost is not None
            else domain.CostFact(
                candidate.estimated_cost_minor,
                context.preferences.currency,
                "per_person",
                "unknown" if candidate.estimated_cost_minor is None else "estimated",
                "synthetic",
            )
        )
        facts.append(
            domain.CandidateFacts(
                candidate.candidate_id, candidate.estimated_duration_minutes, cost
            )
        )
    preferences = context.preferences
    return domain.FeasibilitySnapshot(
        proposal=proposal.to_domain(),
        trip=domain.TripConstraints(
            preferences.start_date,
            preferences.end_date,
            preferences.timezone,
            preferences.traveler_count,
            preferences.budget_per_person_minor,
            preferences.currency,
            tuple(preferences.interests),
            preferences.free_text_constraints,
        ),
        candidates=tuple(facts),
        evidence=tuple(
            domain.CandidateEvidence(
                item.candidate_id,
                item.location_id,
                tuple(
                    domain.AvailabilityDay(
                        hours.date,
                        hours.status,
                        tuple(
                            domain.OpeningInterval(i.start_minute, i.end_minute)
                            for i in sorted(
                                hours.intervals,
                                key=lambda i: (i.start_minute, i.end_minute),
                            )
                        ),
                    )
                    for hours in sorted(item.availability, key=lambda h: h.date)
                ),
                item.cost.to_domain() if item.cost is not None else None,
            )
            for item in sorted(evidence.candidates, key=lambda c: c.candidate_id)
        ),
        routes=tuple(
            RouteEstimate(
                r.origin_id,
                r.destination_id,
                r.travel_mode,
                r.status,
                r.distance_meters,
                r.duration_seconds,
                r.provider,
                r.mode,
                r.traffic_aware,
                r.observed_at,
                tuple(r.warnings),
            )
            for r in sorted(
                evidence.routes,
                key=lambda r: (r.origin_id, r.destination_id, r.travel_mode),
            )
        ),
        shared_expenses=tuple(
            domain.SharedExpense(item.expense_id, item.cost.to_domain())
            for item in sorted(evidence.shared_expenses, key=lambda e: e.expense_id)
        ),
        policy=policy.to_domain(),
    )
