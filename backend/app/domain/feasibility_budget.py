"""Integer USD budget checks on M1 facts; no conversion or overall trip verdict."""

from dataclasses import dataclass
from typing import Literal

from app.domain.feasibility import (
    BudgetSummary,
    CostBasis,
    CostFact,
    FeasibilityIssue,
    FeasibilitySnapshot,
    IssueCode,
    IssueDetails,
)


@dataclass(frozen=True)
class BudgetCharge:
    kind: Literal["activity", "shared_expense"]
    reference_id: str
    cost: CostFact
    # None is unknown, not a free expense or a zero contribution claim.
    group_amount_minor: int | None


@dataclass(frozen=True)
class BudgetValidation:
    summary: BudgetSummary
    charges: tuple[BudgetCharge, ...]
    issues: tuple[FeasibilityIssue, ...]
    scope: Literal["selected_activities_and_explicit_shared_expenses"] = (
        "selected_activities_and_explicit_shared_expenses"
    )


def group_cost_minor(
    amount_minor: int | None, basis: CostBasis | None, travelers: int
) -> int | None:
    if amount_minor is None or basis is None:
        return None
    return amount_minor * travelers if basis == "per_person" else amount_minor


def budget_overrun(
    summary: BudgetSummary,
) -> tuple[Literal["BUDGET_EXCEEDED", "ESTIMATED_BUDGET_EXCEEDED"], int] | None:
    budget = summary.group_budget_minor
    if budget is None:
        return None
    if summary.confirmed_group_minor > budget:
        return "BUDGET_EXCEEDED", summary.confirmed_group_minor - budget
    if summary.known_group_minor > budget:
        return "ESTIMATED_BUDGET_EXCEEDED", summary.known_group_minor - budget
    return None


def _charge(
    kind: Literal["activity", "shared_expense"],
    reference_id: str,
    cost: CostFact,
    travelers: int,
) -> BudgetCharge:
    return BudgetCharge(
        kind,
        reference_id,
        cost,
        group_cost_minor(cost.amount_minor, cost.basis, travelers),
    )


def _issue(
    code: IssueCode,
    severity: Literal["error", "warning"],
    message: str,
    charges: tuple[BudgetCharge, ...],
    summary: BudgetSummary,
    excess: int | None = None,
) -> FeasibilityIssue:
    return FeasibilityIssue(
        code=code,
        category="budget",
        severity=severity,
        day=None,
        candidate_ids=tuple(c.reference_id for c in charges if c.kind == "activity"),
        message=message,
        details=IssueDetails(
            confirmed_minor=summary.confirmed_group_minor,
            estimated_minor=summary.estimated_group_minor,
            budget_minor=summary.group_budget_minor,
            expense_ids=tuple(
                c.reference_id for c in charges if c.kind == "shared_expense"
            ),
            excess_minor=excess,
        ),
    )


def validate_budget(snapshot: FeasibilitySnapshot) -> BudgetValidation:
    """Aggregate only selected effective costs and explicit shared expenses once.

    Requires an M1-prepared snapshot: strict nonnegative integer USD amounts,
    consistent certainty, unique proposal/expense IDs and disjoint ID namespaces.
    M1 already chooses sidecar overrides over context estimates. Never sum both.
    This does not establish affordability of unlisted expense categories.
    """
    selected = {
        activity.candidate_id
        for day in snapshot.proposal.days
        for activity in day.activities
    }
    travelers = snapshot.trip.traveler_count
    charges = tuple(
        sorted(
            [
                _charge("activity", c.candidate_id, c.cost, travelers)
                for c in snapshot.candidates
                if c.candidate_id in selected
            ]
            + [
                _charge("shared_expense", e.expense_id, e.cost, travelers)
                for e in snapshot.shared_expenses
            ],
            key=lambda c: (c.kind, c.reference_id),
        )
    )
    confirmed = tuple(c for c in charges if c.cost.certainty == "confirmed")
    estimated = tuple(c for c in charges if c.cost.certainty == "estimated")
    unknown = tuple(c for c in charges if c.cost.certainty == "unknown")
    confirmed_total = 0
    estimated_total = 0
    for charge in confirmed:
        assert charge.group_amount_minor is not None  # M1 cost consistency.
        confirmed_total += charge.group_amount_minor
    for charge in estimated:
        assert charge.group_amount_minor is not None
        estimated_total += charge.group_amount_minor
    budget = snapshot.trip.budget_per_person_minor
    summary = BudgetSummary(
        snapshot.trip.currency,
        budget * travelers if budget is not None else None,
        confirmed_total,
        estimated_total,
        len(unknown),
    )
    issues: list[FeasibilityIssue] = []
    overrun = budget_overrun(summary)
    if summary.group_budget_minor is None:
        issues.append(
            _issue(
                "BUDGET_UNKNOWN",
                "warning",
                "No numeric budget was supplied.",
                (),
                summary,
            )
        )
    elif overrun is not None and overrun[0] == "BUDGET_EXCEEDED":
        issues.append(
            _issue(
                "BUDGET_EXCEEDED",
                "error",
                "Confirmed synthetic costs alone exceed the supplied budget."
                if snapshot.schema_version == "1"
                else "Confirmed costs alone exceed the supplied budget.",
                tuple(
                    c
                    for c in confirmed
                    if c.group_amount_minor is not None and c.group_amount_minor > 0
                ),
                summary,
                overrun[1],
            )
        )
    elif overrun is not None:
        issues.append(
            _issue(
                "ESTIMATED_BUDGET_EXCEEDED",
                "error",
                "Known costs including estimates exceed the planning budget.",
                tuple(
                    c
                    for c in charges
                    if c.group_amount_minor is not None and c.group_amount_minor > 0
                ),
                summary,
                overrun[1],
            )
        )
    if unknown:
        issues.append(
            _issue(
                "COST_UNKNOWN",
                "warning",
                "Unknown costs prevent full affordability verification.",
                unknown,
                summary,
            )
        )
    if estimated:
        issues.append(
            _issue(
                "COST_ESTIMATED",
                "warning",
                "Estimated costs are not confirmed expenses.",
                estimated,
                summary,
            )
        )
    return BudgetValidation(summary, charges, tuple(issues))
