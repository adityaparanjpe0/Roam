"""Separate mock defaults from explicitly enabled reviewed inference."""

import os
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    model_validator,
)


class LlmConfigurationError(ValueError):
    """Safe failure without environment values."""


class LlmSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    mode: Literal["mock", "groq"] = "mock"
    model: Literal["openai/gpt-oss-20b"] = "openai/gpt-oss-20b"
    reasoning_effort: Literal["low"] = "low"
    max_completion_tokens: Literal[4096] = 4096


def require_non_ci() -> None:
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
        raise LlmConfigurationError("Live generation is forbidden in CI.")


class GroqAccess(BaseModel):
    """Explicit development access; never include credentials in diagnostics."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True, extra="forbid")
    app_env: Literal["development"]
    approved: bool = Field(strict=True)
    api_key: SecretStr = Field(repr=False, exclude=True)

    @model_validator(mode="after")
    def approved_key(self) -> "GroqAccess":
        key = self.api_key.get_secret_value()
        if (
            not self.approved
            or not 1 <= len(key) <= 256
            or any(not c.isascii() or not (c.isalnum() or c in "-_") for c in key)
        ):
            raise ValueError(
                "Explicit approved development access and a safe key required"
            )
        return self


def _require_supported_model() -> None:
    model = LlmSettings().model
    if os.environ.get("LLM_MODEL", model) != model:
        raise LlmConfigurationError("The requested model is not approved.")


def load_reviewed_groq_settings() -> tuple[LlmSettings, GroqAccess]:
    """Fail closed; no client-controlled inputs or implicit credential discovery."""
    require_non_ci()
    if (
        os.environ.get("LLM_MODE") != "groq"
        or os.environ.get("LLM_LIVE_ACCESS_APPROVED") != "true"
        or os.environ.get("APP_ENV") != "development"
    ):
        raise LlmConfigurationError(
            "Reviewed Groq access is not enabled for development."
        )
    _require_supported_model()
    try:
        access = GroqAccess(
            app_env="development",
            approved=True,
            api_key=SecretStr(os.environ.get("GROQ_API_KEY", "")),
        )
    except ValidationError:
        raise LlmConfigurationError("Invalid reviewed Groq credentials.") from None
    return LlmSettings(mode="groq"), access


def load_llm_settings() -> LlmSettings:
    if (
        os.environ.get("LLM_MODE", "mock") != "mock"
        or os.environ.get("LLM_LIVE_ACCESS_APPROVED", "false") != "false"
    ):
        raise LlmConfigurationError(
            "This entry point requires offline LLM configuration."
        )
    _require_supported_model()
    return LlmSettings()
