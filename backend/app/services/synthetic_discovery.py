"""Offline planner discovery; only allowlisted synthetic fields enter the prompt."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from pydantic import ValidationError

from app.providers.synthetic_activity_catalog import (
    SYNTHETIC_ACTIVITIES,
    SyntheticActivity,
)
from app.schemas.feasibility import CandidateEvidenceInput
from app.schemas.itinerary_proposals import (
    MAX_CANDIDATES,
    CandidateContext,
    PlanningContext,
)
from app.services.generation_snapshot import GenerationTripSnapshot


class SyntheticDiscoveryError(ValueError):
    """The permitted catalog cannot produce a valid planning context."""


class InsufficientSyntheticCandidates(SyntheticDiscoveryError):
    """Fewer distinct activities than inclusive trip days."""


@dataclass(frozen=True, slots=True)
class SyntheticDiscovery:
    context: PlanningContext
    # Never include this reverse lookup in the LLM context.
    evidence_by_candidate_id: Mapping[str, CandidateEvidenceInput]


def discover_synthetic_candidates(
    snapshot: GenerationTripSnapshot,
) -> SyntheticDiscovery:
    """Rank interest matches first, then supplement from the same catalog."""
    days = (snapshot.end_date - snapshot.start_date).days + 1
    limit = min(6 * days, MAX_CANDIDATES)
    interests = frozenset(snapshot.interests)
    unique: dict[str, SyntheticActivity] = {}
    matching: list[SyntheticActivity] = []
    other: list[SyntheticActivity] = []
    for activity in SYNTHETIC_ACTIVITIES:
        previous = unique.get(activity.key)
        if previous is not None:
            if previous != activity:
                raise SyntheticDiscoveryError("Conflicting synthetic activity keys")
            continue
        unique[activity.key] = activity
        (matching if activity.interest in interests else other).append(activity)

    if len(unique) < days:
        raise InsufficientSyntheticCandidates(
            "Not enough distinct synthetic activities"
        )

    candidates: list[CandidateContext] = []
    evidence: dict[str, CandidateEvidenceInput] = {}
    try:
        for activity in (matching + other)[:limit]:
            candidate_id = f"c_{activity.key}"
            candidates.append(
                CandidateContext(
                    candidate_id=candidate_id,
                    label=activity.label,
                    category=activity.interest,
                    estimated_duration_minutes=activity.duration_minutes,
                    estimated_cost_minor=None,
                    cost_source="unknown",
                    availability="unknown",
                    data_source="synthetic",
                )
            )
            evidence[candidate_id] = CandidateEvidenceInput(
                candidate_id=candidate_id,
                location_id=f"synthetic:{activity.key}",
            )
        # Reuse the PR #15 64 KiB byte bound and distinct-candidate validation.
        context = PlanningContext(
            schema_version="1",
            preferences=snapshot.to_proposal_preferences(),
            candidates=tuple(candidates),
        )
    except ValidationError:
        raise SyntheticDiscoveryError("Synthetic planning context is invalid") from None
    return SyntheticDiscovery(context, MappingProxyType(evidence))
