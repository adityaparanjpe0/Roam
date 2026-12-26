"""Deterministic shortlist of reviewed evidence, not a feasibility verdict."""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from zoneinfo import ZoneInfo

from app.domain.feasibility import AvailabilityDay, FeasibilityPolicy, TripConstraints
from app.domain.feasibility_availability import normalize_availability
from app.domain.feasibility_temporal import resolve_local_time
from app.domain.places import Coordinates, PlaceCategory
from app.domain.reviewed_sources import ReviewedCost, SourceIdentity

PROXIMITY_SCALE_KM = 5.0  # Soft preference, not a coverage or travel constraint.
EARTH_RADIUS_KM = 6371.0
ESTIMATE_DISCOUNT = 0.75
CATEGORY_INTEREST: dict[PlaceCategory, str] = {
    "restaurant": "food",
    "museum": "culture",
    "tourist_attraction": "sightseeing",
    "park": "outdoors",
}


@dataclass(frozen=True)
class RankingCandidate:
    candidate_id: str
    identity: SourceIdentity
    category: PlaceCategory
    interests: frozenset[str]
    coordinates: Coordinates
    cost: ReviewedCost | None = None
    availability: tuple[AvailabilityDay, ...] = ()


@dataclass(frozen=True)
class ComponentScores:
    interest: float
    proximity: float
    diversity: float
    budget: float
    availability: float
    completeness: float

    def weighted(self) -> "ComponentScores":
        return ComponentScores(
            self.interest * WEIGHTS.interest,
            self.proximity * WEIGHTS.proximity,
            self.diversity * WEIGHTS.diversity,
            self.budget * WEIGHTS.budget,
            self.availability * WEIGHTS.availability,
            self.completeness * WEIGHTS.completeness,
        )

    @property
    def total(self) -> float:
        return sum(
            (
                self.interest,
                self.proximity,
                self.diversity,
                self.budget,
                self.availability,
                self.completeness,
            )
        )


WEIGHTS = ComponentScores(35, 20, 15, 15, 10, 5)


@dataclass(frozen=True)
class RankedCandidate:
    candidate_id: str
    rank: int
    components: ComponentScores

    @property
    def contributions(self) -> ComponentScores:
        return self.components.weighted()

    @property
    def score(self) -> float:
        return self.contributions.total


@dataclass(frozen=True)
class _StaticScores:
    interest: float
    budget: float
    availability: float
    completeness: float


def _budget_fit(cost: ReviewedCost | None, trip: TripConstraints) -> float | None:
    if (
        trip.budget_per_person_minor is None
        or cost is None
        or cost.amount_minor is None
    ):
        return 0.0  # No fit evidence; neither a verified zero nor a hard failure.
    budget = trip.budget_per_person_minor * trip.traveler_count
    amount = cost.amount_minor
    if cost.basis == "per_person":
        amount *= trip.traveler_count
    if amount > budget:
        return None  # Even this single visit exceeds the entire budget.
    fit = 1 - amount / budget
    return fit * ESTIMATE_DISCOUNT if cost.certainty == "estimated" else fit


def _local_clock(day: date, minute: int, zone: ZoneInfo) -> datetime | None:
    if minute == 1440:
        if day == date.max:
            return None
        day, minute = day + timedelta(days=1), 0
    hour, remainder = divmod(minute, 60)
    instant = resolve_local_time(day, f"{hour:02}:{remainder:02}", zone)
    return instant if isinstance(instant, datetime) else None


