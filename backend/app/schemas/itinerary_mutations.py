"""Request contracts for manual edits; no authorization or schedule validation."""

from datetime import date as CalendarDate
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
    with_config,
)
from typing_extensions import TypedDict

from app.domain.feasibility import CostBasis
from app.schemas.edited_itineraries import CanonicalSavedItineraryResponse
from app.schemas.itineraries import ItineraryModel, TripVersion
from app.schemas.itinerary_proposals import MinorUnits
from app.schemas.trips import Destination, Title, TripMetadata

ActivityCategory = Literal[
    "sightseeing", "food", "culture", "outdoors", "shopping", "other"
]
LocalDate = Annotated[CalendarDate, BeforeValidator(TripMetadata.calendar_date)]
LocalMinute = Annotated[
    str, StringConstraints(strict=True, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
]
AcknowledgementToken = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[0-9a-f]{64}$")
]


class ManualCost(ItineraryModel):
    amount_minor: MinorUnits
    basis: CostBasis


class _Schedule(ItineraryModel):
    date: LocalDate
    start_time: LocalMinute
    end_time: LocalMinute

    @model_validator(mode="after")
    def forward_interval(self) -> "_Schedule":
        if self.start_time >= self.end_time:
            raise ValueError("Activity must end after it starts on the same day")
        return self


class AddActivity(_Schedule):
    type: Literal["add_activity"]
    title: Title
    category: ActivityCategory
    location_label: Destination | None = None
    cost: ManualCost | None = None


@with_config(ConfigDict(extra="forbid"))
class ActivityChanges(TypedDict, total=False):
    title: Title
    category: ActivityCategory
    location_label: Destination | None
    cost: ManualCost | None


class EditActivity(ItineraryModel):
    type: Literal["edit_activity"]
    activity_id: UUID
    changes: ActivityChanges

    @field_validator("changes")
    @classmethod
    def nonempty_changes(cls, value: ActivityChanges) -> ActivityChanges:
        if not value:
            raise ValueError("Supply at least one activity field to edit")
        return value


class MoveActivity(_Schedule):
    type: Literal["move_activity"]
    activity_id: UUID


class RemoveActivity(ItineraryModel):
    type: Literal["remove_activity"]
    activity_id: UUID
    confirm_empty_itinerary: StrictBool = False


class SetActivityLock(ItineraryModel):
    type: Literal["set_activity_lock"]
    activity_id: UUID
    locked: StrictBool


ManualOperation = Annotated[
    AddActivity | EditActivity | MoveActivity | RemoveActivity | SetActivityLock,
    Field(discriminator="type"),
]


class ManualItineraryMutationRequest(ItineraryModel):
    base_version: TripVersion
    operation: ManualOperation
    acknowledgement_token: AcknowledgementToken | None = None


class ManualEvidenceFinding(ItineraryModel):
    code: Literal["ROUTE_UNVERIFIED", "HOURS_UNKNOWN", "SOURCE_STALE"]
    date: LocalDate
    activity_ids: Annotated[tuple[UUID, ...], Field(max_length=2)]
    # New activities have no persisted UUID until the mutation commits.
    includes_new_activity: StrictBool


class ManualAcknowledgementDetails(ItineraryModel):
    base_version: TripVersion
    acknowledgement_token: AcknowledgementToken
    findings: Annotated[tuple[ManualEvidenceFinding, ...], Field(min_length=1)]


class ManualItineraryMutationResponse(ItineraryModel):
    applied_version: TripVersion
    replayed: StrictBool
    itinerary: CanonicalSavedItineraryResponse
