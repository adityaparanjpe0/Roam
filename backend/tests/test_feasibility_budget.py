"""Synthetic integer money through M1; no network, database or currency services."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from random import Random

import pytest

from app.domain.feasibility import FeasibilitySnapshot, InvalidFeasibilityInput
from app.domain.feasibility_budget import validate_budget
from app.schemas.feasibility import FeasibilityEvidence
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext
from app.services.feasibility import prepare_feasibility
from tests.feasibility_fixtures import cost_data, feasibility_inputs
from tests.test_proposal_contracts import context_data


def budget_inputs(
    costs: list[dict[str, object] | None],
    *,
    shared: list[dict[str, object]] | None = None,
    travelers: int = 1,
    budget: int | None = 1000,
    unselected: int = 0,
    context_estimate: int | None = None,
):
    raw = context_data(1, len(costs) + unselected)
    raw["preferences"].update(traveler_count=travelers, budget_per_person_minor=budget)
    if context_estimate is not None:
        raw["candidates"][0].update(
            estimated_cost_minor=context_estimate, cost_source="synthetic"
        )
    context = PlanningContext.model_validate(raw)
    proposal = ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": "2027-03-01",
                    "activities": [
                        {
                            "candidate_id": f"c_{index:08x}",
                            "start_time": f"{9 + index:02}:00",
                            "end_time": f"{10 + index:02}:00",
                        }
                        for index in range(len(costs))
                    ],
                }
            ]
        }
    )
    evidence = FeasibilityEvidence.model_validate(
        {
            "candidates": [
                {"candidate_id": f"c_{index:08x}", "cost": cost}
                for index, cost in enumerate(costs)
                if cost is not None
            ],
            "shared_expenses": shared or [],
        }
    )
    return proposal, context, evidence, feasibility_inputs()[3]


def budget_snapshot(costs, **kwargs) -> FeasibilitySnapshot:
    snapshot = prepare_feasibility(*budget_inputs(costs, **kwargs))
    assert isinstance(snapshot, FeasibilitySnapshot)
    return snapshot


def fact(
    amount: int | None, certainty: str = "confirmed", basis: str = "per_person"
) -> dict[str, object]:
    return cost_data(amount_minor=amount, certainty=certainty, basis=basis)


def shared_expense(
    expense_id: str, amount: int | None, certainty: str = "confirmed"
) -> dict[str, object]:
    return {"expense_id": expense_id, "cost": fact(amount, certainty, "group")}


@pytest.mark.parametrize(
    "amount,error,excess",
    [(999, None, None), (1000, None, None), (1001, "BUDGET_EXCEEDED", 1)],
)
def test_confirmed_below_equal_and_one_cent_above_budget(amount, error, excess) -> None:
    result = validate_budget(budget_snapshot([fact(amount)]))
    assert result.summary.group_budget_minor == 1000
    assert result.summary.confirmed_group_minor == amount
    assert (
        result.summary.estimated_group_minor == result.summary.unknown_cost_count == 0
    )
    if error:
        (issue,) = result.issues
        assert issue.code == error and issue.severity == "error"
        assert issue.category == "budget" and issue.day is None
        assert issue.candidate_ids == ("c_00000000",)
        assert issue.details.confirmed_minor == amount
        assert (
            issue.details.budget_minor == 1000 and issue.details.excess_minor == excess
        )
    else:
        assert result.issues == ()


@pytest.mark.parametrize("travelers", [1, 2, 3, 20])
def test_per_person_and_group_expenses_with_different_party_sizes(travelers) -> None:
    result = validate_budget(
        budget_snapshot(
            [fact(100), fact(200, basis="group")],
            shared=[shared_expense("group:taxi", 301)],
            travelers=travelers,
        )
    )
    assert result.summary.group_budget_minor == 1000 * travelers
    assert result.summary.confirmed_group_minor == 100 * travelers + 200 + 301
    assert [c.group_amount_minor for c in result.charges] == [100 * travelers, 200, 301]


@pytest.mark.parametrize("amount,exceeded", [(999, False), (1000, False), (1001, True)])
def test_estimates_have_separate_warning_and_violation_code(amount, exceeded) -> None:
    result = validate_budget(budget_snapshot([fact(amount, "estimated")]))
    assert result.summary.confirmed_group_minor == 0
    assert result.summary.estimated_group_minor == amount
    assert [i.code for i in result.issues] == (
        ["ESTIMATED_BUDGET_EXCEEDED"] if exceeded else []
    ) + ["COST_ESTIMATED"]
    assert all(i.code != "BUDGET_EXCEEDED" for i in result.issues)


def test_confirmed_subtotal_precedence_avoids_duplicate_estimated_violation() -> None:
    result = validate_budget(
        budget_snapshot([fact(1001), fact(500, "estimated"), fact(None, "unknown")])
    )
    assert [issue.code for issue in result.issues] == [
        "BUDGET_EXCEEDED",
        "COST_UNKNOWN",
        "COST_ESTIMATED",
    ]
    assert result.issues[0].details.excess_minor == 1
    assert result.issues[0].candidate_ids == ("c_00000000",)
    assert result.summary.known_group_minor == 1501
    assert result.summary.unknown_cost_count == 1


def test_combined_known_costs_can_exceed_budget_only_with_estimate_qualification() -> (
    None
):
    result = validate_budget(budget_snapshot([fact(900), fact(101, "estimated"), None]))
    assert [i.code for i in result.issues] == [
        "ESTIMATED_BUDGET_EXCEEDED",
        "COST_UNKNOWN",
        "COST_ESTIMATED",
    ]
    assert result.issues[0].details.confirmed_minor == 900
    assert result.issues[0].details.estimated_minor == 101
    assert result.issues[0].details.excess_minor == 1


@pytest.mark.parametrize(
    "costs,unknown_count,known",
    [
        ([None], 1, 0),
        ([fact(None, "unknown"), None], 2, 0),
        ([fact(500), None], 1, 500),
    ],
)
def test_unknowns_are_not_zero_or_affordability_pass(
    costs, unknown_count, known
) -> None:
    result = validate_budget(budget_snapshot(costs))
    assert result.summary.unknown_cost_count == unknown_count
    assert result.summary.known_group_minor == known
    assert sum(c.group_amount_minor is None for c in result.charges) == unknown_count
    assert [i.code for i in result.issues] == ["COST_UNKNOWN"]


def test_unknown_shared_expense_is_located_separately_from_activity_ids() -> None:
    result = validate_budget(
        budget_snapshot(
            [fact(100)], shared=[shared_expense("group:hotel", None, "unknown")]
        )
    )
    assert result.summary.confirmed_group_minor == 100
    assert result.summary.unknown_cost_count == 1
    (issue,) = result.issues
    assert issue.code == "COST_UNKNOWN" and issue.candidate_ids == ()
    assert issue.details.expense_ids == ("group:hotel",)


def test_shared_cost_can_independently_exceed_the_group_budget() -> None:
    result = validate_budget(
        budget_snapshot(
            [fact(0)], travelers=3, shared=[shared_expense("group:hotel", 3001)]
        )
    )
    (issue,) = result.issues
    assert issue.code == "BUDGET_EXCEEDED"
    assert issue.details.budget_minor == 3000 and issue.details.excess_minor == 1
    assert issue.details.expense_ids == ("group:hotel",)
    assert issue.candidate_ids == ()  # A known-free activity is not a contributor.


def test_missing_budget_preserves_totals_and_all_uncertainty() -> None:
    result = validate_budget(
        budget_snapshot([fact(5000), fact(10, "estimated"), None], budget=None)
    )
    assert result.summary.group_budget_minor is None
    assert result.summary.known_group_minor == 5010
    assert [i.code for i in result.issues] == [
        "BUDGET_UNKNOWN",
        "COST_UNKNOWN",
        "COST_ESTIMATED",
    ]


@pytest.mark.parametrize(
    "certainty,codes", [("confirmed", []), ("estimated", ["COST_ESTIMATED"])]
)
def test_known_zero_keeps_its_certainty(certainty, codes) -> None:
    result = validate_budget(budget_snapshot([fact(0, certainty)], budget=1))
    assert result.charges[0].group_amount_minor == 0
    assert result.summary.unknown_cost_count == 0
    assert [i.code for i in result.issues] == codes


def test_group_pennies_are_neither_divided_nor_rounded_away() -> None:
    result = validate_budget(
        budget_snapshot(
            [fact(0)], travelers=3, budget=1, shared=[shared_expense("group:fee", 3)]
        )
    )
    assert (
        result.summary.confirmed_group_minor == result.summary.group_budget_minor == 3
    )
    assert result.issues == ()
    result = validate_budget(
        budget_snapshot(
            [fact(0)], travelers=3, budget=1, shared=[shared_expense("group:fee", 4)]
        )
    )
    assert result.issues[0].details.excess_minor == 1


def test_large_valid_inputs_do_not_overflow_32_bit_totals() -> None:
    result = validate_budget(
        budget_snapshot(
            [fact(100_000_000), fact(100_000_000)], travelers=20, budget=100_000_000
        )
    )
    assert result.summary.confirmed_group_minor == 4_000_000_000
    assert result.issues[0].details.excess_minor == 2_000_000_000


def test_effective_override_replaces_context_estimate_once() -> None:
    result = validate_budget(budget_snapshot([fact(100)], context_estimate=9999))
    assert result.summary.confirmed_group_minor == 100
    assert result.summary.estimated_group_minor == 0 and len(result.charges) == 1
    assert result.issues == ()
    result = validate_budget(
        budget_snapshot([fact(None, "unknown")], context_estimate=9999)
    )
    assert result.charges[0].group_amount_minor is None
    assert result.summary.known_group_minor == 0


def test_context_only_cost_remains_a_per_person_estimate() -> None:
    result = validate_budget(budget_snapshot([None], travelers=3, context_estimate=101))
    assert result.summary.estimated_group_minor == 303
    assert [i.code for i in result.issues] == ["COST_ESTIMATED"]


def test_unselected_candidates_are_not_charged_and_scope_is_explicit() -> None:
    result = validate_budget(budget_snapshot([fact(100)], unselected=2))
    assert result.summary.confirmed_group_minor == 100 and len(result.charges) == 1
    assert result.summary.unknown_cost_count == 0
    assert result.scope == "selected_activities_and_explicit_shared_expenses"


def test_equal_values_with_distinct_expense_ids_are_both_counted() -> None:
    result = validate_budget(
        budget_snapshot(
            [fact(100)],
            shared=[
                shared_expense("group:taxi", 100),
                shared_expense("group:meal", 100),
            ],
        )
    )
    assert result.summary.confirmed_group_minor == 300 and len(result.charges) == 3


@pytest.mark.parametrize("expense_id", ["group:taxi", "c_00000000", "c_00000001"])
def test_duplicate_or_cross_namespace_expenses_are_rejected(expense_id) -> None:
    proposal, context, _, policy = budget_inputs([fact(100)], unselected=1)
    expenses = [shared_expense(expense_id, 100)]
    if expense_id == "group:taxi":
        expenses *= 2
    invalid = FeasibilityEvidence.model_construct(shared_expenses=expenses)
    assert prepare_feasibility(
        proposal, context, invalid, policy
    ) == InvalidFeasibilityInput("INVALID_EVIDENCE")


def test_duplicate_activity_reference_is_rejected_before_budget_calculation() -> None:
    proposal, context, evidence, policy = budget_inputs([fact(100), fact(200)])
    day = proposal.days[0]
    invalid_day = day.model_copy(
        update={"activities": (day.activities[0], day.activities[0])}
    )
    result = prepare_feasibility(
        proposal.model_copy(update={"days": (invalid_day,)}), context, evidence, policy
    )
    assert result == InvalidFeasibilityInput("INVALID_PROPOSAL", "DUPLICATE_CANDIDATE")


@pytest.mark.parametrize(
    "changes",
    [
        {"amount_minor": -1},
        {"amount_minor": True},
        {"amount_minor": 1.01},
        {"amount_minor": "100"},
        {"amount_minor": Decimal("1.00")},
        {"amount_minor": float("nan")},
        {"amount_minor": float("inf")},
        {"amount_minor": 100_000_001},
        {"amount_minor": None},
        {"currency": "EUR"},
        {"certainty": "unknown"},
        {"source": "google_places"},
    ],
)
def test_invalid_or_mismatched_money_cannot_bypass_m1(changes) -> None:
    proposal, context, _, policy = budget_inputs([fact(100)])
    raw_cost = fact(100) | changes
    invalid = FeasibilityEvidence.model_construct(
        candidates=[{"candidate_id": "c_00000000", "cost": raw_cost}]
    )
    assert prepare_feasibility(
        proposal, context, invalid, policy
    ) == InvalidFeasibilityInput("INVALID_EVIDENCE")


@pytest.mark.parametrize(
    "changes",
    [
        {"currency": "EUR"},
        {"budget_per_person_minor": 0},
        {"budget_per_person_minor": True},
        {"budget_per_person_minor": 1.5},
        {"traveler_count": 0},
        {"traveler_count": 21},
    ],
)
def test_invalid_budget_currency_or_traveler_contract_stays_a_boundary_error(
    changes,
) -> None:
    proposal, context, evidence, policy = budget_inputs([fact(100)])
    invalid_context = context.model_copy(
        update={"preferences": context.preferences.model_copy(update=changes)}
    )
    assert prepare_feasibility(
        proposal, invalid_context, evidence, policy
    ) == InvalidFeasibilityInput("INVALID_CONTEXT")


def test_input_immutability_and_deterministic_charge_order() -> None:
    snapshot = budget_snapshot(
        [fact(100), fact(200, "estimated"), None],
        shared=[shared_expense("group:z", 50), shared_expense("group:a", 50)],
    )
    original = deepcopy(snapshot)
    result = validate_budget(snapshot)
    assert snapshot == original and snapshot.feasibility == "not_checked"
    assert result == validate_budget(deepcopy(snapshot))
    assert result == validate_budget(
        replace(
            snapshot,
            candidates=tuple(reversed(snapshot.candidates)),
            shared_expenses=tuple(reversed(snapshot.shared_expenses)),
        )
    )
    assert result == validate_budget(
        replace(
            snapshot,
            proposal=replace(
                snapshot.proposal,
                days=tuple(
                    replace(day, activities=tuple(reversed(day.activities)))
                    for day in snapshot.proposal.days
                ),
            ),
        )
    )
    with pytest.raises(FrozenInstanceError):
        setattr(result.summary, "confirmed_group_minor", 0)
    with pytest.raises(FrozenInstanceError):
        setattr(result.charges[0], "group_amount_minor", 0)


@pytest.mark.parametrize("seed", range(16))
def test_seeded_integer_totals_agree_with_independent_decimal_oracle(seed) -> None:
    rng = Random(seed)
    travelers = rng.randrange(1, 21)
    costs = []
    expected_confirmed = Decimal(0)
    expected_estimated = Decimal(0)
    unknown = 0
    for _ in range(4):
        certainty = rng.choice(("confirmed", "estimated", "unknown"))
        basis = rng.choice(("per_person", "group"))
        amount = None if certainty == "unknown" else rng.randrange(10001)
        costs.append(fact(amount, certainty, basis))
        if amount is None:
            unknown += 1
        else:
            value = Decimal(amount) * (travelers if basis == "per_person" else 1)
            if certainty == "confirmed":
                expected_confirmed += value
            else:
                expected_estimated += value
    result = validate_budget(budget_snapshot(costs, travelers=travelers))
    assert result.summary.confirmed_group_minor == expected_confirmed
    assert result.summary.estimated_group_minor == expected_estimated
    assert result.summary.unknown_cost_count == unknown
    assert result.summary.known_group_minor == expected_confirmed + expected_estimated
