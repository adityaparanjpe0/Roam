"""Synthetic directed travel checks through the real M1/M2 boundary; no HTTP."""

from copy import deepcopy
from dataclasses import FrozenInstanceError
from datetime import date, timedelta
from itertools import permutations

import pytest
from pydantic import ValidationError

from app.domain.feasibility import FeasibilitySnapshot, InvalidFeasibilityInput
from app.domain.feasibility_schedule import validate_schedule
from app.domain.feasibility_temporal import validate_temporal
from app.domain.feasibility_travel import validate_travel
from app.schemas.feasibility import FeasibilityEvidence, FeasibilityPolicyInput
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext
from app.services.feasibility import prepare_feasibility
from tests.feasibility_fixtures import route_data
from tests.test_feasibility_temporal import temporal_snapshot


def with_routes(
    snapshot: FeasibilitySnapshot,
    routes: list[dict[str, object]],
    *,
    buffer: int = 0,
    mode: str = "walking",
    locations: list[str | None] | None = None,
) -> FeasibilitySnapshot:
    """Validate all route/mapping/policy inputs through M1, not patched domain data."""
    proposal = ItineraryProposalModel.model_validate(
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
                for day in snapshot.proposal.days
            ]
        }
    )
    context = PlanningContext.model_validate(
        {
            "schema_version": "1",
            "preferences": {
                "destination_label": "Synthetic city",
                "timezone": snapshot.trip.timezone,
                "start_date": snapshot.trip.start_date.isoformat(),
                "end_date": snapshot.trip.end_date.isoformat(),
                "traveler_count": snapshot.trip.traveler_count,
                "budget_per_person_minor": snapshot.trip.budget_per_person_minor,
                "currency": "USD",
                "interests": list(snapshot.trip.interests),
            },
            "candidates": [
                {
                    "candidate_id": c.candidate_id,
                    "label": "Synthetic venue",
                    "category": "culture",
                    "estimated_duration_minutes": None,
                    "estimated_cost_minor": None,
                    "cost_source": "unknown",
                    "availability": "unknown",
                    "data_source": "synthetic",
                }
                for c in snapshot.candidates
            ],
        }
    )
    locations = (
        locations
        if locations is not None
        else [f"synthetic:{i}" for i in range(len(snapshot.candidates))]
    )
    evidence = FeasibilityEvidence.model_validate(
        {
            "candidates": [
                {"candidate_id": c.candidate_id, "location_id": location}
                for c, location in zip(snapshot.candidates, locations, strict=True)
            ],
            "routes": routes,
        }
    )
    policy = FeasibilityPolicyInput(
        daily_start_minute=snapshot.policy.daily_start_minute,
        daily_end_minute=snapshot.policy.daily_end_minute,
        min_activity_seconds=snapshot.policy.min_activity_seconds,
        max_activity_seconds=snapshot.policy.max_activity_seconds,
        travel_buffer_seconds=buffer,
        travel_mode=mode,
    )
    result = prepare_feasibility(proposal, context, evidence, policy)
    assert isinstance(result, FeasibilitySnapshot)
    return result


def route(
    origin: int = 0, destination: int = 1, **changes: object
) -> dict[str, object]:
    return route_data(
        origin_id=f"synthetic:{origin}",
        destination_id=f"synthetic:{destination}",
        **changes,
    )


@pytest.mark.parametrize(
    "seconds,buffer,expected,shortfall",
    [
        (600, 300, "satisfied", 0),
        (900, 0, "satisfied", 0),
        (900, 1, "insufficient", 1),
        (901, 0, "insufficient", 1),
        (599, 300, "satisfied", 0),
        (1200, 300, "insufficient", 600),
    ],
)
def test_sufficient_exact_and_insufficient_gaps(
    seconds, buffer, expected, shortfall
) -> None:
    snapshot = with_routes(
        temporal_snapshot(clocks=(("09:00", "10:00"), ("10:15", "11:00"))),
        [route(duration_seconds=seconds)],
        buffer=buffer,
    )
    result = validate_travel(snapshot, validate_temporal(snapshot))
    (leg,) = result.legs
    assert leg.status == expected
    assert leg.details.actual_seconds == 900
    assert leg.details.required_seconds == seconds + buffer
    assert leg.details.shortfall_seconds == shortfall
    assert leg.details.route_duration_seconds == seconds
    assert leg.details.travel_buffer_seconds == buffer
    assert leg.details.travel_mode == "walking"
    if shortfall:
        (issue,) = result.issues
        assert issue.code == "INSUFFICIENT_TRAVEL_TIME"
        assert issue.category == "travel" and issue.severity == "error"
        assert issue.candidate_ids == ("c_00000000", "c_00000001")
        assert issue.day == snapshot.trip.start_date
        assert issue.details == leg.details
    else:
        assert result.issues == ()


