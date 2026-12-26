"""Reviewed planning evidence and server-owned field permissions. No I/O."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, get_args

from app.domain.feasibility import CostBasis, CostCertainty

SourceOrigin = Literal[
    "wikidata", "original_observation", "osm", "application_estimate"
]
ReviewedField = Literal[
    "label",
    "category",
    "locality",
    "coordinates",
    "hours",
    "cost",
    "visit_duration",
    "walking_leg",
]
EvidenceUse = Literal["planning", "display", "persist", "inference", "export"]


@dataclass(frozen=True)
class SourceIdentity:
    origin: SourceOrigin
    source_id: str
    entity_id: str


def _utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("Reviewed evidence requires an aware timestamp")
    return value.astimezone(UTC)


@dataclass(frozen=True)
class ReviewedProvenance:
    """Identity stays stable across revisions; a claim is not a clearance."""

    identity: SourceIdentity
    version: str
    observed_at: datetime


@dataclass(frozen=True)
class ReviewedCost:
    amount_minor: int | None
    currency: Literal["USD"]
    basis: CostBasis
    certainty: CostCertainty
    provenance: ReviewedProvenance | None


@dataclass(frozen=True)
class SourceAttribution:
    """Notice and license reference supplied by a trusted source review."""

    credit: str
    license_reference: str

    def __post_init__(self) -> None:
        if not self.credit.strip() or not self.license_reference.strip():
            raise ValueError("Reviewed sources require credit and a license reference")


@dataclass(frozen=True)
class ReviewedUsePolicy:
    """Trusted grant for one field of one reviewed entity/revision.

    Never construct this from an import row, client body or model response.
    Matching provenance is not proof that arbitrary supplied values were reviewed.
    Persist grants require trip-lifetime retention rights. No expiry decision
    means no new use; a freshness deadline is not a retention deadline.
    """

    provenance: ReviewedProvenance
    field: ReviewedField
    attribution: SourceAttribution
    uses: frozenset[EvidenceUse] = frozenset()
    fresh_until: datetime | None = None

    def __post_init__(self) -> None:
        origin = self.provenance.identity.origin
        if origin not in get_args(SourceOrigin) or self.field not in get_args(
            ReviewedField
        ):
            raise ValueError("Unsupported reviewed source or field")
        if not isinstance(self.uses, frozenset) or not self.uses.issubset(
            get_args(EvidenceUse)
        ):
            raise ValueError("Invalid reviewed evidence uses")
        if "inference" in self.uses and (
            origin == "osm" or self.field == "walking_leg"
        ):
            raise ValueError("OSM and walking evidence must remain local")
        observed = _utc(self.provenance.observed_at)
        if self.fresh_until is not None and _utc(self.fresh_until) <= observed:
            raise ValueError("Freshness deadline must follow observation")


def require_reviewed_use(
    provenance: ReviewedProvenance,
    field: ReviewedField,
    use: EvidenceUse,
    *,
    policy: ReviewedUsePolicy | None,
    as_of: datetime,
    historical: bool = False,
) -> None:
    """Require clearance; only trusted saved-record readers set historical=True."""
    now = _utc(as_of)
    if (
        policy is None
        or policy.provenance.identity != provenance.identity
        or policy.provenance.version != provenance.version
        or _utc(policy.provenance.observed_at) != _utc(provenance.observed_at)
        or policy.field != field
        or use not in policy.uses
        or now < _utc(provenance.observed_at)
    ):
        raise PermissionError("Reviewed evidence use is not permitted")
    if historical:
        if use not in ("display", "export") or "persist" not in policy.uses:
            raise PermissionError("Reviewed historical use is not permitted")
    elif policy.fresh_until is None or now >= _utc(policy.fresh_until):
        raise PermissionError("Reviewed evidence is not fresh for new use")
