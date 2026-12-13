"""Offline-only Milestone 1 configuration. No real adapter or live activation."""

import os
from typing import Literal

from pydantic import BaseModel, ConfigDict


class LlmConfigurationError(ValueError):
    """Safe failure without environment values."""


class LlmSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    mode: Literal["mock"] = "mock"
    model: Literal["openai/gpt-oss-20b"] = "openai/gpt-oss-20b"
    reasoning_effort: Literal["low"] = "low"
    max_completion_tokens: Literal[4096] = 4096


def load_llm_settings() -> LlmSettings:
    # Fail closed until the provider-specific opt-in is implemented/reviewed.
    if (
        os.environ.get("LLM_MODE", "mock") != "mock"
        or os.environ.get("LLM_LIVE_ACCESS_APPROVED", "false") != "false"
    ):
        raise LlmConfigurationError(
            "Only offline LLM configuration is available in this milestone."
        )
    if os.environ.get("LLM_MODEL", "openai/gpt-oss-20b") != "openai/gpt-oss-20b":
        raise LlmConfigurationError("The requested model is not approved.")
    return LlmSettings()
