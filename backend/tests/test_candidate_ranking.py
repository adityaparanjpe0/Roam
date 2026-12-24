from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.candidate_ranking import (
    ComponentScores,
    RankingCandidate,
    rank_candidates,
)
from app.domain.feasibility import (
    AvailabilityDay,
    CostBasis,
    FeasibilityPolicy,
    OpeningInterval,
    TripConstraints,
)
from app.domain.places import Coordinates, PlaceCategory
from app.domain.reviewed_sources import (
    ReviewedCost,
    ReviewedProvenance,
    SourceIdentity,
)

DAY = date(2027, 1, 2)
POLICY = FeasibilityPolicy(540, 1140, 1800, 10800, 900, "walking")
TRIP = TripConstraints(DAY, DAY, "America/Chicago", 2, 1000, "USD", ("culture",), None)


def candidate(
    key: str,
    category: PlaceCategory = "museum",
    longitude: float = 1.5,
) -> RankingCandidate:
    return RankingCandidate(
        f"c_{key}",
        SourceIdentity("original_observation", "fixture", key),
        category,
        frozenset(),
        Coordinates(1.5, longitude),
    )


def price(
    amount: int,
    basis: CostBasis = "per_person",
    *,
    estimated: bool = False,
) -> ReviewedCost:
    provenance = ReviewedProvenance(
        SourceIdentity(
            "application_estimate" if estimated else "original_observation",
            "fixture",
            "cost",
        ),
        "1",
        datetime(2027, 1, 1, tzinfo=UTC),
    )
    return ReviewedCost(
        amount, "USD", basis, "estimated" if estimated else "confirmed", provenance
    )


def test_weighted_scores_use_all_six_components() -> None:
    scores = ComponentScores(0.5, 0.25, 1, 0.5, 0.75, 0.5).weighted()
    assert scores == ComponentScores(17.5, 5, 15, 7.5, 7.5, 2.5)
    assert scores.total == 55
    opened = (
        AvailabilityDay(DAY - timedelta(days=1), "known", ()),
        AvailabilityDay(DAY, "known", (OpeningInterval(600, 720),)),
    )
    item = replace(candidate("a"), cost=price(0), availability=opened)
    (result,) = rank_candidates((item,), TRIP, POLICY, limit=1)
    assert result.components == ComponentScores(1, 1, 1, 1, 1, 1)
    assert result.rank == 1 and result.score == 100


def test_multiple_and_empty_interests_and_redundant_tags() -> None:
    museum = replace(candidate("z"), interests=frozenset({"culture", "sightseeing"}))
    restaurant = replace(candidate("a", "restaurant"), interests=frozenset({"food"}))
    values = (museum, restaurant)
    culture = replace(TRIP, interests=("culture", "sightseeing", "culture"))
    food = replace(TRIP, interests=("food",))
    neutral = replace(TRIP, interests=())
    assert rank_candidates(values, culture, POLICY, limit=1)[0].components.interest == 1
    assert rank_candidates(values, culture, POLICY, limit=1)[0].candidate_id == "c_z"
    assert rank_candidates(values, food, POLICY, limit=1)[0].candidate_id == "c_a"
    result = rank_candidates(values, neutral, POLICY, limit=1)[0]
    assert result.candidate_id == "c_a"
    assert result.components.interest == 0
    assert result.components.diversity == 1


def test_greedy_rewards_proximity_and_relevant_new_categories() -> None:
    first = candidate("a")
    near_museum = candidate("b", longitude=1.501)
    far_museum = candidate("c", longitude=2.0)
    relevant_park = replace(candidate("d", "park"), interests=frozenset({"culture"}))
    irrelevant_restaurant = candidate("e", "restaurant")
    pool = (far_museum, irrelevant_restaurant, near_museum, relevant_park, first)
    ranking = rank_candidates(pool, TRIP, POLICY, limit=5)
    assert [item.candidate_id for item in ranking] == [
        "c_a",
        "c_d",
        "c_b",
        "c_c",
        "c_e",
    ]
    assert ranking[1].components.diversity == 1
    assert ranking[2].components.diversity == 0.5
    assert ranking[3].components.diversity == pytest.approx(1 / 3)
    assert ranking[4].components.diversity == 0
    assert 0 < ranking[2].components.proximity < 1
    assert ranking[3].components.proximity == 0
    assert all(0 <= item.score <= 100 for item in ranking)
    assert ranking == rank_candidates(tuple(reversed(pool)), TRIP, POLICY, limit=5)


