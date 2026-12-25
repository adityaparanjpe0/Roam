"""Deterministic permitted context, schema projection and private lookup; no I/O."""

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from app.core.llm_config import LlmSettings
from app.core.llm_limits import MAX_RESERVED_UNITS
from app.domain.reviewed_sources import ReviewedField, require_reviewed_use
from app.providers.reviewed_places import (
    CatalogReview,
    CatalogValidation,
    ReviewedPlace,
)
from app.schemas.itinerary_proposals import (
    CandidateContext,
    ItineraryProposalModel,
    PlanningContext,
)
from app.services.generation_snapshot import SCHEDULING_POLICY_V1
from app.services.reviewed_discovery import ReviewedDiscovery
from app.services.reviewed_evidence import checked_reviewed_places

PROMPT_VERSION = "itinerary-proposal-v2"
REVIEWED_PROMPT_VERSION = "itinerary-proposal-v3"
COMPLETION_TOKEN_CAP = LlmSettings().max_completion_tokens  # Output plus reasoning.
TOKEN_FRAMING_MARGIN = 512
PUBLISHED_FREE_TPM = MAX_RESERVED_UNITS  # Reference only; not an account cap.
MAX_PREPARED_BYTES = 73_728  # Existing 64 KiB context plus bounded prompt/schema.


class ProposalContextError(ValueError):
    """Safe context/schema capacity error; never include supplied text."""


class ReviewedContextTooLarge(ProposalContextError):
    """Even the minimum useful reviewed shortlist exceeds the input budget."""


class InsufficientClearedCandidates(ProposalContextError):
    """Too few candidates have the required inference grants."""