def test_reverse_direction_is_not_a_fallback_for_missing_forward_route() -> None:
    snapshot = with_routes(
        temporal_snapshot(clocks=(("09:00", "10:00"), ("10:15", "11:00"))),
        [route(1, 0, duration_seconds=0)],
    )
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert result.legs[0].status == "missing_route"
    assert result.issues[0].severity == "warning"
    assert result.issues[0].details.required_seconds is None


@pytest.mark.parametrize(
    "clocks,status",
    [
        ((("09:00", "10:00"), ("10:15", "11:00")), "satisfied"),
        ((("10:15", "11:00"), ("09:00", "10:00")), "insufficient"),
    ],
)
def test_asymmetry_and_unsorted_candidate_order(clocks, status) -> None:
    snapshot = with_routes(
        temporal_snapshot(clocks=clocks),
        [route(duration_seconds=60), route(1, 0, duration_seconds=1800)],
    )
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert result.legs[0].status == status
    assert result.legs[0].details.route_duration_seconds == (
        60 if status == "satisfied" else 1800
    )


@pytest.mark.parametrize(
    "routes,status",
    [
        ([], "missing_route"),
        (
            [route(status="unavailable", distance_meters=None, duration_seconds=None)],
            "unavailable",
        ),
        ([route(travel_mode="driving", duration_seconds=0)], "missing_route"),
    ],
)
def test_missing_unavailable_or_wrong_mode_remains_unknown(routes, status) -> None:
    snapshot = with_routes(
        temporal_snapshot(clocks=(("09:00", "10:00"), ("10:15", "11:00"))), routes
    )
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert result.legs[0].status == status
    (issue,) = result.issues
    assert issue.code == "ROUTE_UNVERIFIED" and issue.severity == "warning"
    assert issue.details.actual_seconds == 900
    assert issue.details.required_seconds is None
    assert issue.details.shortfall_seconds is None


@pytest.mark.parametrize(
    "locations", [[None, "synthetic:1"], ["synthetic:0", None], [None, None]]
)
def test_missing_location_mapping_is_explicit(locations) -> None:
    snapshot = with_routes(
        temporal_snapshot(clocks=(("09:00", "10:00"), ("10:15", "11:00"))),
        [],
        locations=locations,
    )
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert result.legs[0].status == "missing_location"
    assert result.issues[0].code == "ROUTE_UNVERIFIED"


def test_same_location_ids_do_not_invent_zero_duration() -> None:
    snapshot = with_routes(
        temporal_snapshot(clocks=(("09:00", "10:00"), ("10:00", "11:00"))),
        [],
        locations=["synthetic:same"] * 2,
    )
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert result.legs[0].status == "missing_route"


@pytest.mark.parametrize(
    "seconds,buffer,status",
    [(0, 0, "satisfied"), (0, 1, "insufficient"), (1, 0, "insufficient")],
)
def test_touching_activities_can_pass_only_with_explicit_zero_and_zero_buffer(
    seconds, buffer, status
) -> None:
    snapshot = with_routes(
        temporal_snapshot(clocks=(("09:00", "10:00"), ("10:00", "11:00"))),
        [route(duration_seconds=seconds)],
        buffer=buffer,
    )
    assert validate_schedule(validate_temporal(snapshot).activities) == ()
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert result.legs[0].status == status
    assert result.legs[0].details.actual_seconds == 0


