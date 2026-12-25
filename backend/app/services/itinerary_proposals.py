"""Internal generation service; no endpoint, DB, retries or feasibility claims."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from time import monotonic
from typing import Literal, Protocol

from app.core.llm_config import (
    LlmConfigurationError,
    LlmSettings,
    load_llm_settings,
    load_reviewed_groq_settings,
    require_non_ci,
)
from app.core.llm_limits import GenerationGuard
from app.providers.fake_llm import FakeLlmProvider
from app.providers.groq_llm import (
    GroqAccess,
    GroqLlmProvider,
    LlmProviderError,
    LlmResponse,
    TokenUsage,
)
from app.providers.reviewed_places import CatalogReview
from app.schemas.feasibility import FeasibilityPolicyInput
from app.schemas.itinerary_proposals import (
    ItineraryProposalModel,
    PlanningContext,
    ProposalResult,
)
from app.services.proposal_context import (
    PreparedProposal,
    PreparedReviewedProposal,
    prepare_proposal,
    prepare_reviewed_proposal,
)
from app.services.proposal_validation import (
    accept_proposal,
    check_proposal_references,
    parse_proposal,
)
from app.services.reviewed_discovery import ReviewedDiscovery


def accept_reviewed_proposal(
    content: str, prepared: PreparedReviewedProposal
) -> ItineraryProposalModel:
    """Offline response boundary: only IDs actually present in the envelope count."""
    proposal = parse_proposal(content)
    check_proposal_references(
        proposal, prepared.start_date, prepared.end_date, set(prepared.candidate_lookup)
    )
    return proposal


class StructuredLlmProvider(Protocol):
    def generate(self, prepared: PreparedProposal) -> LlmResponse: ...


@dataclass(frozen=True, repr=False)
class GenerationOutcome:
    result: ProposalResult
    prompt_version: str
    attempts: int
    usage: TokenUsage | None
    reasoning_tokens: int | None
    reserved_units: int | None = None
    elapsed_ms: int | None = None
    included_ids: tuple[str, ...] = ()


_guard = GenerationGuard()


def generate_reviewed_proposal(
    discovery: ReviewedDiscovery,
    *,
    review: CatalogReview,
    as_of: datetime,
    mode: Literal["mock", "groq"] = "groq",
    check_deadline: Callable[[], None] | None = None,
    remaining: Callable[[], float] | None = None,
    measurements: dict[str, int | str] | None = None,
) -> GenerationOutcome:
    """Build one v3 context, then validate either response against exactly those IDs."""
    if mode == "mock":
        load_llm_settings()
    elif mode == "groq":
        settings, access = load_reviewed_groq_settings()
    else:
        raise LlmConfigurationError("Unsupported reviewed inference mode.")
    prepared = prepare_reviewed_proposal(discovery, review=review, as_of=as_of)
    counts = measurements if measurements is not None else {}
    counts.update(
        context_candidates=len(prepared.candidate_lookup),
        prompt_version=prepared.prompt_version,
        input_bytes=prepared.input_bytes,
        context_units=prepared.conservative_token_reservation,
    )
    if check_deadline is not None:
        check_deadline()
    included = tuple(prepared.candidate_lookup)
    if mode == "mock":
        counts.update(inference_attempts=1, mock_attempts=1)
        content = FakeLlmProvider().propose_reviewed(prepared)
        proposal = accept_reviewed_proposal(content, prepared)
        return GenerationOutcome(
            ProposalResult(
                schema_version="1",
                mode="mock",
                provider="mock",
                model=None,
                feasibility="not_checked",
                proposal=proposal,
            ),
            prepared.prompt_version,
            0,
            None,
            None,
            included_ids=included,
        )

    def dispatched(mock_transport: bool) -> None:
        counts.update(
            inference_attempts=1,
            external_requests=int(not mock_transport),
            mode="mock_http" if mock_transport else "live",
        )

    with _guard.reserve(prepared.conservative_token_reservation):
        counts.update(
            reserved_units=prepared.conservative_token_reservation, model=settings.model
        )
        start = monotonic()
        output = GroqLlmProvider(access, settings).generate(
            prepared, remaining=remaining, on_dispatch=dispatched
        )
        if output.usage is not None:
            counts.update(
                prompt_tokens=output.usage.prompt_tokens,
                completion_tokens=output.usage.completion_tokens,
            )
        proposal = accept_reviewed_proposal(output.content, prepared)
        return GenerationOutcome(
            ProposalResult(
                schema_version="1",
                mode="live",
                provider="groq",
                model=settings.model,
                feasibility="not_checked",
                proposal=proposal,
            ),
            prepared.prompt_version,
            1,
            output.usage,
            output.reasoning_tokens,
            reserved_units=prepared.conservative_token_reservation,
            elapsed_ms=int((monotonic() - start) * 1000),
            included_ids=included,
        )


def generate_proposal(
    context: PlanningContext,
    *,
    access: GroqAccess | None = None,
    provider: StructuredLlmProvider | None = None,
    guard: GenerationGuard | None = None,
    fixture_policy: FeasibilityPolicyInput | None = None,
) -> GenerationOutcome:
    if fixture_policy is not None and access is not None:
        raise LlmConfigurationError("A fixture policy is only supported offline.")
    context = PlanningContext.model_validate_json(context.model_dump_json())
    prepared = prepare_proposal(context)
    if access is None:
        load_llm_settings()  # Normal environment remains offline only.
        if provider is not None:
            raise LlmConfigurationError("Provider injection requires explicit access.")
        fake_provider = FakeLlmProvider()
        fake = (
            fake_provider.propose(context)
            if fixture_policy is None
            else fake_provider.propose(
                context,
                fixture_policy=FeasibilityPolicyInput.model_validate_json(
                    fixture_policy.model_dump_json()
                ),
            )
        )
        proposal = accept_proposal(fake.proposal.model_dump_json(), context)
        return GenerationOutcome(
            fake.model_copy(update={"proposal": proposal}),
            prepared.prompt_version,
            0,
            None,
            None,
        )
    require_non_ci()
    # Revalidate explicit settings even when a test provider is injected.
    validated = GroqAccess.model_validate(
        {
            "app_env": access.app_env,
            "approved": access.approved,
            "api_key": access.api_key,
        }
    )
    chosen = (
        provider if provider is not None else GroqLlmProvider(validated, LlmSettings())
    )
    with (guard if guard is not None else _guard).reserve(
        prepared.conservative_token_reservation
    ):
        output = chosen.generate(prepared)
        if output.model != LlmSettings().model:
            raise LlmProviderError("INVALID_RESPONSE")
        proposal = accept_proposal(output.content, context)
        result = ProposalResult(
            schema_version="1",
            mode="live",
            provider="groq",
            model=LlmSettings().model,
            feasibility="not_checked",
            proposal=proposal,
        )
        return GenerationOutcome(
            result, prepared.prompt_version, 1, output.usage, output.reasoning_tokens
        )
