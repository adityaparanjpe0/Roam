"""Allowlisted projection of delivered schedules; no provider I/O or writes."""

from dataclasses import asdict
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from pydantic import StrictBool, model_validator

from app.domain.feasibility import InvalidFeasibilityInput
from app.domain.feasibility_temporal import resolve_local_time
from app.domain.reviewed_sources import (
    ReviewedField,
    ReviewedProvenance,
    require_reviewed_use,
)
from app.schemas.feasibility import FeasibilityEvidence
from app.schemas.itineraries import (
    ItineraryModel,
    ItineraryPreview,
    ReviewedItineraryPreview,
)
from app.schemas.itinerary_proposals import CandidateID, ProposalResult
from app.schemas.reviewed_sources import EntityID, SourceID
from app.services.feasibility import _input_json
from app.services.generation_admission import GenerationReservation
from app.services.itinerary_review import save_policy
from app.services.reviewed_evidence import ReviewedEvidence, repair_reviewed_schedule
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


class ReviewedSourceRef(ItineraryModel):
    source_id: SourceID
    entity_id: EntityID


class StoredReviewedPreview(ReviewedItineraryPreview):
    """Private candidate/source references for later canonical storage."""

    candidate_ids: dict[UUID, CandidateID]
    source_refs: dict[UUID, ReviewedSourceRef]
    # Older previews can replay, but lack the server's retention attestation.
    persistence_approved: StrictBool = False

    @model_validator(mode="after")
    def consistent_private_refs(self) -> "StoredReviewedPreview":
        ids = {stop.id for day in self.days for stop in day.activities}
        if (
            ids != self.candidate_ids.keys()
            or ids != self.source_refs.keys()
            or any(
                uuid5(self.generation_id, candidate_id) != activity_id
                for activity_id, candidate_id in self.candidate_ids.items()
            )
        ):
            raise ValueError("Invalid reviewed preview identities")
        return self

    def public_preview(self) -> ReviewedItineraryPreview:
        return ReviewedItineraryPreview.model_validate(
            self.model_dump(
                exclude={"candidate_ids", "source_refs", "persistence_approved"}
            )
        )


