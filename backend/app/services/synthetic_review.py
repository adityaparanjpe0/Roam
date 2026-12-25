"""Offline feasibility review and ADR 0022 save eligibility, not acceptance."""

from dataclasses import dataclass
from typing import Literal

from app.domain.feasibility import InvalidFeasibilityInput, RepairResult
from app.schemas.feasibility import FeasibilityEvidence
from app.schemas.itinerary_proposals import ItineraryProposalModel
from app.services.feasibility_repair import repair_schedule
from app.services.itinerary_review import save_policy as _save_policy
from app.services.synthetic_proposals import SyntheticProposal


@dataclass(frozen=True, slots=True)
class SyntheticReview:
    original_proposal: ItineraryProposalModel
    repair: RepairResult
    save_eligible: bool
    acknowledgement_required: bool
    data_mode: Literal["synthetic"] = "synthetic"
    model_mode: Literal["mock"] = "mock"


def review_synthetic_proposal(
    generated: SyntheticProposal,
    evidence: FeasibilityEvidence,
    *,
    fixed_candidate_ids: frozenset[str] = frozenset(),
) -> SyntheticReview | InvalidFeasibilityInput:
    """Use resolved evidence once, retaining the original and any repair diagnostics."""
    result = generated.generation.result
    if (
        result.mode != "mock"
        or result.provider != "mock"
        or result.model is not None
        or result.feasibility != "not_checked"
    ):
        return InvalidFeasibilityInput("INVALID_PROPOSAL")
    context = generated.discovery.context
    repair = repair_schedule(
        result.proposal,
        context,
        evidence,
        generated.policy,
        fixed_candidate_ids=fixed_candidate_ids,
    )
    if isinstance(repair, InvalidFeasibilityInput):
        return repair
    save_eligible, acknowledgement_required = _save_policy(
        repair,
        preferences_applicable=context.preferences.free_text_constraints is not None,
    )
    return SyntheticReview(
        original_proposal=result.proposal,
        repair=repair,
        save_eligible=save_eligible,
        acknowledgement_required=acknowledgement_required,
    )
