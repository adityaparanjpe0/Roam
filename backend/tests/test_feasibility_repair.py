"""Bounded greedy repair, preservation guards and full M7 revalidation, offline."""

from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta
from random import Random

import pytest

from app.domain.feasibility import InvalidFeasibilityInput, RepairResult
from app.domain.feasibility_temporal import validate_temporal
from app.schemas.feasibility import FeasibilityEvidence
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext
from app.services import feasibility_repair as service
from app.services.feasibility import prepare_feasibility, validate_feasibility
from tests.feasibility_fixtures import cost_data, feasibility_inputs, route_data
from tests.test_proposal_contracts import context_data


def repair_inputs(
    clocks=(("09:00", "10:00"), ("09:30", "10:30")),
    *,
    seconds=600,
    buffer=300,
    openings=None,
    day="2027-03-01",
    timezone="UTC",
    daily_start=480,
    daily_end=1200,
    cost=100,
    certainty="confirmed",
    days=1,
):
    count = len(clocks)
    raw = context_data(days, count * days)
    first = date.fromisoformat(day)
    raw["preferences"].update(
        start_date=day,
        end_date=(first + timedelta(days=days - 1)).isoformat(),
        timezone=timezone,
    )
    context = PlanningContext.model_validate(raw)
    proposal_days, candidates, routes = [], [], []
    for day_index in range(days):
        current = first + timedelta(days=day_index)
        activities = []
        for index, (start, end) in enumerate(clocks):
            number = day_index * count + index
            candidate_id = f"c_{number:08x}"
            activities.append(
                {"candidate_id": candidate_id, "start_time": start, "end_time": end}
            )
            hours = ((540, 1020),) if openings is None else openings[index]
            candidates.append(
                {
                    "candidate_id": candidate_id,
                    "location_id": f"synthetic:{number}",
                    "cost": cost_data(amount_minor=cost, certainty=certainty),
                    "availability": []
                    if hours is None
                    else [
                        {
                            "date": (current - timedelta(days=1)).isoformat(),
                            "status": "known",
                            "intervals": [],
                        },
                        {
                            "date": current.isoformat(),
                            "status": "known",
                            "intervals": [
                                {"start_minute": start, "end_minute": end}
                                for start, end in hours
                            ],
                        },
                    ],
                }
            )
            if index and seconds is not None:
                routes.append(
                    route_data(
                        origin_id=f"synthetic:{number - 1}",
                        destination_id=f"synthetic:{number}",
                        duration_seconds=seconds,
                    )
                )
        proposal_days.append({"date": current.isoformat(), "activities": activities})
    proposal = ItineraryProposalModel.model_validate({"days": proposal_days})
    evidence = FeasibilityEvidence.model_validate(
        {"candidates": candidates, "routes": routes}
    )
    policy = feasibility_inputs()[3].model_copy(
        update={
            "daily_start_minute": daily_start,
            "daily_end_minute": daily_end,
            "travel_buffer_seconds": buffer,
        }
    )
    return proposal, context, evidence, policy


def repair(inputs, **kwargs) -> RepairResult:
    result = service.repair_schedule(*inputs, **kwargs)
    assert isinstance(result, RepairResult)
    return result


def verify_candidate(inputs, result: RepairResult) -> None:
    assert result.repaired_proposal is not None
    proposal, context, evidence, policy = inputs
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
                for day in result.repaired_proposal.days
            ]
        }
    )
    assert (
        validate_feasibility(candidate, context, evidence, policy)
        == result.final_report
    )
    old = prepare_feasibility(proposal, context, evidence, policy)
    new = prepare_feasibility(candidate, context, evidence, policy)
    assert not isinstance(old, InvalidFeasibilityInput) and not isinstance(
        new, InvalidFeasibilityInput
    )
    old_times = {a.candidate_id: a for a in validate_temporal(old).activities}
    new_times = {a.candidate_id: a for a in validate_temporal(new).activities}
    assert old_times.keys() == new_times.keys()
    for candidate_id, previous in old_times.items():
        current = new_times[candidate_id]
        assert current.duration_seconds == previous.duration_seconds
        assert current.day == previous.day and current.start_utc >= previous.start_utc


