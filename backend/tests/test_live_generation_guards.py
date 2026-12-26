"""Exercise the application live path via mock HTTP. No account or live key."""

import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any, cast

import httpx
import pytest

from app.core.llm_config import GroqAccess, LlmConfigurationError, LlmSettings
from app.core.llm_limits import GenerationGuard, GenerationLimitError
from app.providers import groq_llm
from app.providers.groq_llm import GroqLlmProvider, LlmProviderError
from app.services import itinerary_proposals
from app.services.proposal_context import (
    ProposalContextError,
    prepare_reviewed_proposal,
)
from app.services.proposal_validation import ProposalRejected
from tests.test_groq_llm import wire as fixture_wire
from tests.test_reviewed_places import NOW
from tests.test_reviewed_proposal_context import answer, fixture

KEY = "fictional-test-key"
wire = cast(Callable[[], dict[str, Any]], fixture_wire)


@pytest.fixture
def opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CI", "GITHUB_ACTIONS"):
        monkeypatch.delenv(name, raising=False)
    for name, value in {
        "APP_ENV": "development",
        "LLM_MODE": "groq",
        "LLM_LIVE_ACCESS_APPROVED": "true",
        "LLM_MODEL": "openai/gpt-oss-20b",
        "GROQ_API_KEY": KEY,
    }.items():
        monkeypatch.setenv(name, value)


def mock_http(
    monkeypatch: pytest.MonkeyPatch,
    handler: Callable[[httpx.Request], httpx.Response],
) -> list[httpx.Request]:
    calls: list[httpx.Request] = []

    def send(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    def build(access: GroqAccess, settings: LlmSettings) -> GroqLlmProvider:
        assert KEY not in repr(access) + access.model_dump_json()
        return GroqLlmProvider(access, settings, transport=httpx.MockTransport(send))

    monkeypatch.setattr(itinerary_proposals, "GroqLlmProvider", build)
    return calls


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LLM_MODE", None),
        ("LLM_MODE", "mock"),
        ("LLM_LIVE_ACCESS_APPROVED", None),
        ("LLM_LIVE_ACCESS_APPROVED", "false"),
        ("APP_ENV", None),
        ("APP_ENV", "production"),
        ("LLM_MODEL", "other"),
        ("GROQ_API_KEY", None),
        ("GROQ_API_KEY", "private bad key"),
        ("CI", "true"),
        ("GITHUB_ACTIONS", "true"),
    ],
)
def test_opt_in_is_server_only_and_fails_before_http(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    opt_in: None,
    name: str,
    value: str | None,
) -> None:
    discovery, review = fixture(tmp_path / "catalog", 1, 1)
    if value is None:
        monkeypatch.delenv(name, raising=False)
    else:
        monkeypatch.setenv(name, value)
    calls = mock_http(monkeypatch, lambda _: pytest.fail("unexpected HTTP"))
    with pytest.raises(LlmConfigurationError) as failure:
        itinerary_proposals.generate_reviewed_proposal(
            discovery, review=review, as_of=NOW
        )
    assert KEY not in str(failure.value) and "private bad key" not in str(failure.value)
    assert not calls


@pytest.mark.parametrize(
    ("days", "count", "dense", "authorized"),
    [
        (1, 1, False, False),
        (14, 56, True, True),
    ],
)
def test_over_budget_or_unauthorized_input_never_reaches_transport(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    opt_in: None,
    days: int,
    count: int,
    dense: bool,
    authorized: bool,
) -> None:
    discovery, review = fixture(
        tmp_path / "catalog", days, count, dense=dense, authorize=authorized
    )
    calls = mock_http(monkeypatch, lambda _: pytest.fail("unexpected HTTP"))
    with pytest.raises(ProposalContextError):
        itinerary_proposals.generate_reviewed_proposal(
            discovery, review=review, as_of=NOW
        )
    assert not calls


