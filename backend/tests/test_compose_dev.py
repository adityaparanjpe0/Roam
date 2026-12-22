"""Offline checks for the development entry points; no developer settings needed."""

import os
from unittest.mock import Mock

import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from app.core.config import DatabaseConfigurationError
from scripts import compose_dev

HOST_URL = "postgresql+psycopg://dev:SYNTHETIC_ONLY@127.0.0.1:55432/roam_dev"


@pytest.fixture(autouse=True)
def local_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", HOST_URL)
    monkeypatch.setenv("POSTGRES_DB", "roam_dev")
    monkeypatch.setenv("POSTGRES_PORT", "55432")
    for name in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "[::1]"])
def test_retarget_preserves_encoded_credentials_and_sslmode(
    monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    value = (
        f"postgresql+psycopg://user%40example:a%2Fb%3A%25%40%23%3F@{host}:55432/"
        "roam_dev?sslmode=prefer"
    )
    monkeypatch.setenv("DATABASE_URL", value)
    settings = compose_dev.compose_database_settings()
    assert settings.sqlalchemy_url() == make_url(value).set(host="db", port=5432)
    assert settings.sqlalchemy_url().password == "a/b:%@#?"
    assert os.environ["DATABASE_URL"] == value
    assert "a/b" not in repr(settings)


def test_default_host_port(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POSTGRES_PORT")
    monkeypatch.setenv("DATABASE_URL", HOST_URL.replace(":55432", ""))
    assert compose_dev.compose_database_settings().sqlalchemy_url().port == 5432


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DATABASE_URL", ""),
        ("DATABASE_URL", "SYNTHETIC_ONLY"),
        ("DATABASE_URL", HOST_URL.replace("127.0.0.1", "db")),
        (
            "DATABASE_URL",
            HOST_URL.replace("127.0.0.1", "remote.invalid") + "?sslmode=verify-full",
        ),
        ("DATABASE_URL", HOST_URL + "?hostaddr=127.0.0.1"),
        ("DATABASE_URL", HOST_URL + "?service=other"),
        ("DATABASE_URL", HOST_URL + "?options=-csearch_path%3Dother"),
        ("DATABASE_URL", HOST_URL + "?sslmode=disable&sslmode=require"),
        ("DATABASE_URL", HOST_URL + "?sslmode=invalid"),
        ("POSTGRES_PORT", "5432"),
        ("POSTGRES_PORT", "invalid"),
        ("POSTGRES_DB", "other"),
        ("POSTGRES_DB", ""),
        ("PGHOSTADDR", "127.0.0.1"),
        ("PGSERVICE", "other"),
        ("PGSERVICEFILE", "other"),
        ("PGOPTIONS", "-csearch_path=other"),
    ],
)
def test_invalid_configuration_fails_before_connecting(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
    value: str,
) -> None:
    monkeypatch.setenv(name, value)
    engine = Mock()
    monkeypatch.setattr(compose_dev, "create_database_engine", engine)
    assert compose_dev.main(["migrate"]) == 2
    engine.assert_not_called()
    output = capsys.readouterr()
    assert output.err and "SYNTHETIC_ONLY" not in output.err
    assert not output.out


@pytest.mark.parametrize("name", ["postgres", "template0", "template1"])
def test_refuse_maintenance_databases(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setenv("POSTGRES_DB", name)
    monkeypatch.setenv("DATABASE_URL", HOST_URL.replace("roam_dev", name))
    with pytest.raises(DatabaseConfigurationError):
        compose_dev.compose_database_settings()


def test_serve_replaces_process_without_migrating(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    execute = Mock(side_effect=SystemExit)
    migrate = Mock()
    monkeypatch.setattr(os, "execve", execute)
    monkeypatch.setattr(compose_dev, "upgrade_to_head", migrate)
    with pytest.raises(SystemExit):
        compose_dev.main(["serve"])
    migrate.assert_not_called()
    _, args, env = execute.call_args.args
    assert args[1:4] == ["-m", "uvicorn", "app.main:app"]
    assert "--reload" in args
    assert all("SYNTHETIC_ONLY" not in arg for arg in args)
    assert make_url(env["DATABASE_URL"]) == make_url(HOST_URL).set(host="db", port=5432)
    assert os.environ["DATABASE_URL"] == HOST_URL


@pytest.mark.parametrize("args", [[], ["downgrade"], ["migrate", "base"]])
def test_invalid_command_never_runs_ddl(
    monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    migrate = Mock()
    monkeypatch.setattr(compose_dev, "upgrade_to_head", migrate)
    assert compose_dev.main(args) == 2
    migrate.assert_not_called()


@pytest.mark.parametrize(
    "error", [RuntimeError(HOST_URL), OperationalError(None, None, Exception(HOST_URL))]
)
def test_migration_failure_is_sanitized_and_disposes_engine(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: Exception,
) -> None:
    engine = Mock()
    monkeypatch.setattr(
        compose_dev, "create_database_engine", Mock(return_value=engine)
    )
    monkeypatch.setattr(compose_dev, "upgrade_to_head", Mock(side_effect=error))
    assert compose_dev.main(["migrate"]) == 1
    engine.dispose.assert_called_once_with()
    output = capsys.readouterr()
    assert output.err and "SYNTHETIC_ONLY" not in output.err
    assert not output.out