def test_already_feasible_returns_unchanged_without_greedy_work(monkeypatch) -> None:
    inputs = repair_inputs(clocks=(("09:00", "10:00"), ("10:15", "11:15")))

    def deny(*args, **kwargs):
        raise AssertionError("No greedy pass is needed")

    monkeypatch.setattr(service, "forward_shift", deny)
    result = repair(inputs)
    assert result.outcome == "ALREADY_FEASIBLE"
    assert result.repaired_proposal == inputs[0].to_domain()
    assert result.changes == result.attempted_changes == ()
    assert result.activities_considered == result.windows_considered == 0


def test_overlap_repair_moves_only_the_flexible_activity_and_explains_why() -> None:
    inputs = repair_inputs()
    result = repair(inputs)
    assert result.outcome == "REPAIRED" and result.final_report.status == "FEASIBLE"
    (change,) = result.changes
    assert change.candidate_id == "c_00000001"
    assert (change.repaired_start_time, change.repaired_end_time) == ("10:15", "11:15")
    assert change.shift_seconds == 2700
    assert change.reasons == ("PREVIOUS_ACTIVITY", "TRAVEL_GAP")
    verify_candidate(inputs, result)


@pytest.mark.parametrize(
    "seconds,buffer,start", [(0, 0, "10:00"), (600, 300, "10:15"), (601, 300, "10:16")]
)
def test_arrival_rounds_up_to_a_representable_local_minute(
    seconds, buffer, start
) -> None:
    inputs = repair_inputs(seconds=seconds, buffer=buffer)
    result = repair(inputs)
    assert result.outcome == "REPAIRED"
    assert result.changes[0].repaired_start_time == start
    verify_candidate(inputs, result)


def test_insufficient_travel_gap_is_repaired_without_an_original_overlap() -> None:
    inputs = repair_inputs(clocks=(("09:00", "10:00"), ("10:05", "11:05")))
    result = repair(inputs)
    assert [i.code for i in result.original_report.issues] == [
        "INSUFFICIENT_TRAVEL_TIME"
    ]
    assert result.outcome == "REPAIRED" and result.changes[0].shift_seconds == 600


def test_cascading_changes_preserve_all_durations_and_order() -> None:
    inputs = repair_inputs(
        clocks=(
            ("09:00", "10:00"),
            ("09:30", "10:30"),
            ("10:00", "11:00"),
            ("10:30", "11:30"),
        ),
        seconds=300,
    )
    result = repair(inputs)
    assert result.outcome == "REPAIRED"
    assert [c.repaired_start_time for c in result.changes] == [
        "10:10",
        "11:20",
        "12:30",
    ]
    assert [c.shift_seconds for c in result.changes] == [2400, 4800, 7200]
    verify_candidate(inputs, result)


def test_single_activity_jumps_to_opening_and_multiple_windows_skip_lunch() -> None:
    inputs = repair_inputs(clocks=(("09:00", "10:00"),), openings=[((600, 720),)])
    result = repair(inputs)
    assert (
        result.outcome == "REPAIRED"
        and result.changes[0].repaired_start_time == "10:00"
    )
    assert result.changes[0].reasons == ("OPENING_HOURS",)
    inputs = repair_inputs(
        clocks=(("11:30", "12:30"),), openings=[((540, 720), (780, 1020))]
    )
    result = repair(inputs)
    assert (
        result.outcome == "REPAIRED"
        and result.changes[0].repaired_start_time == "13:00"
    )
    assert result.windows_considered == 2
    verify_candidate(inputs, result)


def test_early_daily_boundary_can_be_fixed_by_forward_shifting() -> None:
    inputs = repair_inputs(clocks=(("07:00", "08:00"),), openings=[((360, 1080),)])
    result = repair(inputs)
    assert result.outcome == "REPAIRED"
    assert result.changes[0].repaired_start_time == "08:00"
    assert "DAILY_BOUNDARY" in result.changes[0].reasons


def test_late_boundary_cannot_be_fixed_by_leaving_the_day() -> None:
    result = repair(
        repair_inputs(
            clocks=(("19:00", "20:00"), ("19:30", "20:30")),
            openings=[((540, 1380),)] * 2,
        )
    )
    assert result.outcome == "FAILED" and result.failure_code == "NO_FITTING_WINDOW"
    assert result.repaired_proposal is None and result.changes == ()


