"""Canonical GET contracts for manually edited saves, not generated proposals."""

from datetime import date as CalendarDate
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import Field, StrictBool, field_validator, model_validator

from app.domain.feasibility import CostBasis, CostCertainty
from app.schemas.feasibility import FeasibilityPolicyInput
from app.schemas.itineraries import (
    ActivityFields,
    GroupAmount,
    Instant,
    ItineraryBudget,
    ItineraryDay,
    ItineraryFindings,
    ItineraryModel,
    ReviewedActivitySource,
    ReviewedSavedItinerary,
    ReviewedTravelLeg,
    SavedItinerary,
    TravelLeg,
    TripVersion,
)
from app.schemas.itinerary_proposals import MAX_ACTIVITIES_PER_DAY
from app.schemas.reviewed_sources import SourceID, SourceVersion
from app.schemas.trips import TimezoneName, TripMetadata


class SyntheticGenerationHistory(ItineraryModel):
    data_mode: Literal["synthetic"]
    model_mode: Literal["mock"]
    saved_at: Instant
    provider: Literal["mock"] | None = None
    model: None = None


class ReviewedGenerationHistory(ItineraryModel):
    data_mode: Literal["reviewed"]
    model_mode: Literal["mock", "live"]
    provider: Literal["mock", "groq"]
    model: Literal["openai/gpt-oss-20b"] | None
    destination_id: SourceID
    catalog_version: SourceVersion
    attribution: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    evidence_as_of: Instant
    evidence_fresh_until: Instant
    saved_at: Instant

    @model_validator(mode="after")
    def consistent_history(self) -> "ReviewedGenerationHistory":
        if (self.model_mode, self.provider, self.model) not in {
            ("mock", "mock", None),
            ("live", "groq", "openai/gpt-oss-20b"),
        } or not self.evidence_as_of <= self.saved_at < self.evidence_fresh_until:
            raise ValueError("Invalid reviewed generation history")
        return self


class EditedItineraryActivity(ActivityFields):
    origin: Literal["synthetic", "reviewed", "user_entered"]
    locked: StrictBool
    cost_certainty: CostCertainty | Literal["user"]
    cost_basis: CostBasis | None
    hours_status: Literal["verified", "unknown"]
    source: ReviewedActivitySource | None
    travel_from_previous: ReviewedTravelLeg | TravelLeg | None

    @model_validator(mode="after")
    def consistent_evidence(self) -> "EditedItineraryActivity":
        if (self.cost_certainty == "unknown") != (self.estimated_cost_minor is None):
            raise ValueError("Only unknown costs have null amounts")
        leg = self.travel_from_previous
        if self.origin == "user_entered":
            if (
                self.cost_certainty not in ("user", "unknown")
                or self.cost_certainty == "unknown"
                and self.cost_basis is not None
                or leg is not None
                and leg.status == "available"
            ):
                raise ValueError("Manual stops cannot carry generated cost or travel")
        elif self.cost_basis is None:
            raise ValueError("Generated stops must retain a cost basis")
        if (self.origin == "reviewed") != (self.source is not None):
            raise ValueError("Only reviewed stops have reviewed source evidence")
        if self.source is None and self.hours_status != "unknown":
            raise ValueError("Opening hours require reviewed evidence")
        if leg is not None and leg.status == "available":
            if (self.origin == "reviewed") != isinstance(leg, ReviewedTravelLeg):
                raise ValueError("Incoming travel provenance must match the activity")
        return self


class EditedItineraryDay(ItineraryModel):
    id: UUID
    date: CalendarDate
    activities: Annotated[
        tuple[EditedItineraryActivity, ...], Field(max_length=MAX_ACTIVITIES_PER_DAY)
    ]

    @field_validator("date", mode="before")
    @classmethod
    def local_date(cls, value: object) -> CalendarDate:
        return ItineraryDay.local_date(value)

    @model_validator(mode="after")
    def ordered_stops(self) -> "EditedItineraryDay":
        for index, activity in enumerate(self.activities):
            if (index == 0) != (activity.travel_from_previous is None):
                raise ValueError("Only the first activity has no incoming leg")
            if index and self.activities[index - 1].ends_at > activity.starts_at:
                raise ValueError("Expected non-overlapping activities in time order")
        return self


class EditedItineraryBudget(ItineraryBudget):
    """User-known subtotal is included in confirmed_group_minor, not added again."""

    user_group_minor: GroupAmount

    @model_validator(mode="after")
    def user_subtotal(self) -> "EditedItineraryBudget":
        if self.user_group_minor > self.confirmed_group_minor:
            raise ValueError("User cost subtotal must be included in confirmed costs")
        return self


