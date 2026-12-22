"""Development container commands. No env file loading or import-time migrations."""

import os
import sys
from pathlib import Path
from typing import Never

from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from app.core.config import (
    DatabaseConfigurationError,
    DatabaseSettings,
    load_database_settings,
)
from app.db.session import create_database_engine

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
# Stable, database-local key shared by all Roam development migration runners.
MIGRATION_LOCK = 0x524F414D


def compose_database_settings() -> DatabaseSettings:
    """Translate only the documented host development endpoint to Compose DNS."""
    url = load_database_settings().sqlalchemy_url()
    published_port = os.environ.get("POSTGRES_PORT") or "5432"
    if (
        url.host not in {"localhost", "127.0.0.1", "::1"}
        or str(url.port or 5432) != published_port
        or url.database != os.environ.get("POSTGRES_DB")
        or url.database in {"postgres", "template0", "template1"}
    ):
        raise DatabaseConfigurationError(
            "Expected a loopback DATABASE_URL matching POSTGRES_PORT and "
            "POSTGRES_DB for a non-maintenance database."
        )
    # libpq can route independently of the URL (e.g. via PGHOSTADDR).
    if (
        set(url.query) - {"sslmode"}
        or url.query.get("sslmode")
        not in {
            None,
            "disable",
            "allow",
            "prefer",
            "require",
            "verify-ca",
            "verify-full",
        }
        or any(
            os.environ.get(key)
            for key in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS")
        )
    ):
        raise DatabaseConfigurationError(
            "Remove libpq overrides and extra DATABASE_URL parameters; "
            "only a single sslmode is supported."
        )
    internal = url.set(host="db", port=5432)
    return DatabaseSettings(
        database_url=SecretStr(internal.render_as_string(hide_password=False))
    )


def upgrade_to_head(engine: Engine) -> None:
    """Serialize version reads and DDL under the engine's bounded lock timeout."""
    with engine.begin() as connection:
        connection.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": MIGRATION_LOCK}
        )
        config = Config(ALEMBIC_INI, attributes={"connection": connection})
        command.upgrade(config, "head")


def serve(settings: DatabaseSettings) -> Never:
    # Replace the wrapper so Uvicorn receives termination signals directly.
    os.execve(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            "8000",
            "--reload",
            "--reload-dir",
            "app",
        ],
        {**os.environ, "DATABASE_URL": settings.database_url.get_secret_value()},
    )


def main(args: list[str]) -> int:
    if args not in (["serve"], ["migrate"]):
        print("Usage: python -m scripts.compose_dev {serve|migrate}", file=sys.stderr)
        return 2

    try:
        settings = compose_database_settings()
        if args == ["serve"]:
            serve(settings)

        engine = create_database_engine(settings)
        try:
            upgrade_to_head(engine)
        finally:
            engine.dispose()
    except DatabaseConfigurationError as error:
        print(error, file=sys.stderr)
        return 2
    except DBAPIError as error:
        if getattr(error.orig, "sqlstate", None) == "55P03":
            print(
                "Migration lock timed out. Check other transactions.", file=sys.stderr
            )
        else:
            print(
                "Check database connectivity, credentials and schema.", file=sys.stderr
            )
        return 1
    except Exception:
        # Driver and revision exceptions can contain URLs, SQL or user data.
        print("Startup failed. Check the command and Alembic history.", file=sys.stderr)
        return 1

    print("Alembic upgrade to head complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
