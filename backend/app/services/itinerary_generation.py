"""Owner-scoped offline generation. Only admission and finalization use SQL."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from time import monotonic
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import DatabaseConfigurationError
from app.core.llm_config import LlmConfigurationError
from app.db.session import get_engine
from app.domain.feasibility import InvalidFeasibilityInput
from app.providers.fake_llm import FixtureScheduleUnavailable
from app.schemas.itineraries import GenerateItineraryRequest, ItineraryPreview
from app.services.generation_admission import (
    GENERATION_LEASE,
    GenerationInProgress,
    GenerationReplay,
    GenerationReservation,
    admit_generation,
    lock_generation_claim,
)
from app.services.generation_preview import StoredPreview, build_preview
from app.services.proposal_context import ProposalContextError
from app.services.proposal_validation import ProposalRejected
from app.services.synthetic_discovery import (
    InsufficientSyntheticCandidates,
    SyntheticDiscoveryError,
    discover_synthetic_candidates,
)
from app.services.synthetic_evidence import (
    SyntheticEvidenceError,
    resolve_synthetic_evidence,
)
from app.services.synthetic_proposals import propose_from_discovery
from app.services.synthetic_review import review_synthetic_proposal
from app.services.trips import TripStorageUnavailable

PREVIEW_WINDOW = timedelta(minutes=30)


@dataclass(frozen=True, slots=True)
class GenerationResult:
    generation_id: UUID
    status: str
    preview: ItineraryPreview | None = None
    error_code: str | None = None
    preview_expired: bool = False


class _DeadlineExceeded(Exception):
    pass


@dataclass
class _Measurements:
    clock: Callable[[], float]
    started: float
    durations: dict[str, int] = field(default_factory=dict)
    counts: dict[str, int | str] = field(default_factory=dict)

    def expired(self) -> bool:
        return self.clock() - self.started >= GENERATION_LEASE.total_seconds()

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        if self.expired():
            raise _DeadlineExceeded
        start = self.clock()
        try:
            yield
        finally:
            self.durations[name] = round((self.clock() - start) * 1000)
        if self.expired():
            raise _DeadlineExceeded

    def snapshot(self, status: str) -> dict[str, object]:
        return {
            "mode": "offline",
            "external_requests": 0,
            "total_ms": round((self.clock() - self.started) * 1000),
            "stage_ms": self.durations,
            "outcome": status,
            **self.counts,
        }


@dataclass(frozen=True)
class _Completion:
    status: str
    code: str | None = None
    preview: StoredPreview | None = None


def _plan(claim: GenerationReservation, metrics: _Measurements) -> _Completion:
    try:
        with metrics.stage("discovery"):
            discovery = discover_synthetic_candidates(claim.trip)
            metrics.counts["candidates"] = len(discovery.context.candidates)
        with metrics.stage("proposal"):
            generated = propose_from_discovery(discovery, claim.policy)
            metrics.counts["activities"] = sum(
                len(day.activities) for day in generated.generation.result.proposal.days
            )
        with metrics.stage("evidence"):
            evidence = resolve_synthetic_evidence(generated)
            metrics.counts["mock_legs"] = len(evidence.routes)
        with metrics.stage("review"):
            review = review_synthetic_proposal(generated, evidence)
            if isinstance(review, InvalidFeasibilityInput):
                return _Completion("rejected", review.code)
            repair = review.repair
            metrics.counts.update(
                original_status=repair.original_report.status,
                original_issues=len(repair.original_report.issues),
                repair_outcome=repair.outcome,
                shifts=len(repair.changes),
            )
            if repair.final_report is not None:
                metrics.counts.update(
                    final_status=repair.final_report.status,
                    final_issues=len(repair.final_report.issues),
                )
            if repair.outcome == "FAILED":
                return _Completion("rejected", repair.failure_code or "REPAIR_FAILED")
        with metrics.stage("preview"):
            preview = build_preview(claim, generated, evidence, review)
        return _Completion("preview_ready", preview=preview)
    except _DeadlineExceeded:
        return _Completion("failed", "GENERATION_TIMEOUT")
    except InsufficientSyntheticCandidates:
        return _Completion("rejected", "INSUFFICIENT_CANDIDATES")
    except (SyntheticDiscoveryError, ProposalContextError):
        return _Completion("rejected", "INVALID_CONTEXT")
    except (FixtureScheduleUnavailable, ProposalRejected):
        return _Completion("rejected", "INVALID_PROPOSAL")
    except SyntheticEvidenceError:
        return _Completion("rejected", "INVALID_EVIDENCE")
    except LlmConfigurationError:
        return _Completion("failed", "PROVIDER_CONFIGURATION")
    except ValidationError:
        return _Completion("failed", "INVALID_GENERATION_OUTPUT")


def _finish(
    owner_id: UUID,
    claim: GenerationReservation,
    completion: _Completion,
    metrics: _Measurements,
) -> GenerationResult:
    try:
        with Session(get_engine()) as db, db.begin():
            run, version, now = lock_generation_claim(
                db,
                owner_id=owner_id,
                trip_id=claim.trip.trip_id,
                run_id=claim.generation_id,
            )
            lease_end = run.expires_at
            if lease_end is None or now >= lease_end:
                completion = _Completion("expired", "GENERATION_EXPIRED")
            elif run.base_version != version or version != claim.trip.base_version:
                completion = _Completion("rejected", "VERSION_CONFLICT")
            elif metrics.expired():
                completion = _Completion("failed", "GENERATION_TIMEOUT")

            public = None
            run.completed_at = now
            run.status = completion.status
            run.error_code = completion.code
            if completion.preview is not None:
                run.expires_at = now + PREVIEW_WINDOW
                stored = completion.preview.model_copy(
                    update={"expires_at": run.expires_at}
                )
                public = stored.public_preview()
                run.result_snapshot = stored.model_dump(mode="json")
            run.metrics = metrics.snapshot(run.status)
            db.flush()
            # A slow write must not turn an expired reservation into a preview.
            if public is not None:
                assert lease_end is not None
                written_at: datetime = db.execute(
                    select(func.clock_timestamp())
                ).scalar_one()
                if written_at >= lease_end or metrics.expired():
                    public = None
                    run.result_snapshot = None
                    run.expires_at = lease_end
                    run.status = "expired" if written_at >= lease_end else "failed"
                    run.error_code = (
                        "GENERATION_EXPIRED"
                        if run.status == "expired"
                        else "GENERATION_TIMEOUT"
                    )
                    run.metrics = metrics.snapshot(run.status)
            return GenerationResult(run.id, run.status, public, run.error_code)
    except (DatabaseConfigurationError, SQLAlchemyError):
        raise TripStorageUnavailable from None


def _replay(
    replay: GenerationReplay, trip_id: UUID, request: GenerateItineraryRequest
) -> GenerationResult:
    if replay.status == "in_progress":
        raise GenerationInProgress
    if replay.status in {"failed", "rejected", "expired"}:
        return GenerationResult(
            replay.generation_id, replay.status, error_code=replay.error_code
        )
    try:
        stored = StoredPreview.model_validate(replay.result_snapshot)
    except ValidationError:
        raise TripStorageUnavailable from None
    if (
        stored.generation_id != replay.generation_id
        or stored.trip_id != trip_id
        or stored.trip_version != request.base_version
        or stored.expires_at != replay.expires_at
    ):
        raise TripStorageUnavailable
    return GenerationResult(
        replay.generation_id,
        replay.status,
        stored.public_preview(),
        preview_expired=replay.preview_expired,
    )


def generate_itinerary(
    *,
    owner_id: UUID,
    trip_id: UUID,
    key: UUID,
    request: GenerateItineraryRequest,
    clock: Callable[[], float] = monotonic,
) -> GenerationResult:
    """Use the authenticated principal's ID, never an owner from a request body."""
    metrics = _Measurements(clock, clock())
    claim = admit_generation(
        owner_id=owner_id, trip_id=trip_id, key=key, request=request
    )
    if isinstance(claim, GenerationReplay):
        return _replay(claim, trip_id, request)
    metrics.durations["admission"] = round((clock() - metrics.started) * 1000)
    try:
        completion = _plan(claim, metrics)
    except Exception:
        # Terminate the claim without persisting exception text or retrying work.
        _finish(owner_id, claim, _Completion("failed", "GENERATION_FAILED"), metrics)
        raise
    return _finish(owner_id, claim, completion, metrics)
