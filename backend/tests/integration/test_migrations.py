"""Exercise reversible migrations on an independent, initially empty database."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from uuid import uuid4

import pytest
from alembic import command
from pydantic import SecretStr
from sqlalchemy import insert, inspect, select, text
from sqlalchemy.engine import URL

from app.core.config import DatabaseSettings
from app.db.models import User
from app.db.session import create_database_engine
from tests.migration_support import migration_config

pytestmark = pytest.mark.database
TABLES = {
    "users",
    "sessions",
    "trips",
    "trip_days",
    "activities",
    "planner_runs",
    "alembic_version",
}


def test_fresh_upgrade_downgrade_upgrade_and_metadata_match(
    scratch_database: Callable[[], AbstractContextManager[URL]],
) -> None:
    with scratch_database() as url:
        settings = DatabaseSettings(
            database_url=SecretStr(url.render_as_string(hide_password=False))
        )
        engine = create_database_engine(settings)
        try:
            with engine.connect() as connection:
                assert inspect(connection).get_table_names() == []
                connection.commit()
                config = migration_config(connection)
                command.upgrade(config, "head")
                assert set(inspect(connection).get_table_names()) == TABLES
                assert connection.scalar(
                    text("SELECT version_num FROM alembic_version")
                )
                connection.commit()
                # Alembic raises if any autogenerate operation is needed.
                command.check(config)
                connection.commit()
                command.downgrade(config, "base")
                assert inspect(connection).get_table_names() == ["alembic_version"]
                assert (
                    connection.scalar(text("SELECT count(*) FROM alembic_version")) == 0
                )
                connection.commit()
                command.upgrade(config, "head")
                assert set(inspect(connection).get_table_names()) == TABLES
                command.check(config)
                connection.commit()
        finally:
            engine.dispose()


def test_session_revision_preserves_existing_users(
    scratch_database: Callable[[], AbstractContextManager[URL]],
) -> None:
    with scratch_database() as url:
        engine = create_database_engine(
            DatabaseSettings(
                database_url=SecretStr(url.render_as_string(hide_password=False))
            )
        )
        try:
            with engine.connect() as connection:
                config = migration_config(connection)
                command.upgrade(config, "0001")
                user_id = uuid4()
                connection.execute(
                    insert(User).values(
                        id=user_id,
                        oidc_issuer="https://accounts.google.com",
                        oidc_subject="existing-subject",
                        email="existing@example.com",
                    )
                )
                connection.commit()
                command.upgrade(config, "head")
                assert connection.scalar(select(User.id)) == user_id
                connection.commit()
                command.downgrade(config, "0001")
                assert "sessions" not in inspect(connection).get_table_names()
                assert connection.scalar(select(User.id)) == user_id
                connection.commit()
                command.upgrade(config, "head")
                command.check(config)
                connection.commit()
        finally:
            engine.dispose()


def test_planner_revision_preserves_legacy_rows_and_guards_downgrade(
    scratch_database: Callable[[], AbstractContextManager[URL]],
) -> None:
    with scratch_database() as url:
        engine = create_database_engine(
            DatabaseSettings(
                database_url=SecretStr(url.render_as_string(hide_password=False))
            )
        )
        try:
            with engine.connect() as connection:
                config = migration_config(connection)
                command.upgrade(config, "0002")
                # Insert against the old schema, independent of current ORM defaults.
                ids = {key: uuid4() for key in ("owner", "trip", "day", "stop")}
                for statement in (
                    "INSERT INTO users (id,oidc_issuer,oidc_subject,email) "
                    "VALUES (:owner,'https://issuer.invalid','test','old@example.invalid')",
                    "INSERT INTO trips (id,owner_id,title,destination_label,timezone,"
                    "start_date,end_date,traveler_count,currency) VALUES "
                    "(:trip,:owner,'Trip','City','UTC','2027-01-01','2027-01-01',1,'USD')",
                    "INSERT INTO trip_days (id,trip_id,local_date) "
                    "VALUES (:day,:trip,'2027-01-01')",
                    "INSERT INTO activities (id,trip_day_id,title,category,starts_at,"
                    "ends_at,locked,estimated_cost_minor,cost_confidence) VALUES "
                    "(:stop,:day,'Museum','culture','2027-01-01 09:00+00',"
                    "'2027-01-01 10:00+00',true,0,'user')",
                ):
                    connection.execute(text(statement), ids)
                connection.commit()
                legacy = text(
                    "SELECT id,trip_day_id,origin,locked,estimated_cost_minor,"
                    "cost_confidence FROM activities"
                )
                expected = (ids["stop"], ids["day"], "user_entered", True, 0, "user")
                for target in ("0003", "0002", "0003"):
                    if target == "0002":
                        command.downgrade(config, target)
                    else:
                        command.upgrade(config, target)
                    assert connection.execute(legacy).one() == expected
                    connection.commit()

                connection.execute(
                    text(
                        "INSERT INTO planner_runs (id,trip_id,owner_id,operation_kind,"
                        "idempotency_key,request_hash,status,base_version,expires_at) "
                        "VALUES (gen_random_uuid(),:trip,:owner,'generate',"
                        "gen_random_uuid(),:digest,'in_progress',1,"
                        "now()+interval '1 minute')"
                    ),
                    {**ids, "digest": b"x" * 32},
                )
                connection.commit()
                with pytest.raises(RuntimeError, match="Refusing to discard"):
                    command.downgrade(config, "0002")
                connection.rollback()
                assert connection.scalar(text("SELECT count(*) FROM planner_runs")) == 1
                assert (
                    connection.scalar(text("SELECT version_num FROM alembic_version"))
                    == "0003"
                )
        finally:
            engine.dispose()
