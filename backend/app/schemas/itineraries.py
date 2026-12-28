"""PR #18 wire contracts, not a substitute for server-side feasibility checks."""

from datetime import UTC, datetime
from datetime import date as CalendarDate
from typing import Annotated, Literal, get_args
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
    model_validator,
)

from app.domain.feasibility import CheckCategory, CostBasis, CostCertainty
from app.domain.routing import TravelMode
from app.schemas.feasibility import FeasibilityPolicyInput
from app.schemas.itinerary_proposals import (
    MAX_ACTIVITIES,
    MAX_ACTIVITIES_PER_DAY,
    MinorUnits,
)
from app.schemas.reviewed_sources import SourceID, SourceVersion
from app.schemas.routing import DurationSeconds
from app.schemas.trips import Destination, TimezoneName, Title, TripMetadata

TripVersion = Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]
GroupAmount = Annotated[int, Field(strict=True, ge=0, le=9_007_199_254_740_991)]


def _timestamp(value: object) -> str | datetime:
    if isinstance(value, datetime) or isinstance(value, str) and "T" in value:
        return value
    raise ValueError("Expected a timestamp with an explicit offset")


Instant = Annotated[
    AwareDatetime,
    BeforeValidator(_timestamp),
    AfterValidator(lambda value: value.astimezone(UTC)),
]


class ItineraryModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class GenerateItineraryRequest(ItineraryModel):
    base_version: TripVersion
    replace_existing: StrictBool = False


class AcceptItineraryRequest(ItineraryModel):
    base_version: TripVersion
    generation_id: UUID
    acknowledge_warnings: StrictBool = False


class TravelLeg(ItineraryModel):
    mode: TravelMode
    status: Literal["available", "unavailable"]
    duration_seconds: DurationSeconds | None
    buffer_seconds: Annotated[int, Field(strict=True, ge=0, le=86_400)]

    @model_validator(mode="after")
    def honest_duration(self) -> "TravelLeg":
        if (self.status == "unavailable") != (self.duration_seconds is None):
            raise ValueError("Only unavailable travel has null duration")
        return self


class ActivityFields(ItineraryModel):
    id: UUID
    title: Title
    category: Literal["sightseeing", "food", "culture", "outdoors", "shopping", "other"]
    starts_at: Instant
    ends_at: Instant
    location_label: Destination | None
    estimated_cost_minor: MinorUnits | None

    @model_validator(mode="after")
    def positive_duration(self) -> "ActivityFields":
        if self.starts_at >= self.ends_at:
            raise ValueError("Activity must have positive duration")
        return self


class ItineraryActivity(ActivityFields):
    cost_certainty: CostCertainty
    cost_basis: CostBasis
    travel_from_previous: TravelLeg | None

    @model_validator(mode="after")
    def consistent_activity(self) -> "ItineraryActivity":
        if (self.cost_certainty == "unknown") != (self.estimated_cost_minor is None):
            raise ValueError("Only unknown costs have null amounts")
        return self


class ItineraryDay(ItineraryModel):
    id: UUID
    date: CalendarDate
    activities: Annotated[
        tuple[ItineraryActivity, ...],
        Field(min_length=1, max_length=MAX_ACTIVITIES_PER_DAY),
    ]

    @field_validator("date", mode="before")
    @classmethod
    def local_date(cls, value: object) -> CalendarDate:
        if type(value) is CalendarDate:
            return value
        return TripMetadata.calendar_date(value)

    @model_validator(mode="after")
    def ordered_stops(self) -> "ItineraryDay":
        for index, activity in enumerate(self.activities):
            if (index == 0) != (activity.travel_from_previous is None):
                raise ValueError("Only the first activity has no incoming leg")
            if index and self.activities[index - 1].ends_at > activity.starts_at:
                raise ValueError("Expected non-overlapping activities in time order")
        return self