def test_fixed_first_activity_is_preserved() -> None:
    inputs = repair_inputs()
    result = repair(inputs, fixed_candidate_ids=frozenset({"c_00000000"}))
    assert result.outcome == "REPAIRED"
    assert (
        result.repaired_proposal.days[0].activities[0]
        == inputs[0].to_domain().days[0].activities[0]
    )
    verify_candidate(inputs, result)


def test_fixed_conflict_does_not_imply_no_feasible_schedule_exists() -> None:
    inputs = repair_inputs(seconds=0, buffer=0, openings=[((480, 1020),)] * 2)
    result = repair(inputs, fixed_candidate_ids=frozenset({"c_00000001"}))
    assert (
        result.outcome == "FAILED" and result.failure_code == "FIXED_ACTIVITY_CONFLICT"
    )
    proposal, context, evidence, policy = inputs
    day = proposal.days[0]
    earlier = day.activities[0].model_copy(
        update={"start_time": "08:30", "end_time": "09:30"}
    )
    alternative = proposal.model_copy(
        update={
            "days": (
                day.model_copy(update={"activities": (earlier, day.activities[1])}),
            )
        }
    )
    assert (
        validate_feasibility(alternative, context, evidence, policy).status
        == "FEASIBLE"
    )


def test_failed_prefix_changes_are_tentative_and_never_return_a_partial_proposal() -> (
    None
):
    inputs = repair_inputs(
        clocks=(("09:00", "10:00"), ("10:00", "11:00")),
        seconds=0,
        buffer=0,
        openings=[((660, 1020),), ((540, 1020),)],
    )
    before = deepcopy(inputs)
    result = repair(inputs, fixed_candidate_ids=frozenset({"c_00000001"}))
    assert (
        result.outcome == "FAILED" and result.failure_code == "FIXED_ACTIVITY_CONFLICT"
    )
    assert (
        result.repaired_proposal is None
        and result.changes == ()
        and result.final_report is None
    )
    assert result.attempted_changes[0].candidate_id == "c_00000000"
    assert result.blocked_candidate_id == "c_00000001" and inputs == before


@pytest.mark.parametrize(
    "kind", ["missing_route", "wrong_mode", "unavailable", "missing_hours", "closed"]
)
def test_missing_evidence_is_not_fabricated_and_closed_windows_fail(kind) -> None:
    inputs = repair_inputs(
        seconds=None if kind == "missing_route" else 600,
        openings=[((540, 1020),), None if kind == "missing_hours" else ()]
        if kind in {"missing_hours", "closed"}
        else None,
    )
    proposal, context, evidence, policy = inputs
    if kind == "wrong_mode":
        policy = policy.model_copy(update={"travel_mode": "driving"})
    elif kind == "unavailable":
        raw = evidence.model_dump(mode="json")
        raw["routes"][0].update(
            status="unavailable", duration_seconds=None, distance_meters=None
        )
        evidence = FeasibilityEvidence.model_validate(raw)
    result = repair((proposal, context, evidence, policy))
    assert result.outcome == "FAILED"
    assert result.failure_code == (
        "NO_FITTING_WINDOW" if kind == "closed" else "MISSING_EVIDENCE"
    )
    assert result.repaired_proposal is None


def test_completed_timing_repair_with_unknown_costs_is_unverified_not_success() -> None:
    inputs = repair_inputs(cost=None, certainty="unknown")
    result = repair(inputs)
    assert result.outcome == "UNVERIFIED" and result.changes
    assert result.final_report.status == "UNVERIFIED"
    assert all(i.severity != "error" for i in result.final_report.issues)
    assert "COST_UNKNOWN" in [i.code for i in result.final_report.issues]
    verify_candidate(inputs, result)


def test_unchanged_unknown_schedule_is_not_called_already_feasible() -> None:
    inputs = repair_inputs(
        clocks=(("09:00", "10:00"), ("10:15", "11:15")), cost=None, certainty="unknown"
    )
    result = repair(inputs)
    assert result.outcome == "UNVERIFIED" and result.changes == ()
    assert result.activities_considered == 0


def test_fixed_unknown_hours_remain_unverified() -> None:
    inputs = repair_inputs(openings=[None, ((540, 1020),)])
    result = repair(inputs, fixed_candidate_ids=frozenset({"c_00000000"}))
    assert result.outcome == "UNVERIFIED" and result.changes
    assert "HOURS_UNKNOWN" in [i.code for i in result.final_report.issues]
    verify_candidate(inputs, result)


