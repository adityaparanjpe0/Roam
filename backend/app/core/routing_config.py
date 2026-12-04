"""Offline-default routing configuration; no clients, .env reads or I/O."""

import os
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)


class RoutingConfigurationError(ValueError):
    """Safe failure; configuration values never appear in the message."""


class RoutingSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    mode: Literal["mock", "google_demo"] = "mock"
    app_env: Literal["development", "test", "production"] | None = None
    live_access_approved: bool = Field(default=False, strict=True)
    google_routes_api_key: SecretStr | None = Field(
        default=None, repr=False, exclude=True
    )

    @field_validator("google_routes_api_key")
    @classmethod
    def header_safe_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None:
            key = value.get_secret_value()
            if not 1 <= len(key) <= 256 or any(
                not char.isascii() or not (char.isalnum() or char in "-_")
                for char in key
            ):
                raise ValueError("Expected a nonblank header-safe API key")
        return value

    @model_validator(mode="after")
    def approved_development_only(self) -> "RoutingSettings":
        if self.mode == "google_demo" and (
            self.app_env != "development"
            or not self.live_access_approved
            or self.google_routes_api_key is None
        ):
            raise ValueError("Demo mode requires development, approval and a key")
        return self


def load_routing_settings() -> RoutingSettings:
    mode = os.environ.get("ROUTING_MODE", "mock")
    approved = os.environ.get("ROUTING_LIVE_ACCESS_APPROVED", "false")
    if approved not in {"true", "false"}:
        raise RoutingConfigurationError("Routing approval must be true or false.")
    if mode == "google_demo" and (
        os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS")
    ):
        raise RoutingConfigurationError(
            "Live routing configuration is forbidden in CI."
        )
    try:
        return RoutingSettings.model_validate(
            {
                "mode": mode,
                "app_env": os.environ.get("APP_ENV") or None,
                "live_access_approved": approved == "true",
                "google_routes_api_key": (
                    os.environ.get("GOOGLE_ROUTES_API_KEY")
                    if mode == "google_demo"
                    else None
                ),
            }
        )
    except ValidationError:
        raise RoutingConfigurationError(
            "Routing settings are invalid. Use mock mode, or separately approved "
            "development Demo settings without billing."
        ) from None