class ItineraryBudget(ItineraryModel):
    currency: Literal["USD"]
    group_budget_minor: GroupAmount | None
    confirmed_group_minor: GroupAmount
    estimated_group_minor: GroupAmount
    known_group_minor: GroupAmount
    unknown_cost_count: Annotated[int, Field(strict=True, ge=0, le=112)]

    @model_validator(mode="after")
    def consistent_total(self) -> "ItineraryBudget":
        if (
            self.known_group_minor
            != self.confirmed_group_minor + self.estimated_group_minor
        ):
            raise ValueError("Known subtotal must equal confirmed plus estimated costs")
        if (
            self.group_budget_minor is not None
            and self.known_group_minor > self.group_budget_minor
        ):
            raise ValueError("Over-budget plans are not deliverable")
        return self


# Rejected proposals use the error envelope, never a successful itinerary body.
WARNING_CHECK: dict[str, CheckCategory] = {
    "HOURS_UNKNOWN": "hours",
    "BUDGET_UNKNOWN": "budget",
    "COST_UNKNOWN": "budget",
    "COST_ESTIMATED": "budget",
    "PREFERENCES_NOT_VERIFIED": "preferences",
    "ROUTE_UNVERIFIED": "travel",
}


class ItineraryWarning(ItineraryModel):
    code: Literal[
        "HOURS_UNKNOWN",
        "BUDGET_UNKNOWN",
        "COST_UNKNOWN",
        "COST_ESTIMATED",
        "PREFERENCES_NOT_VERIFIED",
        "ROUTE_UNVERIFIED",
    ]
    severity: Literal["warning"]
    activity_ids: Annotated[tuple[UUID, ...], Field(max_length=MAX_ACTIVITIES)]
    message: Annotated[str, Field(min_length=1, max_length=300)]


class Coverage(ItineraryModel):
    category: CheckCategory
    status: Literal["passed", "unverified", "not_applicable"]


class ItineraryFindings(ItineraryModel):
    status: Literal["FEASIBLE", "UNVERIFIED"]
    coverage: Annotated[tuple[Coverage, ...], Field(min_length=6, max_length=6)]
    issues: Annotated[
        tuple[ItineraryWarning, ...], Field(max_length=2 * MAX_ACTIVITIES + 4)
    ]

    @model_validator(mode="after")
    def consistent_findings(self) -> "ItineraryFindings":
        if {c.category for c in self.coverage} != set(get_args(CheckCategory)):
            raise ValueError("Expected one coverage entry per check")
        gaps = {c.category for c in self.coverage if c.status == "unverified"}
        if gaps != {WARNING_CHECK[issue.code] for issue in self.issues}:
            raise ValueError("Coverage gaps must match the reported warnings")
        if (self.status == "UNVERIFIED") != bool(gaps):
            raise ValueError("Coverage gaps must match the report status")
        return self


class ItineraryValidation(ItineraryFindings):
    repair_outcome: Literal["ALREADY_FEASIBLE", "REPAIRED", "UNVERIFIED"]
    save_eligible: StrictBool
    acknowledgement_required: StrictBool

    @model_validator(mode="after")
    def consistent_report(self) -> "ItineraryValidation":
        gaps = {c.category for c in self.coverage if c.status == "unverified"}
        if "travel" in gaps and self.save_eligible:
            raise ValueError("Unverified travel blocks saving")
        partial = self.status == "UNVERIFIED"
        if partial != (self.repair_outcome == "UNVERIFIED"):
            raise ValueError("Inconsistent final report and repair outcome")
        if self.acknowledgement_required != (partial and self.save_eligible):
            raise ValueError("Only eligible partial plans require acknowledgement")
        return self


