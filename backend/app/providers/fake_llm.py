"""Synthetic proposal fixture, not an optimizer or an evaluated language model."""

from datetime import timedelta

from app.schemas.feasibility import FeasibilityPolicyInput
from app.schemas.itinerary_proposals import (
    MAX_ACTIVITIES_PER_DAY,
    ItineraryProposalModel,
    PlanningContext,
    ProposalResult,
)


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
