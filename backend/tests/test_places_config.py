"""Offline defaults and safe, explicit preparation for later Demo-only access."""

import pytest

from app.core.places_config import PlacesConfigurationError, load_places_settings

KEY = "synthetic-demo-key-not-a-real-credential"


@pytest.fixture(autouse=True)
def clean_places_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "PLACES_MODE",
        "PLACES_LIVE_ACCESS_APPROVED",
        "GOOGLE_PLACES_API_KEY",
        "APP_ENV",
    ):
        monkeypatch.delenv(name, raising=False)


def test_offline_default_needs_no_credentials() -> None:
    settings = load_places_settings()
    assert settings.mode == "mock"
    assert settings.live_access_approved is False
    assert settings.google_places_api_key is None


def test_key_and_approval_alone_cannot_enable_live_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", KEY)
    monkeypatch.setenv("PLACES_LIVE_ACCESS_APPROVED", "true")
    assert load_places_settings().mode == "mock"
    assert load_places_settings().google_places_api_key is None


def test_explicit_demo_settings_redact_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PLACES_MODE", "google_demo")
    monkeypatch.setenv("PLACES_LIVE_ACCESS_APPROVED", "true")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", KEY)
    settings = load_places_settings()
    assert settings.mode == "google_demo"
    assert settings.google_places_api_key is not None
    assert settings.google_places_api_key.get_secret_value() == KEY
    assert KEY not in repr(settings)
    assert KEY not in str(settings)
    assert "google_places_api_key" not in settings.model_dump()
    assert KEY not in settings.model_dump_json()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("PLACES_MODE", "live"),
        ("PLACES_MODE", "google_standard"),
        ("PLACES_MODE", ""),
        ("APP_ENV", "production"),
        ("APP_ENV", "test"),
        ("APP_ENV", ""),
        ("APP_ENV", "staging"),
        ("PLACES_LIVE_ACCESS_APPROVED", "false"),
        ("PLACES_LIVE_ACCESS_APPROVED", "1"),
        ("PLACES_LIVE_ACCESS_APPROVED", "TRUE"),
        ("GOOGLE_PLACES_API_KEY", ""),
        ("GOOGLE_PLACES_API_KEY", "bad\nkey"),
        ("GOOGLE_PLACES_API_KEY", "bad key"),
        ("GOOGLE_PLACES_API_KEY", "é"),
        ("GOOGLE_PLACES_API_KEY", "x" * 257),
    ],
)
def test_invalid_live_settings_fail_closed_without_values(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    for env_name, env_value in {
        "PLACES_MODE": "google_demo",
        "PLACES_LIVE_ACCESS_APPROVED": "true",
        "APP_ENV": "development",
        "GOOGLE_PLACES_API_KEY": KEY,
    }.items():
        monkeypatch.setenv(env_name, env_value)
    monkeypatch.setenv(name, value)
    with pytest.raises(PlacesConfigurationError) as error:
        load_places_settings()
    assert KEY not in str(error.value)
    assert "bad" not in str(error.value)


@pytest.mark.parametrize(
    "missing", ["APP_ENV", "GOOGLE_PLACES_API_KEY", "PLACES_LIVE_ACCESS_APPROVED"]
)
def test_demo_requires_each_opt_in(
    monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    for name, value in {
        "PLACES_MODE": "google_demo",
        "PLACES_LIVE_ACCESS_APPROVED": "true",
        "APP_ENV": "development",
        "GOOGLE_PLACES_API_KEY": KEY,
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv(missing)
    with pytest.raises(PlacesConfigurationError):
        load_places_settings()


@pytest.mark.parametrize("app_env", ["development", "test", "production"])
def test_mock_works_in_each_environment(
    monkeypatch: pytest.MonkeyPatch, app_env: str
) -> None:
    monkeypatch.setenv("APP_ENV", app_env)
    assert load_places_settings().mode == "mock"
