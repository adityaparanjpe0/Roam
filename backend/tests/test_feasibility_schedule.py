"""Maximum-end scan against a quadratic test-only oracle; synthetic intervals."""

from copy import deepcopy
from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime, timedelta
from itertools import combinations, permutations
from random import Random

import pytest

from app.domain.feasibility_schedule import validate_schedule
from app.domain.feasibility_temporal import ResolvedActivity, validate_temporal
from tests.test_feasibility_temporal import temporal_snapshot


def intervals(*bounds: tuple[int, int]) -> tuple[ResolvedActivity, ...]:
    """Minutes from synthetic UTC midnight, with stable identities assigned once."""
    midnight = datetime(2027, 3, 1, tzinfo=UTC)
    return tuple(
        ResolvedActivity(
            candidate_id=f"c_{index:08x}",
            day=midnight.date(),
            start_utc=midnight + timedelta(minutes=start),
            end_utc=midnight + timedelta(minutes=end),
        )
        for index, (start, end) in enumerate(bounds)
    )


def pairwise_oracle(
    activities: tuple[ResolvedActivity, ...],
) -> set[frozenset[str]]:
    """Intentionally O(n²), testing the interval intersection definition directly."""
    return {
        frozenset((left.candidate_id, right.candidate_id))
        for left, right in combinations(activities, 2)
        if left.day == right.day
        and max(left.start_utc, right.start_utc) < min(left.end_utc, right.end_utc)
    }


def assert_matches_oracle(activities: tuple[ResolvedActivity, ...]) -> None:
    expected_pairs = pairwise_oracle(activities)
    issues = validate_schedule(activities)
    pairs = {frozenset(issue.candidate_ids) for issue in issues}
    # A representative scan intentionally returns a subset of all true pairs.
    assert pairs <= expected_pairs
    assert len(pairs) == len(issues)
    assert set().union(*pairs) == set().union(*expected_pairs)

    # Independently derive every later endpoint of a true pair in canonical order.
    ordered = sorted(
        activities, key=lambda a: (a.day, a.start_utc, a.end_utc, a.candidate_id)
    )
    rank = {activity.candidate_id: index for index, activity in enumerate(ordered)}
    expected_later = {max(pair, key=rank.__getitem__) for pair in expected_pairs}
    assert {issue.candidate_ids[1] for issue in issues} == expected_later
    assert len(issues) == len(expected_later)
    by_id = {activity.candidate_id: activity for activity in activities}
    for issue in issues:
        left, right = (by_id[candidate_id] for candidate_id in issue.candidate_ids)
        assert issue.day == left.day == right.day
        assert issue.code == "ACTIVITY_OVERLAP"
        assert issue.category == "overlap" and issue.severity == "error"
        assert issue.details.actual_seconds == (
            min(left.end_utc, right.end_utc) - max(left.start_utc, right.start_utc)
        ) // timedelta(seconds=1)


@pytest.mark.parametrize(
    "bounds", [(), ((540, 600),), ((540, 600), (660, 720)), ((540, 600), (600, 660))]
)
def test_empty_single_disjoint_and_touching_subsets(bounds) -> None:
    activities = intervals(*bounds)
    assert validate_schedule(activities) == ()
    assert_matches_oracle(activities)


def test_partial_overlap_has_stable_ids_day_and_overlap_seconds() -> None:
    activities = intervals((540, 660), (600, 720))
    (issue,) = validate_schedule(activities)
    assert issue.candidate_ids == ("c_00000000", "c_00000001")
    assert issue.day == date(2027, 3, 1)
    assert issue.details.actual_seconds == 3600
    assert_matches_oracle(activities)


def test_nested_interval_does_not_replace_the_maximum_end_owner() -> None:
    # Adjacent-only comparison misses A/C because B has already ended at 10:30.
    activities = intervals((540, 720), (600, 630), (660, 690))
    assert [issue.candidate_ids for issue in validate_schedule(activities)] == [
        ("c_00000000", "c_00000001"),
        ("c_00000000", "c_00000002"),
    ]
    assert_matches_oracle(activities)


@pytest.mark.parametrize(
    "bounds",
    [
        ((540, 720), (570, 690), (600, 660), (630, 645)),
        ((540, 660), (600, 720), (630, 690), (720, 780)),
        ((540, 600), (540, 660), (540, 720), (540, 780)),
        ((540, 720), (600, 720), (630, 720), (720, 780)),
        ((540, 600), (660, 720), (690, 750), (780, 840)),
    ],
)
def test_nested_simultaneous_equal_start_equal_end_and_new_components(bounds) -> None:
    assert_matches_oracle(intervals(*bounds))


def test_identical_intervals_report_representatives_not_every_pair() -> None:
    activities = intervals(*[(540, 600)] * 4)
    issues = validate_schedule(activities)
    assert len(pairwise_oracle(activities)) == 6
    assert len(issues) == 3
    assert [issue.candidate_ids for issue in issues] == [
        ("c_00000000", f"c_{index:08x}") for index in range(1, 4)
    ]
    assert_matches_oracle(activities)


