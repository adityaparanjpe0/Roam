"""Regression coverage for offline manual validation and acknowledgement."""

from dataclasses import replace
from datetime import date, timedelta
from uuid import UUID

import pytest

from app.domain.feasibility import AvailabilityDay, OpeningInterval
from app.domain.manual_evidence import HoursEvidence
from app.domain.manual_feasibility import evaluate_manual_schedule
from app.domain.manual_schedule import ActivityCost, ManualScheduleError, ScheduleDay
from app.schemas.itinerary_mutations import ManualItineraryMutationRequest
from app.services.manual_itinerary_validation import validate_manual_mutation
from tests.test_manual_evidence import AB, CURRENT, NOW, PLACES, reconcile
from tests.test_manual_itinerary_commands import (
    FIRST,
    NEW_DAY,
    NEW_STOP,
    SECOND,
    add,
    edit,
    lock_command,
    move,
    time_on,
)
from tests.test_manual_itinerary_commands import (
    schedule as schedule,
)

A, B = UUID(int=2), UUID(int=3)
OWNER, TRIP = UUID(int=20), UUID(int=21)


def hours_for(location, *intervals):
    return (
        HoursEvidence(
            location, AvailabilityDay(FIRST - timedelta(days=1), "known", ()), CURRENT
        ),
        HoursEvidence(location, AvailabilityDay(FIRST, "known", intervals), CURRENT),
    )


OPEN = hours_for("a", OpeningInterval(9 * 60, 19 * 60)) + hours_for(
    "b", OpeningInterval(9 * 60, 19 * 60)
)


def validate(
    schedule,
    command,
    *,
    hours=OPEN,
    routes=(AB,),
    token=None,
    version=3,
    owner=OWNER,
    trip=TRIP,
    new_id=NEW_STOP,
    as_of=NOW,
):
    request = ManualItineraryMutationRequest.model_validate(
        {"base_version": version, "operation": command, "acknowledgement_token": token}
    )
    return validate_manual_mutation(
        schedule,
        request,
        owner_id=owner,
        trip_id=trip,
        hours=hours,
        places=PLACES,
        routes=routes,
        as_of=as_of,
        trusted_day_id=NEW_DAY,
        trusted_activity_id=new_id,
    )


def errors(result):
    return tuple(
        issue for issue in result.feasibility.issues if issue.severity == "error"
    )


def warnings(result):
    return {
        issue.code for issue in result.feasibility.issues if issue.severity == "warning"
    }


@pytest.mark.parametrize(
    ("start", "end", "code"),
    [
        ("10:30", "11:30", "ACTIVITY_OVERLAP"),
        ("11:19", "12:19", "INSUFFICIENT_TRAVEL_TIME"),
    ],
)
def test_known_schedule_conflicts_block_without_repair(schedule, start, end, code):
    result = validate(schedule, move(3, FIRST, start, end), token="0" * 64)
    assert not result.can_apply and result.acknowledgement_required is None
    (issue,) = errors(result)
    assert issue.code == code and issue.activity_ids == (A, B)
    assert result.projected.schedule.find(B)[1].starts_at.strftime("%H:%M") == start
    assert schedule.find(B)[1].starts_at.hour == 15


def test_unknown_route_below_known_buffer_is_not_waivable(schedule):
    result = validate(schedule, move(3, FIRST, "11:10", "12:10"), routes=())
    (issue,) = errors(result)
    assert issue.code == "INSUFFICIENT_TRAVEL_TIME"
    assert issue.details.actual_seconds == 600
    assert issue.details.route_duration_seconds is None
    assert result.acknowledgement_required is None


def test_exact_known_travel_gap_passes_with_verified_hours(schedule):
    result = validate(schedule, move(3, FIRST, "11:20", "12:20"))
    assert result.can_apply and not errors(result)
    assert warnings(result) == {"BUDGET_UNKNOWN"}


def test_unknown_travel_worsens_only_when_gap_shrinks(schedule):
    unchanged = validate(schedule, lock_command(2, True), routes=())
    assert unchanged.can_apply and "ROUTE_UNVERIFIED" in warnings(unchanged)
    improved = validate(schedule, move(3, FIRST, "16:00", "17:00"), routes=())
    assert improved.can_apply
    command = move(3, FIRST, "14:00", "15:00")
    result = validate(schedule, command, routes=())
    details = result.acknowledgement_required
    assert not result.can_apply and details is not None and not errors(result)
    assert [(f.code, f.activity_ids) for f in details.findings] == [
        ("ROUTE_UNVERIFIED", (A, B))
    ]
    assert result.projected.evidence[1].incoming_travel.duration_seconds is None
    assert validate(
        schedule, command, routes=(), token=details.acknowledgement_token
    ).can_apply


