"""Generate a mock, not-checked proposal from a committed reservation snapshot."""

from dataclasses import dataclass

from app.schemas.feasibility import FeasibilityPolicyInput
from app.services.generation_snapshot import (
    SCHEDULING_POLICY_V1,
    GenerationTripSnapshot,
)
from app.services.itinerary_proposals import GenerationOutcome, generate_proposal
from app.services.synthetic_discovery import (
    SyntheticDiscovery,
    discover_synthetic_candidates,
)


@dataclass(frozen=True, slots=True)
class SyntheticProposal:
    discovery: SyntheticDiscovery
    policy: FeasibilityPolicyInput
    generation: GenerationOutcome


def generate_synthetic_proposal(
    snapshot: GenerationTripSnapshot,
    *,
    policy: FeasibilityPolicyInput = SCHEDULING_POLICY_V1,
) -> SyntheticProposal:
    """Call after admission commits; this path never opens a DB session."""
    discovery = discover_synthetic_candidates(snapshot)
    return propose_from_discovery(discovery, policy)


def propose_from_discovery(
    discovery: SyntheticDiscovery, policy: FeasibilityPolicyInput
) -> SyntheticProposal:
    """Separate the one mock call so the coordinator can budget both stages."""
    generation = generate_proposal(discovery.context, fixture_policy=policy)
    return SyntheticProposal(discovery, policy, generation)