def _compact(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _schema_projection(value: object) -> object:
    if isinstance(value, list):
        return [_schema_projection(item) for item in value]
    if not isinstance(value, dict):
        return value
    # Explicitly retain object/array structure. All omitted format/bound checks
    # remain in local Pydantic validators; this is not a provider capability claim.
    omitted = {
        "title",
        "format",
        "pattern",
        "minItems",
        "maxItems",
        "minLength",
        "maxLength",
    }
    supported = {
        "type",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "$defs",
        "$ref",
        "description",
    }
    result: dict[str, object] = {}
    for key, item in value.items():
        if key in omitted:
            continue
        if key not in supported:
            raise ProposalContextError(
                "The proposal schema contains an unsupported keyword."
            )
        if key in {"properties", "$defs"}:
            if not isinstance(item, dict):
                raise ProposalContextError("Invalid proposal schema structure.")
            result[key] = {
                name: _schema_projection(child) for name, child in item.items()
            }
        else:
            result[key] = _schema_projection(item)
    return result


@dataclass(frozen=True, repr=False)
class PreparedMessages:
    prompt_version: str
    system_message: str
    user_message: str
    response_schema: dict[str, object]
    input_bytes: int
    conservative_token_reservation: int

    @property
    def fits_reference_free_tpm(self) -> bool:
        return self.conservative_token_reservation <= PUBLISHED_FREE_TPM


@dataclass(frozen=True, repr=False)
class PreparedProposal(PreparedMessages):
    candidate_lookup: Mapping[str, CandidateContext]


@dataclass(frozen=True, repr=False)
class PreparedReviewedProposal(PreparedMessages):
    start_date: date
    end_date: date
    candidate_lookup: Mapping[str, ReviewedPlace]


def _system_message(version: str) -> str:
    return (
        Path(__file__).resolve().parents[1]
        / "prompts"
        / (version.replace("-", "_") + ".txt")
    ).read_text(encoding="utf-8")


def _response_schema() -> dict[str, object]:
    projected = _schema_projection(ItineraryProposalModel.model_json_schema())
    if not isinstance(projected, dict):
        raise ProposalContextError("Invalid proposal schema root.")
    return projected


def _prepared_bytes(system: str, user: str, schema: dict[str, object]) -> int:
    return len(
        _compact(
            {
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "response_schema": schema,
            }
        ).encode("utf-8")
    )


def _reservation(input_bytes: int) -> int:
    return input_bytes + COMPLETION_TOKEN_CAP + TOKEN_FRAMING_MARGIN


def prepare_proposal(context: PlanningContext) -> PreparedProposal:
    # Revalidate trusted internal calls too; model_construct must not bypass this
    # boundary. Preserve the input and IDs, never truncate to make a request fit.
    context = PlanningContext.model_validate_json(context.model_dump_json())
    preferences = context.preferences.model_dump(mode="json", exclude={"title"})
    candidates = [
        candidate.model_dump(mode="json", exclude={"data_source"})
        for candidate in sorted(context.candidates, key=lambda item: item.candidate_id)
    ]
    user_message = _compact(
        {"schema_version": "1", "preferences": preferences, "candidates": candidates}
    )
    system_message = _system_message(PROMPT_VERSION)
    projected = _response_schema()
    input_bytes = _prepared_bytes(system_message, user_message, projected)
    if input_bytes > MAX_PREPARED_BYTES:
        raise ProposalContextError(
            "Prepared context exceeds the application byte bound."
        )
    return PreparedProposal(
        prompt_version=PROMPT_VERSION,
        system_message=system_message,
        user_message=user_message,
        response_schema=projected,
        candidate_lookup=MappingProxyType(
            {c.candidate_id: c for c in context.candidates}
        ),
        input_bytes=input_bytes,
        conservative_token_reservation=_reservation(input_bytes),
    )


def _reviewed_row(
    place: ReviewedPlace, validation: CatalogValidation, start: date, end: date
) -> tuple[object, ...] | None:
    source = place.source
    fields = source.field_provenance()

    def permitted(field: ReviewedField) -> bool:
        provenance = fields.get(field)
        if provenance is None:
            return False
        try:
            require_reviewed_use(
                provenance,
                field,
                "inference",
                policy=validation.policies.get((provenance, field)),
                as_of=validation.as_of,
            )
        except PermissionError:
            return False
        return True

    # The stable ID identifies a venue even without its label. Require
    # clearance to identify the venue and disclose its category/tags.
    if not (permitted("label") and permitted("category")):
        return None
    duration = source.visit_duration
    cost = source.cost
    hours = source.hours
    calendar = None
    if hours is not None and permitted("hours"):
        calendar = (
            tuple(
                (
                    (day.date - start).days,
                    tuple(
                        (interval.start_minute, interval.end_minute)
                        for interval in sorted(
                            day.intervals, key=lambda i: (i.start_minute, i.end_minute)
                        )
                    ),
                )
                for day in sorted(hours.days, key=lambda day: day.date)
                if (day.date - start).days >= -1 and day.date <= end
            )
            or None
        )
    row: tuple[object, ...] = (
        place.candidate_id,
        place.category,
        tuple(sorted(place.interests)),
        duration.minutes
        if duration is not None and permitted("visit_duration")
        else None,
        (cost.amount_minor, cost.basis, cost.certainty)
        if cost is not None and cost.amount_minor is not None and permitted("cost")
        else None,
        calendar,
    )
    while row[-1] is None:
        row = row[:-1]  # Interior nulls keep field positions intact.
    return row


def prepare_reviewed_proposal(
    discovery: ReviewedDiscovery, *, review: CatalogReview, as_of: datetime
) -> PreparedReviewedProposal:
    """Prepare an offline inference envelope; do not acquire or call a provider."""
    trip = discovery.snapshot
    try:
        preferences = trip.to_proposal_preferences()
        places, validation = checked_reviewed_places(trip, discovery, review, as_of)
    except (ValueError, PermissionError, TypeError, KeyError):
        raise ProposalContextError("Invalid reviewed planning context.") from None
    if preferences.free_text_constraints is not None:
        raise ProposalContextError(
            "Unstructured trip constraints cannot be transmitted."
        )
    start, end = preferences.start_date, preferences.end_date
    days = (end - start).days + 1
    ranked = sorted(
        discovery.shortlist,
        key=lambda item: (item.ranking.rank, item.ranking.candidate_id),
    )
    eligible: list[tuple[str, tuple[object, ...]]] = []
    for item in ranked:
        key = item.ranking.candidate_id
        row = _reviewed_row(places[key], validation, start, end)
        if row is not None:
            eligible.append((key, row))
    if len(eligible) < days:
        raise InsufficientClearedCandidates(
            "Too few inference-cleared candidates for trip dates."
        )

    system = _system_message(REVIEWED_PROMPT_VERSION)
    schema = _response_schema()
    trip_fields = {
        "dates": (start.isoformat(), end.isoformat()),
        "tz": preferences.timezone,
        "interests": sorted(preferences.interests),
        "party": preferences.traveler_count,
        "budget_pp": preferences.budget_per_person_minor,
        "currency": preferences.currency,
        "window": (
            SCHEDULING_POLICY_V1.daily_start_minute,
            SCHEDULING_POLICY_V1.daily_end_minute,
        ),
        "visit_s": (
            SCHEDULING_POLICY_V1.min_activity_seconds,
            SCHEDULING_POLICY_V1.max_activity_seconds,
        ),
        "buffer_s": SCHEDULING_POLICY_V1.travel_buffer_seconds,
    }
    # Keep the longest fitting M5 prefix; serialize by ID, not rank or score.
    while len(eligible) >= days:
        user = _compact(
            {"trip": trip_fields, "c": [row for _, row in sorted(eligible)]}
        )
        size = _prepared_bytes(system, user, schema)
        reservation = _reservation(size)
        if size <= MAX_PREPARED_BYTES and reservation <= PUBLISHED_FREE_TPM:
            return PreparedReviewedProposal(
                REVIEWED_PROMPT_VERSION,
                system,
                user,
                schema,
                size,
                reservation,
                start,
                end,
                MappingProxyType({key: places[key] for key, _ in eligible}),
            )
        eligible.pop()
    raise ReviewedContextTooLarge(
        "Reviewed proposal context exceeds inference capacity."
    )
