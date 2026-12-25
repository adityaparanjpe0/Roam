"""Bounded Groq wire adapter; content is NOT an accepted itinerary proposal."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic

import httpx
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from app.core.llm_config import GroqAccess as GroqAccess
from app.core.llm_config import LlmConfigurationError, LlmSettings, require_non_ci
from app.core.llm_limits import MAX_RESERVED_UNITS
from app.services.proposal_context import (
    PreparedMessages,
    PreparedReviewedProposal,
    _prepared_bytes,
    _reservation,
)

URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_REQUEST_BYTES = 81_920
MAX_RESPONSE_BYTES = 262_144


class LlmProviderError(Exception):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__("LLM request failed: " + code)


class TokenUsage(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, hide_input_in_errors=True)
    prompt_tokens: int = Field(ge=0, le=131072)
    completion_tokens: int = Field(ge=0, le=4096)
    total_tokens: int = Field(ge=0, le=135168)

    @model_validator(mode="after")
    def totals(self) -> "TokenUsage":
        if self.total_tokens != self.prompt_tokens + self.completion_tokens:
            raise ValueError("Inconsistent token usage")
        return self


@dataclass(frozen=True, repr=False)
class LlmResponse:
    content: str
    model: str
    usage: TokenUsage | None
    reasoning_tokens: int | None


def _parse(document: object, model: str) -> LlmResponse:
    if not isinstance(document, dict) or document.get("model") != model:
        raise ValueError("Invalid model envelope")
    choices = document.get("choices")
    if (
        not isinstance(choices, list)
        or len(choices) != 1
        or not isinstance(choices[0], dict)
    ):
        raise ValueError("Invalid choices")
    choice = choices[0]
    reason = choice.get("finish_reason")
    if reason == "length":
        raise LlmProviderError("TRUNCATED")
    if reason == "content_filter":
        raise LlmProviderError("REFUSED")
    if (
        reason != "stop"
        or type(choice.get("index")) is not int
        or choice.get("index") != 0
    ):
        raise ValueError("Incomplete generation")
    message = choice.get("message")
    if not isinstance(message, dict) or message.get("role") != "assistant":
        raise ValueError("Invalid message")
    if message.get("refusal"):
        raise LlmProviderError("REFUSED")
    if message.get("tool_calls") or message.get("function_call"):
        raise ValueError("Tools are forbidden")
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Empty content")
    raw_usage = document.get("usage")
    usage = TokenUsage.model_validate(raw_usage) if raw_usage is not None else None
    reasoning = None
    if isinstance(raw_usage, dict) and "completion_tokens_details" in raw_usage:
        details = raw_usage["completion_tokens_details"]
        if not isinstance(details, dict):
            raise ValueError("Invalid usage details")
        reasoning = details.get("reasoning_tokens")
        if reasoning is not None and (
            type(reasoning) is not int
            or usage is None
            or not 0 <= reasoning <= usage.completion_tokens
        ):
            raise ValueError("Invalid reasoning usage")
    return LlmResponse(content, model, usage, reasoning)


class GroqLlmProvider:
    def __init__(
        self,
        access: GroqAccess,
        settings: LlmSettings,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        # Revalidate even internally constructed configuration before any I/O.
        try:
            self._access = GroqAccess.model_validate(
                {
                    "app_env": access.app_env,
                    "approved": access.approved,
                    "api_key": access.api_key,
                }
            )
            self._settings = LlmSettings.model_validate(settings.model_dump())
        except ValidationError:
            raise LlmConfigurationError("Invalid explicit Groq access.") from None
        self._transport = transport

    def generate(
        self,
        prepared: PreparedMessages,
        *,
        remaining: Callable[[], float] | None = None,
        on_dispatch: Callable[[bool], None] | None = None,
    ) -> LlmResponse:
        reviewed = isinstance(prepared, PreparedReviewedProposal)
        if reviewed != (self._settings.mode == "groq"):
            raise LlmConfigurationError(
                "Proposal mode does not match Groq configuration."
            )
        if reviewed or self._transport is None:
            require_non_ci()
        measured = _prepared_bytes(
            prepared.system_message, prepared.user_message, prepared.response_schema
        )
        reservation = _reservation(measured)
        if (
            measured != prepared.input_bytes
            or reservation != prepared.conservative_token_reservation
            or reservation > MAX_RESERVED_UNITS
        ):
            raise LlmProviderError("INPUT_LIMIT")
        payload = {
            "model": self._settings.model,
            "messages": [
                {"role": "system", "content": prepared.system_message},
                {"role": "user", "content": prepared.user_message},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "itinerary_proposal_v1",
                    "strict": True,
                    "schema": prepared.response_schema,
                },
            },
            "reasoning_effort": self._settings.reasoning_effort,
            "include_reasoning": False,
            "max_completion_tokens": self._settings.max_completion_tokens,
            "stream": False,
            "n": 1,
        }
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        if len(body) > MAX_REQUEST_BYTES:
            raise LlmProviderError("INPUT_LIMIT")
        raw = self._request(body, remaining=remaining, on_dispatch=on_dispatch)
        try:
            return _parse(json.loads(raw), self._settings.model)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            raise LlmProviderError("INVALID_RESPONSE") from None

    def _request(
        self,
        body: bytes,
        *,
        remaining: Callable[[], float] | None,
        on_dispatch: Callable[[bool], None] | None,
    ) -> bytes:
        deadline = monotonic() + min(60.0, remaining() if remaining else 60.0)
        try:
            with httpx.Client(
                trust_env=False,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                seconds = deadline - monotonic()
                if seconds <= 0:
                    raise LlmProviderError("TIMEOUT")
                if on_dispatch is not None:
                    on_dispatch(isinstance(self._transport, httpx.MockTransport))
                with client.stream(
                    "POST",
                    URL,
                    timeout=httpx.Timeout(
                        min(30.0, seconds), connect=min(10.0, seconds)
                    ),
                    content=body,
                    headers={
                        "Authorization": "Bearer "
                        + self._access.api_key.get_secret_value(),
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                ) as response:
                    if monotonic() > deadline:
                        raise LlmProviderError("TIMEOUT")
                    status = response.status_code
                    if status in {400, 401, 403, 404}:
                        raise LlmProviderError("CONFIGURATION")
                    if status == 429:
                        raise LlmProviderError("RATE_LIMITED")
                    if status >= 500:
                        raise LlmProviderError("UNAVAILABLE")
                    if (
                        status != 200
                        or response.headers.get("content-type", "")
                        .split(";")[0]
                        .strip()
                        .lower()
                        != "application/json"
                    ):
                        raise LlmProviderError("INVALID_RESPONSE")
                    data = bytearray()
                    for chunk in response.iter_bytes():
                        if monotonic() > deadline:
                            raise LlmProviderError("TIMEOUT")
                        if len(data) + len(chunk) > MAX_RESPONSE_BYTES:
                            raise LlmProviderError("RESPONSE_LIMIT")
                        data.extend(chunk)
                    if monotonic() > deadline:
                        raise LlmProviderError("TIMEOUT")
                    return bytes(data)
        except httpx.TimeoutException:
            raise LlmProviderError("TIMEOUT") from None
        except httpx.DecodingError:
            raise LlmProviderError("INVALID_RESPONSE") from None
        except httpx.HTTPError:
            raise LlmProviderError("UNAVAILABLE") from None
