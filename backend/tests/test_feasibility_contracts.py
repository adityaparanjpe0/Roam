"""M1 acceptance: honest, bounded, detached inputs; no feasibility verdict yet."""

from dataclasses import FrozenInstanceError
from datetime import date
from typing import get_args

import pytest
from pydantic import ValidationError

from app.domain.feasibility import (
    BudgetSummary,
    FeasibilitySnapshot,
    InvalidFeasibilityInput,
    RepairResult,
)
from app.schemas.feasibility import (
    AvailabilityDayInput,
    CandidateEvidenceInput,
    CostFactInput,
    FeasibilityEvidence,
    FeasibilityPolicyInput,
    OpeningIntervalInput,
    SharedExpenseInput,
)
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext
from app.services.feasibility import prepare_feasibility
from tests.feasibility_fixtures import (
    cost_data,
    evidence_data,
    feasibility_inputs,
    route_data,
)
from tests.test_proposal_contracts import context_data


def test_shared_proposal_overlap_is_accepted_but_never_certified() -> None:
    proposal, context, evidence, policy = feasibility_inputs()
    before = (proposal.model_dump_json(), context.model_dump_json())
    result = prepare_feasibility(proposal, context, evidence, policy)
    assert isinstance(result, FeasibilitySnapshot)
    assert result.proposal == proposal.to_domain()
    assert result.feasibility == "not_checked"
    assert result.trip.timezone == "America/New_York"
    assert result.candidates[0].cost.amount_minor is None
    assert result.candidates[0].cost.certainty == "unknown"
    assert before == (proposal.model_dump_json(), context.model_dump_json())
    assert result == prepare_feasibility(proposal, context, evidence, policy)


def test_snapshot_detaches_mutable_preferences_and_route_warnings() -> None:
    proposal, context, _, policy = feasibility_inputs()
    evidence = FeasibilityEvidence.model_validate(evidence_data())
    result = prepare_feasibility(proposal, context, evidence, policy)
    assert isinstance(result, FeasibilitySnapshot)
    context.preferences.interests.clear()
    evidence.routes[0].warnings.clear()
    assert result.trip.interests == ("food", "culture")
    assert result.routes[0].warnings == ("SIMULATED_ROUTE", "ESTIMATE_NOT_GUARANTEE")
    with pytest.raises(FrozenInstanceError):
        setattr(result.trip, "traveler_count", 99)
    with pytest.raises(FrozenInstanceError):
        setattr(result.proposal.days[0].activities[0], "start_time", "00:00")


@pytest.mark.parametrize(
    "certainty,amount", [("confirmed", 0), ("estimated", 1250), ("unknown", None)]
)
def test_cost_certainty_and_known_zero_are_distinct(certainty, amount) -> None:
    fact = CostFactInput.model_validate(
        cost_data(certainty=certainty, amount_minor=amount)
    )
    assert fact.to_domain().certainty == certainty
    assert fact.to_domain().amount_minor == amount


@pytest.mark.parametrize(
    "changes",
    [
        {"amount_minor": -1},
        {"amount_minor": True},
        {"amount_minor": 1.5},
        {"amount_minor": "100"},
        {"amount_minor": 100_000_001},
        {"amount_minor": None},
        {"certainty": "unknown"},
        {"currency": "EUR"},
        {"source": "google_places"},
        {"url": "private"},
    ],
)
def test_invalid_cost_contracts(changes) -> None:
    with pytest.raises(ValidationError):
        CostFactInput.model_validate(cost_data(**changes))


def test_explicit_cost_replaces_estimate_without_double_counting() -> None:
    proposal, _, _, policy = feasibility_inputs()
    raw = context_data(1, 2)
    raw["candidates"][0].update(estimated_cost_minor=9999, cost_source="user")
    context = PlanningContext.model_validate(raw)
    initial = prepare_feasibility(proposal, context, FeasibilityEvidence(), policy)
    assert isinstance(initial, FeasibilitySnapshot)
    assert initial.candidates[0].cost.certainty == "estimated"
    evidence = FeasibilityEvidence.model_validate(
        {
            "candidates": [
                {
                    "candidate_id": "c_00000000",
                    "cost": cost_data(certainty="confirmed", amount_minor=0),
                }
            ]
        }
    )
    result = prepare_feasibility(proposal, context, evidence, policy)
    assert isinstance(result, FeasibilitySnapshot)
    assert result.candidates[0].cost.certainty == "confirmed"
    assert result.candidates[0].cost.amount_minor == 0


