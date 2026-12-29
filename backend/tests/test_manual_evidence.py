"""Fictional normalized historical evidence, with an explicit test clock."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from uuid import UUID

import pytest

from app.domain.feasibility import AvailabilityDay, OpeningInterval
from app.domain.feasibility_availability import (
    contains_operating_interval,
    normalize_availability,
)
from app.domain.manual_evidence import (
    EvidenceWindow,
    HoursEvidence,
    PlaceBinding,
    TravelEvidence,
    reconcile_manual_evidence,
)
from app.domain.manual_schedule import ActivityCost, ManualScheduleError
from tests.test_manual_itinerary_commands import (
    FIRST,
    NEW_STOP,
    SECOND,
    add,
    apply,
    edit,
    lock_command,
    move,
    stop,
    time_on,
)
from tests.test_manual_itinerary_commands import (
    schedule as schedule,
)

NOW = datetime(2027, 4, 9, 12, tzinfo=UTC)
CURRENT = EvidenceWindow(NOW - timedelta(days=1), NOW + timedelta(days=2), True)
A, B, C = UUID(int=2), UUID(int=3), UUID(int=4)
PLACES = MappingProxyType(
    {A: PlaceBinding("a"), B: PlaceBinding("b"), C: PlaceBinding("c")}
)
AB = TravelEvidence("a", "b", "walking", FIRST, 300, "observed", CURRENT)
BC = TravelEvidence("b", "c", "walking", FIRST, 600, "engine_estimate", CURRENT)
B_HOURS = (
    HoursEvidence(
        "b", AvailabilityDay(FIRST - timedelta(days=1), "known", ()), CURRENT
    ),
    HoursEvidence(
        "b",
        AvailabilityDay(FIRST, "known", (OpeningInterval(12 * 60, 15 * 60),)),
        CURRENT,
    ),
)


@pytest.fixture
def three(schedule):
    day = replace(schedule.days[0], activities=(stop(2, 10), stop(3, 13), stop(4, 16)))
    return replace(schedule, days=(day, schedule.days[1]))


def reconcile(
    before, proposed, *, routes=(AB, BC), hours=B_HOURS, places=PLACES, **kwargs
):
    return reconcile_manual_evidence(
        before, proposed, routes=routes, hours=hours, places=places, as_of=NOW, **kwargs
    )


def incoming(result):
    return {
        row.activity_id: (
            (
                row.incoming_travel.previous_activity_id,
                row.incoming_travel.duration_seconds,
            )
            if row.incoming_travel is not None
            else None
        )
        for row in result.evidence
    }


def remove(identifier):
    return {"type": "remove_activity", "activity_id": identifier}


def test_unchanged_reuses_only_supplied_facts(three):
    result = reconcile(three, three)
    assert result.schedule == three
    assert result.schedule.days[0] is three.days[0]
    assert incoming(result) == {A: None, B: (A, 300), C: (B, 600)}
    assert result.evidence[1].hours == B_HOURS
    assert result.evidence[1].incoming_travel.evidence is AB
    assert result.evidence[0].hours == ()


@pytest.mark.parametrize(
    ("cost", "expected"),
    [
        ({"amount_minor": 0, "basis": "group"}, ActivityCost(0, "group", "user")),
        (None, ActivityCost(basis="per_person")),
    ],
)
def test_cost_override_or_clear_preserves_place_hours_and_both_routes(
    three, cost, expected
):
    before = three.find(B)[1]
    result = reconcile(three, apply(three, edit(3, cost=cost)))
    assert result.schedule.find(B)[1] == replace(before, cost=expected)
    assert result.evidence[1].place == PLACES[B]
    assert result.evidence[1].hours == B_HOURS
    assert incoming(result) == {A: None, B: (A, 300), C: (B, 600)}
    assert three.find(B)[1] is before


@pytest.mark.parametrize(
    "changes",
    [{"title": "Different museum"}, {"category": "food"}, {"location_label": None}],
)
def test_identity_change_drops_binding_and_provider_cost_but_keeps_id(three, changes):
    result = reconcile(three, apply(three, edit(3, **changes)))
    assert result.schedule.find(B)[1] == replace(
        three.find(B)[1],
        origin="user_entered",
        candidate_id=None,
        cost=ActivityCost(),
        **changes,
    )
    assert result.evidence[1].place is None and result.evidence[1].hours == ()
    assert incoming(result) == {A: None, B: (A, None), C: (B, None)}


def test_identity_change_keeps_explicit_and_legacy_user_costs(three):
    replaced = reconcile(
        three,
        apply(
            three,
            edit(3, title="User stop", cost={"amount_minor": 0, "basis": "group"}),
        ),
    )
    assert replaced.schedule.find(B)[1].cost == ActivityCost(0, "group", "user")
    day = three.days[0]
    with_legacy_cost = replace(day.activities[1], cost=ActivityCost(900, None, "user"))
    before = replace(
        three,
        days=(
            replace(
                day, activities=(day.activities[0], with_legacy_cost, day.activities[2])
            ),
            three.days[1],
        ),
    )
    result = reconcile(before, apply(before, edit(3, title="User stop")))
    assert result.schedule.find(B)[1].cost == ActivityCost(900, None, "user")


def test_insert_then_remove_middle_rebuilds_directed_adjacency(three):
    inserted = reconcile(three, apply(three, add(FIRST, "12:00", "12:30")))
    assert incoming(inserted) == {
        A: None,
        NEW_STOP: (A, None),
        B: (NEW_STOP, None),
        C: (B, 600),
    }
    assert inserted.evidence[1].place is None
    assert inserted.schedule.find(NEW_STOP)[1].cost == ActivityCost()
    # The scoped store can independently supply A -> C even though it was not
    # adjacent in the original schedule. Neither A -> B nor B -> C can fill it.
    proposed = apply(inserted.schedule, remove(B))
    after_remove = reconcile(inserted.schedule, proposed)
    assert incoming(after_remove) == {A: None, NEW_STOP: (A, None), C: (NEW_STOP, None)}
    proposed = apply(after_remove.schedule, remove(NEW_STOP))
    assert incoming(reconcile(after_remove.schedule, proposed)) == {
        A: None,
        C: (A, None),
    }
    direct = replace(AB, destination_id="c", duration_seconds=125)
    assert incoming(
        reconcile(after_remove.schedule, proposed, routes=(AB, BC, direct))
    ) == {A: None, C: (A, 125)}
    assert incoming(reconcile(three, three)) == {A: None, B: (A, 300), C: (B, 600)}


@pytest.mark.parametrize(
    ("identifier", "expected"),
    [
        (A, {B: None, C: (B, 600)}),
        (B, {A: None, C: (A, None)}),
        (C, {A: None, B: (A, 300)}),
    ],
)
def test_removal_first_middle_or_last_never_reuses_wrong_leg(
    three, identifier, expected
):
    assert incoming(reconcile(three, apply(three, remove(identifier)))) == expected


def test_same_day_reorder_needs_reverse_route_and_time_window(three):
    proposed = apply(three, move(2, FIRST, "14:00", "15:00"))
    reverse = replace(
        AB,
        origin_id="b",
        destination_id="a",
        departure_window=(time_on(FIRST, 14), time_on(FIRST, 15)),
    )
    assert incoming(reconcile(three, proposed)) == {B: None, A: (B, None), C: (A, None)}
    assert incoming(reconcile(three, proposed, routes=(AB, BC, reverse))) == {
        B: None,
        A: (B, 300),
        C: (A, None),
    }
    later = replace(reverse, departure_window=(time_on(FIRST, 15), time_on(FIRST, 16)))
    assert incoming(reconcile(three, proposed, routes=(AB, BC, later)))[A] == (B, None)


def test_cross_day_move_keeps_place_but_drops_previous_day_hours_and_legs(three):
    proposed = apply(three, move(3, SECOND, "13:00", "14:00"))
    result = reconcile(three, proposed)
    assert incoming(result) == {A: None, C: (A, None), B: None}
    moved = result.evidence[-1]
    assert moved.place == PLACES[B]
    # The original date remains available as a previous-day anchor for carry;
    # there is no known opening schedule on the moved date.
    windows = normalize_availability(
        SECOND, "UTC", tuple(f.availability for f in moved.hours)
    )
    assert not windows.complete and windows.intervals == ()


def test_rescheduling_uses_dated_openings_and_retains_known_conflict(three):
    proposed = apply(three, move(3, FIRST, "15:00", "16:00"))
    result = reconcile(three, proposed)
    moved = result.schedule.find(B)[1]
    evidence = result.evidence[1]
    assert evidence.hours == B_HOURS
    windows = normalize_availability(
        FIRST, "UTC", tuple(f.availability for f in evidence.hours)
    )
    assert windows.complete
    assert not contains_operating_interval(
        windows.intervals, moved.starts_at, moved.ends_at
    )
    # A known route duration also remains visible despite a now too-small gap.
    assert incoming(result)[C] == (B, 600)


@pytest.mark.parametrize(
    "bad_route",
    [
        replace(AB, window=replace(CURRENT, fresh_until=NOW)),
        replace(AB, window=replace(CURRENT, planning_allowed=False)),
        replace(AB, window=replace(CURRENT, observed_at=NOW + timedelta(hours=1))),
        replace(AB, mode="driving"),
        replace(AB, origin_id="different-place"),
        replace(AB, local_date=SECOND),
    ],
)
def test_stale_disallowed_or_incompatible_route_is_unknown(three, bad_route):
    assert incoming(reconcile(three, three, routes=(bad_route, BC))) == {
        A: None,
        B: (A, None),
        C: (B, 600),
    }


def test_policy_mode_change_cannot_reuse_a_walk(three):
    proposed = replace(three, policy=replace(three.policy, travel_mode="driving"))
    assert incoming(reconcile(three, proposed)) == {A: None, B: (A, None), C: (B, None)}


def test_stale_hours_and_unknown_route_are_not_confused_with_known_zero(three):
    stale_hours = tuple(
        replace(f, window=replace(CURRENT, fresh_until=NOW)) for f in B_HOURS
    )
    result = reconcile(
        three,
        three,
        routes=(replace(AB, duration_seconds=0, classification="synthetic"),),
        hours=stale_hours,
    )
    assert result.evidence[1].hours == ()
    assert incoming(result) == {A: None, B: (A, 0), C: (B, None)}


def test_conflicting_fact_cannot_be_downgraded_to_unknown(three):
    with pytest.raises(ManualScheduleError, match="INVALID_EVIDENCE"):
        reconcile(three, three, routes=(AB, replace(AB, duration_seconds=900)))


def test_lock_preserved_when_adjacent_leg_is_invalidated(
    three,
):
    locked = apply(three, lock_command(3, True))
    inserted = reconcile(locked, apply(locked, add(FIRST, "12:00", "12:30")))
    assert inserted.schedule.find(B)[1] is locked.find(B)[1]
    assert incoming(inserted)[B] == (NEW_STOP, None)
    unlocked = apply(locked, lock_command(3, False))
    assert (
        not reconcile(locked, unlocked, explicitly_unlocked_id=B)
        .schedule.find(B)[1]
        .locked
    )
    with pytest.raises(ManualScheduleError, match="LOCKED_ACTIVITY"):
        reconcile(locked, unlocked)


def test_empty_days_and_empty_itinerary_do_not_gain_evidence(three):
    empty = replace(
        three, days=tuple(replace(day, activities=()) for day in three.days)
    )
    result = reconcile(three, empty)
    assert result.schedule == empty and result.evidence == ()
    assert reconcile(three, replace(empty, days=())).schedule.days == ()
