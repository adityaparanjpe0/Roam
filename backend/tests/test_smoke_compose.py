"""The smoke script must refuse a non-fixture target before opening a connection."""

from unittest.mock import Mock

import pytest

from scripts import smoke_compose


@pytest.mark.parametrize(
    ("app_env", "database", "role", "credential"),
    [
        ("development", "roam_smoke_0123456789abcdef", "roam_smoke", None),
        ("test", "roam_dev", "roam_smoke", None),
        ("test", "roam_smoke_0123456789abcdef", "roam_dev", None),
        ("test", "roam_smoke_0123456789abcdef", "roam_smoke", "GOOGLE_OIDC_CLIENT_ID"),
        ("test", "roam_smoke_0123456789abcdef", "roam_smoke", "GROQ_API_KEY"),
        (
            "test",
            "roam_smoke_0123456789abcdef",
            "roam_smoke",
            "TEST_DATABASE_ADMIN_URL",
        ),
    ],
)
def test_rejects_unsafe_probe_before_connection(
    monkeypatch: pytest.MonkeyPatch,
    app_env: str,
    database: str,
    role: str,
    credential: str | None,
) -> None:
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("POSTGRES_DB", database)
    monkeypatch.setenv("POSTGRES_PORT", "5432")
    monkeypatch.setenv(
        "DATABASE_URL", f"postgresql+psycopg://{role}:synthetic@localhost/{database}"
    )
    for key in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS"):
        monkeypatch.delenv(key, raising=False)
    if credential:
        monkeypatch.setenv(credential, "synthetic")
    engine = Mock()
    monkeypatch.setattr(smoke_compose, "get_engine", engine)
    expected = "Unexpected credentials" if credential else "Refusing to run"
    with pytest.raises(SystemExit, match=expected):
        smoke_compose.check_stack("create")
    engine.assert_not_called()
