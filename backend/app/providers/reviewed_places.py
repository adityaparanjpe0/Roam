"""Validate local reviewed-place catalogs; catalog data grants no permissions."""

import json
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    Field,
    HttpUrl,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from app.domain.places import PlaceCategory
from app.domain.reviewed_sources import (
    EvidenceUse,
    ReviewedField,
    ReviewedProvenance,
    ReviewedUsePolicy,
    SourceAttribution,
    SourceIdentity,
    require_reviewed_use,
)
from app.providers.reviewed_destinations import ReviewedDestination
from app.schemas.feasibility import AvailabilityDayInput
from app.schemas.itinerary_proposals import CandidateID, Label
from app.schemas.places import CoordinatesInput
from app.schemas.reviewed_sources import (
    EntityID,
    ReviewedCostInput,
    ReviewedInput,
    ReviewedProvenanceInput,
    SourceID,
    SourceVersion,
)
from app.schemas.trips import Destination, Interest
from app.services.destination_resolution import require_reviewed_coverage

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_PLACES = 2000
SourceDigest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
PolicyKey = tuple[ReviewedProvenance, ReviewedField]


class ReviewedCatalogError(ValueError):
    """Safe catalog validation failure; no raw input values."""


def canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")


def read_local_file(path: Path) -> bytes:
    with path.open("rb") as file:
        data = file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ReviewedCatalogError("Local file exceeds the catalog size limit")
    return data


class VisitEstimate(ReviewedInput):
    minutes: Annotated[int, Field(ge=1, le=1440)]
    provenance: ReviewedProvenanceInput

    @model_validator(mode="after")
    def estimate_origin(self) -> Self:
        if self.provenance.origin != "application_estimate":
            raise ValueError(
                "Visit suggestions require application estimate provenance"
            )
        return self


class ReviewedHours(ReviewedInput):
    days: Annotated[
        tuple[AvailabilityDayInput, ...], Field(min_length=1, max_length=15)
    ]
    provenance: ReviewedProvenanceInput

    @model_validator(mode="after")
    def sourced_dates(self) -> Self:
        if self.provenance.origin not in ("wikidata", "original_observation"):
            raise ValueError("Opening hours require a factual place source")
        dates = [day.date for day in self.days]
        if len(set(dates)) != len(dates) or any(
            day.status != "known" for day in self.days
        ):
            raise ValueError("Supply unique known dates; omit unknown dates")
        return self


