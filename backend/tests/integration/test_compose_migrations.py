"""Exercise the Compose runner only on fixture-owned PostgreSQL databases."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from uuid import uuid4

import pytest
from alembic import command
from alembic.util.exc import CommandError
from pydantic import SecretStr
from sqlalchemy import Engine, insert, inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.core.config import DatabaseSettings
from app.db.models import User
from app.db.session import create_database_engine
from scripts.compose_dev import MIGRATION_LOCK, upgrade_to_head
from tests.migration_support import migration_config

pytestmark = pytest.mark.database


@pytest.fixture
def engine(
    scratch_database: Callable[[], AbstractContextManager[URL]],
) -> Iterator[Engine]:
    with scratch_database() as url:
        settings = DatabaseSettings(
            database_url=SecretStr(url.render_as_string(hide_password=False))
        )
        database = create_database_engine(settings)
        try:
            yield database
        finally:
            database.dispose()


@pytest.mark.parametrize("existing", [False, True])
def test_fresh_and_existing_upgrades_are_repeatable(
    engine: Engine, existing: bool
) -> None:
    if existing:
        with engine.begin() as connection:
            command.upgrade(migration_config(connection), "0001")
    else:
        upgrade_to_head(engine)

    user_id = uuid4()
    with engine.begin() as connection:
        connection.execute(
            insert(User).values(
                id=user_id,
                oidc_issuer="https://accounts.google.com",
                oidc_subject="synthetic",
                email="fixture@example.invalid",
            )
        )

    upgrade_to_head(engine)
    upgrade_to_head(engine)
    with engine.connect() as connection:
        assert connection.scalar(select(User.id)) == user_id
        command.check(migration_config(connection))


def test_conflict_rolls_back_all_new_ddl(engine: Engine) -> None:
    # Revision 0002 will collide after 0001 has created the other tables.
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE sessions (marker integer)"))
    with pytest.raises(ProgrammingError) as error:
        upgrade_to_head(engine)
    assert error.value.orig.sqlstate == "42P07"  # duplicate_table
    assert inspect(engine).get_table_names() == ["sessions"]


def test_unknown_revision_is_not_reset(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE alembic_version (version_num varchar(32))")
        )
        connection.execute(text("INSERT INTO alembic_version VALUES ('unknown')"))
    with pytest.raises(CommandError):
        upgrade_to_head(engine)
    with engine.connect() as connection:
        assert (
            connection.scalar(text("SELECT version_num FROM alembic_version"))
            == "unknown"
        )
        assert inspect(connection).get_table_names() == ["alembic_version"]


def test_second_runner_times_out_before_ddl_then_can_retry(engine: Engine) -> None:
    # Two simultaneous transactions; no sleeps or timing-dependent thread ordering.
    with engine.begin() as first:
        first.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": MIGRATION_LOCK}
        )
        with pytest.raises(OperationalError) as error:
            upgrade_to_head(engine)
        assert error.value.orig.sqlstate == "55P03"  # lock_not_available
        assert inspect(first).get_table_names() == []
    upgrade_to_head(engine)
    assert "sessions" in inspect(engine).get_table_names()
