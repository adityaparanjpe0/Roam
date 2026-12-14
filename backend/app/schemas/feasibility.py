"""Bounded synthetic-only evidence; shared PR #15 proposal types stay unchanged."""

from datetime import date as CalendarDate
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain import feasibility as domain
from app.domain.routing import TravelMode
from app.schemas.itinerary_proposals import CandidateID, MinorUnits
from app.schemas.routing import LocationID, RouteEstimateResponse, RouteLocationInput
from app.schemas.trips import TripMetadata


class FeasibilityModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class CostFactInput(FeasibilityModel):
    amount_minor: MinorUnits | None
    currency: Literal["USD"]
    basis: domain.CostBasis
    certainty: domain.CostCertainty
    source: Literal["synthetic"]

    @model_validator(mode="after")
    def honest_amount(self) -> "CostFactInput":
        if (self.amount_minor is None) != (self.certainty == "unknown"):
            raise ValueError(
                "Unknown cost requires null; known costs require an amount"
            )
        return self

    def to_domain(self) -> domain.CostFact:
        return domain.CostFact(
            self.amount_minor, self.currency, self.basis, self.certainty, self.source
        )


class OpeningIntervalInput(FeasibilityModel):
    start_minute: Annotated[int, Field(strict=True, ge=0, lt=1440)]
    end_minute: Annotated[int, Field(strict=True, ge=1, le=2880)]

    @model_validator(mode="after")
    def forward_window(self) -> "OpeningIntervalInput":
        if not 0 < self.end_minute - self.start_minute <= 1440:
            raise ValueError("Opening intervals must be positive and at most one day")
        return self


class AvailabilityDayInput(FeasibilityModel):
    date: CalendarDate
    status: Literal["known", "unknown"]
    intervals: Annotated[tuple[OpeningIntervalInput, ...], Field(max_length=24)] = ()

    @field_validator("date", mode="before")
    @classmethod
    def calendar_date(cls, value: object) -> CalendarDate:
        return TripMetadata.calendar_date(value)

    @model_validator(mode="after")
    def honest_hours(self) -> "AvailabilityDayInput":
        if self.status == "unknown" and self.intervals:
            raise ValueError("Unknown hours must not contain opening intervals")
        pairs = [(i.start_minute, i.end_minute) for i in self.intervals]
        if len(set(pairs)) != len(pairs):
            raise ValueError("Opening intervals must not be duplicated")
        return self


class CandidateEvidenceInput(FeasibilityModel):
    candidate_id: CandidateID
    location_id: LocationID | None = None
    # Fourteen trip dates plus the preceding date for overnight opening windows.
    availability: Annotated[tuple[AvailabilityDayInput, ...], Field(max_length=15)] = ()
    cost: CostFactInput | None = None

    @field_validator("location_id")
    @classmethod
    def opaque_location(cls, value: str | None) -> str | None:
        return RouteLocationInput.opaque_id(value) if value is not None else None

    @model_validator(mode="after")
    def unique_dates(self) -> "CandidateEvidenceInput":
        dates = [item.date for item in self.availability]
        if len(set(dates)) != len(dates):
            raise ValueError("Availability dates must be unique per candidate")
        return self


class SharedExpenseInput(FeasibilityModel):
    expense_id: LocationID
    cost: CostFactInput

    @field_validator("expense_id")
    @classmethod
    def opaque_expense(cls, value: str) -> str:
        return RouteLocationInput.opaque_id(value)

    @model_validator(mode="after")
    def group_only(self) -> "SharedExpenseInput":
        if self.cost.basis != "group":
            raise ValueError("Shared expenses must use the group cost basis")
        return self


class FeasibilityEvidence(FeasibilityModel):
    schema_version: Literal["1"] = "1"
    source: Literal["synthetic"] = "synthetic"
    candidates: Annotated[tuple[CandidateEvidenceInput, ...], Field(max_length=56)] = ()
    # Enough for adjacent legs in both modes; never request an all-pairs matrix.
    routes: Annotated[tuple[RouteEstimateResponse, ...], Field(max_length=112)] = ()
    shared_expenses: Annotated[
        tuple[SharedExpenseInput, ...], Field(max_length=56)
    ] = ()

    @model_validator(mode="after")
    def unique_synthetic_evidence(self) -> "FeasibilityEvidence":
        ids = [item.candidate_id for item in self.candidates]
        expenses = [item.expense_id for item in self.shared_expenses]
        keys = [(r.origin_id, r.destination_id, r.travel_mode) for r in self.routes]
        if (
            len(set(ids)) != len(ids)
            or len(set(expenses)) != len(expenses)
            or len(set(keys)) != len(keys)
        ):
            raise ValueError("Evidence keys must be unique")
        if any(r.mode != "mock" or r.provider != "mock" for r in self.routes):
            raise ValueError("Only synthetic mock route evidence is permitted")
        if len(self.model_dump_json().encode("utf-8")) > 262_144:
            raise ValueError("Evidence exceeds the 256 KiB input bound")
        return self


class FeasibilityPolicyInput(FeasibilityModel):
    # Explicit inputs: no invented product-wide scheduling or duration defaults.
    daily_start_minute: Annotated[int, Field(strict=True, ge=0, lt=1440)]
    daily_end_minute: Annotated[int, Field(strict=True, ge=1, le=1440)]
    min_activity_seconds: Annotated[int, Field(strict=True, ge=1, le=86400)]
    max_activity_seconds: Annotated[int, Field(strict=True, ge=1, le=86400)]
    travel_buffer_seconds: Annotated[int, Field(strict=True, ge=0, le=86400)]
    travel_mode: TravelMode

    @model_validator(mode="after")
    def ordered_bounds(self) -> "FeasibilityPolicyInput":
        if self.daily_start_minute >= self.daily_end_minute:
            raise ValueError("Daily scheduling window must be positive and same-day")
        if self.min_activity_seconds > self.max_activity_seconds:
            raise ValueError("Minimum duration must not exceed maximum duration")
        return self

    def to_domain(self) -> domain.FeasibilityPolicy:
        return domain.FeasibilityPolicy(
            self.daily_start_minute,
            self.daily_end_minute,
            self.min_activity_seconds,
            self.max_activity_seconds,
            self.travel_buffer_seconds,
            self.travel_mode,
        )
