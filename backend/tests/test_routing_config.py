"""No ambient key, typo, test runtime or CI may silently enable live routing."""

import pytest

from app.core.routing_config import RoutingConfigurationError, load_routing_settings

KEY = "synthetic-demo-key-not-a-real-credential"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "APP_ENV",
        "ROUTING_MODE",
        "ROUTING_LIVE_ACCESS_APPROVED",
        "GOOGLE_ROUTES_API_KEY",
        "CI",
        "GITHUB_ACTIONS",
    ):
        monkeypatch.delenv(name, raising=False)


def demo_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {
        "APP_ENV": "development",
        "ROUTING_MODE": "google_demo",
        "ROUTING_LIVE_ACCESS_APPROVED": "true",
        "GOOGLE_ROUTES_API_KEY": KEY,
    }.items():
        monkeypatch.setenv(name, value)


def test_offline_default_needs_no_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    assert load_routing_settings().mode == "mock"
    monkeypatch.setenv("GOOGLE_ROUTES_API_KEY", KEY)
    monkeypatch.setenv("ROUTING_LIVE_ACCESS_APPROVED", "true")
    settings = load_routing_settings()
    assert settings.mode == "mock"
    assert settings.google_routes_api_key is None


def test_explicit_demo_configuration_has_no_io_and_redacts_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    demo_environment(monkeypatch)
    settings = load_routing_settings()
    assert settings.mode == "google_demo"
    assert settings.google_routes_api_key is not None
    assert settings.google_routes_api_key.get_secret_value() == KEY
    assert KEY not in repr(settings) + str(settings) + settings.model_dump_json()
    assert "google_routes_api_key" not in settings.model_dump()


@pytest.mark.parametrize(
    "name,value",
    [
        ("ROUTING_MODE", "live"),
        ("ROUTING_MODE", "google_standard"),
        ("ROUTING_MODE", ""),
        ("APP_ENV", "production"),
        ("APP_ENV", "test"),
        ("APP_ENV", ""),
        ("ROUTING_LIVE_ACCESS_APPROVED", "false"),
        ("ROUTING_LIVE_ACCESS_APPROVED", "TRUE"),
        ("ROUTING_LIVE_ACCESS_APPROVED", "1"),
        ("GOOGLE_ROUTES_API_KEY", ""),
        ("GOOGLE_ROUTES_API_KEY", "bad\nkey"),
        ("GOOGLE_ROUTES_API_KEY", "é"),
        ("GOOGLE_ROUTES_API_KEY", "x" * 257),
        ("CI", "true"),
        ("GITHUB_ACTIONS", "true"),
    ],
)
def test_invalid_or_unapproved_demo_fails_closed(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    demo_environment(monkeypatch)
    monkeypatch.setenv(name, value)
    with pytest.raises(RoutingConfigurationError) as error:
        load_routing_settings()
    assert KEY not in str(error.value)
    assert "bad" not in str(error.value)


@pytest.mark.parametrize(
    "missing", ["APP_ENV", "GOOGLE_ROUTES_API_KEY", "ROUTING_LIVE_ACCESS_APPROVED"]
)
def test_each_demo_requirement_is_mandatory(
    monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    demo_environment(monkeypatch)
    monkeypatch.delenv(missing)
    with pytest.raises(RoutingConfigurationError):
        load_routing_settings()


def test_offline_is_available_in_ci(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("APP_ENV", "test")
    assert load_routing_settings().mode == "mock"
