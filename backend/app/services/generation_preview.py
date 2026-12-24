"""Allowlisted projection of a delivered synthetic schedule; no provider I/O."""

from dataclasses import asdict
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from pydantic import model_validator

from app.domain.feasibility_temporal import resolve_local_time
from app.schemas.feasibility import FeasibilityEvidence
from app.schemas.itineraries import ItineraryPreview
from app.schemas.itinerary_proposals import CandidateID
from app.services.generation_admission import GenerationReservation
from app.services.synthetic_proposals import SyntheticProposal
from app.services.synthetic_review import SyntheticReview


class StoredPreview(ItineraryPreview):
    """The ledger retains the candidate mapping, not the private discovery payload."""

    candidate_ids: dict[UUID, CandidateID]

    @model_validator(mode="after")
    def consistent_identity(self) -> "StoredPreview":
        ids = {stop.id for day in self.days for stop in day.activities}
        if ids != self.candidate_ids.keys() or any(
            uuid5(self.generation_id, candidate_id) != activity_id
            for activity_id, candidate_id in self.candidate_ids.items()
        ):
            raise ValueError("Invalid preview identities")
        return self

    def public_preview(self) -> ItineraryPreview:
        return ItineraryPreview.model_validate(
            self.model_dump(exclude={"candidate_ids"})
        )


def build_preview(
    claim: GenerationReservation,
    generated: SyntheticProposal,
    evidence: FeasibilityEvidence,
    review: SyntheticReview,
) -> StoredPreview:
    repair = review.repair
    delivered, report = repair.repaired_proposal, repair.final_report
    if delivered is None or report is None or repair.outcome == "FAILED":
        raise ValueError("No delivered schedule")
    zone = ZoneInfo(claim.trip.timezone)
    candidates = {c.candidate_id: c for c in generated.discovery.context.candidates}
    facts = {c.candidate_id: c for c in evidence.candidates}
    routes = {
        (r.origin_id, r.destination_id, r.travel_mode): r for r in evidence.routes
    }
    ids = {
        a.candidate_id: uuid5(claim.generation_id, a.candidate_id)
        for day in delivered.days
        for a in day.activities
    }
    days = []
    for day in delivered.days:
        activities = []
        previous = None
        for stop in sorted(day.activities, key=lambda item: item.start_time):
            item = candidates[stop.candidate_id]
            fact = facts[stop.candidate_id]
            cost = fact.cost
            incoming = None
            if previous is not None:
                mode = claim.policy.travel_mode
                route = (
                    routes.get((previous, fact.location_id, mode))
                    if fact.location_id
                    else None
                )
                incoming = {
                    "mode": mode,
                    "buffer_seconds": claim.policy.travel_buffer_seconds,
                    "status": route.status if route else "unavailable",
                    "duration_seconds": route.duration_seconds if route else None,
                }
            previous = fact.location_id
            category = (
                item.category
                if item.category
                in {"sightseeing", "food", "culture", "outdoors", "shopping"}
                else "other"
            )
            activities.append(
                {
                    "id": ids[stop.candidate_id],
                    "title": item.label,
                    "category": category,
                    "starts_at": resolve_local_time(day.date, stop.start_time, zone),
                    "ends_at": resolve_local_time(day.date, stop.end_time, zone),
                    "location_label": None,
                    "estimated_cost_minor": cost.amount_minor if cost else None,
                    "cost_certainty": cost.certainty if cost else "unknown",
                    "cost_basis": cost.basis if cost else "per_person",
                    "travel_from_previous": incoming,
                }
            )
        days.append(
            {
                "id": uuid5(claim.generation_id, day.date.isoformat()),
                "date": day.date,
                "activities": activities,
            }
        )

    return StoredPreview.model_validate(
        {
            "state": "preview",
            "trip_id": claim.trip.trip_id,
            "trip_version": claim.trip.base_version,
            "generation_id": claim.generation_id,
            "data_mode": review.data_mode,
            "model_mode": review.model_mode,
            "timezone": claim.trip.timezone,
            "policy": claim.policy,
            # Replaced with the independent acceptance expiry at the final write.
            "expires_at": claim.expires_at,
            "candidate_ids": {value: key for key, value in ids.items()},
            "days": days,
            "budget": {
                **asdict(report.budget),
                "known_group_minor": report.budget.known_group_minor,
            },
            "validation": {
                "status": report.status,
                "repair_outcome": repair.outcome,
                "save_eligible": review.save_eligible,
                "acknowledgement_required": review.acknowledgement_required,
                "coverage": [asdict(check) for check in report.coverage],
                "issues": [
                    {
                        "code": issue.code,
                        "severity": issue.severity,
                        "message": issue.message,
                        "activity_ids": [ids[key] for key in issue.candidate_ids],
                    }
                    for issue in report.issues
                ],
            },
        }
    )
