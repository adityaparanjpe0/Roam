"""Small synthetic feasibility inputs using real PR #15 contracts; no providers."""

from app.schemas.feasibility import FeasibilityEvidence, FeasibilityPolicyInput
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext
from tests.test_proposal_contracts import context_data


def feasibility_inputs() -> tuple[
    ItineraryProposalModel, PlanningContext, FeasibilityEvidence, FeasibilityPolicyInput
]:
    context = PlanningContext.model_validate(context_data(1, 2))
    proposal = ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": "2027-03-01",
                    "activities": [
                        {
                            "candidate_id": "c_00000000",
                            "start_time": "09:00",
                            "end_time": "10:00",
                        },
                        {
                            "candidate_id": "c_00000001",
                            "start_time": "09:30",
                            "end_time": "10:30",
                        },
                    ],
                }
            ]
        }
    )
    policy = FeasibilityPolicyInput(
        daily_start_minute=480,
        daily_end_minute=1200,
        min_activity_seconds=60,
        max_activity_seconds=14400,
        travel_buffer_seconds=300,
        travel_mode="walking",
    )
    return proposal, context, FeasibilityEvidence(), policy


def cost_data(**changes: object) -> dict[str, object]:
    return {
        "amount_minor": 1250,
        "currency": "USD",
        "basis": "per_person",
        "certainty": "estimated",
        "source": "synthetic",
    } | changes


def route_data(**changes: object) -> dict[str, object]:
    return {
        "origin_id": "synthetic:a",
        "destination_id": "synthetic:b",
        "travel_mode": "walking",
        "status": "available",
        "distance_meters": 0,
        "duration_seconds": 0,
        "provider": "mock",
        "mode": "mock",
        "traffic_aware": False,
        "observed_at": None,
        "attribution": {"google_maps_required": False},
        "warnings": ["SIMULATED_ROUTE", "ESTIMATE_NOT_GUARANTEE"],
    } | changes


def evidence_data() -> dict[str, object]:
    return {
        "candidates": [
            {"candidate_id": "c_00000000", "location_id": "synthetic:a"},
            {"candidate_id": "c_00000001", "location_id": "synthetic:b"},
        ],
        "routes": [route_data()],
    }
