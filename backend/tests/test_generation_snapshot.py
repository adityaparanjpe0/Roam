from dataclasses import FrozenInstanceError
from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.db.models import Trip
from app.domain.feasibility import FeasibilitySnapshot
from app.schemas.feasibility import FeasibilityPolicyInput
from app.schemas.itinerary_proposals import PlanningContext
from app.services.destination_resolution import DestinationResolutionError
from app.services.feasibility import prepare_feasibility
from app.services.generation_snapshot import (
    SCHEDULING_POLICY_V1,
    GenerationTripSnapshot,
    InvalidGenerationTrip,
)
from app.services.synthetic_discovery import discover_synthetic_candidates
from tests.feasibility_fixtures import feasibility_inputs


def trip_for_planning(**changes: object) -> Trip:
    data: dict[str, object] = {
        "id": uuid4(),
        "version": 7,
        "title": "Synthetic Weekend",
        "destination_label": "Fictional Borough",
        "timezone": "America/New_York",
        "start_date": date(2027, 3, 1),
        "end_date": date(2027, 3, 1),
        "traveler_count": 3,
        "currency": "USD",
        "budget_per_person_minor": 25001,
        "interests": ["culture", "food"],
        "free_text_constraints": "  Prefer a quiet lunch  ",
        "preferences": {
            "schema_version": 1,
            "uncontracted": {"travel_mode": "driving"},
        },
    }
    return Trip(**(data | changes))


def test_detached_snapshot_and_proposal_projection() -> None:
    trip = trip_for_planning()
    snapshot = GenerationTripSnapshot.from_trip(trip)
    assert (snapshot.trip_id, snapshot.base_version) == (trip.id, 7)
    with pytest.raises(FrozenInstanceError):
        setattr(snapshot, "base_version", 8)
    trip.version = 8
    trip.destination_label = "Edited"
    trip.interests.append("outdoors")
    trip.preferences.clear()
    projection = snapshot.to_proposal_preferences()
    assert projection.model_dump(mode="json") == {
        "destination_label": "Fictional Borough",
        "title": "Synthetic Weekend",
        "timezone": "America/New_York",
        "start_date": "2027-03-01",
        "end_date": "2027-03-01",
        "traveler_count": 3,
        "currency": "USD",
        "budget_per_person_minor": 25001,
        "interests": ["culture", "food"],
        "free_text_constraints": "Prefer a quiet lunch",
    }
    projection.interests.clear()
    assert snapshot.interests == ("culture", "food")
    assert snapshot.to_proposal_preferences().interests == ["culture", "food"]


@pytest.mark.parametrize("constraints", [None, "  "])
def test_optional_inputs_remain_unknown(constraints: str | None) -> None:
    snapshot = GenerationTripSnapshot.from_trip(
        trip_for_planning(
            budget_per_person_minor=None, free_text_constraints=constraints
        )
    )
    assert snapshot.to_proposal_preferences().budget_per_person_minor is None
    assert snapshot.to_proposal_preferences().free_text_constraints is None


@pytest.mark.parametrize(
    ("label", "zone", "code"),
    [
        ("Fictional Borough", "America/New_York", "DESTINATION_UNSUPPORTED"),
        ("Chicago", "America/New_York", "DESTINATION_TIMEZONE_MISMATCH"),
    ],
)
def test_reviewed_failures_do_not_change_synthetic_discovery(
    label: str, zone: str, code: str
) -> None:
    snapshot = GenerationTripSnapshot.from_trip(
        trip_for_planning(destination_label=label, timezone=zone)
    )
    with pytest.raises(DestinationResolutionError) as caught:
        snapshot.resolve_reviewed_destination()
    assert caught.value.code == code
    discovery = discover_synthetic_candidates(snapshot)
    assert discovery.context.preferences.destination_label == label
    assert discovery.context.preferences.timezone == zone
    assert discovery.context.candidates[0].data_source == "synthetic"


def test_snapshot_resolves_identity_without_rewriting_trip_inputs() -> None:
    snapshot = GenerationTripSnapshot.from_trip(
        trip_for_planning(destination_label="chicago,IL", timezone="America/Chicago")
    )
    assert snapshot.resolve_reviewed_destination().destination_id == "chicago-us-il"
    assert snapshot.destination_label == "chicago,IL"
    assert snapshot.timezone == "America/Chicago"


@pytest.mark.parametrize(
    "changes",
    [
        {"end_date": date(2027, 2, 28)},
        {"end_date": date(2027, 3, 15)},
        {"timezone": "not/a-timezone"},
        {"currency": "EUR"},
        {"budget_per_person_minor": 0},
        {"interests": []},
    ],
)
def test_invalid_stored_inputs_do_not_become_defaults(
    changes: dict[str, object],
) -> None:
    with pytest.raises(InvalidGenerationTrip):
        GenerationTripSnapshot.from_trip(trip_for_planning(**changes))


def test_scheduling_defaults_fit_existing_engines() -> None:
    proposal, example, evidence, _ = feasibility_inputs()
    snapshot = GenerationTripSnapshot.from_trip(trip_for_planning())
    context = PlanningContext(
        schema_version="1",
        preferences=snapshot.to_proposal_preferences(),
        candidates=example.candidates,
    )
    policy = SCHEDULING_POLICY_V1
    assert policy.model_dump() == {
        "daily_start_minute": 540,
        "daily_end_minute": 1140,
        "min_activity_seconds": 1800,
        "max_activity_seconds": 10800,
        "travel_buffer_seconds": 900,
        "travel_mode": "walking",
    }
    with pytest.raises(ValidationError):
        setattr(policy, "daily_start_minute", 0)
    prepared = prepare_feasibility(proposal, context, evidence, policy)
    assert isinstance(prepared, FeasibilitySnapshot)
    assert prepared.policy == policy.to_domain()
    assert prepared.trip.budget_per_person_minor == 25001


@pytest.mark.parametrize(
    "changes", [{"daily_end_minute": 540}, {"min_activity_seconds": 10801}]
)
def test_existing_policy_validation_rejects_inverted_bounds(
    changes: dict[str, int],
) -> None:
    with pytest.raises(ValidationError):
        FeasibilityPolicyInput.model_validate(
            SCHEDULING_POLICY_V1.model_dump() | changes
        )
