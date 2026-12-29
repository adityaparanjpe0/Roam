"""Compose one manual command, evidence projection and acknowledgement, offline."""

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
from uuid import UUID

from app.domain.manual_evidence import (
    HoursEvidence,
    PlaceBinding,
    ReconciledSchedule,
    TravelEvidence,
    activity_evidence_identity,
    reconcile_manual_evidence,
)
from app.domain.manual_feasibility import (
    ManualFeasibility,
    ManualIssue,
    evaluate_manual_schedule,
)
from app.domain.manual_schedule import ManualSchedule, ScheduledActivity
from app.schemas.itinerary_mutations import (
    ManualAcknowledgementDetails,
    ManualEvidenceFinding,
    ManualItineraryMutationRequest,
    SetActivityLock,
)
from app.services.manual_itinerary_commands import apply_manual_operation


@dataclass(frozen=True)
class ManualMutationValidation:
    projected: ReconciledSchedule
    feasibility: ManualFeasibility
    acknowledgement_required: ManualAcknowledgementDetails | None = None

    @property
    def can_apply(self) -> bool:
        return (
            not self.feasibility.has_conflicts and self.acknowledgement_required is None
        )


def _worsened(
    issue: ManualIssue,
    prior: ManualIssue | None,
    before: Mapping[UUID, ScheduledActivity],
    after: Mapping[UUID, ScheduledActivity],
) -> bool:
    if prior is None or any(
        activity_evidence_identity(before[ident])
        != activity_evidence_identity(after[ident])
        for ident in issue.activity_ids
    ):
        return True
    if issue.code == "ROUTE_UNVERIFIED":
        gap = issue.details.actual_seconds
        prior_gap = prior.details.actual_seconds
        assert gap is not None and prior_gap is not None
        return gap < prior_gap
    ident = issue.activity_ids[0]
    original, proposed = before[ident], after[ident]
    assert issue.hours is not None and prior.hours is not None
    return (
        proposed.starts_at < original.starts_at
        or proposed.ends_at > original.ends_at
        or not set(issue.hours.unknown_reasons).issubset(prior.hours.unknown_reasons)
    )


def validate_manual_mutation(
    before: ManualSchedule,
    request: ManualItineraryMutationRequest,
    *,
    owner_id: UUID,
    trip_id: UUID,
    places: Mapping[UUID, PlaceBinding],
    hours: tuple[HoursEvidence, ...],
    routes: tuple[TravelEvidence, ...],
    as_of: datetime,
    trusted_activity_id: UUID | None = None,
    trusted_day_id: UUID | None = None,
) -> ManualMutationValidation:
    """Use owner-scoped data; the caller owns the version check and transaction."""
    operation = request.operation
    proposal = apply_manual_operation(
        before,
        operation,
        trusted_activity_id=trusted_activity_id,
        trusted_day_id=trusted_day_id,
    )
    projected = reconcile_manual_evidence(
        before,
        proposal,
        places=places,
        hours=hours,
        routes=routes,
        as_of=as_of,
        explicitly_unlocked_id=(
            operation.activity_id
            if isinstance(operation, SetActivityLock) and not operation.locked
            else None
        ),
    )
    report = evaluate_manual_schedule(projected)
    if report.has_conflicts:
        return ManualMutationValidation(projected, report)
    uncertainties = tuple(
        issue
        for issue in report.issues
        if issue.code in ("ROUTE_UNVERIFIED", "HOURS_UNKNOWN")
    )
    if not uncertainties:
        return ManualMutationValidation(projected, report)

    # Use the same evidence and clock so unrelated edits don't get blamed for
    # an already-expired fact. Never use a previously persisted verdict here.
    baseline = evaluate_manual_schedule(
        reconcile_manual_evidence(
            before,
            before,
            places=places,
            hours=hours,
            routes=routes,
            as_of=as_of,
        )
    )
    prior_issues = {
        (issue.code, issue.day, issue.activity_ids): issue for issue in baseline.issues
    }
    original_stops = {stop.id: stop for day in before.days for stop in day.activities}
    proposed_stops = {
        stop.id: stop for day in projected.schedule.days for stop in day.activities
    }
    findings: list[ManualEvidenceFinding] = []
    scopes: list[dict[str, object]] = []
    for issue in uncertainties:
        prior = prior_issues.get((issue.code, issue.day, issue.activity_ids))
        if not _worsened(issue, prior, original_stops, proposed_stops):
            continue
        code, day = issue.code, issue.day
        assert code in ("ROUTE_UNVERIFIED", "HOURS_UNKNOWN") and day is not None
        saved_ids = tuple(
            ident for ident in issue.activity_ids if ident in original_stops
        )
        finding = ManualEvidenceFinding.model_validate(
            {
                "code": code,
                "date": day.isoformat(),
                "activity_ids": saved_ids,
                "includes_new_activity": len(saved_ids) != len(issue.activity_ids),
            }
        )
        findings.append(finding)
        scopes.append(
            {
                "finding": finding.model_dump(mode="json"),
                "travel": asdict(issue.details) if issue.hours is None else None,
                "hours": (
                    {
                        "unknown_reasons": issue.hours.unknown_reasons,
                        "windows": [
                            (window.start_utc.isoformat(), window.end_utc.isoformat())
                            for window in issue.hours.intervals
                        ],
                    }
                    if issue.hours is not None
                    else None
                ),
            }
        )
    if not findings:
        return ManualMutationValidation(projected, report)

    # Same canonical JSON pattern as the planner's request hashes. Exclude the
    # submitted token and provisional UUIDs; neither describes what was reviewed.
    canonical = json.dumps(
        {
            "scope": "manual_itinerary_ack_v1",
            "owner_id": str(owner_id),
            "trip_id": str(trip_id),
            "base_version": request.base_version,
            "operation": operation.model_dump(mode="json"),
            "findings": scopes,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    token = sha256(canonical.encode("utf-8")).hexdigest()
    if token == request.acknowledgement_token:
        return ManualMutationValidation(projected, report)
    return ManualMutationValidation(
        projected,
        report,
        ManualAcknowledgementDetails(
            base_version=request.base_version,
            acknowledgement_token=token,
            findings=tuple(findings),
        ),
    )