class _ItinerarySchedule(ItineraryModel):
    trip_id: UUID
    trip_version: TripVersion
    generation_id: UUID
    timezone: TimezoneName
    policy: FeasibilityPolicyInput
    validation: ItineraryValidation
    budget: ItineraryBudget
    days: Annotated[tuple[ItineraryDay, ...], Field(min_length=1, max_length=14)]

    @field_validator("timezone")
    @classmethod
    def supported_zone(cls, value: str) -> str:
        return TripMetadata.iana_timezone(value)

    @model_validator(mode="after")
    def consistent_schedule(self) -> "_ItinerarySchedule":
        zone = ZoneInfo(self.timezone)
        if len({day.id for day in self.days}) != len(self.days):
            raise ValueError("Duplicate day ID")
        ids: set[UUID] = set()
        has_legs = False
        unavailable = False
        unknown_costs = 0
        estimated = False
        for index, day in enumerate(self.days):
            if (day.date - self.days[0].date).days != index:
                raise ValueError("Days must be consecutive and ordered")
            for activity in day.activities:
                if activity.id in ids:
                    raise ValueError("Duplicate activity ID")
                ids.add(activity.id)
                unknown_costs += activity.cost_certainty == "unknown"
                estimated |= activity.cost_certainty == "estimated"
                leg = activity.travel_from_previous
                if leg is not None:
                    has_legs = True
                    unavailable |= leg.status == "unavailable"
                    if (leg.mode, leg.buffer_seconds) != (
                        self.policy.travel_mode,
                        self.policy.travel_buffer_seconds,
                    ):
                        raise ValueError("Travel leg does not match policy")
                for instant in (activity.starts_at, activity.ends_at):
                    if instant.astimezone(zone).date() != day.date:
                        raise ValueError("Activity outside its local day")
        codes = {issue.code for issue in self.validation.issues}
        if unavailable != ("ROUTE_UNVERIFIED" in codes):
            raise ValueError("Missing travel must be reported")
        if (self.budget.group_budget_minor is None) != ("BUDGET_UNKNOWN" in codes):
            raise ValueError("Missing budget must be reported")
        if unknown_costs > self.budget.unknown_cost_count or bool(
            self.budget.unknown_cost_count
        ) != ("COST_UNKNOWN" in codes):
            raise ValueError("Unknown costs must be reported")
        if (
            estimated or self.budget.estimated_group_minor
        ) and "COST_ESTIMATED" not in codes:
            raise ValueError("Estimated costs must be reported")
        for check in self.validation.coverage:
            if check.category == "preferences":
                continue
            skipped = check.category in {"travel", "overlap"} and not has_legs
            if skipped != (check.status == "not_applicable"):
                raise ValueError("Coverage does not match the schedule")
        for issue in self.validation.issues:
            if not ids.issuperset(issue.activity_ids):
                raise ValueError("Warning references an unknown activity")
        return self


class ItineraryResponse(_ItinerarySchedule):
    data_mode: Literal["synthetic"]
    model_mode: Literal["mock"]


class ItineraryPreview(ItineraryResponse):
    state: Literal["preview"]
    expires_at: Instant


class SavedItinerary(ItineraryResponse):
    state: Literal["saved"]
    saved_at: Instant

    @model_validator(mode="after")
    def eligible(self) -> "SavedItinerary":
        if not self.validation.save_eligible:
            raise ValueError("Blocked previews cannot be saved")
        return self


class ReviewedActivitySource(ItineraryModel):
    origin: Literal["wikidata", "original_observation"]
    version: SourceVersion
    observed_at: Instant


class ReviewedTravelLeg(TravelLeg):
    mode: Literal["walking"]
    classification: Literal["observed", "engine_estimate"] | None
    source_version: SourceVersion | None
    observed_at: Instant | None

    @model_validator(mode="after")
    def evidence_matches_status(self) -> "ReviewedTravelLeg":
        metadata = (self.classification, self.source_version, self.observed_at)
        if self.status == "available":
            if self.duration_seconds == 0 or any(value is None for value in metadata):
                raise ValueError(
                    "Available reviewed walking requires positive sourced evidence"
                )
        elif any(value is not None for value in metadata):
            raise ValueError("Unavailable walking cannot carry evidence")
        return self


class ReviewedItineraryActivity(ItineraryActivity):
    source: ReviewedActivitySource
    hours_status: Literal["verified", "unknown"]
    travel_from_previous: ReviewedTravelLeg | None


