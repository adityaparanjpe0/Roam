import json
from dataclasses import replace
from datetime import date, timedelta
from uuid import UUID

import pytest

from app.providers.synthetic_activity_catalog import SYNTHETIC_ACTIVITIES
from app.schemas import itinerary_proposals
from app.schemas.itinerary_proposals import MAX_CONTEXT_BYTES, PlanningContext
from app.schemas.trips import Interest
from app.services import synthetic_discovery
from app.services.generation_snapshot import GenerationTripSnapshot
from app.services.proposal_context import prepare_proposal
from app.services.synthetic_discovery import (
    InsufficientSyntheticCandidates,
    SyntheticDiscoveryError,
    discover_synthetic_candidates,
)

ALL_INTERESTS: tuple[Interest, ...] = (
    "food",
    "sightseeing",
    "outdoors",
    "nightlife",
    "shopping",
    "culture",
    "adventure",
    "relaxation",
)


def snapshot_for(
    days: int = 1, interests: tuple[Interest, ...] = ("culture",)
) -> GenerationTripSnapshot:
    start = date(2027, 3, 1)
    return GenerationTripSnapshot(
        trip_id=UUID(int=1),
        base_version=2,
        title="Test",
        destination_label="Test destination",
        timezone="America/New_York",
        start_date=start,
        end_date=start + timedelta(days=days - 1),
        traveler_count=2,
        currency="USD",
        budget_per_person_minor=None,
        interests=interests,
        free_text_constraints=None,
    )


@pytest.mark.parametrize(
    ("days", "expected"), [(1, 6), (3, 18), (9, 54), (10, 56), (14, 56)]
)
def test_deterministic_unique_pool_with_trip_size_cap(days: int, expected: int) -> None:
    snapshot = snapshot_for(days, ALL_INTERESTS)
    result = discover_synthetic_candidates(snapshot)
    assert result == discover_synthetic_candidates(snapshot)
    candidates = result.context.candidates
    assert (
        len(candidates)
        == len({candidate.candidate_id for candidate in candidates})
        == expected
    )
    assert set(result.evidence_by_candidate_id) == {
        item.candidate_id for item in candidates
    }
    assert (
        len({item.location_id for item in result.evidence_by_candidate_id.values()})
        == expected
    )
    assert len({item.category for item in candidates[:days]}) == min(days, 8)
    if days == 14:
        assert {item.category for item in candidates} == set(ALL_INTERESTS)


@pytest.mark.parametrize("interest", ALL_INTERESTS)
def test_one_day_shortlist_filters_to_matching_interest(interest: Interest) -> None:
    result = discover_synthetic_candidates(snapshot_for(interests=(interest,)))
    assert {candidate.category for candidate in result.context.candidates} == {interest}


def test_multi_interest_ranking_ignores_order_and_supplements_without_repeating() -> (
    None
):
    result = discover_synthetic_candidates(snapshot_for(14, ("food", "culture")))
    reordered = discover_synthetic_candidates(snapshot_for(14, ("culture", "food")))
    assert result.context.candidates == reordered.context.candidates
    assert [item.category for item in result.context.candidates[:14]] == [
        "food",
        "culture",
    ] * 7
    assert all(
        item.category not in {"food", "culture"}
        for item in result.context.candidates[14:]
    )
    food = discover_synthetic_candidates(snapshot_for(interests=("food",)))
    assert {item.candidate_id for item in food.context.candidates} <= {
        item.candidate_id for item in result.context.candidates
    }


def test_duplicate_keys_collapse_but_conflicting_records_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, second = SYNTHETIC_ACTIVITIES[:2]
    monkeypatch.setattr(
        synthetic_discovery, "SYNTHETIC_ACTIVITIES", (first, first, second)
    )
    context = discover_synthetic_candidates(snapshot_for(2)).context
    assert len(context.candidates) == 2
    monkeypatch.setattr(
        synthetic_discovery,
        "SYNTHETIC_ACTIVITIES",
        (first, replace(first, label="Conflicting fixture"), second),
    )
    with pytest.raises(SyntheticDiscoveryError, match="Conflicting"):
        discover_synthetic_candidates(snapshot_for())


@pytest.mark.parametrize("copies", [0, 3])
def test_zero_or_insufficient_distinct_supply_fails(
    monkeypatch: pytest.MonkeyPatch, copies: int
) -> None:
    monkeypatch.setattr(
        synthetic_discovery, "SYNTHETIC_ACTIVITIES", SYNTHETIC_ACTIVITIES[:1] * copies
    )
    with pytest.raises(InsufficientSyntheticCandidates):
        discover_synthetic_candidates(snapshot_for(2))


def test_contract_projection_and_private_unknown_evidence() -> None:
    result = discover_synthetic_candidates(
        replace(snapshot_for(14, ALL_INTERESTS), free_text_constraints="🧭" * 4000)
    )
    context_json = result.context.model_dump_json()
    assert len(context_json.encode("utf-8")) <= MAX_CONTEXT_BYTES
    assert PlanningContext.model_validate_json(context_json) == result.context
    payload = json.loads(prepare_proposal(result.context).user_message)
    assert "synthetic:" not in json.dumps(payload)
    assert payload["preferences"]["budget_per_person_minor"] is None
    for item in result.context.candidates:
        assert item.estimated_cost_minor is None
        assert item.availability == item.cost_source == "unknown"
        assert item.data_source == "synthetic"
        evidence = result.evidence_by_candidate_id[item.candidate_id]
        assert evidence.location_id == item.candidate_id.replace("c_", "synthetic:", 1)
        assert evidence.cost is None and evidence.availability == ()


def test_oversize_uses_existing_context_byte_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(itinerary_proposals, "MAX_CONTEXT_BYTES", 500)
    with pytest.raises(SyntheticDiscoveryError, match="context is invalid"):
        discover_synthetic_candidates(snapshot_for())
