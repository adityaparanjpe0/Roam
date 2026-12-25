"""Owner-scoped generation. Only admission and finalization use SQL."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic
from typing import Literal
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import DatabaseConfigurationError
from app.core.llm_config import LlmConfigurationError
from app.core.llm_limits import GenerationLimitError
from app.db.session import get_engine
from app.domain.feasibility import InvalidFeasibilityInput
from app.providers.fake_llm import FixtureScheduleUnavailable
from app.providers.groq_llm import LlmProviderError
from app.providers.reviewed_places import CatalogReview, ReviewedCatalogError
from app.providers.reviewed_routes import ReviewedRoutes
from app.schemas.itineraries import GenerateItineraryRequest, ItineraryPreview
from app.services.destination_resolution import (
    DestinationResolutionError,
    DestinationResolver,
    reviewed_destination_resolver,
)
from app.services.generation_admission import (
    GENERATION_LEASE,
    GenerationInProgress,
    GenerationReplay,
    GenerationReservation,
    admit_generation,
    lock_generation_claim,
)
from app.services.generation_preview import (
    ReviewedScheduleRejected,
    StoredPreview,
    StoredReviewedPreview,
    build_preview,
    build_reviewed_preview,
)
from app.services.generation_snapshot import SCHEDULING_POLICY_V1
from app.services.itinerary_proposals import generate_reviewed_proposal
from app.services.proposal_context import (
    InsufficientClearedCandidates,
    ProposalContextError,
    ReviewedContextTooLarge,
)
from app.services.proposal_validation import ProposalRejected
from app.services.reviewed_discovery import (
    InsufficientReviewedCandidates,
    discover_reviewed_candidates,
)
from app.services.reviewed_evidence import (
    ReviewedEvidenceError,
    resolve_reviewed_evidence,
)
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
    preview: StoredPreview | StoredReviewedPreview | None = None


@dataclass(frozen=True, slots=True, repr=False)
class ReviewedProfile:
    """Server-owned dependencies only. Not a request body or live-access grant."""

    catalog_path: Path
    review: CatalogReview
    routes: ReviewedRoutes | None
    model: Literal["mock", "groq"] = "mock"
    resolver: DestinationResolver = reviewed_destination_resolver


def _reviewed_plan(
    claim: GenerationReservation,
    metrics: _Measurements,
    profile: ReviewedProfile,
    now: Callable[[], datetime],
) -> StoredReviewedPreview:
    def check_deadline() -> None:
        if metrics.expired() or now() >= claim.expires_at:
            raise _DeadlineExceeded

    if (
        not isinstance(profile, ReviewedProfile)
        or profile.model not in ("mock", "groq")
        or not isinstance(profile.review, CatalogReview)
        or not isinstance(profile.catalog_path, Path)
        or not isinstance(profile.resolver, DestinationResolver)
        or claim.policy != SCHEDULING_POLICY_V1
    ):
        raise LlmConfigurationError("Invalid reviewed planning profile")
    check_deadline()
    with metrics.stage("discovery"):
        discovery = discover_reviewed_candidates(
            claim.trip,
            catalog_path=profile.catalog_path,
            review=profile.review,
            resolver=profile.resolver,
            as_of=now(),
        )
        if profile.routes is not None and (
            not isinstance(profile.routes, ReviewedRoutes)
            or not profile.routes.matches_catalog(discovery.catalog)
        ):
            raise ReviewedEvidenceError("Incompatible reviewed routing table")
    with metrics.stage("proposal"):
        generated = generate_reviewed_proposal(
            discovery,
            review=profile.review,
            as_of=now(),
            mode=profile.model,
            check_deadline=check_deadline,
        )
        # M9 may omit unauthorized or over-budget rows. Never widen the
        # permitted ID set back to the original ranking after inference.
        included = frozenset(generated.included_ids)
        discovery = replace(
            discovery,
            shortlist=tuple(
                item
                for item in discovery.shortlist
                if item.place.candidate_id in included
            ),
        )
        if (
            len(discovery.shortlist) != len(included)
            or generated.result.provider != profile.model
        ):
            raise ProposalRejected("INVALID_PROPOSAL")
    check_deadline()
    with metrics.stage("evidence"):
        evidence = resolve_reviewed_evidence(
            generated.result.proposal,
            claim.trip,
            discovery,
            review=profile.review,
            routes=profile.routes,
            as_of=now(),
        )
    with metrics.stage("preview"):
        # M12 owns the single repair pass and revalidation. The lease isn't
        # the acceptance window; M13B will anchor that window at finalization.
        preview = build_reviewed_preview(
            replace(claim, expires_at=now() + PREVIEW_WINDOW),
            generated.result,
            evidence,
        )
    check_deadline()
    if now() >= preview.expires_at:
        raise ReviewedEvidenceError("Reviewed preview expired during planning")
    return preview


def _plan(
    claim: GenerationReservation,
    metrics: _Measurements,
    *,
    reviewed: ReviewedProfile | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> _Completion:
    try:
        if reviewed is not None:
            return _Completion(
                "preview_ready", preview=_reviewed_plan(claim, metrics, reviewed, now)
            )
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
    except DestinationResolutionError as error:
        return _Completion("rejected", error.code)
    except (
        InsufficientSyntheticCandidates,
        InsufficientReviewedCandidates,
        InsufficientClearedCandidates,
    ):
        return _Completion("rejected", "INSUFFICIENT_CANDIDATES")
    except ReviewedContextTooLarge:
        return _Completion("rejected", "GENERATION_CONTEXT_TOO_LARGE")
    except ReviewedScheduleRejected as error:
        return _Completion("rejected", error.code)
    except (ReviewedCatalogError, ReviewedEvidenceError, PermissionError):
        return _Completion("rejected", "INVALID_EVIDENCE")
    except GenerationLimitError as error:
        return _Completion("failed", error.code)
    except LlmProviderError as error:
        return _Completion("failed", "PROVIDER_" + error.code)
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
    except (ValueError, OSError):
        if reviewed is None:
            raise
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
                if not isinstance(completion.preview, StoredPreview):
                    raise TripStorageUnavailable  # No reviewed writes in M13A.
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
