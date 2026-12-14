"""Final PR #15 -> PR #16 contract regression; no HTTP, DB or orchestration."""

import ast
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from app.domain.feasibility import (
    FeasibilityReport,
    InvalidFeasibilityInput,
    RepairResult,
)
from app.domain.feasibility_temporal import validate_temporal
from app.providers.fake_llm import FakeLlmProvider
from app.schemas.itinerary_proposals import ItineraryProposalModel, ProposalResult
from app.services.feasibility import prepare_feasibility, validate_feasibility
from app.services.feasibility_repair import repair_schedule
from app.services.proposal_validation import accept_proposal
from scripts.feasibility_scenarios import Scenario, scenario, scenarios


def test_actual_pr15_result_round_trip_remains_not_checked() -> None:
    s = scenario("pr15")
    generated = FakeLlmProvider().propose(s.context)
    result = ProposalResult.model_validate_json(generated.model_dump_json())
    accepted = accept_proposal(result.proposal.model_dump_json(), s.context)
    report = validate_feasibility(accepted, s.context, s.evidence, s.policy)
    assert isinstance(report, FeasibilityReport) and report.status == "FEASIBLE"
    repaired = repair_schedule(accepted, s.context, s.evidence, s.policy)
    assert isinstance(repaired, RepairResult)
    assert repaired.outcome == "ALREADY_FEASIBLE"
    assert result == generated and result.feasibility == "not_checked"


def candidate_model(result: RepairResult) -> ItineraryProposalModel:
    assert result.repaired_proposal is not None
    return ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": day.date.isoformat(),
                    "activities": [
                        dict(
                            candidate_id=a.candidate_id,
                            start_time=a.start_time,
                            end_time=a.end_time,
                        )
                        for a in day.activities
                    ],
                }
                for day in result.repaired_proposal.days
            ]
        }
    )


@pytest.mark.parametrize(
    "s",
    scenarios()
    + (
        replace(
            scenario("fixed_first_success", kind="overlap"),
            fixed_ids=frozenset({"c_00000000"}),
        ),
    ),
    ids=lambda s: s.name,
)
def test_public_pipeline_preserves_outcomes_and_invariants(s: Scenario) -> None:
    original_inputs = deepcopy(s)
    args = (s.proposal, s.context, s.evidence, s.policy)
    initial = validate_feasibility(*args)
    result = repair_schedule(*args, fixed_candidate_ids=s.fixed_ids)
    assert result == repair_schedule(*args, fixed_candidate_ids=s.fixed_ids)
    assert s == original_inputs
    if isinstance(initial, InvalidFeasibilityInput):
        assert result == initial
        return
    assert isinstance(result, RepairResult)
    assert result.original_report == initial
    count = sum(len(d.activities) for d in s.proposal.days)
    assert 0 <= result.activities_considered <= count
    assert 0 <= result.windows_considered <= 48 * count
    if result.outcome == "FAILED":
        assert result.repaired_proposal is None and not result.changes
        assert result.failure_code is not None
        return
    model = candidate_model(result)
    # Re-enter both PR #15's acceptance boundary and the complete public engine.
    accepted = accept_proposal(model.model_dump_json(), s.context)
    final = validate_feasibility(accepted, s.context, s.evidence, s.policy)
    assert isinstance(final, FeasibilityReport) and final == result.final_report
    if result.outcome == "REPAIRED":
        assert initial.status == "INFEASIBLE" and final.status == "FEASIBLE"
        assert all(c.status in {"passed", "not_applicable"} for c in final.coverage)
        assert not final.issues and result.changes
    elif result.outcome == "ALREADY_FEASIBLE":
        assert initial.status == final.status == "FEASIBLE"
        assert model == s.proposal and result.activities_considered == 0
    else:
        assert result.outcome == "UNVERIFIED" and final.status == "UNVERIFIED"
    old = prepare_feasibility(*args)
    new = prepare_feasibility(model, s.context, s.evidence, s.policy)
    assert not isinstance(old, InvalidFeasibilityInput)
    assert not isinstance(new, InvalidFeasibilityInput)
    assert tuple(
        (d.date, tuple(a.candidate_id for a in d.activities)) for d in old.proposal.days
    ) == tuple(
        (d.date, tuple(a.candidate_id for a in d.activities)) for d in new.proposal.days
    )
    before = {a.candidate_id: a for a in validate_temporal(old).activities}
    after = {a.candidate_id: a for a in validate_temporal(new).activities}
    assert before.keys() == after.keys()
    for cid, activity in before.items():
        assert activity.day == after[cid].day
        assert activity.duration_seconds == after[cid].duration_seconds
        assert after[cid].start_utc >= activity.start_utc
    for left_day, right_day in zip(old.proposal.days, new.proposal.days, strict=True):
        for left, right in zip(left_day.activities, right_day.activities, strict=True):

            def wall_duration(a):
                start = int(a.start_time[:2]) * 60 + int(a.start_time[3:])
                end = int(a.end_time[:2]) * 60 + int(a.end_time[3:])
                return end - start

            assert wall_duration(left) == wall_duration(right)
            if left.candidate_id in s.fixed_ids:
                assert left == right
    assert old.trip == new.trip and old.policy == new.policy
    assert old.evidence == new.evidence and old.routes == new.routes
    assert (
        old.candidates == new.candidates and old.shared_expenses == new.shared_expenses
    )


def test_repaired_result_is_idempotent_under_another_validation_and_repair() -> None:
    s = scenario("overlap", kind="overlap")
    result = repair_schedule(s.proposal, s.context, s.evidence, s.policy)
    assert isinstance(result, RepairResult) and result.outcome == "REPAIRED"
    again = repair_schedule(candidate_model(result), s.context, s.evidence, s.policy)
    assert isinstance(again, RepairResult) and again.outcome == "ALREADY_FEASIBLE"
    assert again.repaired_proposal == result.repaired_proposal and not again.changes


def test_public_boundary_rejects_bypassed_policy_for_validation_and_repair() -> None:
    s = scenario("invalid_policy")
    policy = s.policy.model_copy(update={"travel_buffer_seconds": True})
    for function in (validate_feasibility, repair_schedule):
        result = function(s.proposal, s.context, s.evidence, policy)
        assert result == InvalidFeasibilityInput("INVALID_POLICY")


def test_feasibility_domain_remains_independent_of_adapters() -> None:
    domain = Path(__file__).resolve().parents[1] / "app" / "domain"
    forbidden = (
        "fastapi",
        "sqlalchemy",
        "httpx",
        "app.db",
        "app.schemas",
        "app.api",
        "app.providers",
        "app.services",
    )
    for path in domain.glob("feasibility*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            modules = (
                [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else []
            )
            assert not any(
                module == prefix or module.startswith(prefix + ".")
                for module in modules
                for prefix in forbidden
            ), path.name
