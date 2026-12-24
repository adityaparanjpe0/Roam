"""Resolve reviewed destination identities without network or fallback."""

from datetime import datetime
from typing import Literal

from pydantic import TypeAdapter, ValidationError

from app.domain.reviewed_sources import ReviewedUsePolicy, require_reviewed_use
from app.providers.reviewed_destinations import (
    REVIEWED_DESTINATIONS,
    ReviewedDestination,
    ReviewedDestinationCoverage,
)
from app.schemas.trips import Destination

DestinationErrorCode = Literal[
    "DESTINATION_INVALID",
    "DESTINATION_UNSUPPORTED",
    "DESTINATION_AMBIGUOUS",
    "DESTINATION_TIMEZONE_MISMATCH",
    "DESTINATION_COVERAGE_UNAVAILABLE",
]


class DestinationResolutionError(ValueError):
    def __init__(self, code: DestinationErrorCode) -> None:
        self.code = code
        messages = {
            "DESTINATION_INVALID": "Enter a valid destination.",
            "DESTINATION_UNSUPPORTED": "This destination is not supported.",
            "DESTINATION_AMBIGUOUS": "Specify the destination's region or country.",
            "DESTINATION_TIMEZONE_MISMATCH": "Use the destination's IANA timezone.",
            "DESTINATION_COVERAGE_UNAVAILABLE": (
                "Reviewed geographic coverage is unavailable."
            ),
        }
        super().__init__(messages[code])


_destination_input: TypeAdapter[str] = TypeAdapter(Destination)


def _alias_key(label: object) -> str:
    try:
        value = _destination_input.validate_python(label)
    except ValidationError:
        raise DestinationResolutionError("DESTINATION_INVALID") from None
    if any(not char.isprintable() and not char.isspace() for char in value):
        raise DestinationResolutionError("DESTINATION_INVALID")
    parts = [" ".join(part.split()).casefold() for part in value.split(",")]
    if any(not any(char.isalnum() for char in part) for part in parts):
        raise DestinationResolutionError("DESTINATION_INVALID")
    # Keep comma separators. An omitted comma is supported only by another alias.
    return ",".join(parts)


class DestinationResolver:
    """One index over reviewed records. Collisions across IDs remain ambiguous."""

    def __init__(self, destinations: tuple[ReviewedDestination, ...]) -> None:
        index: dict[str, list[ReviewedDestination]] = {}
        ids: set[str] = set()
        for destination in destinations:
            if destination.destination_id in ids:
                raise ValueError("Reviewed destination IDs must be unique")
            ids.add(destination.destination_id)
            keys = {
                _alias_key(label)
                for label in (destination.display_name, *destination.aliases)
            }
            for key in keys:
                index.setdefault(key, []).append(destination)
        self._by_alias = {key: tuple(matches) for key, matches in index.items()}

    def resolve(self, label: object, timezone: str) -> ReviewedDestination:
        """Resolve identity only; coverage is a separate capability."""
        matches = self._by_alias.get(_alias_key(label), ())
        if not matches:
            raise DestinationResolutionError("DESTINATION_UNSUPPORTED")
        if len(matches) > 1:
            raise DestinationResolutionError("DESTINATION_AMBIGUOUS")
        destination = matches[0]
        if timezone != destination.timezone:
            raise DestinationResolutionError("DESTINATION_TIMEZONE_MISMATCH")
        return destination


def require_reviewed_coverage(
    destination: ReviewedDestination,
    *,
    policy: ReviewedUsePolicy | None,
    as_of: datetime,
) -> ReviewedDestinationCoverage:
    """Fail closed for coverage-dependent work, even after identity resolution."""
    coverage = destination.coverage
    if coverage is None:
        raise DestinationResolutionError("DESTINATION_COVERAGE_UNAVAILABLE")
    try:
        require_reviewed_use(
            coverage.provenance.to_domain(),
            "coordinates",
            "planning",
            policy=policy,
            as_of=as_of,
        )
    except PermissionError:
        raise DestinationResolutionError("DESTINATION_COVERAGE_UNAVAILABLE") from None
    return coverage


reviewed_destination_resolver = DestinationResolver(REVIEWED_DESTINATIONS)