@pytest.mark.parametrize("mode,seconds", [("walking", 1800), ("driving", 60)])
def test_selected_transport_mode_uses_its_own_estimate(mode, seconds) -> None:
    snapshot = with_routes(
        temporal_snapshot(clocks=(("09:00", "10:00"), ("10:15", "11:00"))),
        [
            route(duration_seconds=1800),
            route(travel_mode="driving", duration_seconds=60),
        ],
        mode=mode,
    )
    (leg,) = validate_travel(snapshot, validate_temporal(snapshot)).legs
    assert leg.details.route_duration_seconds == seconds
    assert leg.details.travel_mode == mode
    assert leg.status == ("insufficient" if mode == "walking" else "satisfied")


@pytest.mark.parametrize(
    "clocks",
    [
        (("09:00", "11:00"), ("10:00", "12:00")),
        (("09:00", "12:00"), ("10:00", "10:30"), ("11:00", "11:30")),
        (("09:00", "10:00"), ("09:00", "10:00")),
    ],
)
def test_overlap_participants_skip_travel_even_for_a_positive_nested_gap(
    clocks,
) -> None:
    snapshot = with_routes(temporal_snapshot(clocks=clocks), [])
    temporal = validate_temporal(snapshot)
    assert validate_schedule(temporal.activities)
    result = validate_travel(snapshot, temporal)
    assert result.legs and all(leg.status == "skipped_overlap" for leg in result.legs)
    assert result.issues == ()
    assert all(leg.details.required_seconds is None for leg in result.legs)


def test_unaffected_leg_still_validates_on_an_overlapping_day() -> None:
    snapshot = with_routes(
        temporal_snapshot(
            clocks=(
                ("09:00", "11:00"),
                ("10:00", "10:30"),
                ("12:00", "13:00"),
                ("13:15", "14:00"),
            )
        ),
        [route(2, 3, duration_seconds=901)],
    )
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert [leg.status for leg in result.legs] == [
        "skipped_overlap",
        "skipped_overlap",
        "insufficient",
    ]
    assert [issue.candidate_ids for issue in result.issues] == [
        ("c_00000002", "c_00000003")
    ]


def test_unresolved_middle_activity_does_not_invent_a_bridge_leg() -> None:
    snapshot = with_routes(
        temporal_snapshot(
            day="2027-03-14",
            clocks=(("00:00", "01:00"), ("01:30", "02:30"), ("03:00", "04:00")),
        ),
        [route(0, 2, duration_seconds=604800)],
    )
    temporal = validate_temporal(snapshot)
    assert len(temporal.activities) == 2 and temporal.issues
    result = validate_travel(snapshot, temporal)
    assert result.legs == result.issues == ()
    assert result.unresolved_days == (snapshot.trip.start_date,)


def test_single_activity_requires_no_route_and_does_not_certify_the_trip() -> None:
    snapshot = temporal_snapshot()
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert result.legs == result.issues == result.unresolved_days == ()
    assert snapshot.feasibility == "not_checked"


def test_empty_resolved_singleton_subset_is_supported() -> None:
    snapshot = temporal_snapshot(day="2027-03-14", clocks=(("01:30", "02:30"),))
    temporal = validate_temporal(snapshot)
    assert temporal.activities == () and temporal.issues
    assert validate_travel(snapshot, temporal).legs == ()


def test_multiple_days_only_check_within_day_legs() -> None:
    from tests.test_proposal_contracts import context_data

    context = PlanningContext.model_validate(context_data(2, 4))
    proposal = ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": (date(2027, 3, 1) + timedelta(days=day)).isoformat(),
                    "activities": [
                        {
                            "candidate_id": f"c_{day * 2 + index:08x}",
                            "start_time": start,
                            "end_time": end,
                        }
                        for index, (start, end) in enumerate(
                            (("09:00", "10:00"), ("10:15", "11:00"))
                        )
                    ],
                }
                for day in range(2)
            ]
        }
    )
    from tests.feasibility_fixtures import feasibility_inputs

    initial = prepare_feasibility(
        proposal, context, FeasibilityEvidence(), feasibility_inputs()[3]
    )
    assert isinstance(initial, FeasibilitySnapshot)
    snapshot = with_routes(
        initial, [route(duration_seconds=900), route(2, 3, duration_seconds=901)]
    )
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert [leg.status for leg in result.legs] == ["satisfied", "insufficient"]
    assert [leg.day for leg in result.legs] == [date(2027, 3, 1), date(2027, 3, 2)]