def test_stale_travel_is_unknown_and_unrelated_edit_does_not_prompt(schedule):
    result = validate(schedule, lock_command(2, True), as_of=CURRENT.fresh_until)
    assert result.can_apply and {"ROUTE_UNVERIFIED", "HOURS_UNKNOWN"} <= warnings(
        result
    )


def test_moving_departure_can_lose_a_previously_verified_leg(schedule):
    scoped = replace(AB, departure_window=(time_on(FIRST, 11), time_on(FIRST, 12)))
    result = validate(schedule, move(2, FIRST, "09:00", "10:00"), routes=(scoped,))
    details = result.acknowledgement_required
    assert details is not None
    assert [(f.code, f.activity_ids) for f in details.findings] == [
        ("ROUTE_UNVERIFIED", (A, B))
    ]
    assert not errors(result)


def test_unknown_hours_interval_expansion_prompts_but_narrowing_does_not(schedule):
    assert validate(schedule, move(3, FIRST, "15:15", "15:45"), hours=()).can_apply
    result = validate(schedule, move(3, FIRST, "15:15", "16:15"), hours=())
    details = result.acknowledgement_required
    assert details is not None
    assert [(f.code, f.activity_ids) for f in details.findings] == [
        ("HOURS_UNKNOWN", (B,))
    ]


def test_known_closure_blocks_even_on_unrelated_edit(schedule):
    closed = OPEN[:2] + hours_for("b", OpeningInterval(9 * 60, 14 * 60))
    result = validate(schedule, lock_command(2, True), hours=closed, token="0" * 64)
    (issue,) = errors(result)
    assert issue.code == "PLACE_CLOSED" and issue.activity_ids == (B,)
    assert not result.can_apply and result.acknowledgement_required is None


def test_identity_change_keeps_uuid_but_requires_review(schedule):
    result = validate(schedule, edit(3, title="Different place"), hours=(), routes=())
    details = result.acknowledgement_required
    assert details is not None
    assert {(f.code, f.activity_ids) for f in details.findings} == {
        ("HOURS_UNKNOWN", (B,)),
        ("ROUTE_UNVERIFIED", (A, B)),
    }
    assert result.projected.schedule.find(B)[1].origin == "user_entered"


def test_addition_ack_uses_marker_and_is_stable_across_provisional_ids(schedule):
    command = add()
    result = validate(schedule, command)
    details = result.acknowledgement_required
    assert details is not None and details.base_version == 3
    assert {
        (f.code, f.activity_ids, f.includes_new_activity) for f in details.findings
    } == {
        ("HOURS_UNKNOWN", (), True),
        ("ROUTE_UNVERIFIED", (A,), True),
        ("ROUTE_UNVERIFIED", (B,), True),
    }
    assert validate(
        schedule, command, token=details.acknowledgement_token, new_id=UUID(int=77)
    ).can_apply


def test_token_is_scoped_to_owner_trip_version_command_and_recomputed_findings(
    schedule,
):
    command = move(3, FIRST, "14:00", "15:00")
    # Initially only the tighter unverified leg needs acknowledgement.
    result = validate(schedule, command, routes=())
    details = result.acknowledgement_required
    assert details is not None
    token = details.acknowledgement_token
    variants = (
        validate(schedule, command, routes=(), token=token, owner=UUID(int=22)),
        validate(schedule, command, routes=(), token=token, trip=UUID(int=23)),
        validate(schedule, command, routes=(), token=token, version=4),
        validate(schedule, move(3, FIRST, "13:30", "14:30"), routes=(), token=token),
        validate(schedule, command, routes=(), token=token, hours=()),
    )
    for changed in variants:
        assert not changed.can_apply and changed.acknowledgement_required is not None
        assert changed.acknowledgement_required.acknowledgement_token != token
    # Even a previously valid token cannot waive later applicable known travel.
    blocked = validate(
        schedule, command, token=token, routes=(replace(AB, duration_seconds=4 * 3600),)
    )
    assert not blocked.can_apply and blocked.acknowledgement_required is None
    assert [issue.code for issue in errors(blocked)] == ["INSUFFICIENT_TRAVEL_TIME"]


def test_cost_override_replaces_prior_cost_and_retains_locked_commitment(schedule):
    day = schedule.days[0]
    locked = replace(day.activities[0], locked=True)
    before = replace(
        schedule, days=(replace(day, activities=(locked, day.activities[1])),)
    )
    group_cost = {"amount_minor": 800, "basis": "group"}
    result = validate(before, edit(3, cost=group_cost))
    assert result.can_apply
    assert result.projected.schedule.find(A)[1] == locked
    assert result.projected.schedule.find(B)[1].cost == ActivityCost(
        800, "group", "user"
    )
    assert result.feasibility.budget.known_group_minor == 3200  # 1200*2 + 800
    assert result.feasibility.user_group_minor == 800
    with pytest.raises(ManualScheduleError, match="LOCKED_ACTIVITY"):
        validate(before, edit(2, cost=group_cost))
    unlocked = validate(before, lock_command(2, False))
    assert unlocked.can_apply
    assert unlocked.projected.schedule.find(A)[1] == replace(locked, locked=False)