def test_unknown_override_does_not_resurrect_context_estimate() -> None:
    proposal, _, _, policy = feasibility_inputs()
    raw = context_data(1, 2)
    raw["candidates"][0].update(estimated_cost_minor=100, cost_source="synthetic")
    evidence = FeasibilityEvidence.model_validate(
        {
            "candidates": [
                {
                    "candidate_id": "c_00000000",
                    "cost": cost_data(certainty="unknown", amount_minor=None),
                }
            ]
        }
    )
    result = prepare_feasibility(
        proposal, PlanningContext.model_validate(raw), evidence, policy
    )
    assert isinstance(result, FeasibilitySnapshot)
    assert result.candidates[0].cost.amount_minor is None


def test_shared_expenses_are_group_only_and_summary_separates_estimates() -> None:
    expense = SharedExpenseInput.model_validate(
        {"expense_id": "taxi", "cost": cost_data(basis="group")}
    )
    assert expense.cost.basis == "group"
    with pytest.raises(ValidationError):
        SharedExpenseInput.model_validate({"expense_id": "taxi", "cost": cost_data()})
    summary = BudgetSummary("USD", 10000, 1000, 2000, 1)
    assert summary.known_group_minor == 3000
    assert summary.confirmed_group_minor == 1000


def test_closed_unknown_and_overnight_hours_are_distinct() -> None:
    closed = AvailabilityDayInput.model_validate(
        {"date": "2027-03-01", "status": "known"}
    )
    unknown = AvailabilityDayInput.model_validate(
        {"date": "2027-03-01", "status": "unknown"}
    )
    assert closed.intervals == unknown.intervals == ()
    assert closed.status != unknown.status
    overnight = OpeningIntervalInput(start_minute=1320, end_minute=1560)
    assert overnight.end_minute > 1440
    with pytest.raises(ValidationError):
        AvailabilityDayInput.model_validate(
            {"date": "2027-03-01", "status": "unknown", "intervals": [overnight]}
        )


@pytest.mark.parametrize(
    "start,end", [(60, 60), (120, 60), (-1, 60), (1440, 1500), (0, 1441), (True, 60)]
)
def test_invalid_opening_windows(start, end) -> None:
    with pytest.raises(ValidationError):
        OpeningIntervalInput(start_minute=start, end_minute=end)


@pytest.mark.parametrize(
    "field,value",
    [
        ("daily_start_minute", True),
        ("daily_end_minute", 0),
        ("min_activity_seconds", 0),
        ("max_activity_seconds", 1),
        ("travel_buffer_seconds", -1),
        ("travel_mode", "transit"),
    ],
)
def test_invalid_policy(field, value) -> None:
    policy = feasibility_inputs()[3].model_dump()
    policy[field] = value
    with pytest.raises(ValidationError):
        FeasibilityPolicyInput.model_validate(policy)


@pytest.mark.parametrize(
    "change",
    [
        "candidate",
        "location",
        "date",
        "route_key",
        "candidate_key",
        "expense_key",
        "live",
    ],
)
def test_bad_evidence_is_rejected(change) -> None:
    proposal, context, _, policy = feasibility_inputs()
    data = evidence_data()
    if change == "candidate":
        data["candidates"][0]["candidate_id"] = "c_deadbeef"
    elif change == "location":
        data["routes"][0]["destination_id"] = "unknown:location"
    elif change == "date":
        data["candidates"][0]["availability"] = [
            {"date": "2027-03-02", "status": "known"}
        ]
    elif change == "route_key":
        data["routes"] *= 2
    elif change == "candidate_key":
        data["candidates"] *= 2
    elif change == "expense_key":
        data["shared_expenses"] = [
            {"expense_id": "taxi", "cost": cost_data(basis="group")}
        ] * 2
    elif change == "live":
        data["source"] = "google_routes"
    # model_construct deliberately bypasses schema checks: the service must recheck.
    evidence = FeasibilityEvidence.model_construct(**data)
    assert prepare_feasibility(
        proposal, context, evidence, policy
    ) == InvalidFeasibilityInput("INVALID_EVIDENCE")