@pytest.mark.parametrize("certainty", ["confirmed", "estimated"])
def test_budget_errors_do_not_trigger_a_temporal_repair_attempt(
    certainty, monkeypatch
) -> None:
    def deny(*args, **kwargs):
        raise AssertionError("A temporal shift cannot change prices")

    monkeypatch.setattr(service, "forward_shift", deny)
    result = repair(repair_inputs(cost=20000, certainty=certainty))
    assert result.outcome == "FAILED" and result.failure_code == "NO_SUPPORTED_REPAIR"
    assert result.activities_considered == 0


def test_invalid_duration_cannot_be_repaired_by_shortening() -> None:
    proposal, context, evidence, policy = repair_inputs()
    result = repair(
        (
            proposal,
            context,
            evidence,
            policy.model_copy(update={"max_activity_seconds": 1800}),
        )
    )
    assert result.outcome == "FAILED" and result.failure_code == "NO_SUPPORTED_REPAIR"


@pytest.mark.parametrize(
    "fixed", [frozenset({"c_deadbeef"}), frozenset({True}), {"c_00000000"}]
)
def test_invalid_fixed_constraints_have_a_separate_input_error(fixed) -> None:
    result = service.repair_schedule(*repair_inputs(), fixed_candidate_ids=fixed)
    assert result == InvalidFeasibilityInput("INVALID_REPAIR_CONSTRAINTS")


def test_invalid_original_input_keeps_m1_rejection() -> None:
    proposal, context, evidence, policy = repair_inputs()
    result = service.repair_schedule(
        proposal.model_copy(update={"days": ()}), context, evidence, policy
    )
    assert result == InvalidFeasibilityInput("INVALID_PROPOSAL", "INVALID_SCHEMA")


@pytest.mark.parametrize(
    "day,clocks,seconds",
    [
        ("2027-11-07", (("00:00", "00:30"), ("00:15", "00:45")), 3600),
        ("2027-03-14", (("00:30", "01:30"), ("01:00", "01:30")), 0),
    ],
)
def test_unsupported_timezone_candidate_fails_without_guessing_or_changing_duration(
    day, clocks, seconds
) -> None:
    inputs = repair_inputs(
        day=day,
        timezone="America/New_York",
        clocks=clocks,
        seconds=seconds,
        buffer=0,
        daily_start=0,
        daily_end=1440,
        openings=[((0, 1440),)] * 2,
    )
    result = repair(inputs)
    assert (
        result.outcome == "FAILED" and result.failure_code == "UNSUPPORTED_LOCAL_TIME"
    )
    assert result.repaired_proposal is None
    if day == "2027-11-07":
        proposal, context, evidence, policy = inputs
        original_day = proposal.days[0]
        later = original_day.activities[1].model_copy(
            update={"start_time": "02:00", "end_time": "02:30"}
        )
        alternative = proposal.model_copy(
            update={
                "days": (
                    original_day.model_copy(
                        update={"activities": (original_day.activities[0], later)}
                    ),
                )
            }
        )
        assert (
            validate_feasibility(alternative, context, evidence, policy).status
            == "FEASIBLE"
        )


def test_unchanged_dst_span_allows_later_repair() -> None:
    inputs = repair_inputs(
        day="2027-03-14",
        timezone="America/New_York",
        clocks=(("01:30", "03:30"), ("03:00", "04:00")),
        seconds=0,
        buffer=0,
        daily_start=0,
        daily_end=1440,
        openings=[((0, 1440),)] * 2,
    )
    result = repair(inputs)
    assert (
        result.outcome == "REPAIRED"
        and result.changes[0].repaired_start_time == "03:30"
    )
    verify_candidate(inputs, result)


def test_unsorted_storage_order_and_directed_route_identity_are_preserved() -> None:
    proposal, context, evidence, policy = repair_inputs(
        clocks=(("10:00", "11:00"), ("09:00", "10:30"))
    )
    raw = evidence.model_dump(mode="json")
    raw["routes"] = [
        route_data(
            origin_id="synthetic:1", destination_id="synthetic:0", duration_seconds=600
        )
    ]
    inputs = proposal, context, FeasibilityEvidence.model_validate(raw), policy
    result = repair(inputs)
    assert (
        result.outcome == "REPAIRED" and result.changes[0].candidate_id == "c_00000000"
    )
    assert [a.candidate_id for a in result.repaired_proposal.days[0].activities] == [
        "c_00000000",
        "c_00000001",
    ]
    verify_candidate(inputs, result)