def test_nearest_selected_stop_updates_proximity_each_round() -> None:
    # In this chain, C is outside A's preference radius but close to B.
    items = (
        candidate("a", longitude=1.0),
        candidate("b", longitude=1.04),
        candidate("c", longitude=1.08),
    )
    ranking = rank_candidates(items, TRIP, POLICY, limit=3)
    assert [item.candidate_id for item in ranking] == ["c_a", "c_b", "c_c"]
    assert ranking[2].components.proximity > 0


def test_known_zero_cost_and_group_basis_beat_unknown_or_estimated_prices() -> None:
    unknown = candidate("a")
    free = replace(candidate("b"), cost=price(0))
    group = replace(candidate("c"), cost=price(800, "group"))
    per_person = replace(candidate("d"), cost=price(800))
    estimated = replace(candidate("e"), cost=price(800, "group", estimated=True))
    too_costly = replace(candidate("f"), cost=price(1001, estimated=True))
    pool = (unknown, free, group, per_person, estimated, too_costly)
    ranking = rank_candidates(pool, TRIP, POLICY, limit=10)
    fit = {item.candidate_id: item.components.budget for item in ranking}
    assert fit == pytest.approx(
        {"c_a": 0, "c_b": 1, "c_c": 0.6, "c_d": 0.2, "c_e": 0.45}
    )
    assert ranking[0].candidate_id == "c_b"
    no_budget = replace(TRIP, budget_per_person_minor=None)
    assert all(
        item.components.budget == 0
        for item in rank_candidates(
            pool,
            no_budget,
            POLICY,
            limit=10,
        )
    )


def test_closure_requires_complete_anchors_and_respects_overnight_opening() -> None:
    prev = DAY - timedelta(days=1)
    closed = replace(
        candidate("a"),
        availability=(
            AvailabilityDay(prev, "known", ()),
            AvailabilityDay(DAY, "known", (OpeningInterval(60, 120),)),
        ),
    )
    partial = replace(candidate("b"), availability=closed.availability[1:])
    overnight = replace(
        candidate("c"),
        availability=(
            AvailabilityDay(prev, "known", (OpeningInterval(1380, 2160),)),
            AvailabilityDay(DAY, "known", ()),
        ),
    )
    unknown = candidate("d")
    ranking = rank_candidates(
        (closed, partial, overnight, unknown), TRIP, POLICY, limit=5
    )
    assert [item.candidate_id for item in ranking] == ["c_c", "c_b", "c_d"]
    assert ranking[0].components.availability == 1
    assert ranking[0].components.completeness == 0.5
    assert ranking[1].components.availability == ranking[2].components.availability == 0


def test_stable_source_ties_and_duplicate_rejection() -> None:
    a = replace(candidate("a"), candidate_id="c_zzzz")
    b = replace(candidate("b"), candidate_id="c_aaaa")
    assert rank_candidates((b, a), TRIP, POLICY, limit=1)[0].candidate_id == "c_zzzz"
    assert rank_candidates((), TRIP, POLICY, limit=6) == ()
    assert rank_candidates((a,), TRIP, POLICY, limit=0) == ()
    for invalid in (
        replace(b, candidate_id=a.candidate_id),
        replace(b, identity=a.identity),
    ):
        with pytest.raises(ValueError, match="unique"):
            rank_candidates((a, invalid), TRIP, POLICY, limit=6)
