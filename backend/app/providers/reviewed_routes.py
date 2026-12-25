"""Directed, offline walking evidence for one independently reviewed catalog."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, ValidationError, model_validator

from app.domain.reviewed_sources import (
    ReviewedProvenance,
    ReviewedUsePolicy,
    require_reviewed_use,
)
from app.providers.reviewed_places import ReviewedCatalog, SourceDigest, read_local_file
from app.schemas.itinerary_proposals import CandidateID
from app.schemas.places import CoordinatesInput
from app.schemas.reviewed_sources import (
    ReviewedInput,
    ReviewedProvenanceInput,
    SourceID,
    SourceVersion,
)
from app.schemas.routing import DistanceMeters, DurationSeconds

RouteKey = tuple[str, str, str]  # Origin candidate, destination candidate, mode.


class ReviewedRouteError(ValueError):
    """Invalid artifact or clearance; never include raw source data."""


class PedestrianBuild(ReviewedInput):
    extract_sha256: SourceDigest
    extract_at: AwareDatetime
    built_at: AwareDatetime
    engine: Literal["osrm"]
    engine_version: SourceVersion
    profile: Literal["foot"]
    profile_version: SourceVersion
    origin_snap: CoordinatesInput
    destination_snap: CoordinatesInput
    fallback: bool

    @model_validator(mode="after")
    def check_build(self) -> Self:
        if self.fallback or self.origin_snap == self.destination_snap:
            raise ValueError("Fallback or coincident snaps are not walking evidence")
        if self.extract_at > self.built_at:
            raise ValueError("Build predates the source extract")
        return self


class ReviewedWalkingLeg(ReviewedInput):
    origin_id: CandidateID
    destination_id: CandidateID
    travel_mode: Literal["walking"]
    duration_seconds: Annotated[DurationSeconds, Field(gt=0)]
    distance_meters: Annotated[DistanceMeters, Field(gt=0)] | None = None
    classification: Literal["observed", "engine_estimate"]
    provenance: ReviewedProvenanceInput
    build: PedestrianBuild | None = None

    @model_validator(mode="after")
    def check_source(self) -> Self:
        if self.origin_id == self.destination_id:
            raise ValueError("Walking endpoints must differ")
        if self.classification == "observed":
            if (
                self.provenance.origin != "original_observation"
                or self.build is not None
            ):
                raise ValueError("Observed legs require independent observations")
        elif self.provenance.origin != "osm" or self.build is None:
            raise ValueError("Engine estimates require OSM pedestrian build evidence")
        elif self.provenance.observed_at != self.build.extract_at:
            raise ValueError("A rebuild cannot reset the source observation date")
        return self

    @property
    def key(self) -> RouteKey:
        return self.origin_id, self.destination_id, self.travel_mode


class WalkingTable(ReviewedInput):
    schema_version: Literal["1"]
    destination_id: SourceID
    catalog_version: SourceVersion
    # The catalog fingerprint pins original coordinates, locality and identities.
    catalog_sha256: SourceDigest
    legs: tuple[ReviewedWalkingLeg, ...]


@dataclass(frozen=True)
class RouteLookup:
    status: Literal["available", "missing", "stale", "invalid"]
    evidence: ReviewedWalkingLeg | None = None


@dataclass(frozen=True)
class RouteCoverage:
    requested: frozenset[RouteKey]
    available: frozenset[RouteKey]
    missing: frozenset[RouteKey]
    stale: frozenset[RouteKey]
    invalid: frozenset[RouteKey]


class ReviewedRoutes:
    """Supply an M4A-validated catalog and server-owned digest and policies.

    Do not label local evidence as either mock or Google. Durations never
    include scheduling buffers; missing legs are not inferred or composed.
    """

    def __init__(
        self,
        path: Path,
        catalog: ReviewedCatalog,
        *,
        approved_sha256: str,
        policies: Mapping[ReviewedProvenance, ReviewedUsePolicy],
    ) -> None:
        try:
            data = read_local_file(path)
            if sha256(data).hexdigest() != approved_sha256:
                raise ReviewedRouteError(
                    "Walking artifact is not the approved revision"
                )
            table = WalkingTable.model_validate_json(data)
        except (OSError, ValidationError, OverflowError):
            raise ReviewedRouteError("Invalid walking artifact") from None
        if (
            table.destination_id != catalog.destination_id
            or table.catalog_version != catalog.catalog_version
            or table.catalog_sha256 != catalog.source_sha256
        ):
            raise ReviewedRouteError("Walking artifact does not match the catalog")
        self._catalog_key = (
            table.destination_id,
            table.catalog_version,
            table.catalog_sha256,
        )
        self._coordinates = {
            place.candidate_id: place.source.coordinates for place in catalog.places
        }
        if len(self._coordinates) != len(catalog.places) or any(
            place.source.destination_id != table.destination_id
            or place.candidate_id != place.source.candidate_id
            for place in catalog.places
        ):
            raise ReviewedRouteError("Inconsistent walking catalog identities")

        self._index: dict[RouteKey, tuple[ReviewedWalkingLeg, ReviewedUsePolicy]] = {}
        for leg in table.legs:
            if not self._valid_key(leg.key):
                raise ReviewedRouteError("Invalid walking endpoints")
            if leg.key in self._index:
                raise ReviewedRouteError("Duplicate directed walking evidence")
            source = leg.provenance.to_domain()
            policy = policies.get(source)
            if (
                policy is None
                or policy.provenance != source
                or policy.field != "walking_leg"
                or not {"planning", "persist"}.issubset(policy.uses)
                or policy.fresh_until is None
            ):
                raise ReviewedRouteError("Walking evidence lacks required clearance")
            self._index[leg.key] = (leg, policy)

    def matches_catalog(self, catalog: ReviewedCatalog) -> bool:
        return self._catalog_key == (
            catalog.destination_id,
            catalog.catalog_version,
            catalog.source_sha256,
        )

    def policy_for(self, leg: ReviewedWalkingLeg) -> ReviewedUsePolicy:
        """Only expose clearance for the exact independently pinned record."""
        entry = self._index.get(leg.key)
        if entry is None or entry[0] != leg:
            raise ReviewedRouteError("Route is not in the approved table")
        return entry[1]

    def _valid_key(self, key: RouteKey) -> bool:
        origin, destination, mode = key
        return (
            mode == "walking"
            and origin in self._coordinates
            and destination in self._coordinates
            and self._coordinates[origin] != self._coordinates[destination]
        )

    def lookup(self, key: RouteKey, *, as_of: datetime) -> RouteLookup:
        if as_of.utcoffset() is None:
            raise ValueError("Walking evidence requires an aware reference time")
        if not self._valid_key(key):
            return RouteLookup("invalid")
        entry = self._index.get(key)
        if entry is None:
            return RouteLookup("missing")
        leg, policy = entry
        now = as_of.astimezone(UTC)
        if leg.build is not None and now < leg.build.built_at:
            return RouteLookup("invalid")
        try:
            require_reviewed_use(
                leg.provenance.to_domain(),
                "walking_leg",
                "planning",
                policy=policy,
                as_of=now,
            )
        except PermissionError:
            if policy.fresh_until is not None and now >= policy.fresh_until:
                return RouteLookup("stale")
            return RouteLookup("invalid")
        return RouteLookup("available", leg)

    def coverage(
        self, required: Iterable[RouteKey], *, as_of: datetime
    ) -> RouteCoverage:
        """Only inspect distinct required legs, not the candidate cross product."""
        requested = frozenset(required)
        groups: dict[str, set[RouteKey]] = {
            "available": set(),
            "missing": set(),
            "stale": set(),
            "invalid": set(),
        }
        for key in requested:
            groups[self.lookup(key, as_of=as_of).status].add(key)
        return RouteCoverage(
            requested,
            frozenset(groups["available"]),
            frozenset(groups["missing"]),
            frozenset(groups["stale"]),
            frozenset(groups["invalid"]),
        )
