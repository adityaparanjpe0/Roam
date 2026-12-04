"""Explicit Places opt-in only; loading settings never opens a connection."""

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


class PlacesConfigurationError(ValueError):
    """Safe configuration failure; never include environment values."""


class PlacesSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    mode: Literal["mock", "google_demo"] = "mock"
    app_env: Literal["development", "test", "production"] | None = None
    live_access_approved: bool = False
    google_places_api_key: SecretStr | None = Field(
        default=None, repr=False, exclude=True
    )

    @field_validator("google_places_api_key")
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
    def demo_requires_opt_in(self) -> "PlacesSettings":
        if self.mode == "google_demo" and (
            self.app_env != "development"
            or not self.live_access_approved
            or self.google_places_api_key is None
        ):
            raise ValueError("Demo mode requires development, approval and a key")
        return self


def load_places_settings() -> PlacesSettings:
    """No automatic .env loading, key-tier detection, or standard-key fallback."""
    mode = os.environ.get("PLACES_MODE", "mock")
    approved = os.environ.get("PLACES_LIVE_ACCESS_APPROVED", "false")
    if approved not in {"true", "false"}:
        raise PlacesConfigurationError("Places approval must be true or false.")
    try:
        return PlacesSettings.model_validate(
            {
                "mode": mode,
                "app_env": os.environ.get("APP_ENV") or None,
                "live_access_approved": approved == "true",
                # A key alone cannot enable live mode; ignore it in offline mode.
                "google_places_api_key": (
                    os.environ.get("GOOGLE_PLACES_API_KEY")
                    if mode == "google_demo"
                    else None
                ),
            }
        )
    except ValidationError:
        raise PlacesConfigurationError(
            "Places settings are invalid. Use mock mode, or explicitly approved "
            "development demo mode with an unbilled Demo Key."
        ) from None
