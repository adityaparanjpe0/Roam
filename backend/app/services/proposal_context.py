"""Deterministic permitted context, schema projection and private lookup; no I/O."""

import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from app.schemas.itinerary_proposals import (
    CandidateContext,
    ItineraryProposalModel,
    PlanningContext,
)

PROMPT_VERSION = "itinerary-proposal-v2"
COMPLETION_TOKEN_CAP = 4096  # Visible output AND reasoning, not two allowances.
TOKEN_FRAMING_MARGIN = 512
PUBLISHED_FREE_TPM = 8000  # Reference only; account limits must be checked live.
MAX_PREPARED_BYTES = 73_728  # Existing 64 KiB context plus bounded prompt/schema.


class ProposalContextError(ValueError):
    """Safe context/schema capacity error; never include supplied text."""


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
class PreparedProposal:
    prompt_version: str
    system_message: str
    user_message: str
    response_schema: dict[str, object]
    candidate_lookup: Mapping[str, CandidateContext]
    input_bytes: int
    conservative_token_reservation: int

    @property
    def fits_reference_free_tpm(self) -> bool:
        return self.conservative_token_reservation <= PUBLISHED_FREE_TPM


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
    system_message = (
        Path(__file__).resolve().parents[1] / "prompts" / "itinerary_proposal_v2.txt"
    ).read_text(encoding="utf-8")
    projected = _schema_projection(ItineraryProposalModel.model_json_schema())
    if not isinstance(projected, dict):
        raise ProposalContextError("Invalid proposal schema root.")
    input_bytes = len(
        _compact(
            {
                "messages": [
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": user_message},
                ],
                "response_schema": projected,
            }
        ).encode("utf-8")
    )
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
        conservative_token_reservation=input_bytes
        + COMPLETION_TOKEN_CAP
        + TOKEN_FRAMING_MARGIN,
    )
