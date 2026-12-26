"""Project the locked trip into the existing synthetic planning contracts."""

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import ValidationError

from app.db.models.trip import Trip
from app.providers.reviewed_destinations import ReviewedDestination
from app.schemas.feasibility import FeasibilityPolicyInput
from app.schemas.itinerary_proposals import ProposalPreferences
from app.schemas.trips import Interest
from app.services.destination_resolution import reviewed_destination_resolver

# ADR 0022: application defaults, not traveler preferences or venue hours.
SCHEDULING_POLICY_V1 = FeasibilityPolicyInput(
    daily_start_minute=9 * 60,
    daily_end_minute=19 * 60,
    min_activity_seconds=30 * 60,
    max_activity_seconds=180 * 60,
    travel_buffer_seconds=15 * 60,
    travel_mode="walking",
)


class InvalidGenerationTrip(ValueError):
    """Stored trip inputs do not meet the existing planning contract."""


@dataclass(frozen=True, slots=True)
class GenerationTripSnapshot:
    """Detached, validated inputs captured at the reserved trip version."""

    trip_id: UUID
    base_version: int
    title: str
    destination_label: str
    timezone: str
    start_date: date
    end_date: date
    traveler_count: int
    currency: Literal["USD"]
    budget_per_person_minor: int | None
    interests: tuple[Interest, ...]
    free_text_constraints: str | None = field(repr=False)

    @classmethod
    def from_trip(cls, trip: Trip) -> "GenerationTripSnapshot":
        """Read only scalar columns and contracted preferences while locked."""
        try:
            preferences = ProposalPreferences.model_validate(
                {
                    "title": trip.title,
                    "destination_label": trip.destination_label,
                    "timezone": trip.timezone,
                    "start_date": trip.start_date.isoformat(),
                    "end_date": trip.end_date.isoformat(),
                    "traveler_count": trip.traveler_count,
                    "currency": trip.currency,
                    "budget_per_person_minor": trip.budget_per_person_minor,
                    "interests": trip.interests,
                    "free_text_constraints": trip.free_text_constraints,
                }
            )
        except ValidationError:
            raise InvalidGenerationTrip from None
        return cls(
            trip_id=trip.id,
            base_version=trip.version,
            title=preferences.resolved_title,
            destination_label=preferences.destination_label,
            timezone=preferences.timezone,
            start_date=preferences.start_date,
            end_date=preferences.end_date,
            traveler_count=preferences.traveler_count,
            currency=preferences.currency,
            budget_per_person_minor=preferences.budget_per_person_minor,
            interests=tuple(preferences.interests),
            free_text_constraints=preferences.free_text_constraints,
        )

    def to_proposal_preferences(self) -> ProposalPreferences:
        """Return a new wire model; neither its list nor defaults alias this input."""
        data = asdict(self)
        del data["trip_id"], data["base_version"]
        data["start_date"] = self.start_date.isoformat()
        data["end_date"] = self.end_date.isoformat()
        return ProposalPreferences.model_validate(data)

    def resolve_reviewed_destination(self) -> ReviewedDestination:
        """Opt in to identity resolution only; synthetic planning does not call this."""
        return reviewed_destination_resolver.resolve(
            self.destination_label, self.timezone
        )
