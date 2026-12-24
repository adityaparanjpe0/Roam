"""M5–M9 offline checkpoint using the real synthetic planning services."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Never

import httpx
import pytest
from sqlalchemy.orm import Session

from app.domain.feasibility import InvalidFeasibilityInput
from app.schemas.feasibility import FeasibilityEvidence, FeasibilityPolicyInput
from app.services import synthetic_evidence
from app.services.generation_snapshot import (
    SCHEDULING_POLICY_V1,
    GenerationTripSnapshot,
)
from app.services.synthetic_evidence import resolve_synthetic_evidence
from app.services.synthetic_proposals import (
    SyntheticProposal,
    generate_synthetic_proposal,
)
from app.services.synthetic_review import (
    SyntheticReview,
    _save_policy,
    review_synthetic_proposal,
)
from tests.test_generation_snapshot import trip_for_planning
from tests.test_synthetic_evidence import with_proposal


@pytest.fixture(autouse=True)
def offline_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("LLM_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("ROUTING_MODE", "google_demo")

    def unexpected_io(*args: object, **kwargs: object) -> Never:
        pytest.fail(
            "Offline planning must not open a database transaction or send HTTP"
        )

    monkeypatch.setattr(httpx.Client, "send", unexpected_io)
    monkeypatch.setattr(Session, "begin", unexpected_io)


def generate(
    *,
    days: int = 1,
    budget: int | None = 10_000,
    constraints: str | None = None,
    **policy_changes: object,
) -> SyntheticProposal:
    start = date(2027, 3, 1)
    snapshot = GenerationTripSnapshot.from_trip(
        trip_for_planning(
            start_date=start,
            end_date=start + timedelta(days=days - 1),
            traveler_count=2,
            budget_per_person_minor=budget,
            interests=["culture"],
            free_text_constraints=constraints,
        )
    )
    policy = FeasibilityPolicyInput.model_validate(
        SCHEDULING_POLICY_V1.model_dump() | policy_changes
    )
    return generate_synthetic_proposal(snapshot, policy=policy)


def first_day_times(
    generated: SyntheticProposal, *times: tuple[str, str]
) -> SyntheticProposal:
    proposal = generated.generation.result.proposal
    day = proposal.days[0]
    activities = tuple(
        stop.model_copy(update={"start_time": start, "end_time": end})
        for stop, (start, end) in zip(day.activities, times, strict=True)
    )
    return with_proposal(
        generated,
        proposal.model_copy(
            update={
                "days": (
                    day.model_copy(update={"activities": activities}),
                    *proposal.days[1:],
                )
            }
        ),
    )


def review(
    generated: SyntheticProposal,
    evidence: FeasibilityEvidence | None = None,
    *,
    fixed: frozenset[str] = frozenset(),
) -> SyntheticReview:
    if evidence is None:
        evidence = resolve_synthetic_evidence(generated)
    result = review_synthetic_proposal(generated, evidence, fixed_candidate_ids=fixed)
    assert isinstance(result, SyntheticReview)
    return result


@pytest.mark.parametrize("opening_shift", [False, True])
def test_fully_verified_unchanged_or_repaired_with_actual_providers(
    opening_shift: bool,
) -> None:
    generated = generate(
        daily_start_minute=510 if opening_shift else 540, daily_end_minute=650
    )
    evidence = resolve_synthetic_evidence(generated)
    checked = review(generated, evidence)
    assert checked == review(
        generate(daily_start_minute=510 if opening_shift else 540, daily_end_minute=650)
    )
    assert checked.save_eligible and not checked.acknowledgement_required
    assert (checked.data_mode, checked.model_mode) == ("synthetic", "mock")
    assert checked.repair.outcome == (
        "REPAIRED" if opening_shift else "ALREADY_FEASIBLE"
    )
    assert checked.repair.final_report is not None
    assert checked.repair.final_report.status == "FEASIBLE"
    assert checked.repair.final_report.issues == ()
    assert checked.repair.repaired_proposal is not None
    original = checked.original_proposal.days[0].activities[0]
    delivered = checked.repair.repaired_proposal.days[0].activities[0]
    assert delivered.candidate_id == original.candidate_id == "c_loomhouse"
    assert (original.start_time, original.end_time) == (
        ("08:30", "09:45") if opening_shift else ("09:00", "10:15")
    )
    assert (delivered.start_time, delivered.end_time) == ("09:00", "10:15")
    assert {issue.code for issue in checked.repair.original_report.issues} == (
        {"PLACE_CLOSED"} if opening_shift else set()
    )


@pytest.mark.parametrize("overlap", [False, True])
def test_bounded_repair_keeps_ids_and_reuses_route_evidence(
    overlap: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated = generate(daily_end_minute=730)
    if overlap:
        generated = first_day_times(generated, ("09:00", "10:15"), ("10:00", "11:00"))
    evidence = resolve_synthetic_evidence(generated)
    assert len(evidence.routes) == 1 and evidence.routes[0].duration_seconds == 240

    def no_refetch(*args: object, **kwargs: object) -> Never:
        pytest.fail("Repair must reuse the resolved route evidence")

    monkeypatch.setattr(
        synthetic_evidence, "estimate_synthetic_activity_route", no_refetch
    )
    checked = review(generated, evidence, fixed=frozenset({"c_loomhouse"}))
    repair = checked.repair
    codes = {issue.code for issue in repair.original_report.issues}
    assert ("ACTIVITY_OVERLAP" if overlap else "INSUFFICIENT_TRAVEL_TIME") in codes
    assert repair.outcome == "UNVERIFIED" and repair.failure_code is None
    assert (
        repair.final_report is not None and repair.final_report.status == "UNVERIFIED"
    )
    assert {issue.code for issue in repair.final_report.issues} == {"COST_ESTIMATED"}
    assert checked.save_eligible and checked.acknowledgement_required
    assert repair.repaired_proposal is not None
    first, second = repair.repaired_proposal.days[0].activities
    assert (first.candidate_id, first.start_time, first.end_time) == (
        "c_loomhouse",
        "09:00",
        "10:15",
    )
    assert (second.candidate_id, second.start_time, second.end_time) == (
        "c_clockward",
        "10:34",
        "11:34",
    )
    (change,) = repair.changes
    assert change.candidate_id == second.candidate_id
    assert checked.original_proposal == generated.generation.result.proposal


def test_unrepairable_draft_does_not_deliver_earlier_tentative_moves() -> None:
    # The second stop can shift; the third has unknown hours and cannot be shifted.
    checked = review(generate())
    repair = checked.repair
    assert repair.outcome == "FAILED" and repair.failure_code == "MISSING_EVIDENCE"
    assert repair.original_report.status == "INFEASIBLE"
    assert repair.blocked_candidate_id == "c_glazevault"
    assert [change.candidate_id for change in repair.attempted_changes] == [
        "c_clockward"
    ]
    assert repair.changes == ()
    assert repair.repaired_proposal is None and repair.final_report is None
    assert not checked.save_eligible and not checked.acknowledgement_required


def test_fixed_activity_conflict_prevents_repair_and_cannot_be_acknowledged() -> None:
    checked = review(generate(daily_end_minute=730), fixed=frozenset({"c_clockward"}))
    assert checked.repair.failure_code == "FIXED_ACTIVITY_CONFLICT"
    assert not checked.save_eligible and not checked.acknowledgement_required


@pytest.mark.parametrize(
    ("budget", "code"), [(500, "BUDGET_EXCEEDED"), (1400, "ESTIMATED_BUDGET_EXCEEDED")]
)
def test_confirmed_and_estimated_overruns_block_even_with_other_warnings(
    budget: int, code: str
) -> None:
    checked = review(generate(budget=budget, daily_end_minute=730))
    assert code in {issue.code for issue in checked.repair.original_report.issues}
    assert checked.repair.failure_code == "NO_SUPPORTED_REPAIR"
    assert not checked.save_eligible and not checked.acknowledgement_required


def test_only_permitted_unknowns_require_acknowledgement_in_final_report() -> None:
    constraints = "Please keep my personal note private"
    generated = first_day_times(
        generate(budget=None, constraints=constraints),
        ("09:00", "10:15"),
        ("10:34", "11:34"),
        ("11:55", "12:55"),
        ("13:17", "14:17"),
    )
    evidence = resolve_synthetic_evidence(generated)
    checked = review(generated, evidence)
    assert checked.repair.outcome == "UNVERIFIED"
    assert checked.save_eligible and checked.acknowledgement_required
    report = checked.repair.final_report
    assert report is not None
    assert {issue.code for issue in report.issues} == {
        "HOURS_UNKNOWN",
        "BUDGET_UNKNOWN",
        "COST_ESTIMATED",
        "COST_UNKNOWN",
        "PREFERENCES_NOT_VERIFIED",
    }
    assert all(constraints not in issue.message for issue in report.issues)
    assert report.budget.group_budget_minor is None
    assert (
        report.budget.known_group_minor == 4200
        and report.budget.unknown_cost_count == 1
    )
    charges = {item.candidate_id: item.cost for item in evidence.candidates}
    free = charges["c_glazevault"]
    assert free is not None and free.amount_minor == 0
    assert charges["c_quillarchive"] is None


@pytest.mark.parametrize("when", ["absent", "unavailable"])
def test_missing_required_route_is_unverified_but_never_acknowledgeable(
    when: str,
) -> None:
    mode = "driving" if when == "unavailable" else "walking"
    generated = generate(daily_end_minute=730, travel_mode=mode)
    evidence = resolve_synthetic_evidence(generated)
    if when == "absent":
        evidence = evidence.model_copy(update={"routes": ()})
    else:
        assert evidence.routes[0].status == "unavailable"
    checked = review(generated, evidence)
    assert checked.repair.outcome == "UNVERIFIED"
    assert checked.repair.final_report is not None
    assert "ROUTE_UNVERIFIED" in {
        issue.code for issue in checked.repair.final_report.issues
    }
    assert not checked.save_eligible and not checked.acknowledgement_required


def test_multi_day_checks_do_not_cross_day_boundaries() -> None:
    generated = generate(days=2, daily_end_minute=665)
    evidence = resolve_synthetic_evidence(generated)
    assert evidence.routes == ()
    checked = review(generated, evidence)
    report = checked.repair.final_report
    assert report is not None
    coverage = {check.category: check.status for check in report.coverage}
    assert coverage["travel"] == coverage["overlap"] == "not_applicable"
    assert checked.save_eligible and checked.acknowledgement_required
    assert checked.repair.repaired_proposal is not None
    assert checked.repair.repaired_proposal.days[1].activities[0].start_time == "10:00"
    proposal = generated.generation.result.proposal
    moved = proposal.days[1].model_copy(
        update={"date": proposal.days[1].date + timedelta(days=1)}
    )
    wrong_dates = proposal.model_copy(update={"days": (proposal.days[0], moved)})
    assert review_synthetic_proposal(
        with_proposal(generated, wrong_dates), evidence
    ) == (InvalidFeasibilityInput("INVALID_PROPOSAL", "TRIP_DATES"))


def test_invalid_duration_cannot_be_fixed_by_shortening_or_waived() -> None:
    checked = review(
        first_day_times(generate(daily_end_minute=650), ("09:00", "09:20"))
    )
    assert checked.repair.failure_code == "NO_SUPPORTED_REPAIR"
    assert "INVALID_TIME_RANGE" in {
        issue.code for issue in checked.repair.original_report.issues
    }
    assert not checked.save_eligible and not checked.acknowledgement_required


def test_reject_inconsistent_route_observation_and_live_provenance() -> None:
    generated = generate(daily_end_minute=730)
    evidence = resolve_synthetic_evidence(generated)
    (route,) = evidence.routes
    dated = route.model_copy(update={"observed_at": datetime(2026, 12, 23, tzinfo=UTC)})
    assert review_synthetic_proposal(
        generated, evidence.model_copy(update={"routes": (dated,)})
    ) == (InvalidFeasibilityInput("INVALID_EVIDENCE"))
    result = generated.generation.result.model_copy(update={"mode": "live"})
    live = replace(generated, generation=replace(generated.generation, result=result))
    assert review_synthetic_proposal(live, evidence) == InvalidFeasibilityInput(
        "INVALID_PROPOSAL"
    )


def test_save_policy_defaults_to_block_on_inconsistent_final_report() -> None:
    checked = review(generate(daily_end_minute=730))
    repair = checked.repair
    report = repair.final_report
    assert report is not None and report.issues and checked.save_eligible
    malformed = (
        replace(report, issues=()),
        replace(report, coverage=report.coverage + report.coverage[:1]),
        replace(
            report, issues=(replace(report.issues[0], code="OUTSIDE_DAILY_WINDOW"),)
        ),
        replace(report, issues=(replace(report.issues[0], severity="error"),)),
        replace(
            report,
            coverage=tuple(
                replace(check, status="not_applicable")
                if check.category == "travel"
                else check
                for check in report.coverage
            ),
        ),
    )
    for final_report in (*malformed, None):
        assert _save_policy(
            replace(repair, final_report=final_report), preferences_applicable=False
        ) == (False, False)
