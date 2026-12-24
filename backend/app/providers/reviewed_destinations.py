"""Server-owned destination identities; coverage is approved separately."""

from typing import Annotated

from pydantic import StringConstraints, field_validator

from app.schemas.places import BoundsInput
from app.schemas.reviewed_sources import (
    ReviewedInput,
    ReviewedProvenanceInput,
    SourceID,
    SourceVersion,
)
from app.schemas.trips import Destination, TimezoneName, TripMetadata


class ReviewedDestinationCoverage(ReviewedInput):
    """A reviewed planning rectangle, not a claim about municipal borders."""

    bounds: BoundsInput
    provenance: ReviewedProvenanceInput


class ReviewedDestination(ReviewedInput):
    destination_id: SourceID
    display_name: Destination
    country_code: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
    region: Destination
    aliases: tuple[Destination, ...]
    timezone: TimezoneName
    registry_version: SourceVersion
    decision_reference: Destination
    coverage: ReviewedDestinationCoverage | None = None

    @field_validator("timezone")
    @classmethod
    def iana_timezone(cls, value: str) -> str:
        return TripMetadata.iana_timezone(value)


REVIEWED_DESTINATIONS = (
    ReviewedDestination(
        destination_id="chicago-us-il",
        display_name="Chicago, Illinois, USA",
        country_code="US",
        region="Illinois",
        aliases=(
            "Chicago",
            "Chicago, IL",
            "Chicago, Illinois",
            "Chicago IL",
            "Chicago Illinois",
            "Chicago Illinois USA",
        ),
        timezone="America/Chicago",
        registry_version="1",
        decision_reference="ADR 0023",
        # ADR 0023 approves identity, not a geographic boundary or catalog.
    ),
)
