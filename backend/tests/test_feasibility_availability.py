"""Synthetic operating hours through the real M1/M2 boundary and union utilities."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, date, datetime, timedelta
from random import Random

import pytest

from app.domain.feasibility import FeasibilitySnapshot
from app.domain.feasibility_availability import (
    OperatingWindow,
    contains_operating_interval,
    merge_opening_windows,
    normalize_availability,
    validate_availability,
)
from app.domain.feasibility_temporal import validate_temporal
from app.schemas.feasibility import FeasibilityEvidence
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext
from app.services.feasibility import prepare_feasibility
from tests.feasibility_fixtures import feasibility_inputs
from tests.test_proposal_contracts import context_data


def hours_records(
    windows: tuple[tuple[int, int], ...] | None = ((540, 1020),),
    *,
    day: str = "2027-03-01",
    previous: tuple[tuple[int, int], ...] | None = (),
) -> list[dict[str, object]]:
    """None omits an anchor; () explicitly closes it. Default previous is known."""
    target = date.fromisoformat(day)
    records = []
    anchors = [(target, windows)]
    if target > date.min:
        anchors.append((target - timedelta(days=1), previous))
    for anchor, intervals in anchors:
        if intervals is not None:
            records.append(
                {
                    "date": anchor.isoformat(),
                    "status": "known",
                    "intervals": [
                        {"start_minute": start, "end_minute": end}
                        for start, end in intervals
                    ],
                }
            )
    return records


def hours_snapshot(
    records: list[dict[str, object]] | None,
    *,
    day: str = "2027-03-01",
    timezone: str = "America/New_York",
    clocks: tuple[tuple[str, str], ...] = (("10:00", "11:00"),),
) -> FeasibilitySnapshot:
    data = context_data(1, len(clocks))
    data["preferences"].update(start_date=day, end_date=day, timezone=timezone)
    context = PlanningContext.model_validate(data)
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
    evidence = FeasibilityEvidence.model_validate(
        {
            "candidates": [
                {"candidate_id": candidate.candidate_id, "availability": records}
                for candidate in context.candidates
            ]
        }
        if records is not None
        else {}
    )
    policy = feasibility_inputs()[3].model_copy(
        update={
            "daily_start_minute": 0,
            "daily_end_minute": 1440,
            "max_activity_seconds": 86400,
        }
    )
    result = prepare_feasibility(proposal, context, evidence, policy)
    assert isinstance(result, FeasibilitySnapshot)
    return result


@pytest.mark.parametrize(
    "start,end,status",
    [
        ("10:00", "11:00", "available"),
        ("09:00", "17:00", "available"),
        ("09:00", "10:00", "available"),
        ("16:00", "17:00", "available"),
        ("08:59", "10:00", "closed"),
        ("16:00", "17:01", "closed"),
        ("08:00", "18:00", "closed"),
        ("17:00", "18:00", "closed"),
    ],
)
def test_full_containment_and_exact_boundaries(start, end, status) -> None:
    snapshot = hours_snapshot(hours_records(), clocks=((start, end),))
    result = validate_availability(snapshot, validate_temporal(snapshot))
    (check,) = result.checks
    assert check.status == status
    assert check.windows.complete
    if status == "closed":
        (issue,) = result.issues
        assert issue.code == "PLACE_CLOSED" and issue.severity == "error"
        assert issue.category == "hours" and issue.day == snapshot.trip.start_date
        assert issue.candidate_ids == ("c_00000000",)
    else:
        assert result.issues == ()


@pytest.mark.parametrize(
    "start,end,status",
    [
        ("09:00", "12:00", "available"),
        ("13:00", "17:00", "available"),
        ("11:00", "14:00", "closed"),
        ("12:00", "13:00", "closed"),
    ],
)
def test_split_openings_preserve_midday_closure(start, end, status) -> None:
    snapshot = hours_snapshot(
        hours_records(((540, 720), (780, 1020))), clocks=((start, end),)
    )
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == status
    assert len(result.checks[0].windows.intervals) == 2


@pytest.mark.parametrize(
    "windows",
    [
        ((540, 720), (720, 1020)),
        ((600, 900), (540, 1020)),
        ((780, 1020), (540, 840)),
    ],
)
def test_touching_overlapping_and_nested_windows_merge_without_false_gaps(
    windows,
) -> None:
    snapshot = hours_snapshot(hours_records(windows), clocks=(("11:00", "14:00"),))
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.issues == ()
    assert result.checks[0].status == "available"
    assert len(result.checks[0].windows.intervals) == 1


def test_explicitly_closed_anchors_confirm_closure() -> None:
    snapshot = hours_snapshot(hours_records(()))
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "closed"
    assert result.checks[0].windows.intervals == ()
    assert result.checks[0].windows.complete


@pytest.mark.parametrize(
    "records", [None, [], [{"date": "2027-03-01", "status": "unknown"}]]
)
def test_missing_and_explicit_unknown_hours_are_not_unrestricted(records) -> None:
    snapshot = hours_snapshot(records)
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "unknown"
    (issue,) = result.issues
    assert issue.code == "HOURS_UNKNOWN" and issue.severity == "warning"


def test_known_current_closure_with_missing_previous_carry_is_unverified() -> None:
    snapshot = hours_snapshot(hours_records((), previous=None))
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "unknown"
    assert result.checks[0].windows.unknown_reasons == ("previous_hours_unknown",)


def test_positive_known_window_can_prove_containment_despite_unknown_other_anchor() -> (
    None
):
    snapshot = hours_snapshot(hours_records(previous=None))
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "available" and result.issues == ()
    assert not result.checks[0].windows.complete


@pytest.mark.parametrize(
    "start,end,status",
    [
        ("00:00", "02:00", "available"),
        ("00:30", "01:30", "available"),
        ("01:30", "02:01", "closed"),
        ("02:00", "03:00", "closed"),
    ],
)
def test_previous_overnight_hours_and_closed_current_anchor(start, end, status) -> None:
    snapshot = hours_snapshot(
        hours_records((), previous=((1320, 1560),)), clocks=((start, end),)
    )
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == status


def test_previous_carry_can_prove_availability_when_current_hours_are_missing() -> None:
    snapshot = hours_snapshot(
        hours_records(None, previous=((1320, 1560),)), clocks=(("00:30", "01:30"),)
    )
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "available" and result.issues == ()
    assert not result.checks[0].windows.complete


def test_current_overnight_opening_does_not_authorize_overnight_activity() -> None:
    snapshot = hours_snapshot(
        hours_records(((1320, 1560),)), clocks=(("22:00", "23:59"),)
    )
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "available"
    assert result.checks[0].windows.intervals[0].end_utc.date() == date(2027, 3, 2)
    # PR #15/M1 still reject end-before-start; M5 never changes proposal dates.
    assert snapshot.proposal.days[0].activities[0].end_time == "23:59"


def test_previous_midnight_close_does_not_open_the_next_day() -> None:
    snapshot = hours_snapshot(
        hours_records((), previous=((1320, 1440),)), clocks=(("00:00", "01:00"),)
    )
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "closed"


@pytest.mark.parametrize(
    "day,timezone,windows,clocks",
    [
        ("2027-03-14", "America/New_York", ((60, 240),), (("01:30", "03:30"),)),
        ("2027-11-07", "America/New_York", ((0, 180),), (("00:30", "02:30"),)),
        ("2027-10-03", "Australia/Lord_Howe", ((60, 240),), (("01:30", "03:30"),)),
        ("2027-03-01", "Pacific/Kiritimati", ((540, 720),), (("09:00", "10:00"),)),
        ("2027-03-01", "Asia/Kathmandu", ((540, 720),), (("09:00", "10:00"),)),
    ],
)
def test_destination_local_hours_and_unambiguous_dst_spanning_windows(
    day, timezone, windows, clocks
) -> None:
    snapshot = hours_snapshot(
        hours_records(windows, day=day), day=day, timezone=timezone, clocks=clocks
    )
    temporal = validate_temporal(snapshot)
    assert temporal.issues == ()
    result = validate_availability(snapshot, temporal)
    assert result.issues == () and result.checks[0].status == "available"


@pytest.mark.parametrize(
    "day,windows,clocks",
    [
        ("2027-03-14", ((150, 240),), (("03:00", "03:30"),)),
        ("2027-03-14", ((60, 150),), (("03:00", "03:30"),)),
        ("2027-11-07", ((90, 180),), (("02:00", "02:30"),)),
        ("2027-11-07", ((0, 90),), (("02:00", "02:30"),)),
    ],
)
def test_ambiguous_or_nonexistent_hour_endpoints_are_uncertainty(
    day, windows, clocks
) -> None:
    snapshot = hours_snapshot(hours_records(windows, day=day), day=day, clocks=clocks)
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "unknown"
    assert "unresolved_window" in result.checks[0].windows.unknown_reasons
    assert result.issues[0].code == "HOURS_UNKNOWN"


def test_invalid_window_does_not_hide_a_separate_provable_open_window() -> None:
    day = "2027-03-14"
    snapshot = hours_snapshot(
        hours_records(((150, 240), (180, 300)), day=day),
        day=day,
        clocks=(("03:00", "04:00"),),
    )
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "available"
    assert not result.checks[0].windows.complete


@pytest.mark.parametrize(
    "day,timezone,windows",
    [
        ("9999-12-31", "UTC", ((0, 1440),)),
        ("0001-01-01", "Asia/Tokyo", ((0, 720),)),
    ],
)
def test_unrepresentable_hour_endpoint_is_unknown_not_an_exception(
    day, timezone, windows
) -> None:
    snapshot = hours_snapshot(
        hours_records(windows, day=day), day=day, timezone=timezone
    )
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "unknown"
    assert result.issues[0].code == "HOURS_UNKNOWN"


def test_minimum_date_does_not_invent_previous_hours_or_closure() -> None:
    snapshot = hours_snapshot(
        hours_records((), day="0001-01-01"), day="0001-01-01", timezone="UTC"
    )
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "unknown"
    assert result.checks[0].windows.unknown_reasons == ("previous_hours_unknown",)


def test_unresolved_activity_retains_temporal_error_without_extra_hours_violation() -> (
    None
):
    snapshot = hours_snapshot(
        hours_records((), day="2011-12-30"), day="2011-12-30", timezone="Pacific/Apia"
    )
    temporal = validate_temporal(snapshot)
    assert temporal.issues and temporal.activities == ()
    result = validate_availability(snapshot, temporal)
    assert result.checks == result.issues == ()
    assert result.unresolved_candidate_ids == ("c_00000000",)


def test_input_immutability_and_canonical_output() -> None:
    snapshot = hours_snapshot(
        hours_records(((780, 1020), (540, 720))),
        clocks=(("13:00", "14:00"), ("11:00", "14:00")),
    )
    temporal = validate_temporal(snapshot)
    before = deepcopy((snapshot, temporal))
    result = validate_availability(snapshot, temporal)
    assert (snapshot, temporal) == before
    assert result == validate_availability(*deepcopy(before))
    assert result == validate_availability(
        snapshot, replace(temporal, activities=tuple(reversed(temporal.activities)))
    )
    assert snapshot.feasibility == "not_checked"
    with pytest.raises(FrozenInstanceError):
        setattr(result.checks[0].windows, "complete", True)


@pytest.mark.parametrize("seed", range(12))
def test_normalized_union_matches_reproducible_unit_segment_oracle(seed: int) -> None:
    rng = Random(seed)
    midnight = datetime(2027, 3, 1, tzinfo=UTC)
    bounds = []
    for _ in range(12):
        start = rng.randrange(120)
        bounds.append((start, rng.randrange(start + 1, 121)))
    original = tuple(
        OperatingWindow(
            midnight + timedelta(minutes=start), midnight + timedelta(minutes=end)
        )
        for start, end in bounds
    )
    merged = merge_opening_windows(original)
    assert merged == merge_opening_windows(tuple(reversed(original)))
    assert merged == merge_opening_windows(merged)
    assert all(
        left.end_utc < right.start_utc for left, right in zip(merged, merged[1:])
    )
    for _ in range(20):
        start = rng.randrange(120)
        end = rng.randrange(start + 1, 122)
        expected = all(
            any(left <= minute and minute + 1 <= right for left, right in bounds)
            for minute in range(start, end)
        )
        assert (
            contains_operating_interval(
                merged,
                midnight + timedelta(minutes=start),
                midnight + timedelta(minutes=end),
            )
            == expected
        )


def test_empty_zero_negative_queries_and_non_touching_union() -> None:
    midnight = datetime(2027, 3, 1, tzinfo=UTC)
    assert merge_opening_windows(()) == ()
    assert not contains_operating_interval((), midnight, midnight + timedelta(hours=1))
    windows = merge_opening_windows(
        (
            OperatingWindow(midnight, midnight + timedelta(hours=1)),
            OperatingWindow(
                midnight + timedelta(hours=2), midnight + timedelta(hours=3)
            ),
        )
    )
    assert len(windows) == 2
    assert not contains_operating_interval(windows, midnight, midnight)
    assert not contains_operating_interval(
        windows, midnight + timedelta(hours=1), midnight
    )


def test_normalization_is_independent_of_evidence_order() -> None:
    snapshot = hours_snapshot(hours_records(((780, 1020), (540, 720))))
    evidence = snapshot.evidence[0]
    expected = normalize_availability(
        snapshot.trip.start_date, snapshot.trip.timezone, evidence.availability
    )
    assert expected == normalize_availability(
        snapshot.trip.start_date,
        snapshot.trip.timezone,
        tuple(reversed(evidence.availability)),
    )


def test_touching_previous_and_current_openings_form_one_continuous_window() -> None:
    snapshot = hours_snapshot(
        hours_records(((120, 240),), previous=((1320, 1560),)),
        clocks=(("01:00", "03:00"),),
    )
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.issues == () and result.checks[0].status == "available"
    assert len(result.checks[0].windows.intervals) == 1


def test_previous_non_carry_window_with_dst_ambiguity_is_irrelevant() -> None:
    snapshot = hours_snapshot(
        hours_records((), day="2027-11-08", previous=((90, 150),)), day="2027-11-08"
    )
    result = validate_availability(snapshot, validate_temporal(snapshot))
    assert result.checks[0].status == "closed"
    assert result.checks[0].windows.complete
