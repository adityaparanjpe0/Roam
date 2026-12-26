"""Strict import boundary. Source claims do not carry permissions."""

import re
from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.domain import reviewed_sources as domain
from app.domain.feasibility import CostBasis, CostCertainty
from app.schemas.itinerary_proposals import MinorUnits

SourceID = Annotated[
    str, StringConstraints(max_length=64, pattern=r"^[a-z0-9]+(?:[-_][a-z0-9]+)*$")
]
EntityID = Annotated[
    str,
    StringConstraints(max_length=96, pattern=r"^[A-Za-z0-9]+(?:[._:-][A-Za-z0-9]+)*$"),
]
SourceVersion = Annotated[
    str,
    StringConstraints(max_length=64, pattern=r"^[A-Za-z0-9]+(?:[._-][A-Za-z0-9]+)*$"),
]


class ReviewedInput(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, hide_input_in_errors=True
    )


class ReviewedProvenanceInput(ReviewedInput):
    origin: domain.SourceOrigin
    source_id: SourceID
    entity_id: EntityID
    version: SourceVersion
    observed_at: AwareDatetime

    @field_validator("observed_at")
    @classmethod
    def observation_in_utc(cls, value: datetime) -> datetime:
        try:
            return value.astimezone(UTC)
        except OverflowError:
            raise ValueError("Observation must be representable in UTC") from None

    @model_validator(mode="after")
    def check_entity_namespace(self) -> Self:
        if self.origin == "wikidata" and not re.fullmatch(
            r"Q[1-9][0-9]*", self.entity_id
        ):
            raise ValueError("Wikidata entities require a QID")
        return self

    def to_domain(self) -> domain.ReviewedProvenance:
        return domain.ReviewedProvenance(
            identity=domain.SourceIdentity(self.origin, self.source_id, self.entity_id),
            version=self.version,
            observed_at=self.observed_at,
        )


class ReviewedCostInput(ReviewedInput):
    amount_minor: MinorUnits | None
    currency: Literal["USD"]
    basis: CostBasis
    certainty: CostCertainty
    provenance: ReviewedProvenanceInput | None

    @model_validator(mode="after")
    def check_evidence_classification(self) -> Self:
        if self.certainty == "unknown":
            if self.amount_minor is not None or self.provenance is not None:
                raise ValueError("Unknown cost requires null amount and provenance")
        else:
            if self.amount_minor is None or self.provenance is None:
                raise ValueError("Known cost requires an amount and provenance")
            is_estimate = self.provenance.origin == "application_estimate"
            if is_estimate != (self.certainty == "estimated"):
                raise ValueError("Cost certainty must match the evidence origin")
        return self

    def to_domain(self) -> domain.ReviewedCost:
        return domain.ReviewedCost(
            self.amount_minor,
            self.currency,
            self.basis,
            self.certainty,
            self.provenance.to_domain() if self.provenance is not None else None,
        )
