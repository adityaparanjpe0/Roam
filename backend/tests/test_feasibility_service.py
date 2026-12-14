"""Unified service on real PR #15 models and synthetic evidence; no providers."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from datetime import date, timedelta

import pytest

from app.domain.feasibility import FeasibilityReport, InvalidFeasibilityInput
from app.schemas.feasibility import FeasibilityEvidence
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext
from app.services import feasibility as service
from tests.feasibility_fixtures import cost_data, feasibility_inputs, route_data
from tests.test_proposal_contracts import context_data


def service_inputs():
    proposal, context, _, policy = feasibility_inputs()
    day = proposal.days[0]
    second = day.activities[1].model_copy(
        update={"start_time": "10:15", "end_time": "11:00"}
    )
    proposal = proposal.model_copy(
        update={
            "days": (
                day.model_copy(update={"activities": (day.activities[0], second)}),
            )
        }
    )
    evidence = FeasibilityEvidence.model_validate(
        {
            "candidates": [
                {
                    "candidate_id": f"c_{index:08x}",
                    "location_id": location,
                    "cost": cost_data(amount_minor=100, certainty="confirmed"),
                    "availability": [
                        {"date": "2027-02-28", "status": "known", "intervals": []},
                        {
                            "date": "2027-03-01",
                            "status": "known",
                            "intervals": [{"start_minute": 540, "end_minute": 1020}],
                        },
                    ],
                }
                for index, location in enumerate(("synthetic:a", "synthetic:b"))
            ],
            "routes": [route_data(duration_seconds=600)],
        }
    )
    return proposal, context, evidence, policy


def report(inputs) -> FeasibilityReport:
    result = service.validate_feasibility(*inputs)
    assert isinstance(result, FeasibilityReport)
    return result


def coverage(result: FeasibilityReport) -> dict[str, str]:
    return {check.category: check.status for check in result.coverage}


def test_fully_supported_synthetic_plan_is_feasible() -> None:
    result = report(service_inputs())
    assert result.status == "FEASIBLE" and result.issues == ()
    assert list(coverage(result)) == list(service.CHECK_ORDER)
    assert coverage(result) == {
        "temporal": "passed",
        "overlap": "passed",
        "travel": "passed",
        "hours": "passed",
        "budget": "passed",
        "preferences": "not_applicable",
    }
    assert result.budget.confirmed_group_minor == 200
    assert result.budget.group_budget_minor == 10000
    assert result.scope == "synthetic_supported_constraints_v1"
    assert not result.repair_eligible


def test_missing_all_optional_evidence_is_unverified_not_free_or_feasible() -> None:
    proposal, context, _, policy = service_inputs()
    result = report((proposal, context, FeasibilityEvidence(), policy))
    assert result.status == "UNVERIFIED"
    assert (
        result.budget.known_group_minor == 0 and result.budget.unknown_cost_count == 2
    )
    assert {issue.code for issue in result.issues} == {
        "ROUTE_UNVERIFIED",
        "HOURS_UNKNOWN",
        "COST_UNKNOWN",
    }
    assert coverage(result)["temporal"] == coverage(result)["overlap"] == "passed"
    assert all(
        coverage(result)[category] == "unverified"
        for category in ("travel", "hours", "budget")
    )


@pytest.mark.parametrize(
    "category,expected_code,eligible",
    [
        ("temporal", "INVALID_TIME_RANGE", False),
        ("overlap", "ACTIVITY_OVERLAP", True),
        ("travel", "INSUFFICIENT_TRAVEL_TIME", True),
        ("hours", "PLACE_CLOSED", True),
        ("budget", "BUDGET_EXCEEDED", False),
    ],
)
def test_each_supported_constraint_failure_is_retained(
    category, expected_code, eligible
) -> None:
    proposal, context, evidence, policy = service_inputs()
    if category == "temporal":
        policy = policy.model_copy(update={"max_activity_seconds": 1800})
    elif category == "overlap":
        day = proposal.days[0]
        second = day.activities[1].model_copy(
            update={"start_time": "09:30", "end_time": "10:30"}
        )
        proposal = proposal.model_copy(
            update={
                "days": (
                    day.model_copy(update={"activities": (day.activities[0], second)}),
                )
            }
        )
    else:
        raw = evidence.model_dump(mode="json")
        if category == "travel":
            raw["routes"][0]["duration_seconds"] = 601
        elif category == "hours":
            raw["candidates"][0]["availability"][1]["intervals"][0]["start_minute"] = (
                660
            )
        else:
            raw["candidates"][0]["cost"]["amount_minor"] = 20000
        evidence = FeasibilityEvidence.model_validate(raw)
    result = report((proposal, context, evidence, policy))
    assert result.status == "INFEASIBLE"
    assert expected_code in [issue.code for issue in result.issues]
    assert coverage(result)[category] == "failed"
    assert result.repair_eligible == eligible
    if category == "overlap":
        assert coverage(result)["travel"] == "unverified"
        assert [i.code for i in result.issues] == ["ACTIVITY_OVERLAP"]


@pytest.mark.parametrize(
    "missing", ["routes", "hours", "cost", "budget", "free_text", "unavailable", "mode"]
)
def test_unknown_information_without_errors_is_unverified(missing) -> None:
    proposal, context, evidence, policy = service_inputs()
    raw = evidence.model_dump(mode="json")
    if missing == "routes":
        raw["routes"] = []
    elif missing == "hours":
        raw["candidates"][0]["availability"] = []
    elif missing == "cost":
        raw["candidates"][0]["cost"] = cost_data(amount_minor=None, certainty="unknown")
    elif missing == "budget":
        context = context.model_copy(
            update={
                "preferences": context.preferences.model_copy(
                    update={"budget_per_person_minor": None}
                )
            }
        )
    elif missing == "free_text":
        context = context.model_copy(
            update={
                "preferences": context.preferences.model_copy(
                    update={"free_text_constraints": "PRIVATE_SENTINEL"}
                )
            }
        )
    elif missing == "unavailable":
        raw["routes"][0].update(
            status="unavailable", distance_meters=None, duration_seconds=None
        )
    else:
        policy = policy.model_copy(update={"travel_mode": "driving"})
    result = report(
        (proposal, context, FeasibilityEvidence.model_validate(raw), policy)
    )
    assert result.status == "UNVERIFIED"
    assert result.issues and all(issue.severity == "warning" for issue in result.issues)
    assert "unverified" in coverage(result).values()
    assert not result.repair_eligible
    assert "PRIVATE_SENTINEL" not in repr(result)


@pytest.mark.parametrize("amount,status", [(100, "UNVERIFIED"), (20000, "INFEASIBLE")])
def test_estimated_prices_preserve_warning_and_qualified_violation(
    amount, status
) -> None:
    proposal, context, evidence, policy = service_inputs()
    raw = evidence.model_dump(mode="json")
    raw["candidates"][0]["cost"] = cost_data(amount_minor=amount, certainty="estimated")
    result = report(
        (proposal, context, FeasibilityEvidence.model_validate(raw), policy)
    )
    codes = [issue.code for issue in result.issues]
    assert result.status == status and "COST_ESTIMATED" in codes
    assert "BUDGET_EXCEEDED" not in codes
    assert ("ESTIMATED_BUDGET_EXCEEDED" in codes) == (status == "INFEASIBLE")
    assert result.budget.confirmed_group_minor == 100
    assert result.budget.estimated_group_minor == amount
    assert not result.repair_eligible


def test_zero_estimate_is_not_a_confirmed_price_pass() -> None:
    proposal, context, evidence, policy = service_inputs()
    raw = evidence.model_dump(mode="json")
    raw["candidates"][0]["cost"] = cost_data(amount_minor=0, certainty="estimated")
    result = report(
        (proposal, context, FeasibilityEvidence.model_validate(raw), policy)
    )
    assert result.status == "UNVERIFIED" and coverage(result)["budget"] == "unverified"


def multiple_failure_inputs():
    proposal, context, evidence, policy = service_inputs()
    day = proposal.days[0]
    second = day.activities[1].model_copy(
        update={"start_time": "09:30", "end_time": "10:30"}
    )
    proposal = proposal.model_copy(
        update={
            "days": (
                day.model_copy(update={"activities": (day.activities[0], second)}),
            )
        }
    )
    raw = evidence.model_dump(mode="json")
    raw["routes"] = []
    raw["candidates"][0]["cost"]["amount_minor"] = 20000
    raw["candidates"][1]["cost"] = cost_data(amount_minor=None, certainty="unknown")
    raw["candidates"][0]["availability"][1]["intervals"] = []
    policy = policy.model_copy(update={"max_activity_seconds": 1800})
    return proposal, context, FeasibilityEvidence.model_validate(raw), policy


def test_multiple_failures_preserve_independent_results_and_unknowns() -> None:
    result = report(multiple_failure_inputs())
    codes = [issue.code for issue in result.issues]
    assert result.status == "INFEASIBLE"
    assert codes == [
        "INVALID_TIME_RANGE",
        "INVALID_TIME_RANGE",
        "ACTIVITY_OVERLAP",
        "PLACE_CLOSED",
        "BUDGET_EXCEEDED",
        "COST_UNKNOWN",
    ]
    assert "ROUTE_UNVERIFIED" not in codes and "INSUFFICIENT_TRAVEL_TIME" not in codes
    assert coverage(result) == {
        "temporal": "failed",
        "overlap": "failed",
        "travel": "unverified",
        "hours": "failed",
        "budget": "failed",
        "preferences": "not_applicable",
    }
    assert (
        result.budget.confirmed_group_minor == 20000
        and result.budget.unknown_cost_count == 1
    )
    assert not result.repair_eligible


def test_unresolved_time_never_becomes_a_pass_or_spurious_dependent_failure() -> None:
    proposal, context, evidence, policy = service_inputs()
    preferences = context.preferences.model_copy(
        update={"start_date": "2027-03-14", "end_date": "2027-03-14"}
    )
    context = context.model_copy(update={"preferences": preferences})
    day = proposal.days[0]
    activities = tuple(
        a.model_copy(update={"start_time": start, "end_time": end})
        for a, (start, end) in zip(
            day.activities, (("01:30", "02:30"), ("03:30", "04:30")), strict=True
        )
    )
    proposal = proposal.model_copy(
        update={
            "days": (
                day.model_copy(update={"date": "2027-03-14", "activities": activities}),
            )
        }
    )
    raw = evidence.model_dump(mode="json")
    for candidate in raw["candidates"]:
        candidate["availability"] = [
            {"date": "2027-03-13", "status": "known", "intervals": []},
            {
                "date": "2027-03-14",
                "status": "known",
                "intervals": [{"start_minute": 0, "end_minute": 1440}],
            },
        ]
    raw["candidates"][0]["cost"]["amount_minor"] = 20000
    policy = policy.model_copy(
        update={"daily_start_minute": 0, "daily_end_minute": 1440}
    )
    result = report(
        (proposal, context, FeasibilityEvidence.model_validate(raw), policy)
    )
    assert [i.code for i in result.issues] == ["INVALID_LOCAL_TIME", "BUDGET_EXCEEDED"]
    assert result.status == "INFEASIBLE"
    assert (
        coverage(result)["overlap"]
        == coverage(result)["travel"]
        == coverage(result)["hours"]
        == "unverified"
    )
    assert coverage(result)["budget"] == "failed" and not result.repair_eligible


def test_single_activity_has_no_required_overlap_or_route_check() -> None:
    proposal, context, evidence, policy = service_inputs()
    day = proposal.days[0]
    proposal = proposal.model_copy(
        update={"days": (day.model_copy(update={"activities": (day.activities[0],)}),)}
    )
    evidence = evidence.model_copy(update={"routes": ()})
    result = report((proposal, context, evidence, policy))
    assert result.status == "FEASIBLE"
    assert coverage(result)["overlap"] == coverage(result)["travel"] == "not_applicable"
    assert result.budget.confirmed_group_minor == 100


def test_proven_activity_hours_do_not_require_unknown_irrelevant_calendar_hours() -> (
    None
):
    proposal, context, evidence, policy = service_inputs()
    raw = evidence.model_dump(mode="json")
    for candidate in raw["candidates"]:
        candidate["availability"] = candidate["availability"][1:]
    result = report(
        (proposal, context, FeasibilityEvidence.model_validate(raw), policy)
    )
    assert result.status == "FEASIBLE" and coverage(result)["hours"] == "passed"


@pytest.mark.parametrize(
    "kind,code",
    [
        ("context", "INVALID_CONTEXT"),
        ("proposal", "INVALID_PROPOSAL"),
        ("evidence", "INVALID_EVIDENCE"),
        ("policy", "INVALID_POLICY"),
    ],
)
def test_invalid_inputs_are_distinct_and_skip_domain_checks(
    kind, code, monkeypatch
) -> None:
    proposal, context, evidence, policy = service_inputs()
    if kind == "context":
        context = context.model_copy(
            update={
                "preferences": context.preferences.model_copy(
                    update={"traveler_count": True}
                )
            }
        )
    elif kind == "proposal":
        proposal = proposal.model_copy(update={"days": ()})
    elif kind == "evidence":
        evidence = evidence.model_copy(update={"source": "google_places"})
    else:
        policy = policy.model_copy(update={"travel_buffer_seconds": -1})

    def deny(*args, **kwargs):
        raise AssertionError("Invalid input must not run domain checks")

    for name in (
        "validate_temporal",
        "validate_schedule",
        "validate_travel",
        "validate_availability",
        "validate_budget",
    ):
        monkeypatch.setattr(service, name, deny)
    result = service.validate_feasibility(proposal, context, evidence, policy)
    assert isinstance(result, InvalidFeasibilityInput) and result.code == code


def test_validation_execution_order_is_explicit(monkeypatch) -> None:
    calls = []
    names = (
        "prepare_feasibility",
        "validate_temporal",
        "validate_schedule",
        "validate_travel",
        "validate_availability",
        "validate_budget",
    )
    for name in names:
        original = getattr(service, name)

        def wrapper(*args, original=original, name=name, **kwargs):
            calls.append(name)
            return original(*args, **kwargs)

        monkeypatch.setattr(service, name, wrapper)
    report(service_inputs())
    assert calls == list(names)


def test_order_is_stable_across_repeated_calls_and_equivalent_input_orders() -> None:
    inputs = multiple_failure_inputs()
    before = deepcopy(inputs)
    expected = report(inputs)
    assert inputs == before
    for _ in range(3):
        assert report(inputs) == expected
    proposal, context, evidence, policy = inputs
    day = proposal.days[0]
    reordered = proposal.model_copy(
        update={
            "days": (
                day.model_copy(update={"activities": tuple(reversed(day.activities))}),
            )
        }
    )
    assert (
        report(
            (
                reordered,
                context,
                evidence.model_copy(
                    update={"candidates": tuple(reversed(evidence.candidates))}
                ),
                policy,
            )
        )
        == expected
    )
    assert inputs == before
    with pytest.raises(FrozenInstanceError):
        setattr(expected, "status", "FEASIBLE")
    with pytest.raises(FrozenInstanceError):
        setattr(expected.coverage[0], "status", "passed")


def test_repair_eligibility_is_a_hint_that_preserves_uncertainty() -> None:
    proposal, context, evidence, policy = service_inputs()
    day = proposal.days[0]
    second = day.activities[1].model_copy(
        update={"start_time": "09:30", "end_time": "10:30"}
    )
    proposal = proposal.model_copy(
        update={
            "days": (
                day.model_copy(update={"activities": (day.activities[0], second)}),
            )
        }
    )
    raw = evidence.model_dump(mode="json")
    raw["candidates"][0]["cost"] = cost_data(amount_minor=None, certainty="unknown")
    result = report(
        (proposal, context, FeasibilityEvidence.model_validate(raw), policy)
    )
    assert result.status == "INFEASIBLE" and result.repair_eligible
    assert [i.code for i in result.issues] == ["ACTIVITY_OVERLAP", "COST_UNKNOWN"]


def test_skipped_metadata_cannot_turn_absence_of_issues_into_a_pass(
    monkeypatch,
) -> None:
    original = service.validate_travel

    def skipped(snapshot, temporal):
        return replace(
            original(snapshot, temporal), legs=(), issues=(), unresolved_days=()
        )

    monkeypatch.setattr(service, "validate_travel", skipped)
    result = report(service_inputs())
    assert result.issues == ()
    assert result.status == "UNVERIFIED" and coverage(result)["travel"] == "unverified"


def test_maximum_pr15_contract_has_no_cross_day_route_requirements() -> None:
    context = PlanningContext.model_validate(context_data(14, 56))
    proposal_days = []
    candidates = []
    routes = []
    for day_index in range(14):
        day = date(2027, 3, 1) + timedelta(days=day_index)
        activities = []
        for index in range(4):
            number = day_index * 4 + index
            candidate_id = f"c_{number:08x}"
            start = f"{9 + index:02}:00" if index == 0 else f"{9 + index:02}:15"
            activities.append(
                {
                    "candidate_id": candidate_id,
                    "start_time": start,
                    "end_time": f"{10 + index:02}:00",
                }
            )
            candidates.append(
                {
                    "candidate_id": candidate_id,
                    "location_id": f"synthetic:{number}",
                    "cost": cost_data(amount_minor=100, certainty="confirmed"),
                    "availability": [
                        {
                            "date": (day - timedelta(days=1)).isoformat(),
                            "status": "known",
                            "intervals": [],
                        },
                        {
                            "date": day.isoformat(),
                            "status": "known",
                            "intervals": [{"start_minute": 540, "end_minute": 1020}],
                        },
                    ],
                }
            )
            if index:
                routes.append(
                    route_data(
                        origin_id=f"synthetic:{number - 1}",
                        destination_id=f"synthetic:{number}",
                        duration_seconds=600,
                    )
                )
        proposal_days.append({"date": day.isoformat(), "activities": activities})
    proposal = ItineraryProposalModel.model_validate({"days": proposal_days})
    evidence = FeasibilityEvidence.model_validate(
        {"candidates": candidates, "routes": routes}
    )
    result = report((proposal, context, evidence, feasibility_inputs()[3]))
    assert result.status == "FEASIBLE" and result.issues == ()
    assert result.budget.confirmed_group_minor == 5600 and len(routes) == 42