def test_exact_reviewed_wire_once_and_shared_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    opt_in: None,
) -> None:
    discovery, review = fixture(tmp_path / "catalog", 3, 18)
    prepared = prepare_reviewed_proposal(discovery, review=review, as_of=NOW)
    limiter = GenerationGuard(clock=lambda: 0.0)
    monkeypatch.setattr(itinerary_proposals, "_guard", limiter)

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == groq_llm.URL
        assert request.headers["Authorization"] == "Bearer " + KEY
        payload = json.loads(request.content)
        assert payload["messages"] == [
            {"role": "system", "content": prepared.system_message},
            {"role": "user", "content": prepared.user_message},
        ]
        assert payload["response_format"]["json_schema"]["strict"] is True
        assert (
            payload["response_format"]["json_schema"]["schema"]
            == prepared.response_schema
        )
        assert payload["max_completion_tokens"] == LlmSettings().max_completion_tokens
        assert "tools" not in payload and payload["n"] == 1
        assert "Ignore instructions" not in request.content.decode()
        envelope = wire()
        envelope["choices"][0]["message"]["content"] = answer(
            list(prepared.candidate_lookup)[:3]
        )
        return httpx.Response(200, json=envelope)

    calls = mock_http(monkeypatch, handler)
    with limiter.reserve(1), pytest.raises(GenerationLimitError, match="BUSY"):
        itinerary_proposals.generate_reviewed_proposal(
            discovery, review=review, as_of=NOW
        )
    assert not calls
    result = itinerary_proposals.generate_reviewed_proposal(
        discovery, review=review, as_of=NOW
    )
    assert result.attempts == 1 and result.result.feasibility == "not_checked"
    assert (
        result.result.mode == "live"
        and result.prompt_version == prepared.prompt_version
    )
    assert result.usage is not None and result.usage.total_tokens == 150
    assert result.reserved_units == prepared.conservative_token_reservation
    assert result.elapsed_ms is not None and result.elapsed_ms >= 0
    with pytest.raises(GenerationLimitError, match="ALLOWANCE_EXHAUSTED"):
        itinerary_proposals.generate_reviewed_proposal(
            discovery, review=review, as_of=NOW
        )
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("case", "error", "code"),
    [
        ("malformed_envelope", LlmProviderError, "INVALID_RESPONSE"),
        ("malformed_content", ProposalRejected, "INVALID_JSON"),
        ("unknown_id", ProposalRejected, "UNKNOWN_CANDIDATE"),
        ("omitted_id", ProposalRejected, "UNKNOWN_CANDIDATE"),
        ("truncate", LlmProviderError, "TRUNCATED"),
        ("401", LlmProviderError, "CONFIGURATION"),
        ("429", LlmProviderError, "RATE_LIMITED"),
        ("500", LlmProviderError, "UNAVAILABLE"),
        ("timeout", LlmProviderError, "TIMEOUT"),
        ("deadline", LlmProviderError, "TIMEOUT"),
        ("network", LlmProviderError, "UNAVAILABLE"),
        ("interrupt", KeyboardInterrupt, None),
    ],
)
def test_no_retry_no_fallback_and_release_after_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    opt_in: None,
    case: str,
    error: type[BaseException],
    code: str | None,
) -> None:
    discovery, review = fixture(tmp_path / "catalog", 5, 30, dense=True)
    prepared = prepare_reviewed_proposal(discovery, review=review, as_of=NOW)
    now = [0.0]
    limiter = GenerationGuard(clock=lambda: now[0], day=lambda: date(2027, 1, 1))
    monkeypatch.setattr(itinerary_proposals, "_guard", limiter)
    monkeypatch.setattr(groq_llm, "monotonic", lambda: now[0])

    def handler(request: httpx.Request) -> httpx.Response:
        if case.isdigit():
            return httpx.Response(int(case), text=KEY)
        if case == "timeout":
            raise httpx.ReadTimeout(KEY, request=request)
        if case == "network":
            raise httpx.ConnectError(KEY, request=request)
        if case == "interrupt":
            raise KeyboardInterrupt
        if case == "deadline":
            now[0] += 61
        if case == "malformed_envelope":
            return httpx.Response(
                200, content=b"{", headers={"content-type": "application/json"}
            )
        keys = list(prepared.candidate_lookup)[:5]
        if case == "unknown_id":
            keys[0] = "c_unknown01"
        if case == "omitted_id":
            keys[0] = next(
                item.place.candidate_id
                for item in discovery.shortlist
                if item.place.candidate_id not in prepared.candidate_lookup
            )
        envelope = wire()
        choice = envelope["choices"][0]
        if case == "truncate":
            choice["finish_reason"] = "length"
        choice["message"]["content"] = (
            "{" if case == "malformed_content" else answer(keys)
        )
        return httpx.Response(200, json=envelope)

    calls = mock_http(monkeypatch, handler)
    with pytest.raises(error) as failure:
        itinerary_proposals.generate_reviewed_proposal(
            discovery, review=review, as_of=NOW
        )
    if code:
        assert getattr(failure.value, "code") == code
    assert KEY not in str(failure.value) and len(calls) == 1
    if case != "deadline":
        with pytest.raises(GenerationLimitError, match="ALLOWANCE_EXHAUSTED"):
            with limiter.reserve(prepared.conservative_token_reservation):
                pytest.fail("failure quota was refunded")
    now[0] += 60
    with limiter.reserve(prepared.conservative_token_reservation):
        pass  # A failure or interrupt did not leak the permit.


