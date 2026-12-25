"""Immutable feasibility contracts; construction is not a feasibility verdict.

Runtime validation belongs to the schemas/service boundary. No I/O belongs here.
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.domain.itinerary_proposals import ItineraryProposal
from app.domain.routing import RouteEstimate, TravelMode

CostCertainty = Literal["confirmed", "estimated", "unknown"]
CostBasis = Literal["per_person", "group"]
RepairReason = Literal[
    "DAILY_BOUNDARY", "PREVIOUS_ACTIVITY", "TRAVEL_GAP", "OPENING_HOURS"
]
RepairFailureCode = Literal[
    "NO_SUPPORTED_REPAIR",
    "MISSING_EVIDENCE",
    "NO_FITTING_WINDOW",
    "REVALIDATION_FAILED",
    "FIXED_ACTIVITY_CONFLICT",
    "UNSUPPORTED_LOCAL_TIME",
]
FeasibilityStatus = Literal["FEASIBLE", "INFEASIBLE", "UNVERIFIED"]
CheckCategory = Literal[
    "temporal", "overlap", "travel", "hours", "budget", "preferences"
]
IssueCode = Literal[
    "OUTSIDE_TRIP_DATES",
    "INVALID_TIME_RANGE",
    "INVALID_LOCAL_TIME",
    "OUTSIDE_DAILY_WINDOW",
    "ACTIVITY_OVERLAP",
    "INSUFFICIENT_TRAVEL_TIME",
    "ROUTE_UNVERIFIED",
    "PLACE_CLOSED",
    "HOURS_UNKNOWN",
    "BUDGET_EXCEEDED",
    "ESTIMATED_BUDGET_EXCEEDED",
    "COST_UNKNOWN",
    "COST_ESTIMATED",
    "BUDGET_UNKNOWN",
    "PREFERENCES_NOT_VERIFIED",
]


@dataclass(frozen=True)
class CostFact:
    amount_minor: int | None
    currency: Literal["USD"]
    basis: CostBasis
    certainty: CostCertainty
    source: Literal["synthetic", "reviewed"]


@dataclass(frozen=True)
class OpeningInterval:
    """Wall-clock minutes from AvailabilityDay.date; end may be next day.

    For example, [1320, 1560) means 22:00 to 02:00 the following day.
    These are local clock coordinates, not elapsed durations or UTC instants.
    """

    start_minute: int
    end_minute: int


@dataclass(frozen=True)
class AvailabilityDay:
    date: date
    status: Literal["known", "unknown"]
    intervals: tuple[OpeningInterval, ...]


@dataclass(frozen=True)
class CandidateEvidence:
    candidate_id: str
    location_id: str | None
    availability: tuple[AvailabilityDay, ...]
    cost: CostFact | None


@dataclass(frozen=True)
class SharedExpense:
    expense_id: str
    cost: CostFact


@dataclass(frozen=True)
class FeasibilityPolicy:
    daily_start_minute: int
    daily_end_minute: int
    min_activity_seconds: int
    max_activity_seconds: int
    travel_buffer_seconds: int
    travel_mode: TravelMode


@dataclass(frozen=True)
class TripConstraints:
    start_date: date
    end_date: date
    timezone: str
    traveler_count: int
    budget_per_person_minor: int | None
    currency: Literal["USD"]
    interests: tuple[str, ...]
    free_text_constraints: str | None


@dataclass(frozen=True)
class CandidateFacts:
    candidate_id: str
    estimated_duration_minutes: int | None
    # Explicit evidence replaces the context estimate; never add both.
    cost: CostFact


@dataclass(frozen=True)
class ReviewedTravel:
    """Duration projection; the resolver retains the full reviewed leg."""

    origin_id: str
    destination_id: str
    duration_seconds: int
    classification: Literal["observed", "engine_estimate"]
    travel_mode: Literal["walking"] = "walking"
    status: Literal["available"] = "available"


@dataclass(frozen=True, repr=False)
class FeasibilitySnapshot:
    proposal: ItineraryProposal
    trip: TripConstraints
    candidates: tuple[CandidateFacts, ...]
    evidence: tuple[CandidateEvidence, ...]
    routes: tuple[RouteEstimate | ReviewedTravel, ...]
    shared_expenses: tuple[SharedExpense, ...]
    policy: FeasibilityPolicy
    schema_version: Literal["1", "reviewed-v1"] = "1"
    feasibility: Literal["not_checked"] = "not_checked"

    def __post_init__(self) -> None:
        reviewed = self.schema_version == "reviewed-v1"
        source = "reviewed" if reviewed else "synthetic"
        if (
            any(item.cost.source != source for item in self.candidates)
            or any(
                item.cost is not None and item.cost.source != source
                for item in self.evidence
            )
            or any(item.cost.source != source for item in self.shared_expenses)
            or any(
                not isinstance(route, ReviewedTravel if reviewed else RouteEstimate)
                for route in self.routes
            )
        ):
            raise ValueError("Mixed feasibility evidence sources")


@dataclass(frozen=True)
class InvalidFeasibilityInput:
    code: Literal[
        "INVALID_CONTEXT",
        "INVALID_PROPOSAL",
        "INVALID_EVIDENCE",
        "INVALID_POLICY",
        "INVALID_REPAIR_CONSTRAINTS",
    ]
    # Only existing safe acceptance codes; never supplied input or error messages.
    proposal_code: str | None = None


@dataclass(frozen=True)
class IssueDetails:
    """Typed diagnostics instead of a mutable/unrestricted provider payload."""

    actual_seconds: int | None = None
    required_seconds: int | None = None
    confirmed_minor: int | None = None
    estimated_minor: int | None = None
    budget_minor: int | None = None
    shortfall_seconds: int | None = None
    route_duration_seconds: int | None = None
    travel_buffer_seconds: int | None = None
    travel_mode: TravelMode | None = None
    expense_ids: tuple[str, ...] = ()
    excess_minor: int | None = None


@dataclass(frozen=True)
class FeasibilityIssue:
    code: IssueCode
    category: CheckCategory
    severity: Literal["error", "warning"]
    day: date | None
    candidate_ids: tuple[str, ...]
    message: str
    details: IssueDetails = IssueDetails()


@dataclass(frozen=True)
class BudgetSummary:
    currency: Literal["USD"]
    group_budget_minor: int | None
    confirmed_group_minor: int
    estimated_group_minor: int
    unknown_cost_count: int

    @property
    def known_group_minor(self) -> int:
        return self.confirmed_group_minor + self.estimated_group_minor


@dataclass(frozen=True)
class CheckCoverage:
    category: CheckCategory
    status: Literal["passed", "failed", "unverified", "not_applicable"]


@dataclass(frozen=True)
class FeasibilityReport:
    """Supported-constraint result, not a real-world price/travel guarantee."""

    status: FeasibilityStatus
    issues: tuple[FeasibilityIssue, ...]
    coverage: tuple[CheckCoverage, ...]
    budget: BudgetSummary
    repair_eligible: bool
    scope: Literal[
        "synthetic_supported_constraints_v1", "reviewed_supported_constraints_v1"
    ] = "synthetic_supported_constraints_v1"


@dataclass(frozen=True)
class ScheduleChange:
    candidate_id: str
    day: date
    original_start_time: str
    original_end_time: str
    repaired_start_time: str
    repaired_end_time: str
    shift_seconds: int = 0
    reasons: tuple[RepairReason, ...] = ()


@dataclass(frozen=True)
class RepairResult:
    """Only REPAIRED is successful; failed prefix moves are tentative diagnostics."""

    outcome: Literal["ALREADY_FEASIBLE", "REPAIRED", "UNVERIFIED", "FAILED"]
    original_report: FeasibilityReport
    repaired_proposal: ItineraryProposal | None
    final_report: FeasibilityReport | None
    changes: tuple[ScheduleChange, ...]
    failure_code: RepairFailureCode | None
    attempted_changes: tuple[ScheduleChange, ...] = ()
    blocked_candidate_id: str | None = None
    activities_considered: int = 0
    windows_considered: int = 0
