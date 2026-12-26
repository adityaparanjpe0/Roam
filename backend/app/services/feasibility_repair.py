"""Validated repair boundary and full revalidation; no persistence or LLM calls."""

from collections.abc import Callable
from typing import Literal

from pydantic import ValidationError

from app.domain.feasibility import (
    FeasibilityReport,
    FeasibilitySnapshot,
    InvalidFeasibilityInput,
    RepairResult,
)
from app.domain.feasibility_repair import forward_shift, preserves_repair_invariants
from app.schemas.feasibility import FeasibilityEvidence, FeasibilityPolicyInput
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext
from app.services.feasibility import prepare_feasibility, validate_feasibility


def repair_schedule(
    proposal: ItineraryProposalModel,
    context: PlanningContext,
    evidence: FeasibilityEvidence,
    policy: FeasibilityPolicyInput,
    *,
    fixed_candidate_ids: frozenset[str] = frozenset(),
) -> RepairResult | InvalidFeasibilityInput:
    """At most one greedy pass and two unified validation runs, all offline."""
    snapshot = prepare_feasibility(proposal, context, evidence, policy)
    if isinstance(snapshot, InvalidFeasibilityInput):
        return snapshot
    return repair_prepared(
        snapshot,
        proposal,
        lambda item: validate_feasibility(item, context, evidence, policy),
        fixed_candidate_ids=fixed_candidate_ids,
    )


def repair_prepared(
    snapshot: FeasibilitySnapshot,
    proposal: ItineraryProposalModel,
    validate: Callable[
        [ItineraryProposalModel], FeasibilityReport | InvalidFeasibilityInput
    ],
    *,
    fixed_candidate_ids: frozenset[str],
) -> RepairResult | InvalidFeasibilityInput:
    """Share one bounded shift and preservation guard across trusted adapters."""
    ids = {a.candidate_id for day in snapshot.proposal.days for a in day.activities}
    if not isinstance(fixed_candidate_ids, frozenset) or not fixed_candidate_ids <= ids:
        return InvalidFeasibilityInput("INVALID_REPAIR_CONSTRAINTS")
    original = validate(proposal)
    if isinstance(original, InvalidFeasibilityInput):
        return original
    if original.status != "INFEASIBLE":
        outcome: Literal["ALREADY_FEASIBLE", "UNVERIFIED"] = (
            "ALREADY_FEASIBLE" if original.status == "FEASIBLE" else "UNVERIFIED"
        )
        return RepairResult(outcome, original, snapshot.proposal, original, (), None)
    if not original.repair_eligible:
        return RepairResult("FAILED", original, None, None, (), "NO_SUPPORTED_REPAIR")
    draft = forward_shift(snapshot, fixed_candidate_ids)
    if draft.proposal is None:
        return RepairResult(
            "FAILED",
            original,
            None,
            None,
            (),
            draft.failure_code,
            attempted_changes=draft.changes,
            blocked_candidate_id=draft.blocked_candidate_id,
            activities_considered=draft.activities_considered,
            windows_considered=draft.windows_considered,
        )
    try:
        candidate = ItineraryProposalModel.model_validate(
            {
                "days": [
                    {
                        "date": day.date.isoformat(),
                        "activities": [
                            {
                                "candidate_id": a.candidate_id,
                                "start_time": a.start_time,
                                "end_time": a.end_time,
                            }
                            for a in day.activities
                        ],
                    }
                    for day in draft.proposal.days
                ]
            }
        )
    except ValidationError:
        candidate = None
    final = None
    if candidate is not None and preserves_repair_invariants(
        snapshot, candidate.to_domain(), fixed_candidate_ids
    ):
        final = validate(candidate)
    if (
        candidate is None
        or final is None
        or isinstance(final, InvalidFeasibilityInput)
        or final.status == "INFEASIBLE"
    ):
        return RepairResult(
            "FAILED",
            original,
            None,
            final if not isinstance(final, InvalidFeasibilityInput) else None,
            (),
            "REVALIDATION_FAILED",
            attempted_changes=draft.changes,
            activities_considered=draft.activities_considered,
            windows_considered=draft.windows_considered,
        )
    return RepairResult(
        "REPAIRED" if final.status == "FEASIBLE" else "UNVERIFIED",
        original,
        candidate.to_domain(),
        final,
        draft.changes,
        None,
        activities_considered=draft.activities_considered,
        windows_considered=draft.windows_considered,
    )