def test_valid_live_route_still_fails_synthetic_only_boundary() -> None:
    data = route_data(
        mode="live",
        provider="google_routes",
        observed_at="2027-03-01T12:00:00Z",
        attribution={"google_maps_required": True},
        warnings=["ESTIMATE_NOT_GUARANTEE", "WALKING_ROUTE_BETA"],
    )
    with pytest.raises(ValidationError):
        FeasibilityEvidence.model_validate({"routes": [data]})


def test_extra_fields_fail_both_schema_and_copied_model_boundary() -> None:
    proposal, context, evidence, policy = feasibility_inputs()
    with pytest.raises(ValidationError):
        FeasibilityEvidence.model_validate({"private": "SECRET_SENTINEL"})
    copied = evidence.model_copy(update={"private": "SECRET_SENTINEL"})
    result = prepare_feasibility(proposal, context, copied, policy)
    assert result == InvalidFeasibilityInput("INVALID_EVIDENCE")
    assert "SECRET_SENTINEL" not in repr(result)


def test_zero_unavailable_reverse_and_mode_specific_routes_survive() -> None:
    proposal, context, _, policy = feasibility_inputs()
    data = evidence_data()
    data["routes"] += [
        route_data(
            origin_id="synthetic:b", destination_id="synthetic:a", duration_seconds=61
        ),
        route_data(
            travel_mode="driving",
            status="unavailable",
            distance_meters=None,
            duration_seconds=None,
        ),
    ]
    evidence = FeasibilityEvidence.model_validate(data)
    result = prepare_feasibility(proposal, context, evidence, policy)
    assert isinstance(result, FeasibilitySnapshot)
    assert [(r.travel_mode, r.duration_seconds) for r in result.routes] == [
        ("driving", None),
        ("walking", 0),
        ("walking", 61),
    ]
    assert result == prepare_feasibility(
        proposal,
        context,
        FeasibilityEvidence.model_validate(
            data | {"routes": list(reversed(data["routes"]))}
        ),
        policy,
    )


@pytest.mark.parametrize(
    "change,code",
    [
        ("date", "TRIP_DATES"),
        ("candidate", "UNKNOWN_CANDIDATE"),
        ("duplicate", "DUPLICATE_CANDIDATE"),
        ("time", "INVALID_SCHEMA"),
    ],
)
def test_reuses_existing_proposal_rejections(change, code) -> None:
    proposal, context, evidence, policy = feasibility_inputs()
    raw = proposal.model_dump(mode="json")
    if change == "date":
        raw["days"][0]["date"] = "2027-03-02"
    elif change == "candidate":
        raw["days"][0]["activities"][0]["candidate_id"] = "c_deadbeef"
    elif change == "duplicate":
        raw["days"][0]["activities"][1]["candidate_id"] = "c_00000000"
    else:
        raw["days"][0]["activities"][0]["start_time"] = "SECRET_SENTINEL"
    invalid = ItineraryProposalModel.model_construct(**raw)
    result = prepare_feasibility(invalid, context, evidence, policy)
    assert result == InvalidFeasibilityInput("INVALID_PROPOSAL", code)
    assert "SECRET_SENTINEL" not in repr(result)


def test_invalid_context_and_policy_cannot_bypass_boundary() -> None:
    proposal, context, evidence, policy = feasibility_inputs()
    bad = context.preferences.model_copy(update={"traveler_count": True})
    result = prepare_feasibility(
        proposal, context.model_copy(update={"preferences": bad}), evidence, policy
    )
    assert result == InvalidFeasibilityInput("INVALID_CONTEXT")
    result = prepare_feasibility(
        proposal,
        context,
        evidence,
        policy.model_copy(update={"daily_start_minute": 1300}),
    )
    assert result == InvalidFeasibilityInput("INVALID_POLICY")


def test_duplicate_availability_and_unsafe_ids_rejected() -> None:
    for data in [
        {"candidate_id": "c_00000000", "location_id": "unsafe\nlocation"},
        {
            "candidate_id": "c_00000000",
            "availability": [{"date": "2027-03-01", "status": "unknown"}] * 2,
        },
    ]:
        with pytest.raises(ValidationError):
            CandidateEvidenceInput.model_validate(data)


