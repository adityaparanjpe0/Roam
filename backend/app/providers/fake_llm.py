"""Synthetic proposal fixture, not an optimizer or an evaluated language model."""

import json
from datetime import timedelta
from typing import TYPE_CHECKING

from app.schemas.feasibility import FeasibilityPolicyInput
from app.schemas.itinerary_proposals import (
    MAX_ACTIVITIES_PER_DAY,
    ItineraryProposalModel,
    PlanningContext,
    ProposalResult,
)

if TYPE_CHECKING:
    from app.services.proposal_context import PreparedReviewedProposal


class FixtureScheduleUnavailable(ValueError):
    """The offline fixture cannot place a stop on each trip date."""


def _local_time(minute: int) -> str:
    hour, minute = divmod(minute, 60)
    return f"{hour:02d}:{minute:02d}"


def _multi_stop_days(
    context: PlanningContext, days: int, policy: FeasibilityPolicyInput
) -> list[dict[str, object]]:
    stops_per_day = min(MAX_ACTIVITIES_PER_DAY, len(context.candidates) // days)
    min_minutes = (policy.min_activity_seconds + 59) // 60
    max_minutes = policy.max_activity_seconds // 60
    buffer_minutes = (policy.travel_buffer_seconds + 59) // 60
    latest_end = min(policy.daily_end_minute, 1439)  # Proposal v1 cannot emit 24:00.
    if not stops_per_day or min_minutes > max_minutes:
        raise FixtureScheduleUnavailable("No valid fixture slots for all trip dates")

    result: list[dict[str, object]] = []
    cursor = 0
    for day in range(days):
        start = policy.daily_start_minute
        activities: list[dict[str, str]] = []
        for _ in range(stops_per_day):
            candidate = context.candidates[cursor]
            hint = candidate.estimated_duration_minutes
            duration = max(
                min_minutes, min(hint if hint is not None else min_minutes, max_minutes)
            )
            end = start + duration
            if end > latest_end:
                break
            activities.append(
                {
                    "candidate_id": candidate.candidate_id,
                    "start_time": _local_time(start),
                    "end_time": _local_time(end),
                }
            )
            cursor += 1
            # Reserve the policy buffer, not an estimated journey time.
            start = end + buffer_minutes
        if not activities:
            raise FixtureScheduleUnavailable(
                "No valid fixture slots for all trip dates"
            )
        result.append(
            {
                "date": (
                    context.preferences.start_date + timedelta(days=day)
                ).isoformat(),
                "activities": activities,
            }
        )
    return result


class FakeLlmProvider:
    def propose_reviewed(self, prepared: "PreparedReviewedProposal") -> str:
        """Mock v3 output from cleared rows only. Slots are not travel evidence."""
        payload = json.loads(prepared.user_message)
        rows = {row[0]: row for row in payload["c"]}
        ranked = list(prepared.candidate_lookup)
        days = (prepared.end_date - prepared.start_date).days + 1
        count = min(3, MAX_ACTIVITIES_PER_DAY, len(ranked) // days)
        if not count:
            raise FixtureScheduleUnavailable("Not enough reviewed fixture candidates")
        start, end = payload["trip"]["window"]
        slot = (end - start) // count
        minimum, maximum = payload["trip"]["visit_s"]
        schedule = []
        for offset in range(days):
            activities = []
            for index in range(count):
                key = ranked[offset * count + index]
                row = rows[key]
                hint = row[3] if len(row) > 3 else None
                minutes = max((minimum + 59) // 60, min(hint or 60, maximum // 60))
                minute = start + index * slot
                activities.append(
                    {
                        "candidate_id": key,
                        "start_time": _local_time(minute),
                        "end_time": _local_time(minute + minutes),
                    }
                )
            schedule.append(
                {
                    "date": (prepared.start_date + timedelta(days=offset)).isoformat(),
                    "activities": activities,
                }
            )
        return json.dumps({"days": schedule})

    def propose(
        self,
        context: PlanningContext,
        *,
        fixture_policy: FeasibilityPolicyInput | None = None,
    ) -> ProposalResult:
        days = (context.preferences.end_date - context.preferences.start_date).days + 1
        if fixture_policy is not None:
            proposal = ItineraryProposalModel.model_validate(
                {"days": _multi_stop_days(context, days, fixture_policy)}
            )
        else:
            proposal = ItineraryProposalModel.model_validate(
                {
                    "days": [
                        {
                            "date": (
                                context.preferences.start_date + timedelta(days=index)
                            ).isoformat(),
                            "activities": [
                                {
                                    "candidate_id": context.candidates[
                                        index
                                    ].candidate_id,
                                    "start_time": "09:00",
                                    "end_time": "10:00",
                                }
                            ],
                        }
                        for index in range(days)
                    ]
                }
            )
        return ProposalResult(
            schema_version="1",
            mode="mock",
            provider="mock",
            model=None,
            feasibility="not_checked",
            proposal=proposal,
        )
