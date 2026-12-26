"""Exercise reversible migrations on an independent, initially empty database."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from uuid import uuid4

import pytest
from alembic import command
from pydantic import SecretStr
from sqlalchemy import insert, inspect, select, text, update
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


@pytest.mark.parametrize("blocker", ["activity", "snapshot", "metadata"])
def test_reviewed_revision_round_trip_and_refusal(
    scratch_database: Callable[[], AbstractContextManager[URL]], blocker: str
) -> None:
    from sqlalchemy.orm import Session

    from tests.integration.test_planner_storage import (
        LIVE,
        NOW,
        PROVENANCE,
        SOURCE,
        new_trip,
        run_for,
    )

    with scratch_database() as url:
        engine = create_database_engine(
            DatabaseSettings(
                database_url=SecretStr(url.render_as_string(hide_password=False))
            )
        )
        try:
            with engine.connect() as connection:
                config = migration_config(connection)
                command.upgrade(config, "0003")
                with Session(connection, expire_on_commit=False) as db:
                    trip = new_trip(db)
                    run = run_for(trip)
                    run.status, run.completed_at, run.committed_version = (
                        "committed",
                        NOW,
                        2,
                    )
                    run.result_snapshot = PROVENANCE
                    db.add(run)
                    db.flush()
                    trip.version = 2
                    trip.accepted_generation_id, trip.itinerary_metadata = (
                        run.id,
                        PROVENANCE,
                    )
                    db.commit()
                day = uuid4()
                connection.execute(
                    text(
                        "INSERT INTO trip_days (id,trip_id,local_date) "
                        "VALUES (:day,:trip,'2027-01-01')"
                    ),
                    {"day": day, "trip": trip.id},
                )
                connection.execute(
                    text("""
                    INSERT INTO activities (id,trip_day_id,title,category,starts_at,
                        ends_at,origin,candidate_id,cost_basis,estimated_cost_minor,
                        cost_confidence,locked,sort_order)
                    VALUES (gen_random_uuid(),:day,'Fixture','culture',
                        '2027-01-01 09:00+00',
                        '2027-01-01 10:00+00','synthetic','c_00000001',
                        'group',0,'confirmed',true,0),
                        (gen_random_uuid(),:day,'Manual','culture',
                        '2027-01-01 11:00+00',
                        '2027-01-01 12:00+00','user_entered',NULL,NULL,0,'user',true,1)
                """),
                    {"day": day},
                )
                legacy = text("""
                    SELECT a.id,a.origin,a.locked,a.estimated_cost_minor,
                           a.cost_confidence,
                           a.candidate_id,t.version,t.accepted_generation_id,
                           t.itinerary_metadata,
                           r.id,r.result_snapshot,r.idempotency_key,r.status
                    FROM activities a JOIN trip_days d ON a.trip_day_id=d.id
                    JOIN trips t ON d.trip_id=t.id
                    JOIN planner_runs r ON r.id=t.accepted_generation_id
                    ORDER BY a.sort_order
                """)
                expected = connection.execute(legacy).all()
                assert len(expected) == 2
                connection.commit()
                for target in ("0004", "0003", "head"):
                    if target == "0003":
                        command.downgrade(config, target)
                    else:
                        command.upgrade(config, target)
                    assert connection.execute(legacy).all() == expected
                    columns = {
                        c["name"] for c in inspect(connection).get_columns("activities")
                    }
                    assert ("reviewed_source" in columns) == (target != "0003")
                    connection.commit()
                command.check(config)
                connection.commit()
                from app.db.models import Activity, PlannerRun, Trip

                if blocker == "activity":
                    connection.execute(
                        update(Activity)
                        .where(Activity.origin == "synthetic")
                        .values(origin="reviewed", reviewed_source=SOURCE)
                    )
                elif blocker == "snapshot":
                    connection.execute(update(PlannerRun).values(result_snapshot=LIVE))
                else:
                    connection.execute(update(Trip).values(itinerary_metadata=LIVE))
                before = connection.execute(legacy).all()
                connection.commit()
                with pytest.raises(RuntimeError, match="Refusing downgrade to 0003"):
                    command.downgrade(config, "0003")
                connection.rollback()
                assert (
                    connection.scalar(text("SELECT version_num FROM alembic_version"))
                    == "0005"
                )
                assert connection.execute(legacy).all() == before
                if blocker == "activity":
                    assert (
                        connection.scalar(
                            select(Activity.reviewed_source).where(
                                Activity.origin == "reviewed"
                            )
                        )
                        == SOURCE
                    )
        finally:
            engine.dispose()


@pytest.mark.parametrize(
    "blocker", ["cost_override", "manual_location", "receipt", "marker"]
)
def test_manual_revision_preserves_legacy_rows_and_guards_downgrade(
    scratch_database: Callable[[], AbstractContextManager[URL]], blocker: str
) -> None:
    from datetime import timedelta

    from sqlalchemy.orm import Session

    from tests.integration.test_planner_storage import (
        LEG,
        NOW,
        REVIEWED,
        SOURCE,
        manual_receipt,
        new_trip,
        run_for,
        stop_for,
    )

    with scratch_database() as url:
        engine = create_database_engine(
            DatabaseSettings(
                database_url=SecretStr(url.render_as_string(hide_password=False))
            )
        )
        try:
            with engine.connect() as connection:
                config = migration_config(connection)
                command.upgrade(config, "0004")
                with Session(connection, expire_on_commit=False) as db:
                    trip = new_trip(db)
                    synthetic = stop_for(trip)
                    reviewed = stop_for(trip, day=synthetic.day)
                    manual = stop_for(trip, day=synthetic.day)
                    reviewed.origin, reviewed.reviewed_source = "reviewed", SOURCE | LEG
                    reviewed.candidate_id = "c_00000002"
                    reviewed.travel_mode, reviewed.travel_seconds = "walking", 300
                    reviewed.travel_buffer_seconds = 900
                    reviewed.starts_at, reviewed.ends_at = (
                        synthetic.ends_at + timedelta(hours=1),
                        synthetic.ends_at + timedelta(hours=2),
                    )
                    manual.starts_at, manual.ends_at = (
                        reviewed.ends_at + timedelta(hours=1),
                        reviewed.ends_at + timedelta(hours=2),
                    )
                    manual.origin, manual.candidate_id, manual.cost_basis = (
                        "user_entered",
                        None,
                        None,
                    )
                    manual.estimated_cost_minor, manual.cost_confidence = 0, "user"
                    synthetic.locked = reviewed.locked = True
                    run = run_for(trip)
                    run.status, run.completed_at, run.committed_version = (
                        "committed",
                        NOW,
                        2,
                    )
                    run.result_snapshot = REVIEWED | {
                        "evidence_as_of": "2026-12-23T12:00:00Z"
                    }
                    db.add_all([synthetic, reviewed, manual, run])
                    db.flush()
                    trip.version, trip.accepted_generation_id = 2, run.id
                    trip.itinerary_metadata = REVIEWED | {
                        "activity_history": {
                            str(reviewed.id): {"hours_status": "verified"}
                        }
                    }
                    db.commit()
                snapshot = text("""
                    SELECT
                        (SELECT jsonb_agg(to_jsonb(a) ORDER BY a.id)
                         FROM activities a),
                        (SELECT jsonb_agg(to_jsonb(d) ORDER BY d.id)
                         FROM trip_days d),
                        (SELECT jsonb_agg(to_jsonb(t) ORDER BY t.id)
                         FROM trips t),
                        (SELECT jsonb_agg(to_jsonb(r) ORDER BY r.id)
                         FROM planner_runs r)
                """)
                before = connection.execute(snapshot).one()
                connection.commit()
                for target in ("0005", "0004", "0005"):
                    if target == "0004":
                        command.downgrade(config, target)
                    else:
                        command.upgrade(config, target)
                    assert connection.execute(snapshot).one() == before
                    connection.commit()
                with Session(connection) as db:
                    if blocker == "cost_override":
                        db.add(reviewed)
                        reviewed.estimated_cost_minor, reviewed.cost_confidence = (
                            0,
                            "user",
                        )
                    elif blocker == "manual_location":
                        db.add(manual)
                        manual.location_label = "Meet at the entrance"
                        manual.cost_basis = "group"
                    elif blocker == "receipt":
                        db.add(manual_receipt(trip))
                    else:
                        db.add(trip)
                        trip.itinerary_metadata = (trip.itinerary_metadata or {}) | {
                            "manually_edited": True
                        }
                    db.commit()
                edited = connection.execute(snapshot).one()
                connection.commit()
                with pytest.raises(RuntimeError, match="Refusing downgrade to 0004"):
                    command.downgrade(config, "0004")
                connection.rollback()
                assert (
                    connection.scalar(text("SELECT version_num FROM alembic_version"))
                    == "0005"
                )
                assert connection.execute(snapshot).one() == edited
        finally:
            engine.dispose()