@pytest.mark.parametrize(
    "collection,maximum", [("candidates", 56), ("routes", 112), ("shared_expenses", 56)]
)
def test_evidence_collection_bounds(collection, maximum) -> None:
    with pytest.raises(ValidationError):
        FeasibilityEvidence.model_validate({collection: [{}] * (maximum + 1)})


def test_maximum_shared_contract_and_minimum_calendar_date_supported() -> None:
    _, _, evidence, policy = feasibility_inputs()
    raw = context_data(14, 56)
    raw["preferences"].update(start_date="0001-01-01", end_date="0001-01-14")
    context = PlanningContext.model_validate(raw)
    proposal = ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": date(1, 1, d + 1).isoformat(),
                    "activities": [
                        {
                            "candidate_id": f"c_{d * 4 + a:08x}",
                            "start_time": f"{9 + a:02}:00",
                            "end_time": f"{10 + a:02}:00",
                        }
                        for a in range(4)
                    ],
                }
                for d in range(14)
            ]
        }
    )
    result = prepare_feasibility(proposal, context, evidence, policy)
    assert isinstance(result, FeasibilitySnapshot)
    assert sum(len(day.activities) for day in result.proposal.days) == 56


def test_repair_outcomes_remain_distinct_contract_values() -> None:
    from typing import get_type_hints

    assert get_args(get_type_hints(RepairResult)["outcome"]) == (
        "ALREADY_FEASIBLE",
        "REPAIRED",
        "UNVERIFIED",
        "FAILED",
    )


def test_evidence_byte_bound_rejects_large_but_count_valid_input() -> None:
    data = {
        "candidates": [
            {
                "candidate_id": f"c_{candidate:08x}",
                "availability": [
                    {
                        "date": date(2027, 3, day).isoformat(),
                        "status": "known",
                        "intervals": [
                            {"start_minute": hour * 60, "end_minute": (hour + 1) * 60}
                            for hour in range(24)
                        ],
                    }
                    for day in range(1, 16)
                ],
            }
            for candidate in range(56)
        ]
    }
    with pytest.raises(ValidationError, match="256 KiB"):
        FeasibilityEvidence.model_validate(data)


def test_availability_cost_and_shared_expense_conversion() -> None:
    proposal, context, _, policy = feasibility_inputs()
    evidence = FeasibilityEvidence.model_validate(
        {
            "candidates": [
                {
                    "candidate_id": "c_00000000",
                    "cost": cost_data(),
                    "availability": [
                        {
                            "date": "2027-02-28",
                            "status": "known",
                            "intervals": [{"start_minute": 1320, "end_minute": 1560}],
                        }
                    ],
                }
            ],
            "shared_expenses": [
                {"expense_id": "group:taxi", "cost": cost_data(basis="group")}
            ],
        }
    )
    result = prepare_feasibility(proposal, context, evidence, policy)
    assert isinstance(result, FeasibilitySnapshot)
    assert result.evidence[0].availability[0].intervals[0].end_minute == 1560
    assert result.evidence[0].cost == result.candidates[0].cost
    assert result.shared_expenses[0].cost.basis == "group"


@pytest.mark.parametrize(
    "field,value",
    [
        ("duration_seconds", True),
        ("duration_seconds", 1.5),
        ("duration_seconds", -1),
        ("distance_meters", None),
    ],
)
def test_reused_route_normalization_rejects_invalid_measurements(field, value) -> None:
    data = evidence_data()
    data["routes"][0][field] = value
    with pytest.raises(ValidationError):
        FeasibilityEvidence.model_validate(data)


def test_boundary_does_no_network_or_database_work(monkeypatch) -> None:
    import socket

    import httpx
    import sqlalchemy

    def deny(*args, **kwargs):
        raise AssertionError("The input boundary must not perform I/O")

    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(httpx.Client, "request", deny)
    monkeypatch.setattr(sqlalchemy, "create_engine", deny)
    monkeypatch.setenv("PLACES_MODE", "google_demo")
    monkeypatch.setenv("ROUTING_MODE", "google_demo")
    monkeypatch.setenv("LLM_MODE", "live")
    assert isinstance(prepare_feasibility(*feasibility_inputs()), FeasibilitySnapshot)