class ReviewedScheduleRejected(ValueError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__("No delivered reviewed schedule")


def build_reviewed_preview(
    claim: GenerationReservation,
    inference: ProposalResult,
    evidence: ReviewedEvidence,
    *,
    measurements: dict[str, int | str] | None = None,
) -> StoredReviewedPreview:
    """Project reviewed facts only after revalidation, repair and display clearance."""
    inference = ProposalResult.model_validate_json(_input_json(inference))
    if (
        claim.trip != evidence.trip
        or claim.policy.to_domain() != evidence.snapshot.policy
        or inference.proposal.to_domain() != evidence.snapshot.proposal
    ):
        raise ValueError("Reviewed preview does not match its generation")
    repair = repair_reviewed_schedule(evidence)
    if isinstance(repair, InvalidFeasibilityInput):
        raise ValueError("Invalid reviewed evidence")
    if measurements is not None:
        measurements.update(
            original_status=repair.original_report.status,
            repair_attempts=int(repair.original_report.repair_eligible),
            repair_outcome=repair.outcome,
            shifts=len(repair.changes),
        )
        if repair.final_report is not None:
            measurements["final_status"] = repair.final_report.status
            measurements["final_issues"] = len(repair.final_report.issues)
    delivered, report = repair.repaired_proposal, repair.final_report
    if (
        delivered is None
        or report is None
        or repair.outcome == "FAILED"
        or report.status == "INFEASIBLE"
        or any(issue.severity == "error" for issue in report.issues)
    ):
        budget_error = next(
            (
                issue.code
                for issue in repair.original_report.issues
                if issue.severity == "error" and issue.category == "budget"
            ),
            None,
        )
        raise ReviewedScheduleRejected(
            budget_error or repair.failure_code or "REPAIR_FAILED"
        )
    eligible, acknowledge = save_policy(
        repair, preferences_applicable=claim.trip.free_text_constraints is not None
    )

    policies = {
        (policy.provenance, policy.field): policy for policy in evidence.policies
    }
    for policy in policies.values():
        require_reviewed_use(
            policy.provenance,
            policy.field,
            "persist",
            policy=policy,
            as_of=evidence.as_of,
        )
    notices: set[str] = set()

    def disclose(provenance: ReviewedProvenance, field: ReviewedField) -> None:
        policy = policies.get((provenance, field))
        require_reviewed_use(
            provenance, field, "display", policy=policy, as_of=evidence.as_of
        )
        assert policy is not None
        attribution = policy.attribution
        notices.add(f"{attribution.credit} ({attribution.license_reference})")

    category_map = {
        "restaurant": "food",
        "museum": "culture",
        "park": "outdoors",
        "tourist_attraction": "sightseeing",
    }
    places = {place.candidate_id: place for place in evidence.places}
    legs = {leg.key: leg for leg in evidence.legs}
    ids = {key: uuid5(claim.generation_id, key) for key in places}
    source_refs = {}
    unknown_hours = {
        key
        for issue in report.issues
        if issue.code == "HOURS_UNKNOWN"
        for key in issue.candidate_ids
    }
    zone = ZoneInfo(claim.trip.timezone)
    days = []
    for day in delivered.days:
        activities = []
        previous: str | None = None
        for stop in sorted(
            day.activities,
            key=lambda item: (item.start_time, item.end_time, item.candidate_id),
        ):
            key = stop.candidate_id
            place = places[key]
            source = place.source
            for field, provenance in source.field_provenance().items():
                if field in ("label", "category", "cost") or (
                    field == "hours" and key not in unknown_hours
                ):
                    disclose(provenance, field)
            source_refs[ids[key]] = {
                "source_id": source.provenance.source_id,
                "entity_id": source.provenance.entity_id,
            }
            leg = legs.get((previous, key, "walking")) if previous is not None else None
            if leg is not None:
                disclose(leg.provenance.to_domain(), "walking_leg")
            incoming: dict[str, object] | None = (
                None
                if previous is None
                else {
                    "mode": "walking",
                    "buffer_seconds": claim.policy.travel_buffer_seconds,
                    "status": "available" if leg else "unavailable",
                    "duration_seconds": leg.duration_seconds if leg else None,
                    "classification": leg.classification if leg else None,
                    "source_version": leg.provenance.version if leg else None,
                    "observed_at": leg.provenance.observed_at if leg else None,
                }
            )
            previous = key
            cost = source.cost
            activities.append(
                {
                    "id": ids[key],
                    "title": source.name,
                    "category": category_map[place.category],
                    "starts_at": resolve_local_time(day.date, stop.start_time, zone),
                    "ends_at": resolve_local_time(day.date, stop.end_time, zone),
                    "location_label": None,
                    "source": {
                        "origin": source.provenance.origin,
                        "version": source.provenance.version,
                        "observed_at": source.provenance.observed_at,
                    },
                    "hours_status": "unknown" if key in unknown_hours else "verified",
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

    # Even evidence omitted from the display can affect the delivered report.
    fresh_until = min(
        policy.fresh_until
        for policy in evidence.policies
        if policy.fresh_until is not None
    )
    return StoredReviewedPreview.model_validate(
        {
            "state": "preview",
            "trip_id": claim.trip.trip_id,
            "trip_version": claim.trip.base_version,
            "generation_id": claim.generation_id,
            "data_mode": "reviewed",
            "model_mode": inference.mode,
            "provider": inference.provider,
            "model": inference.model,
            "destination_id": evidence.destination_id,
            "catalog_version": evidence.catalog_version,
            "attribution": "; ".join(sorted(notices)),
            "evidence_as_of": evidence.as_of,
            "evidence_fresh_until": fresh_until,
            "timezone": claim.trip.timezone,
            "expires_at": min(claim.expires_at, fresh_until),
            "policy": claim.policy,
            "candidate_ids": {value: key for key, value in ids.items()},
            "source_refs": source_refs,
            "persistence_approved": True,
            "days": days,
            "budget": {
                **asdict(report.budget),
                "known_group_minor": report.budget.known_group_minor,
            },
            "validation": {
                "status": report.status,
                "repair_outcome": repair.outcome,
                "save_eligible": eligible,
                "acknowledgement_required": acknowledge,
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
