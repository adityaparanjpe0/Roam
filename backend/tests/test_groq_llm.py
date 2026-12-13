"""Synthetic wire responses only; no live model calls or credentials."""

import json
from dataclasses import replace

import httpx
import pytest
from pydantic import SecretStr

from app.core.llm_config import LlmSettings
from app.providers.groq_llm import URL, GroqAccess, GroqLlmProvider, LlmProviderError
from app.schemas.itinerary_proposals import PlanningContext
from app.services.proposal_context import prepare_proposal
from tests.test_proposal_contracts import context_data

KEY = "synthetic-key"


def wire():
    return {
        "model": "openai/gpt-oss-20b",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": '{"days":[]}',
                    "reasoning": "PRIVATE_REASONING",
                },
            }
        ],
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "total_tokens": 150,
            "completion_tokens_details": {"reasoning_tokens": 30},
        },
    }


def provider(handler):
    return GroqLlmProvider(
        GroqAccess(app_env="development", approved=True, api_key=SecretStr(KEY)),
        LlmSettings(),
        transport=httpx.MockTransport(handler),
    )


def prepared():
    return prepare_proposal(PlanningContext.model_validate(context_data()))


def test_request_body_bound_precedes_transport():
    def handler(request):
        pytest.fail("No outbound call for oversized input")

    with pytest.raises(LlmProviderError) as error:
        provider(handler).generate(replace(prepared(), user_message="x" * 81921))
    assert error.value.code == "INPUT_LIMIT"


def test_explicit_access_requires_approval_and_redacts_key():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        GroqAccess(app_env="development", approved=False, api_key=SecretStr(KEY))
    access = GroqAccess(app_env="development", approved=True, api_key=SecretStr(KEY))
    assert KEY not in repr(access) + access.model_dump_json()


def test_exact_request_and_usage_without_reasoning_leak():
    calls = []

    def handler(request):
        calls.append(request)
        assert str(request.url) == URL and request.method == "POST"
        assert request.headers["authorization"] == "Bearer " + KEY
        body = json.loads(request.content)
        assert body["model"] == "openai/gpt-oss-20b"
        assert body["response_format"]["json_schema"]["strict"] is True
        assert body["response_format"]["type"] == "json_schema"
        assert body["max_completion_tokens"] == 4096
        assert body["reasoning_effort"] == "low" and body["include_reasoning"] is False
        assert body["stream"] is False and "tools" not in body
        return httpx.Response(200, json=wire())

    result = provider(handler).generate(prepared())
    assert len(calls) == 1 and result.content == '{"days":[]}'
    assert result.usage.total_tokens == 150 and result.reasoning_tokens == 30
    assert "PRIVATE" not in repr(result)
    # Empty days are not accepted here: schema/reference acceptance is M4.


@pytest.mark.parametrize(
    "finish,code",
    [
        ("length", "TRUNCATED"),
        ("content_filter", "REFUSED"),
        ("tool_calls", "INVALID_RESPONSE"),
        (None, "INVALID_RESPONSE"),
    ],
)
def test_incomplete_or_refused(finish, code):
    value = wire()
    value["choices"][0]["finish_reason"] = finish
    with pytest.raises(LlmProviderError) as error:
        provider(lambda _: httpx.Response(200, json=value)).generate(prepared())
    assert error.value.code == code


@pytest.mark.parametrize(
    "change", ["model", "choices", "content", "refusal", "tools", "usage", "reasoning"]
)
def test_invalid_envelopes(change):
    value = wire()
    if change == "model":
        value["model"] = "unapproved"
    if change == "choices":
        value["choices"] = []
    if change == "content":
        value["choices"][0]["message"]["content"] = None
    if change == "refusal":
        value["choices"][0]["message"]["refusal"] = "PRIVATE"
    if change == "tools":
        value["choices"][0]["message"]["tool_calls"] = [{}]
    if change == "usage":
        value["usage"]["total_tokens"] = 999
    if change == "reasoning":
        value["usage"]["completion_tokens_details"]["reasoning_tokens"] = 100
    with pytest.raises(LlmProviderError) as error:
        provider(lambda _: httpx.Response(200, json=value)).generate(prepared())
    assert "PRIVATE" not in str(error.value)


def test_absent_usage_remains_unknown():
    value = wire()
    del value["usage"]
    result = provider(lambda _: httpx.Response(200, json=value)).generate(prepared())
    assert result.usage is None and result.reasoning_tokens is None


@pytest.mark.parametrize(
    "status,code",
    [
        (400, "CONFIGURATION"),
        (401, "CONFIGURATION"),
        (403, "CONFIGURATION"),
        (429, "RATE_LIMITED"),
        (500, "UNAVAILABLE"),
        (302, "INVALID_RESPONSE"),
    ],
)
def test_status_no_retry_or_leak(status, code):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            status,
            text="PRIVATE " + KEY,
            headers={"location": "https://attacker.example"},
        )

    with pytest.raises(LlmProviderError) as error:
        provider(handler).generate(prepared())
    assert error.value.code == code and len(calls) == 1
    assert "PRIVATE" not in str(error.value) and KEY not in str(error.value)


@pytest.mark.parametrize(
    "failure,code",
    [(httpx.ReadTimeout, "TIMEOUT"), (httpx.ConnectError, "UNAVAILABLE")],
)
def test_transport_error(failure, code):
    def handler(request):
        raise failure("PRIVATE", request=request)

    with pytest.raises(LlmProviderError) as error:
        provider(handler).generate(prepared())
    assert error.value.code == code and error.value.__suppress_context__


@pytest.mark.parametrize(
    "body,content_type",
    [
        (b"bad", "application/json"),
        (b"{}", "text/html"),
        (b" " * 262145, "application/json"),
    ],
)
def test_bad_or_excessive_response(body, content_type):
    with pytest.raises(LlmProviderError):
        provider(
            lambda _: httpx.Response(
                200, content=body, headers={"content-type": content_type}
            )
        ).generate(prepared())
