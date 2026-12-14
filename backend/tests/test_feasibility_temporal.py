"""Temporal policy/DST checks on real M1 snapshots; zero network or database I/O."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.feasibility import FeasibilitySnapshot, InvalidFeasibilityInput
from app.domain.feasibility_temporal import validate_temporal
from app.domain.itinerary_proposals import (
    ActivityProposal,
    DayProposal,
    ItineraryProposal,
)
from app.schemas.feasibility import FeasibilityEvidence, FeasibilityPolicyInput
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext
from app.services.feasibility import prepare_feasibility
from tests.feasibility_fixtures import feasibility_inputs
from tests.test_proposal_contracts import context_data


def temporal_snapshot(
    *,
    day: str = "2027-03-01",
    timezone: str = "America/New_York",
    clocks: tuple[tuple[str, str], ...] = (("09:00", "10:00"),),
    daily_start: int = 0,
    daily_end: int = 1440,
    minimum: int = 60,
    maximum: int = 86400,
) -> FeasibilitySnapshot:
    raw_context = context_data(1, len(clocks))
    raw_context["preferences"].update(start_date=day, end_date=day, timezone=timezone)
    context = PlanningContext.model_validate(raw_context)
    proposal = ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": day,
                    "activities": [
                        {
                            "candidate_id": f"c_{index:08x}",
                            "start_time": start,
                            "end_time": end,
                        }
                        for index, (start, end) in enumerate(clocks)
                    ],
                }
            ]
        }
    )
    policy = FeasibilityPolicyInput(
        daily_start_minute=daily_start,
        daily_end_minute=daily_end,
        min_activity_seconds=minimum,
        max_activity_seconds=maximum,
        travel_buffer_seconds=0,
        travel_mode="walking",
    )
    result = prepare_feasibility(proposal, context, FeasibilityEvidence(), policy)
    assert isinstance(result, FeasibilitySnapshot)
    return result


def test_regular_time_resolves_to_aware_utc_and_does_not_certify_snapshot() -> None:
    snapshot = temporal_snapshot()
    result = validate_temporal(snapshot)
    assert result.issues == ()
    interval = result.activities[0]
    assert interval.start_utc == datetime(2027, 3, 1, 14, tzinfo=UTC)
    assert interval.end_utc == datetime(2027, 3, 1, 15, tzinfo=UTC)
    assert interval.start_utc.tzinfo is UTC
    assert interval.duration_seconds == 3600
    assert interval.day == date(2027, 3, 1)
    assert snapshot.feasibility == "not_checked"


@pytest.mark.parametrize(
    "start,end,expected_issue",
    [
        (540, 600, False),
        (539, 600, False),
        (540, 601, False),
        (541, 600, True),
        (540, 599, True),
        (541, 599, True),
    ],
)
def test_exact_daily_bounds_and_one_minute_outside(start, end, expected_issue) -> None:
    snapshot = temporal_snapshot(daily_start=start, daily_end=end)
    result = validate_temporal(snapshot)
    if not expected_issue:
        assert result.issues == ()
        return
    (issue,) = result.issues
    assert issue.code == "OUTSIDE_DAILY_WINDOW"
    assert issue.day == date(2027, 3, 1)
    assert issue.candidate_ids == ("c_00000000",)
    assert issue.category == "temporal" and issue.severity == "error"


@pytest.mark.parametrize(
    "clocks", [(("00:00", "00:01"),), (("23:58", "23:59"),), (("00:00", "23:59"),)]
)
def test_first_and_last_representable_local_minutes(clocks) -> None:
    assert (
        validate_temporal(temporal_snapshot(timezone="UTC", clocks=clocks)).issues == ()
    )


@pytest.mark.parametrize(
    "minimum,maximum,required",
    [(3600, 3600, None), (3601, 86400, 3601), (60, 3599, 3599)],
)
def test_elapsed_duration_limits_are_inclusive(minimum, maximum, required) -> None:
    result = validate_temporal(temporal_snapshot(minimum=minimum, maximum=maximum))
    assert len(result.activities) == 1
    if required is None:
        assert result.issues == ()
    else:
        (issue,) = result.issues
        assert issue.code == "INVALID_TIME_RANGE"
        assert issue.details.actual_seconds == 3600
        assert issue.details.required_seconds == required


@pytest.mark.parametrize(
    "day,clocks,field,reason",
    [
        ("2027-03-14", (("02:30", "03:30"),), "Start", "does not exist"),
        ("2027-03-14", (("01:30", "02:30"),), "End", "does not exist"),
        ("2027-11-07", (("01:30", "02:30"),), "Start", "ambiguous"),
        ("2027-11-07", (("00:30", "01:30"),), "End", "ambiguous"),
    ],
)
def test_dst_gap_and_fold_endpoints_are_rejected(day, clocks, field, reason) -> None:
    result = validate_temporal(temporal_snapshot(day=day, clocks=clocks))
    (issue,) = result.issues
    assert issue.code == "INVALID_LOCAL_TIME"
    assert issue.message.startswith(field)
    assert reason in issue.message
    assert issue.details.actual_seconds is None
    assert result.activities == ()


@pytest.mark.parametrize(
    "day,clocks,expected",
    [
        ("2027-03-14", (("01:30", "03:30"),), 3600),
        ("2027-11-07", (("00:30", "02:30"),), 10800),
        ("2027-03-14", (("01:59", "03:00"),), 60),
        ("2027-03-14", (("03:00", "03:01"),), 60),
        ("2027-11-07", (("02:00", "02:01"),), 60),
    ],
)
def test_elapsed_duration_across_dst_uses_utc(day, clocks, expected) -> None:
    result = validate_temporal(
        temporal_snapshot(day=day, clocks=clocks, minimum=expected, maximum=expected)
    )
    assert result.issues == ()
    assert result.activities[0].duration_seconds == expected


def test_dst_duration_conflict_does_not_use_wall_clock_difference() -> None:
    result = validate_temporal(
        temporal_snapshot(day="2027-03-14", clocks=(("01:30", "03:30"),), minimum=7200)
    )
    (issue,) = result.issues
    assert issue.code == "INVALID_TIME_RANGE"
    assert issue.details.actual_seconds == 3600
    result = validate_temporal(
        temporal_snapshot(day="2027-11-07", clocks=(("00:30", "02:30"),), maximum=7200)
    )
    assert result.issues[0].details.actual_seconds == 10800


@pytest.mark.parametrize(
    "timezone,utc_start",
    [
        ("UTC", datetime(2027, 3, 1, 9, tzinfo=UTC)),
        ("Asia/Kolkata", datetime(2027, 3, 1, 3, 30, tzinfo=UTC)),
        ("Asia/Kathmandu", datetime(2027, 3, 1, 3, 15, tzinfo=UTC)),
        ("Pacific/Kiritimati", datetime(2027, 2, 28, 19, tzinfo=UTC)),
    ],
)
def test_destination_zone_and_local_trip_date_control_resolution(
    timezone, utc_start, monkeypatch
) -> None:
    snapshot = temporal_snapshot(timezone=timezone)
    monkeypatch.setenv("TZ", "Pacific/Honolulu")
    result = validate_temporal(snapshot)
    assert result.issues == ()
    assert result.activities[0].start_utc == utc_start
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    assert result == validate_temporal(snapshot)


def test_utc_next_day_is_still_inside_local_trip_date() -> None:
    result = validate_temporal(
        temporal_snapshot(timezone="Pacific/Honolulu", clocks=(("23:00", "23:59"),))
    )
    assert result.issues == ()
    assert result.activities[0].start_utc.date() == date(2027, 3, 2)
    assert result.activities[0].day == date(2027, 3, 1)


@pytest.mark.parametrize(
    "day,start,end,seconds",
    [
        ("2027-10-03", "01:30", "03:00", 3600),
        ("2027-04-04", "00:30", "02:30", 9000),
    ],
)
def test_half_hour_dst_transition(day, start, end, seconds) -> None:
    result = validate_temporal(
        temporal_snapshot(
            day=day, timezone="Australia/Lord_Howe", clocks=((start, end),)
        )
    )
    assert result.issues == ()
    assert result.activities[0].duration_seconds == seconds


@pytest.mark.parametrize(
    "day,start,end,reason",
    [
        ("2027-10-03", "02:15", "03:00", "does not exist"),
        ("2027-04-04", "01:45", "02:30", "ambiguous"),
    ],
)
def test_half_hour_dst_unresolvable_endpoints(day, start, end, reason) -> None:
    result = validate_temporal(
        temporal_snapshot(
            day=day, timezone="Australia/Lord_Howe", clocks=((start, end),)
        )
    )
    assert result.activities == ()
    assert reason in result.issues[0].message


def test_skipped_destination_date_is_not_silently_shifted() -> None:
    result = validate_temporal(
        temporal_snapshot(day="2011-12-30", timezone="Pacific/Apia")
    )
    assert result.activities == ()
    assert len(result.issues) == 2
    assert all(
        i.code == "INVALID_LOCAL_TIME" and "does not exist" in i.message
        for i in result.issues
    )


@pytest.mark.parametrize(
    "day,timezone,clocks",
    [
        ("0001-01-01", "Asia/Tokyo", (("00:00", "01:00"),)),
        ("9999-12-31", "America/New_York", (("23:00", "23:59"),)),
    ],
)
def test_utc_range_overflow_is_a_structured_issue(day, timezone, clocks) -> None:
    result = validate_temporal(
        temporal_snapshot(day=day, timezone=timezone, clocks=clocks)
    )
    assert result.activities == ()
    assert all(
        i.code == "INVALID_LOCAL_TIME" and "UTC instant" in i.message
        for i in result.issues
    )
    assert len(result.issues) == 2


@pytest.mark.parametrize("day", ["0001-01-01", "9999-12-31", "2028-02-29"])
def test_calendar_extremes_and_leap_day_work_when_representable(day) -> None:
    assert validate_temporal(temporal_snapshot(day=day, timezone="UTC")).issues == ()


@pytest.mark.parametrize(
    "start,end",
    [
        ("23:00", "01:00"),
        ("09:00", "09:00"),
        ("10:00", "09:00"),
        ("24:00", "25:00"),
        ("bad", "10:00"),
    ],
)
def test_shared_boundary_owns_overnight_and_malformed_time_rejection(
    start, end
) -> None:
    proposal, context, evidence, policy = feasibility_inputs()
    day = proposal.days[0]
    bad_activity = day.activities[0].model_copy(
        update={"start_time": start, "end_time": end}
    )
    invalid = proposal.model_copy(
        update={"days": (day.model_copy(update={"activities": (bad_activity,)}),)}
    )
    assert prepare_feasibility(
        invalid, context, evidence, policy
    ) == InvalidFeasibilityInput("INVALID_PROPOSAL", "INVALID_SCHEMA")


@pytest.mark.parametrize("change", ["before", "after", "duplicate", "missing"])
def test_existing_trip_date_and_day_coverage_rejections_are_preserved(change) -> None:
    proposal, context, evidence, policy = feasibility_inputs()
    day = proposal.days[0]
    days = {
        "before": (day.model_copy(update={"date": date(2027, 2, 28)}),),
        "after": (day.model_copy(update={"date": date(2027, 3, 2)}),),
        "duplicate": (day, day),
        "missing": (),
    }[change]
    result = prepare_feasibility(
        proposal.model_copy(update={"days": days}), context, evidence, policy
    )
    assert isinstance(result, InvalidFeasibilityInput)
    assert result.proposal_code == (
        "INVALID_SCHEMA" if change == "missing" else "TRIP_DATES"
    )


@pytest.mark.parametrize("offset", [-1, 1])
def test_domain_trip_containment_guard(offset) -> None:
    snapshot = temporal_snapshot()
    day = snapshot.proposal.days[0]
    # Deliberately break a trusted snapshot to exercise the local containment guard.
    invalid = replace(
        snapshot,
        proposal=ItineraryProposal(
            (replace(day, date=day.date + timedelta(days=offset)),)
        ),
    )
    result = validate_temporal(invalid)
    assert result.activities == ()
    (issue,) = result.issues
    assert issue.code == "OUTSIDE_TRIP_DATES"
    assert issue.candidate_ids == ("c_00000000",)


def test_first_and_last_trip_dates_are_inclusive() -> None:
    raw_context = context_data(2, 2)
    context = PlanningContext.model_validate(raw_context)
    proposal = ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": day,
                    "activities": [
                        {
                            "candidate_id": f"c_{index:08x}",
                            "start_time": "09:00",
                            "end_time": "10:00",
                        }
                    ],
                }
                for index, day in enumerate(("2027-03-01", "2027-03-02"))
            ]
        }
    )
    snapshot = prepare_feasibility(
        proposal, context, FeasibilityEvidence(), feasibility_inputs()[3]
    )
    assert isinstance(snapshot, FeasibilitySnapshot)
    result = validate_temporal(snapshot)
    assert result.issues == ()
    assert [a.day for a in result.activities] == [
        snapshot.trip.start_date,
        snapshot.trip.end_date,
    ]


def test_unsorted_overlapping_and_touching_activities_are_not_checked_for_overlap() -> (
    None
):
    snapshot = temporal_snapshot(
        clocks=(
            ("11:00", "12:00"),
            ("09:00", "10:00"),
            ("09:30", "10:30"),
            ("10:30", "11:00"),
        )
    )
    result = validate_temporal(snapshot)
    assert result.issues == ()
    assert [a.candidate_id for a in result.activities] == [
        f"c_{index:08x}" for index in range(4)
    ]


def test_immutable_deterministic_results_and_original_snapshot_preservation() -> None:
    snapshot = temporal_snapshot(
        day="2027-03-14",
        clocks=(("01:00", "02:30"), ("03:00", "04:00")),
        daily_start=90,
        maximum=1800,
    )
    before = deepcopy(snapshot)
    result = validate_temporal(snapshot)
    assert snapshot == before
    assert (
        result == validate_temporal(snapshot) == validate_temporal(deepcopy(snapshot))
    )
    assert [i.code for i in result.issues] == [
        "OUTSIDE_DAILY_WINDOW",
        "INVALID_LOCAL_TIME",
        "INVALID_TIME_RANGE",
    ]
    assert len(result.activities) == 1
    with pytest.raises(FrozenInstanceError):
        setattr(result.activities[0], "start_utc", datetime(2030, 1, 1, tzinfo=UTC))
    with pytest.raises(FrozenInstanceError):
        setattr(result.issues[0], "message", "changed")


def test_domain_elapsed_duration_guard_does_not_roll_end_into_tomorrow() -> None:
    snapshot = temporal_snapshot(timezone="UTC")
    day = snapshot.trip.start_date
    invalid = replace(
        snapshot,
        proposal=ItineraryProposal(
            (DayProposal(day, (ActivityProposal("c_00000000", "23:00", "01:00"),)),)
        ),
    )
    result = validate_temporal(invalid)
    assert result.activities == ()
    (issue,) = result.issues
    assert issue.code == "INVALID_TIME_RANGE"
    assert "overnight" in issue.message
    assert issue.details.actual_seconds == -79200


@pytest.mark.parametrize("hour", range(23))
def test_generated_ordinary_utc_intervals_match_integer_duration_oracle(hour) -> None:
    snapshot = temporal_snapshot(
        timezone="UTC", clocks=((f"{hour:02}:00", f"{hour + 1:02}:00"),)
    )
    result = validate_temporal(snapshot)
    assert result.issues == ()
    assert result.activities[0].duration_seconds == 60 * 60


@pytest.mark.parametrize("end_date", ["2027-02-28", "2027-03-15"])
def test_invalid_trip_ranges_stay_with_existing_boundary(end_date) -> None:
    proposal, context, evidence, policy = feasibility_inputs()
    preferences = context.preferences.model_copy(update={"end_date": end_date})
    invalid_context = context.model_copy(update={"preferences": preferences})
    assert prepare_feasibility(
        proposal, invalid_context, evidence, policy
    ) == InvalidFeasibilityInput("INVALID_CONTEXT")


def test_candidate_duration_estimate_is_not_a_policy_limit() -> None:
    snapshot = temporal_snapshot()
    snapshot = replace(
        snapshot,
        candidates=(replace(snapshot.candidates[0], estimated_duration_minutes=120),),
    )
    assert validate_temporal(snapshot).issues == ()


def test_maximum_pr15_schedule_has_56_resolved_intervals() -> None:
    context = PlanningContext.model_validate(context_data(14, 56))
    proposal = ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": (date(2027, 3, 1) + timedelta(days=day)).isoformat(),
                    "activities": [
                        {
                            "candidate_id": f"c_{day * 4 + activity:08x}",
                            "start_time": f"{9 + activity:02}:00",
                            "end_time": f"{10 + activity:02}:00",
                        }
                        for activity in range(4)
                    ],
                }
                for day in range(14)
            ]
        }
    )
    snapshot = prepare_feasibility(
        proposal, context, FeasibilityEvidence(), feasibility_inputs()[3]
    )
    assert isinstance(snapshot, FeasibilitySnapshot)
    result = validate_temporal(snapshot)
    assert result.issues == ()
    assert len(result.activities) == 56