class PlaceSourceRecord(ReviewedInput):
    """Allowlisted local JSONL projection, not a raw provider response."""

    destination_id: SourceID
    name: Label
    source_category: EntityID
    coordinates: CoordinatesInput
    provenance: ReviewedProvenanceInput
    visit_duration: VisitEstimate | None = None
    cost: ReviewedCostInput | None = None
    hours: ReviewedHours | None = None

    @field_validator("name", mode="before")
    @classmethod
    def normalized_name(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        if any(not char.isprintable() and not char.isspace() for char in value):
            raise ValueError("Place name contains invalid characters")
        return unicodedata.normalize("NFC", " ".join(value.split()))

    @model_validator(mode="after")
    def supported_origins(self) -> Self:
        if self.provenance.origin not in ("wikidata", "original_observation"):
            raise ValueError("Place identities require a factual place source")
        if self.cost and self.cost.provenance and self.cost.provenance.origin == "osm":
            raise ValueError("OSM is not an approved place cost source")
        return self

    @property
    def identity(self) -> SourceIdentity:
        return self.provenance.to_domain().identity

    @property
    def candidate_id(self) -> str:
        identity = self.identity
        key = canonical_bytes((identity.origin, identity.source_id, identity.entity_id))
        return "c_" + sha256(key).hexdigest()[:24]

    @property
    def possible_duplicate_key(self) -> tuple[str, float, float]:
        return (
            self.name.casefold(),
            round(self.coordinates.latitude, 4),
            round(self.coordinates.longitude, 4),
        )

    def field_provenance(self) -> dict[ReviewedField, ReviewedProvenance]:
        provenance = self.provenance.to_domain()
        fields: dict[ReviewedField, ReviewedProvenance] = dict.fromkeys(
            ("label", "category", "locality", "coordinates"), provenance
        )
        if self.visit_duration is not None:
            fields["visit_duration"] = self.visit_duration.provenance.to_domain()
        if self.cost is not None and self.cost.provenance is not None:
            fields["cost"] = self.cost.provenance.to_domain()
        if self.hours is not None:
            fields["hours"] = self.hours.provenance.to_domain()
        return fields


class CategoryMapping(ReviewedInput):
    category: PlaceCategory
    interests: Annotated[tuple[Interest, ...], Field(min_length=1, max_length=8)]

    @field_validator("interests")
    @classmethod
    def normalized_interests(cls, value: tuple[Interest, ...]) -> tuple[Interest, ...]:
        if len(set(value)) != len(value):
            raise ValueError("Interest tags must be unique")
        return tuple(sorted(value))


class CatalogGrant(ReviewedInput):
    """Trusted configuration only; never parsed from a place row or catalog."""

    provenance: ReviewedProvenanceInput
    fields: Annotated[tuple[ReviewedField, ...], Field(min_length=1)]
    uses: frozenset[EvidenceUse]
    fresh_until: AwareDatetime
    credit: Destination
    license_reference: Destination
    source_url: HttpUrl

    @field_validator("source_url")
    @classmethod
    def https_source(cls, url: HttpUrl) -> HttpUrl:
        if (
            url.scheme != "https"
            or url.username is not None
            or url.password is not None
        ):
            raise ValueError("Use an HTTPS source URL without credentials")
        return url


class CatalogReview(ReviewedInput):
    destination_id: SourceID
    registry_version: SourceVersion
    catalog_version: SourceVersion
    source_sha256: SourceDigest
    mapping_version: SourceVersion
    categories: Annotated[dict[EntityID, CategoryMapping], Field(min_length=1)]
    grants: Annotated[tuple[CatalogGrant, ...], Field(min_length=1)]

    def policies(self) -> dict[PolicyKey, ReviewedUsePolicy]:
        policies: dict[PolicyKey, ReviewedUsePolicy] = {}
        for grant in self.grants:
            provenance = grant.provenance.to_domain()
            for field in grant.fields:
                key = (provenance, field)
                if key in policies:
                    raise ReviewedCatalogError("Duplicate review grants")
                policies[key] = ReviewedUsePolicy(
                    provenance,
                    field,
                    SourceAttribution(grant.credit, grant.license_reference),
                    grant.uses,
                    grant.fresh_until,
                )
        return policies


class ReviewedPlace(ReviewedInput):
    candidate_id: CandidateID
    category: PlaceCategory
    interests: tuple[Interest, ...]
    source: PlaceSourceRecord


class ReviewedCatalog(ReviewedInput):
    schema_version: Literal["1"]
    destination_id: SourceID
    registry_version: SourceVersion
    catalog_version: SourceVersion
    mapping_version: SourceVersion
    source_sha256: SourceDigest
    places: Annotated[
        tuple[ReviewedPlace, ...], Field(min_length=1, max_length=MAX_PLACES)
    ]


def source_fingerprint(records: tuple[PlaceSourceRecord, ...]) -> str:
    """Pin approved values independent of JSON key order and exact duplicate rows."""
    rows = {canonical_bytes(record.model_dump(mode="json")) for record in records}
    return sha256(b"\n".join(sorted(rows))).hexdigest()


@dataclass(frozen=True)
class CatalogValidation:
    destination: ReviewedDestination
    review: CatalogReview
    as_of: datetime
    policies: dict[PolicyKey, ReviewedUsePolicy]

    @classmethod
    def prepare(
        cls, destination: ReviewedDestination, review: CatalogReview, as_of: datetime
    ) -> Self:
        if (destination.destination_id, destination.registry_version) != (
            review.destination_id,
            review.registry_version,
        ):
            raise ReviewedCatalogError("Catalog review does not match the destination")
        policies = review.policies()
        coverage = destination.coverage
        policy = (
            policies.get((coverage.provenance.to_domain(), "coordinates"))
            if coverage is not None
            else None
        )
        require_reviewed_coverage(destination, policy=policy, as_of=as_of)
        return cls(destination, review, as_of, policies)

    def normalize(self, row: PlaceSourceRecord) -> ReviewedPlace:
        if row.destination_id != self.destination.destination_id:
            raise ReviewedCatalogError("Place destination does not match the catalog")
        coverage = self.destination.coverage
        if coverage is None:
            raise ReviewedCatalogError("Reviewed geographic coverage is unavailable")
        sw, ne = coverage.bounds.southwest, coverage.bounds.northeast
        coords = row.coordinates
        if not (
            sw.latitude <= coords.latitude <= ne.latitude
            and sw.longitude <= coords.longitude <= ne.longitude
        ):
            raise ReviewedCatalogError(
                "Place coordinates are outside reviewed coverage"
            )
        mapping = self.review.categories.get(row.source_category)
        if mapping is None:
            raise ReviewedCatalogError("Unsupported source category")
        for field, provenance in row.field_provenance().items():
            for use in ("planning", "persist"):
                require_reviewed_use(
                    provenance,
                    field,
                    use,
                    policy=self.policies.get((provenance, field)),
                    as_of=self.as_of,
                )
        return ReviewedPlace(
            candidate_id=row.candidate_id,
            category=mapping.category,
            interests=mapping.interests,
            source=row,
        )

    def assemble(self, places: tuple[ReviewedPlace, ...]) -> ReviewedCatalog:
        digest = source_fingerprint(tuple(place.source for place in places))
        if digest != self.review.source_sha256:
            raise ReviewedCatalogError(
                "Source fingerprint does not match trusted review"
            )
        if len({place.candidate_id for place in places}) != len(places):
            raise ReviewedCatalogError("Duplicate candidate or source identity")
        if len({place.source.possible_duplicate_key for place in places}) != len(
            places
        ):
            raise ReviewedCatalogError("Possible duplicate places require review")
        return ReviewedCatalog(
            schema_version="1",
            destination_id=self.destination.destination_id,
            registry_version=self.destination.registry_version,
            catalog_version=self.review.catalog_version,
            mapping_version=self.review.mapping_version,
            source_sha256=digest,
            places=tuple(sorted(places, key=lambda place: place.candidate_id)),
        )


def load_reviewed_places(
    path: Path,
    destination: ReviewedDestination,
    *,
    review: CatalogReview,
    as_of: datetime,
) -> ReviewedCatalog:
    """Revalidate a locally deployed snapshot against independently trusted review."""
    try:
        catalog = ReviewedCatalog.model_validate_json(read_local_file(path))
        validator = CatalogValidation.prepare(destination, review, as_of)
        expected = validator.assemble(
            tuple(validator.normalize(place.source) for place in catalog.places)
        )
    except (OSError, ValidationError, PermissionError):
        raise ReviewedCatalogError("Catalog is invalid or not cleared") from None
    if catalog != expected:
        raise ReviewedCatalogError("Catalog does not match the approved normalization")
    return catalog
