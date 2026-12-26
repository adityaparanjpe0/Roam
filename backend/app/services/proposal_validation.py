"""Syntax/schema/reference acceptance only, not scheduling feasibility."""

import json
from datetime import date, timedelta

from pydantic import ValidationError

from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext


class ProposalRejected(Exception):
    def __init__(
        self, code: str, issues: list[dict[str, object]] | None = None
    ) -> None:
        self.code = code
        self.issues = issues or []  # Locations/types only, never input/msg/context.
        super().__init__("Proposal rejected: " + code)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate JSON key")
        value[key] = item
    return value


def _invalid_constant(value: str) -> None:
    raise ValueError("Nonstandard JSON number")


def parse_proposal(content: str) -> ItineraryProposalModel:
    try:
        size = len(content.encode("utf-8"))
    except UnicodeError:
        raise ProposalRejected("INVALID_JSON") from None
    if size > 65536:
        raise ProposalRejected("OUTPUT_LIMIT")
    try:
        raw = json.loads(
            content, object_pairs_hook=_unique_object, parse_constant=_invalid_constant
        )
    except (ValueError, UnicodeError, RecursionError):
        raise ProposalRejected("INVALID_JSON") from None
    try:
        proposal = ItineraryProposalModel.model_validate(raw)
    except ValidationError as error:
        allowed = {
            "days",
            "date",
            "activities",
            "candidate_id",
            "start_time",
            "end_time",
        }
        issues: list[dict[str, object]] = [
            {
                "loc": [
                    part
                    if isinstance(part, int) or part in allowed
                    else "unknown_field"
                    for part in issue["loc"]
                ],
                "type": issue["type"],
            }
            for issue in error.errors(
                include_input=False, include_context=False, include_url=False
            )[:20]
        ]
        raise ProposalRejected("INVALID_SCHEMA", issues) from None
    return proposal


def accept_proposal(content: str, context: PlanningContext) -> ItineraryProposalModel:
    proposal = parse_proposal(content)
    check_proposal_references(
        proposal,
        context.preferences.start_date,
        context.preferences.end_date,
        {candidate.candidate_id for candidate in context.candidates},
    )
    return proposal


def check_proposal_references(
    proposal: ItineraryProposalModel, start: date, end: date, allowed: set[str]
) -> None:
    """Check the exact supplied dates and shortlist after structural validation."""
    dates = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    if [day.date for day in proposal.days] != dates:
        raise ProposalRejected("TRIP_DATES")
    seen: set[str] = set()
    for day in proposal.days:
        for activity in day.activities:
            if activity.candidate_id not in allowed:
                raise ProposalRejected("UNKNOWN_CANDIDATE")
            if activity.candidate_id in seen:
                raise ProposalRejected("DUPLICATE_CANDIDATE")
            seen.add(activity.candidate_id)
