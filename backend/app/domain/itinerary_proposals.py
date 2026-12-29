"""Immutable proposal values for PR #16; not validated schedules or DB records."""

from dataclasses import dataclass
from datetime import date

MAX_ACTIVITIES_PER_DAY = 4


@dataclass(frozen=True)
class ActivityProposal:
    candidate_id: str
    start_time: str
    end_time: str


@dataclass(frozen=True)
class DayProposal:
    date: date
    activities: tuple[ActivityProposal, ...]


@dataclass(frozen=True)
class ItineraryProposal:
    days: tuple[DayProposal, ...]