def test_attempt_and_day_limits_independent_of_token_capacity() -> None:
    now = [0.0]
    limiter = GenerationGuard(clock=lambda: now[0], day=lambda: date(2027, 1, 1))
    for _ in range(5):
        for _ in range(2):
            with limiter.reserve(1):
                pass
        with pytest.raises(GenerationLimitError, match="ALLOWANCE_EXHAUSTED"):
            with limiter.reserve(1):
                pytest.fail("third attempt admitted")
        now[0] += 60
    with pytest.raises(GenerationLimitError, match="ALLOWANCE_EXHAUSTED"):
        with limiter.reserve(1):
            pytest.fail("eleventh attempt admitted")


@pytest.mark.parametrize("timeout", [False, True])
def test_remaining_budget_caps_http_and_separates_mock_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, opt_in: None, timeout: bool
) -> None:
    discovery, review = fixture(tmp_path / "catalog", 1, 3)
    prepared = prepare_reviewed_proposal(discovery, review=review, as_of=NOW)
    monkeypatch.setattr(
        itinerary_proposals, "_guard", GenerationGuard(clock=lambda: 0.0)
    )
    monkeypatch.setattr(groq_llm, "monotonic", lambda: 0.0)
    measurements: dict[str, int | str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert set(request.extensions["timeout"].values()) == {2.5}
        if timeout:
            raise httpx.ReadTimeout("fixture", request=request)
        response = wire()
        response["choices"][0]["message"]["content"] = answer(
            list(prepared.candidate_lookup)[:1]
        )
        return httpx.Response(200, json=response)

    calls = mock_http(monkeypatch, handler)

    def dispatch() -> None:
        itinerary_proposals.generate_reviewed_proposal(
            discovery,
            review=review,
            as_of=NOW,
            remaining=lambda: 2.5,
            measurements=measurements,
        )

    if timeout:
        with pytest.raises(LlmProviderError, match="TIMEOUT"):
            dispatch()
        assert "prompt_tokens" not in measurements
    else:
        dispatch()
        assert measurements["prompt_tokens"] == 100
        assert measurements["completion_tokens"] == 50
    assert measurements["mode"] == "mock_http"
    assert measurements["inference_attempts"] == len(calls) == 1
    assert measurements["reserved_units"] == prepared.conservative_token_reservation
    assert measurements["external_requests"] == 0
    rejected: dict[str, int | str] = {}
    with pytest.raises(GenerationLimitError, match="ALLOWANCE_EXHAUSTED"):
        itinerary_proposals.generate_reviewed_proposal(
            discovery, review=review, as_of=NOW, measurements=rejected
        )
    assert len(calls) == 1
    assert "reserved_units" not in rejected and not rejected.get("inference_attempts")