class EditedSavedItinerary(ItineraryModel):
    data_mode: Literal["manual"]
    state: Literal["saved"]
    trip_id: UUID
    trip_version: TripVersion
    generation_id: UUID
    timezone: TimezoneName
    policy: FeasibilityPolicyInput
    historical_generation: Annotated[
        SyntheticGenerationHistory | ReviewedGenerationHistory,
        Field(discriminator="data_mode"),
    ]
    validation: ItineraryFindings
    budget: EditedItineraryBudget
    days: Annotated[tuple[EditedItineraryDay, ...], Field(max_length=14)]

    @field_validator("timezone")
    @classmethod
    def supported_zone(cls, value: str) -> str:
        return TripMetadata.iana_timezone(value)

    @model_validator(mode="after")
    def consistent_schedule(self) -> "EditedSavedItinerary":
        if len({day.id for day in self.days}) != len(self.days):
            raise ValueError("Duplicate day ID")
        if any(
            left.date >= right.date for left, right in zip(self.days, self.days[1:])
        ):
            raise ValueError("Expected unique dates in chronological order")
        zone = ZoneInfo(self.timezone)
        ids: set[UUID] = set()
        missing_hours: set[UUID] = set()
        missing_travel: set[UUID] = set()
        unknown_cost: set[UUID] = set()
        estimated_cost: set[UUID] = set()
        has_legs = False
        history = self.historical_generation
        if (
            isinstance(history, ReviewedGenerationHistory)
            and self.policy.travel_mode != "walking"
        ):
            raise ValueError("Reviewed generation history requires a walking policy")
        for day in self.days:
            previous = None
            for activity in day.activities:
                if activity.id in ids or any(
                    time.astimezone(zone).date() != day.date
                    for time in (activity.starts_at, activity.ends_at)
                ):
                    raise ValueError(
                        "Duplicate activity ID or activity outside local day"
                    )
                ids.add(activity.id)
                if activity.origin not in (
                    "user_entered",
                    self.historical_generation.data_mode,
                ):
                    raise ValueError(
                        "Activity origin does not match generation history"
                    )
                if (
                    isinstance(history, ReviewedGenerationHistory)
                    and activity.source is not None
                    and activity.source.observed_at > history.evidence_as_of
                ):
                    raise ValueError(
                        "Activity evidence cannot postdate the historical review"
                    )
                if activity.hours_status == "unknown":
                    missing_hours.add(activity.id)
                if activity.cost_certainty == "unknown" or activity.cost_basis is None:
                    unknown_cost.add(activity.id)
                if activity.cost_certainty == "estimated":
                    estimated_cost.add(activity.id)
                leg = activity.travel_from_previous
                if leg is not None:
                    has_legs = True
                    if (
                        isinstance(history, ReviewedGenerationHistory)
                        and isinstance(leg, ReviewedTravelLeg)
                        and leg.observed_at is not None
                        and leg.observed_at > history.evidence_as_of
                    ):
                        raise ValueError(
                            "Travel evidence cannot postdate the historical review"
                        )
                    if (leg.mode, leg.buffer_seconds) != (
                        self.policy.travel_mode,
                        self.policy.travel_buffer_seconds,
                    ):
                        raise ValueError("Travel leg does not match policy")
                    if leg.duration_seconds is None:
                        missing_travel.add(activity.id)
                    elif (
                        previous is None
                        or previous.origin != activity.origin
                        or (
                            (activity.starts_at - previous.ends_at).total_seconds()
                            < leg.duration_seconds + leg.buffer_seconds
                        )
                    ):
                        raise ValueError("Known travel and buffer exceed activity gap")
                previous = activity

        expected = {
            "HOURS_UNKNOWN": missing_hours,
            "ROUTE_UNVERIFIED": missing_travel,
            "COST_UNKNOWN": unknown_cost,
            "COST_ESTIMATED": estimated_cost,
        }
        codes = {issue.code for issue in self.validation.issues}
        for code, expected_ids in expected.items():
            reported = {
                item
                for issue in self.validation.issues
                if issue.code == code
                for item in issue.activity_ids
            }
            if expected_ids != reported or bool(expected_ids) != (code in codes):
                raise ValueError("Uncertainty must match the saved evidence")
        if any(
            not ids.issuperset(issue.activity_ids) for issue in self.validation.issues
        ):
            raise ValueError("Warning references an unknown activity")
        if self.budget.unknown_cost_count != len(unknown_cost) or (
            (self.budget.group_budget_minor is None) != ("BUDGET_UNKNOWN" in codes)
        ):
            raise ValueError("Budget uncertainty must match saved activity costs")
        for check in self.validation.coverage:
            if check.category in {"travel", "overlap"} and (
                (check.status == "not_applicable") == has_legs
            ):
                raise ValueError("Coverage does not match the schedule")
        return self


CanonicalSavedItineraryResponse = Annotated[
    SavedItinerary | ReviewedSavedItinerary | EditedSavedItinerary,
    Field(discriminator="data_mode"),
]
