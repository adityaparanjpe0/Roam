"""Offline feasibility review and ADR 0022 save eligibility, not acceptance."""

from dataclasses import dataclass
from typing import Literal, get_args

from app.domain.feasibility import CheckCategory, InvalidFeasibilityInput, RepairResult
from app.schemas.feasibility import FeasibilityEvidence
from app.schemas.itineraries import WARNING_CHECK
from app.schemas.itinerary_proposals import ItineraryProposalModel
from app.services.feasibility_repair import repair_schedule
from app.services.synthetic_proposals import SyntheticProposal


@dataclass(frozen=True, slots=True)
class SyntheticReview:
    original_proposal: ItineraryProposalModel
    repair: RepairResult
    save_eligible: bool
    acknowledgement_required: bool
    data_mode: Literal["synthetic"] = "synthetic"
    model_mode: Literal["mock"] = "mock"


def _save_policy(
    repair: RepairResult, *, preferences_applicable: bool
) -> tuple[bool, bool]:
    """Return the M2 eligibility flags for the delivered proposal and report."""
    proposal, report = repair.repaired_proposal, repair.final_report
    if (
        repair.outcome == "FAILED"
        or proposal is None
        or report is None
        or report.status == "INFEASIBLE"
        or any(issue.severity == "error" for issue in report.issues)
    ):
        return False, False

    coverage = {check.category: check.status for check in report.coverage}
    if (
        coverage.keys() != set(get_args(CheckCategory))
        or len(coverage) != len(report.coverage)
        or "failed" in coverage.values()
    ):
        return False, False

    # Only a plan with no same-day pair may skip overlap and travel checks.
    not_applicable: set[CheckCategory] = set()
    if not any(len(day.activities) > 1 for day in proposal.days):
        not_applicable.update(("travel", "overlap"))
    if not preferences_applicable:
        not_applicable.add("preferences")
    if {
        category for category, status in coverage.items() if status == "not_applicable"
    } != not_applicable:
        return False, False

    gaps = {category for category, status in coverage.items() if status == "unverified"}
    if gaps.intersection(("temporal", "overlap", "travel")):
        return False, False
    if report.status == "FEASIBLE":
        eligible = (
            not gaps
            and not report.issues
            and repair.outcome
            in (
                "ALREADY_FEASIBLE",
                "REPAIRED",
            )
        )
        return eligible, False

    if report.status != "UNVERIFIED" or repair.outcome != "UNVERIFIED":
        return False, False
    warning_categories: set[CheckCategory] = set()
    for issue in report.issues:
        category = WARNING_CHECK.get(issue.code)
        if (
            issue.severity != "warning"
            or category is None
            or category != issue.category
        ):
            return False, False
        warning_categories.add(category)
    eligible = bool(gaps) and gaps == warning_categories
    return eligible, eligible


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