class ReviewedItineraryDay(ItineraryDay):
    activities: Annotated[
        tuple[ReviewedItineraryActivity, ...],
        Field(min_length=1, max_length=MAX_ACTIVITIES_PER_DAY),
    ]


class ReviewedItineraryResponse(_ItinerarySchedule):
    model_config = ConfigDict(
        json_schema_extra={
            "oneOf": [
                {
                    "properties": {
                        "model_mode": {"const": "mock"},
                        "provider": {"const": "mock"},
                        "model": {"type": "null"},
                    }
                },
                {
                    "properties": {
                        "model_mode": {"const": "live"},
                        "provider": {"const": "groq"},
                        "model": {"const": "openai/gpt-oss-20b"},
                    }
                },
            ]
        }
    )
    data_mode: Literal["reviewed"]
    model_mode: Literal["mock", "live"]
    provider: Literal["mock", "groq"]
    model: Literal["openai/gpt-oss-20b"] | None
    destination_id: SourceID
    catalog_version: SourceVersion
    attribution: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    evidence_as_of: Instant
    evidence_fresh_until: Instant
    days: Annotated[
        tuple[ReviewedItineraryDay, ...], Field(min_length=1, max_length=14)
    ]

    @model_validator(mode="after")
    def consistent_reviewed_provenance(self) -> "ReviewedItineraryResponse":
        if (self.model_mode, self.provider, self.model) not in {
            ("mock", "mock", None),
            ("live", "groq", "openai/gpt-oss-20b"),
        }:
            raise ValueError("Unsupported reviewed inference provenance")
        if (
            self.policy.travel_mode != "walking"
            or self.evidence_as_of >= self.evidence_fresh_until
        ):
            raise ValueError("Invalid reviewed travel policy or freshness interval")
        unknown_hours = set()
        for day in self.days:
            previous = None
            for activity in day.activities:
                incoming = activity.travel_from_previous
                if activity.source.observed_at > self.evidence_as_of or (
                    incoming
                    and incoming.observed_at is not None
                    and incoming.observed_at > self.evidence_as_of
                ):
                    raise ValueError("Evidence cannot postdate the review")
                if activity.hours_status == "unknown":
                    unknown_hours.add(activity.id)
                if (
                    previous is not None
                    and incoming is not None
                    and incoming.duration_seconds is not None
                    and (activity.starts_at - previous.ends_at).total_seconds()
                    < incoming.duration_seconds + incoming.buffer_seconds
                ):
                    raise ValueError(
                        "Reviewed walking and buffer exceed the activity gap"
                    )
                previous = activity
        reported = {
            key
            for warning in self.validation.issues
            if warning.code == "HOURS_UNKNOWN"
            for key in warning.activity_ids
        }
        if unknown_hours != reported:
            raise ValueError("Opening-hour uncertainty must match validation")
        return self


class ReviewedItineraryPreview(ReviewedItineraryResponse):
    state: Literal["preview"]
    expires_at: Instant

    @model_validator(mode="after")
    def bound_expiry(self) -> "ReviewedItineraryPreview":
        if not self.evidence_as_of < self.expires_at <= self.evidence_fresh_until:
            raise ValueError("Preview must expire within its reviewed evidence window")
        return self


class ReviewedSavedItinerary(ReviewedItineraryResponse):
    state: Literal["saved"]
    saved_at: Instant

    @model_validator(mode="after")
    def eligible(self) -> "ReviewedSavedItinerary":
        if not self.validation.save_eligible:
            raise ValueError("Blocked previews cannot be saved")
        if not self.evidence_as_of <= self.saved_at < self.evidence_fresh_until:
            raise ValueError("Reviewed evidence must be current at acceptance")
        return self


ItineraryPreviewResponse = Annotated[
    ItineraryPreview | ReviewedItineraryPreview, Field(discriminator="data_mode")
]
SavedItineraryResponse = Annotated[
    SavedItinerary | ReviewedSavedItinerary, Field(discriminator="data_mode")
]
