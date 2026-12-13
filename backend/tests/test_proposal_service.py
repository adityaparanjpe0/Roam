"""Service and bounded admission use synthetic providers only."""

from datetime import date

import pytest
from pydantic import SecretStr

from app.core.llm_limits import GenerationGuard, GenerationLimitError
from app.providers.fake_llm import FakeLlmProvider
from app.providers.groq_llm import GroqAccess, LlmProviderError, LlmResponse
from app.schemas.itinerary_proposals import PlanningContext
from app.services.itinerary_proposals import generate_proposal
from app.services.proposal_validation import ProposalRejected
from tests.test_proposal_contracts import context_data


def guard(clock=lambda: 0.0, day=lambda: date(2026, 12, 7)):
    return GenerationGuard(clock=clock, day=day)


def test_offline_accepts_max_context_without_model_capacity_gate(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("LLM_LIVE_ACCESS_APPROVED", "false")
    context = PlanningContext.model_validate(context_data(14, 56, maximum=True))
    result = generate_proposal(context)
    assert result.result.feasibility == "not_checked" and result.result.mode == "mock"
    assert (
        len(result.result.proposal.days) == 14
        and result.attempts == 0
        and result.usage is None
    )


def test_guard_busy_release_and_failed_attempts_are_not_refunded():
    limiter = guard()
    with limiter.reserve(4000):
        with pytest.raises(GenerationLimitError) as error:
            with limiter.reserve(4000):
                pass
        assert error.value.code == "BUSY"
    with pytest.raises(RuntimeError):
        with limiter.reserve(4000):
            raise RuntimeError("synthetic")
    with pytest.raises(GenerationLimitError):
        with limiter.reserve(1):
            pass


def test_token_capacity_rejected_without_consuming_allowance():
    limiter = guard()
    with pytest.raises(GenerationLimitError):
        with limiter.reserve(8001):
            pass
    with limiter.reserve(8000):
        pass


def test_daily_and_minute_reset():
    now = [0.0]
    today = [date(2026, 12, 7)]
    limiter = guard(lambda: now[0], lambda: today[0])
    for _ in range(10):
        with limiter.reserve(7000):
            pass
        now[0] += 60
    with pytest.raises(GenerationLimitError):
        with limiter.reserve(7000):
            pass
    today[0] = date(2026, 12, 8)
    with limiter.reserve(7000):
        pass


@pytest.mark.parametrize("failure", [None, "provider", "proposal"])
def test_live_service_is_mocked_and_never_falls_back(monkeypatch, failure):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    context = PlanningContext.model_validate(context_data())
    calls = []

    class Stub:
        def generate(self, prepared):
            calls.append(prepared)
            if failure == "provider":
                raise LlmProviderError("TIMEOUT")
            content = (
                '{"days":[]}'
                if failure == "proposal"
                else FakeLlmProvider().propose(context).proposal.model_dump_json()
            )
            return LlmResponse(content, "openai/gpt-oss-20b", None, None)

    access = GroqAccess(
        app_env="development", approved=True, api_key=SecretStr("synthetic-key")
    )
    if failure:
        with pytest.raises((LlmProviderError, ProposalRejected)):
            generate_proposal(context, access=access, provider=Stub(), guard=guard())
    else:
        result = generate_proposal(
            context, access=access, provider=Stub(), guard=guard()
        )
        assert (
            result.result.mode == "live"
            and result.attempts == 1
            and result.usage is None
        )
    assert len(calls) == 1


def test_large_live_context_is_rejected_before_provider(monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    class Stub:
        def generate(self, prepared):
            pytest.fail("No provider call")

    with pytest.raises(GenerationLimitError):
        generate_proposal(
            PlanningContext.model_validate(context_data(14, 56)),
            access=GroqAccess(
                app_env="development", approved=True, api_key=SecretStr("synthetic-key")
            ),
            provider=Stub(),
            guard=guard(),
        )
