"""Shared proposal/context v1. No provider transport or feasibility certification."""

import re
from datetime import date as CalendarDate
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.domain.itinerary_proposals import (
    MAX_ACTIVITIES_PER_DAY as MAX_ACTIVITIES_PER_DAY,
)
from app.domain.itinerary_proposals import (
    ActivityProposal,
    DayProposal,
    ItineraryProposal,
)
from app.schemas.trips import TripMetadata

MAX_CANDIDATES = 56
MAX_ACTIVITIES = 56
MAX_CONTEXT_BYTES = 65_536
CandidateID = Annotated[
    str, StringConstraints(strict=True, pattern=r"^c_[a-z0-9]{8,24}$")
]
Label = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=120),
]
MinorUnits = Annotated[int, Field(strict=True, ge=0, le=100_000_000)]


class ProposalModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class CandidateContext(ProposalModel):
    candidate_id: CandidateID
    label: Label
    category: Annotated[
        str, StringConstraints(strict=True, min_length=1, max_length=40)
    ]
    estimated_duration_minutes: Annotated[int, Field(strict=True, ge=1, le=1440)] | None
    estimated_cost_minor: MinorUnits | None
    cost_source: Literal["synthetic", "user", "unknown"]
    availability: Literal["unknown"]
    data_source: Literal["synthetic"]

    @model_validator(mode="after")
    def honest_cost(self) -> "CandidateContext":
        if (self.estimated_cost_minor is None) != (self.cost_source == "unknown"):
            raise ValueError("Unknown cost must remain null with unknown provenance")
        return self


class ProposalPreferences(TripMetadata):
    """Reuse all existing date/timezone/budget/text bounds; no new form limits."""


class PlanningContext(ProposalModel):
    schema_version: Literal["1"]
    preferences: ProposalPreferences
    candidates: Annotated[
        tuple[CandidateContext, ...], Field(min_length=1, max_length=MAX_CANDIDATES)
    ]

    @model_validator(mode="after")
    def bounded_context(self) -> "PlanningContext":
        ids = [candidate.candidate_id for candidate in self.candidates]
        if len(set(ids)) != len(ids):
            raise ValueError("Candidate IDs must be unique")
        days = (self.preferences.end_date - self.preferences.start_date).days + 1
        if len(ids) < days:
            raise ValueError("At least one distinct candidate is required per trip day")
        if len(self.model_dump_json().encode("utf-8")) > MAX_CONTEXT_BYTES:
            raise ValueError("Planning context exceeds the application byte bound")
        return self


class ActivityProposalModel(ProposalModel):
    candidate_id: CandidateID
    start_time: str = Field(
        description=(
            "CHOOSE a proposed local 24-hour HH:MM start (00:00–23:59), "
            "e.g. 09:00. Never unknown or null."
        )
    )
    end_time: str = Field(
        description=(
            "CHOOSE a proposed local 24-hour HH:MM end, e.g. 10:00, "
            "strictly after start_time on the same date. Never unknown or null."
        )
    )

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def local_minute(cls, value: object) -> str:
        if (
            not isinstance(value, str)
            or re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value) is None
        ):
            raise ValueError("Use local HH:MM without seconds or offset")
        return value

    @model_validator(mode="after")
    def forward_interval(self) -> "ActivityProposalModel":
        if self.start_time >= self.end_time:
            raise ValueError("Activity must end after it starts on the same day")
        return self


class DayProposalModel(ProposalModel):
    date: CalendarDate
    activities: Annotated[
        tuple[ActivityProposalModel, ...],
        Field(min_length=1, max_length=MAX_ACTIVITIES_PER_DAY),
    ]

    @field_validator("date", mode="before")
    @classmethod
    def calendar_date(cls, value: object) -> CalendarDate:
        return TripMetadata.calendar_date(value)


class ItineraryProposalModel(ProposalModel):
    days: Annotated[tuple[DayProposalModel, ...], Field(min_length=1, max_length=14)]

    def to_domain(self) -> ItineraryProposal:
        return ItineraryProposal(
            tuple(
                DayProposal(
                    day.date,
                    tuple(
                        ActivityProposal(a.candidate_id, a.start_time, a.end_time)
                        for a in day.activities
                    ),
                )
                for day in self.days
            )
        )


class ProposalResult(ProposalModel):
    schema_version: Literal["1"]
    mode: Literal["mock", "live"]
    provider: Literal["mock", "groq"]
    model: str | None
    feasibility: Literal["not_checked"]
    proposal: ItineraryProposalModel

    @model_validator(mode="after")
    def provenance(self) -> "ProposalResult":
        live = self.mode == "live"
        if (self.provider == "groq") != live or (self.model is not None) != live:
            raise ValueError("Provider, model and mode must agree")
        return self