@pytest.mark.parametrize(
    ("other_cost", "expected_code"),
    [
        (ActivityCost(basis="group"), "BUDGET_EXCEEDED"),
        (ActivityCost(1200, "group", "estimated"), "ESTIMATED_BUDGET_EXCEEDED"),
    ],
)
def test_budget_overrun_blocks_even_with_unknowns_or_estimates(
    schedule,
    other_cost,
    expected_code,
):
    day = schedule.days[0]
    second = replace(day.activities[1], cost=other_cost)
    before = replace(
        schedule,
        trip=replace(schedule.trip, budget_per_person_minor=1500),
        days=(replace(day, activities=(day.activities[0], second)),),
    )
    amount = 3100 if expected_code == "BUDGET_EXCEEDED" else 2400
    result = validate(before, edit(cost={"amount_minor": amount, "basis": "group"}))
    (issue,) = errors(result)
    assert issue.code == expected_code and not result.can_apply
    assert result.acknowledgement_required is None
    assert result.feasibility.budget.unknown_cost_count == (
        other_cost.amount_minor is None
    )


def test_zero_is_known_and_clearing_does_not_keep_old_estimate(schedule):
    before = replace(schedule, trip=replace(schedule.trip, budget_per_person_minor=0))
    day = before.days[0]
    zero = replace(day.activities[1], cost=ActivityCost(0, "per_person", "confirmed"))
    before = replace(before, days=(replace(day, activities=(day.activities[0], zero)),))
    result = validate(before, edit(2, cost=None))
    assert result.can_apply and warnings(result) == {"COST_UNKNOWN"}
    assert result.feasibility.budget.unknown_cost_count == 1
    assert result.feasibility.budget.known_group_minor == 0
    explicit = validate(before, edit(2, cost={"amount_minor": 0, "basis": "group"}))
    assert explicit.can_apply and explicit.feasibility.budget.unknown_cost_count == 0


def test_final_removal_keeps_empty_days_and_has_no_route_or_hours_findings(schedule):
    day = replace(schedule.days[0], activities=(schedule.find(A)[1],))
    before = replace(schedule, days=(day, schedule.days[1]))
    command = {"type": "remove_activity", "activity_id": A}
    with pytest.raises(
        ManualScheduleError, match="FINAL_REMOVAL_CONFIRMATION_REQUIRED"
    ):
        validate(before, command)
    result = validate(before, command | {"confirm_empty_itinerary": True})
    assert result.can_apply and warnings(result) == {"BUDGET_UNKNOWN"}
    assert result.feasibility.budget.known_group_minor == 0
    assert result.projected.schedule.days == (
        ScheduleDay(day.id, FIRST, summary=day.summary),
        before.days[1],
    )
    no_day_rows = replace(schedule, days=())
    assert (
        evaluate_manual_schedule(
            reconcile(no_day_rows, no_day_rows)
        ).budget.unknown_cost_count
        == 0
    )
    added = validate(no_day_rows, add(SECOND))
    assert added.acknowledgement_required is not None


@pytest.mark.parametrize(
    ("day", "start", "end", "failure"),
    [
        (date(2027, 3, 14), "02:15", "03:15", "INVALID_LOCAL_TIME"),
        (date(2027, 11, 7), "01:15", "02:15", "INVALID_LOCAL_TIME"),
        (date(2027, 3, 14), "01:50", "03:10", "INVALID_TIME_RANGE"),
        (date(2027, 3, 14), "00:00", "01:00", "OUTSIDE_DAILY_WINDOW"),
    ],
)
def test_dst_and_daily_policy_fail_before_acknowledgement(
    schedule, day, start, end, failure
):
    before = replace(
        schedule,
        days=(),
        trip=replace(
            schedule.trip, start_date=day, end_date=day, timezone="America/New_York"
        ),
        policy=replace(schedule.policy, daily_start_minute=60),
    )
    with pytest.raises(ManualScheduleError, match=failure):
        validate(before, add(day, start, end), token="0" * 64)


def test_validator_rejects_nonchronological_projection(schedule):
    day = schedule.days[0]
    bad = replace(schedule, days=(replace(day, activities=day.activities[::-1]),))
    with pytest.raises(ManualScheduleError, match="INVALID_ACTIVITY_ORDER"):
        evaluate_manual_schedule(reconcile(bad, bad))
