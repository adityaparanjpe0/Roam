"""Synthetic proposal fixture, not an optimizer or an evaluated language model."""

from datetime import timedelta

from app.schemas.itinerary_proposals import (
    ItineraryProposalModel,
    PlanningContext,
    ProposalResult,
)


class FakeLlmProvider:
    def propose(self, context: PlanningContext) -> ProposalResult:
        days = (context.preferences.end_date - context.preferences.start_date).days + 1
        proposal = ItineraryProposalModel.model_validate(
            {
                "days": [
                    {
                        "date": (
                            context.preferences.start_date + timedelta(days=index)
                        ).isoformat(),
                        "activities": [
                            {
                                "candidate_id": context.candidates[index].candidate_id,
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