def test_utc_gap_across_dst_is_not_wall_clock_gap() -> None:
    snapshot = with_routes(
        temporal_snapshot(
            day="2027-03-14", clocks=(("00:30", "01:30"), ("03:30", "04:30"))
        ),
        [route(duration_seconds=3601)],
    )
    (leg,) = validate_travel(snapshot, validate_temporal(snapshot)).legs
    assert leg.details.actual_seconds == 3600
    assert leg.details.shortfall_seconds == 1


def test_input_immutability_and_permutation_determinism() -> None:
    snapshot = with_routes(
        temporal_snapshot(
            clocks=(("11:15", "12:00"), ("09:00", "10:00"), ("10:15", "11:00"))
        ),
        [route(1, 2, duration_seconds=901), route(2, 0, duration_seconds=0)],
    )
    temporal = validate_temporal(snapshot)
    before = deepcopy((snapshot, temporal))
    result = validate_travel(snapshot, temporal)
    assert (snapshot, temporal) == before
    assert result == validate_travel(*deepcopy(before))
    from dataclasses import replace

    for permutation in permutations(temporal.activities):
        assert (
            validate_travel(snapshot, replace(temporal, activities=permutation))
            == result
        )
    assert (
        validate_travel(
            replace(
                snapshot,
                routes=tuple(reversed(snapshot.routes)),
                evidence=tuple(reversed(snapshot.evidence)),
            ),
            temporal,
        )
        == result
    )
    with pytest.raises(FrozenInstanceError):
        setattr(result.legs[0], "status", "satisfied")
    with pytest.raises(FrozenInstanceError):
        setattr(result.issues[0].details, "shortfall_seconds", 0)


@pytest.mark.parametrize("duration", [-1, True, 1.5, "60s", "60"])
def test_unvalidated_route_measurements_fail_at_existing_boundary(duration) -> None:
    with pytest.raises(ValidationError):
        FeasibilityEvidence.model_validate(
            {"routes": [route(duration_seconds=duration)]}
        )


@pytest.mark.parametrize(
    "provider_duration,seconds,status",
    [
        ("59.999999999s", 60, "satisfied"),
        ("60s", 60, "satisfied"),
        ("60.000000001s", 61, "insufficient"),
        ("0.000000001s", 1, "satisfied"),
    ],
)
def test_existing_provider_rounding_boundary_feeds_integer_seconds(
    provider_duration, seconds, status
) -> None:
    # Pure conversion on fictional text, not a provider invocation or Google data.
    from app.providers.google_routes import _duration_seconds

    assert _duration_seconds(provider_duration) == seconds
    snapshot = with_routes(
        temporal_snapshot(clocks=(("09:00", "10:00"), ("10:01", "11:00"))),
        [route(duration_seconds=_duration_seconds(provider_duration))],
    )
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert result.legs[0].status == status
    assert result.legs[0].details.actual_seconds == 60  # Minute clocks -> seconds once.


def test_only_consecutive_pairs_are_checked_not_all_pairs() -> None:
    snapshot = with_routes(
        temporal_snapshot(
            clocks=(
                ("09:00", "10:00"),
                ("10:15", "11:00"),
                ("11:15", "12:00"),
                ("12:15", "13:00"),
            )
        ),
        [
            route(duration_seconds=900),
            route(1, 2, duration_seconds=900),
            route(2, 3, duration_seconds=900),
            route(0, 3, duration_seconds=604800),
        ],
    )
    result = validate_travel(snapshot, validate_temporal(snapshot))
    assert len(result.legs) == 3
    assert all(leg.status == "satisfied" for leg in result.legs)
    assert result.issues == ()


def test_live_route_evidence_cannot_bypass_synthetic_boundary() -> None:
    from tests.feasibility_fixtures import feasibility_inputs

    proposal, context, _, policy = feasibility_inputs()
    evidence = FeasibilityEvidence.model_construct(
        routes=[
            route(
                mode="live",
                provider="google_routes",
                observed_at="2027-03-01T12:00:00Z",
                attribution={"google_maps_required": True},
                warnings=["ESTIMATE_NOT_GUARANTEE", "WALKING_ROUTE_BETA"],
            )
        ]
    )
    assert prepare_feasibility(
        proposal, context, evidence, policy
    ) == InvalidFeasibilityInput("INVALID_EVIDENCE")