def _static_scores(
    candidate: RankingCandidate,
    trip: TripConstraints,
    windows: tuple[tuple[date, datetime | None, datetime | None], ...],
    minimum_duration: timedelta,
    requested: frozenset[str],
) -> _StaticScores | None:
    budget = _budget_fit(candidate.cost, trip)
    if budget is None:
        return None

    fitting = complete = closed = 0
    if candidate.availability:
        for day, start, end in windows:
            if start is None or end is None or start >= end:
                continue  # An unresolved daily window is not proof of closure.
            hours = normalize_availability(day, trip.timezone, candidate.availability)
            fits = any(
                min(end, interval.end_utc) - max(start, interval.start_utc)
                >= minimum_duration
                for interval in hours.intervals
            )
            fitting += fits
            complete += hours.complete
            closed += hours.complete and not fits
    if closed == len(windows):
        return None

    tags = candidate.interests | {CATEGORY_INTEREST[candidate.category]}
    interest = len(requested & tags) / len(requested) if requested else 0.0
    confirmed_price = (
        candidate.cost is not None and candidate.cost.certainty == "confirmed"
    )
    # Small confidence bonus: confirmed price and complete hour anchors, not
    # cheapness or number of open dates. Estimates add no completeness credit.
    return _StaticScores(
        interest,
        budget,
        fitting / len(windows),
        (float(confirmed_price) + complete / len(windows)) / 2,
    )


def _proximity(left: Coordinates, right: Coordinates) -> float:
    lat1, lat2 = radians(left.latitude), radians(right.latitude)
    delta_lon = radians(right.longitude - left.longitude)
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    distance = 2 * EARTH_RADIUS_KM * asin(sqrt(min(1.0, max(0.0, h))))
    return max(0.0, 1 - distance / PROXIMITY_SCALE_KM)


def _stable_key(candidate: RankingCandidate) -> tuple[str, str, str, str]:
    identity = candidate.identity
    return (
        identity.origin,
        identity.source_id,
        identity.entity_id,
        candidate.candidate_id,
    )


def rank_candidates(
    candidates: tuple[RankingCandidate, ...],
    trip: TripConstraints,
    policy: FeasibilityPolicy,
    *,
    limit: int,
) -> tuple[RankedCandidate, ...]:
    """Rank validated, unique candidates from one destination; no I/O.

    Precompute static features. Each greedy round scans the remaining pool
    and evaluates one new pairwise distance per remaining candidate.
    """
    if len({item.candidate_id for item in candidates}) != len(candidates) or len(
        {item.identity for item in candidates}
    ) != len(candidates):
        raise ValueError("Ranking requires unique candidate and source identities")
    if not candidates or limit <= 0:
        return ()

    zone = ZoneInfo(trip.timezone)
    days = (trip.end_date - trip.start_date).days + 1
    windows = tuple(
        (
            day,
            _local_clock(day, policy.daily_start_minute, zone),
            _local_clock(day, policy.daily_end_minute, zone),
        )
        for day in (trip.start_date + timedelta(days=index) for index in range(days))
    )
    requested = frozenset(trip.interests)
    minimum_duration = timedelta(seconds=policy.min_activity_seconds)
    remaining: dict[str, tuple[RankingCandidate, _StaticScores]] = {}
    for candidate in candidates:
        scores = _static_scores(candidate, trip, windows, minimum_duration, requested)
        if scores is not None:
            remaining[candidate.candidate_id] = (candidate, scores)
    counts: Counter[PlaceCategory] = Counter()
    nearby = dict.fromkeys(remaining, 1.0)  # Same proximity for every first choice.
    ranking: list[RankedCandidate] = []

    def components(
        candidate: RankingCandidate, scores: _StaticScores
    ) -> ComponentScores:
        relevance = scores.interest if requested else 1.0
        return ComponentScores(
            scores.interest,
            nearby[candidate.candidate_id],
            relevance / (1 + counts[candidate.category]),
            scores.budget,
            scores.availability,
            scores.completeness,
        )

    while remaining and len(ranking) < limit:
        rank = len(ranking) + 1
        winner, breakdown = min(
            (
                (candidate, components(candidate, scores))
                for candidate, scores in remaining.values()
            ),
            key=lambda item: (-item[1].weighted().total, _stable_key(item[0])),
        )
        ranking.append(RankedCandidate(winner.candidate_id, rank, breakdown))
        del remaining[winner.candidate_id]
        counts[winner.category] += 1
        if rank < limit:
            for candidate_id, (other, _) in remaining.items():
                affinity = _proximity(winner.coordinates, other.coordinates)
                nearby[candidate_id] = (
                    affinity if rank == 1 else max(nearby[candidate_id], affinity)
                )
    return tuple(ranking)