def test_unsorted_input_and_all_permutations_give_the_same_diagnostics() -> None:
    activities = intervals((660, 690), (540, 720), (600, 630), (720, 780))
    expected = validate_schedule(activities)
    assert [issue.candidate_ids for issue in expected] == [
        ("c_00000001", "c_00000002"),
        ("c_00000001", "c_00000000"),
    ]
    for permutation in permutations(activities):
        assert validate_schedule(permutation) == expected
        assert_matches_oracle(permutation)


def test_equal_end_owner_ties_are_independent_of_input_order() -> None:
    activities = intervals((540, 720), (540, 720), (600, 630))
    expected = validate_schedule(activities)
    assert expected[-1].candidate_ids == ("c_00000000", "c_00000002")
    for permutation in permutations(activities):
        assert validate_schedule(permutation) == expected


def test_snapshot_and_temporal_order_and_objects_are_preserved() -> None:
    snapshot = temporal_snapshot(
        clocks=(("11:00", "11:30"), ("09:00", "12:00"), ("10:00", "10:30"))
    )
    original = deepcopy(snapshot)
    temporal = validate_temporal(snapshot)
    before = deepcopy(temporal)
    issues = validate_schedule(temporal.activities)
    assert snapshot == original and temporal == before
    assert [a.candidate_id for a in temporal.activities] == [
        f"c_{index:08x}" for index in range(3)
    ]
    assert issues == validate_schedule(temporal.activities)
    assert issues == validate_schedule(deepcopy(temporal.activities))
    assert snapshot.feasibility == "not_checked"
    with pytest.raises(FrozenInstanceError):
        setattr(issues[0], "candidate_ids", ())


def test_local_day_is_preserved_when_utc_endpoints_cross_midnight() -> None:
    snapshot = temporal_snapshot(
        timezone="Pacific/Honolulu", clocks=(("13:00", "15:00"), ("14:00", "16:00"))
    )
    temporal = validate_temporal(snapshot)
    assert temporal.issues == ()
    assert (
        temporal.activities[0].start_utc.date()
        != temporal.activities[1].start_utc.date()
    )
    (issue,) = validate_schedule(temporal.activities)
    assert issue.day == snapshot.trip.start_date
    assert issue.details.actual_seconds == 3600
    assert_matches_oracle(temporal.activities)


def test_each_day_scans_independently_in_canonical_order() -> None:
    first = intervals((540, 720), (600, 630))
    next_day = tuple(
        ResolvedActivity(
            f"c_{index + 2:08x}",
            activity.day + timedelta(days=1),
            activity.start_utc + timedelta(days=1),
            activity.end_utc + timedelta(days=1),
        )
        for index, activity in enumerate(first)
    )
    activities = next_day + tuple(reversed(first))
    assert [issue.day for issue in validate_schedule(activities)] == [
        date(2027, 3, 1),
        date(2027, 3, 2),
    ]
    assert_matches_oracle(activities)


def test_temporal_policy_issues_do_not_hide_resolvable_overlaps() -> None:
    temporal = validate_temporal(
        temporal_snapshot(clocks=(("09:00", "11:00"), ("10:00", "12:00")), maximum=1800)
    )
    assert [issue.code for issue in temporal.issues] == ["INVALID_TIME_RANGE"] * 2
    (overlap,) = validate_schedule(temporal.activities)
    assert overlap.code == "ACTIVITY_OVERLAP"
    assert len(temporal.issues) == 2  # Independent temporal evidence stays intact.


def test_unresolvable_temporal_subset_is_empty_without_certifying_the_trip() -> None:
    snapshot = temporal_snapshot(day="2027-03-14", clocks=(("01:30", "02:30"),))
    temporal = validate_temporal(snapshot)
    assert temporal.activities == () and temporal.issues
    assert validate_schedule(temporal.activities) == ()
    assert snapshot.feasibility == "not_checked"


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("count", [0, 1, 4, 16, 64])
def test_seeded_generated_cases_match_quadratic_pairwise_oracle(
    seed: int, count: int
) -> None:
    # Larger kernel subsets test the algorithm, not expanded PR #15 input limits.
    rng = Random(seed)
    midnight = datetime(2027, 3, 1, tzinfo=UTC)
    generated = []
    for index in range(count):
        start = rng.randrange(0, 1380)
        end = rng.randrange(start + 1, 1440)
        offset = timedelta(days=rng.randrange(3))
        generated.append(
            ResolvedActivity(
                f"c_{index:08x}",
                (midnight + offset).date(),
                midnight + offset + timedelta(minutes=start),
                midnight + offset + timedelta(minutes=end),
            )
        )
    rng.shuffle(generated)
    activities = tuple(generated)
    before = deepcopy(activities)
    assert_matches_oracle(activities)
    assert activities == before
    expected = validate_schedule(activities)
    rng.shuffle(generated)
    assert validate_schedule(tuple(generated)) == expected
