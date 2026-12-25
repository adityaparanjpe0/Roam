"""Shared ADR 0022 save eligibility. No persistence or user consent handling."""

from typing import get_args

from app.domain.feasibility import CheckCategory, RepairResult
from app.schemas.itineraries import WARNING_CHECK


def save_policy(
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