def test_repeated_calls_preserve_inputs_and_are_deterministic() -> None:
    inputs = repair_inputs()
    before = deepcopy(inputs)
    result = repair(inputs)
    assert inputs == before and result == repair(inputs) == repair(deepcopy(inputs))
    proposal, context, evidence, policy = inputs
    reordered = evidence.model_copy(
        update={"candidates": tuple(reversed(evidence.candidates))}
    )
    assert repair((proposal, context, reordered, policy)) == result


def test_every_success_is_revalidated_and_a_failed_final_report_is_never_success(
    monkeypatch,
) -> None:
    original = service.validate_feasibility
    reports = []

    def record(*args):
        result = original(*args)
        reports.append(result)
        return result

    monkeypatch.setattr(service, "validate_feasibility", record)
    result = repair(repair_inputs())
    assert result.outcome == "REPAIRED" and len(reports) == 2
    assert result.final_report == reports[1] and reports[1].status == "FEASIBLE"
    reports.clear()

    def reject(*args):
        result = record(*args)
        return reports[0] if len(reports) == 2 else result

    monkeypatch.setattr(service, "validate_feasibility", reject)
    failed = repair(repair_inputs())
    assert failed.outcome == "FAILED" and failed.failure_code == "REVALIDATION_FAILED"
    assert failed.repaired_proposal is None and failed.changes == ()


def test_preservation_guard_rejects_a_shortened_draft_even_if_it_would_fit(
    monkeypatch,
) -> None:
    original = service.forward_shift

    def shorten(*args):
        draft = original(*args)
        day = draft.proposal.days[0]
        second = replace(day.activities[1], end_time="10:45")
        changed = replace(
            draft.proposal, days=(replace(day, activities=(day.activities[0], second)),)
        )
        return replace(draft, proposal=changed)

    monkeypatch.setattr(service, "forward_shift", shorten)
    result = repair(repair_inputs())
    assert result.outcome == "FAILED" and result.failure_code == "REVALIDATION_FAILED"


def test_maximum_schedule_is_bounded_and_repaired_without_cross_day_routes() -> None:
    inputs = repair_inputs(
        clocks=(
            ("09:00", "10:00"),
            ("09:30", "10:30"),
            ("10:00", "11:00"),
            ("10:30", "11:30"),
        ),
        days=14,
    )
    result = repair(inputs)
    assert result.outcome == "REPAIRED" and len(result.changes) == 42
    assert result.activities_considered == 56 and result.windows_considered == 42
    verify_candidate(inputs, result)


@pytest.mark.parametrize("seed", range(16))
def test_window_jump_agrees_with_test_only_minute_search_and_preserves_invariants(
    seed,
) -> None:
    rng = Random(seed)
    seconds, buffer = rng.randrange(1801), rng.randrange(301)
    openings = [((540, 1020),), ((540, 670), (780, 1020))]
    inputs = repair_inputs(seconds=seconds, buffer=buffer, openings=openings)
    result = repair(inputs)
    assert result.outcome == "REPAIRED"
    expected = next(
        minute
        for minute in range(570, 1020)
        if minute * 60 >= 600 * 60 + seconds + buffer
        and any(start <= minute and minute + 60 <= end for start, end in openings[1])
    )
    clock = result.repaired_proposal.days[0].activities[1].start_time
    assert int(clock[:2]) * 60 + int(clock[3:]) == expected
    assert result.activities_considered <= 2 and result.windows_considered <= 3
    verify_candidate(inputs, result)


def test_exact_daily_and_opening_closing_boundary_passes() -> None:
    inputs = repair_inputs(
        clocks=(("18:00", "19:00"), ("18:30", "19:30")),
        seconds=0,
        buffer=0,
        openings=[((540, 1200),)] * 2,
    )
    result = repair(inputs)
    assert result.outcome == "REPAIRED"
    assert result.changes[0].repaired_end_time == "20:00"
    verify_candidate(inputs, result)


def test_travel_overflow_is_a_bounded_failure_not_an_exception() -> None:
    result = repair(repair_inputs(day="9999-12-31", seconds=604800, buffer=0))
    assert result.outcome == "FAILED" and result.failure_code == "NO_FITTING_WINDOW"
    assert result.activities_considered == 2
