"""Preserve legacy activities and add isolated synthetic planner storage."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint("uq_trips_id_owner", "trips", ["id", "owner_id"])
    op.create_table(
        "planner_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("trip_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("operation_kind", sa.String(16), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("request_hash", sa.LargeBinary(), nullable=False),
        sa.Column("base_version", sa.Integer(), nullable=False),
        sa.Column("committed_version", sa.Integer()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "replace_existing", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column("result_snapshot", postgresql.JSONB()),
        sa.Column(
            "metrics",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("error_code", sa.String(64)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["trip_id", "owner_id"],
            ["trips.id", "trips.owner_id"],
            name="fk_planner_runs_owned_trip",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "owner_id",
            "operation_kind",
            "idempotency_key",
            name="uq_planner_runs_owner_operation_key",
        ),
        sa.UniqueConstraint("trip_id", "id", name="uq_planner_runs_trip_id"),
        sa.CheckConstraint(
            "octet_length(request_hash) = 32",
            name=op.f("ck_planner_runs_request_hash_length"),
        ),
        sa.CheckConstraint(
            "operation_kind IN ('generate', 'accept')",
            name=op.f("ck_planner_runs_operation"),
        ),
        sa.CheckConstraint(
            "status IN ('in_progress', 'preview_ready', 'committed', 'rejected', "
            "'failed', 'expired') AND (status <> 'preview_ready' OR "
            "operation_kind = 'generate')",
            name=op.f("ck_planner_runs_status"),
        ),
        sa.CheckConstraint(
            "base_version >= 1 AND (status = 'committed') = (committed_version IS "
            "NOT NULL) AND (committed_version IS NULL OR "
            "committed_version::bigint = base_version::bigint + 1)",
            name=op.f("ck_planner_runs_versions"),
        ),
        sa.CheckConstraint(
            "(status = 'in_progress') = (completed_at IS NULL) AND (completed_at "
            "IS NULL OR completed_at >= created_at) AND (status NOT IN "
            "('in_progress','preview_ready') OR expires_at IS NOT NULL) AND "
            "(expires_at IS NULL OR expires_at > created_at)",
            name=op.f("ck_planner_runs_lifecycle"),
        ),
        sa.CheckConstraint(
            "(status IN ('failed','rejected','expired')) = (error_code IS NOT "
            "NULL) AND (error_code IS NULL OR error_code ~ '^[A-Z][A-Z0-9_]*$')",
            name=op.f("ck_planner_runs_error_code"),
        ),
        sa.CheckConstraint(
            "(status <> 'preview_ready' OR result_snapshot IS NOT NULL) AND "
            "(result_snapshot IS NULL OR (status IN "
            "('preview_ready','committed','expired') AND result_snapshot @> "
            '\'{"data_mode":"synthetic","model_mode":"mock"}\'::jsonb AND '
            "octet_length(result_snapshot::text) <= 1048576))",
            name=op.f("ck_planner_runs_snapshot"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(metrics) = 'object' AND octet_length(metrics::text) <= 8192",
            name=op.f("ck_planner_runs_metrics"),
        ),
    )
    op.create_index(
        "uq_planner_runs_active_generation",
        "planner_runs",
        ["trip_id"],
        unique=True,
        postgresql_where=sa.text(
            "operation_kind = 'generate' AND status = 'in_progress'"
        ),
    )
    op.add_column("trips", sa.Column("accepted_generation_id", sa.Uuid()))
    op.add_column("trips", sa.Column("itinerary_metadata", postgresql.JSONB()))
    op.create_foreign_key(
        "fk_trips_accepted_generation",
        "trips",
        "planner_runs",
        ["id", "accepted_generation_id"],
        ["trip_id", "id"],
    )
    op.create_check_constraint(
        op.f("ck_trips_itinerary"),
        "trips",
        "(accepted_generation_id IS NULL) = (itinerary_metadata IS NULL) AND "
        "(itinerary_metadata IS NULL OR (itinerary_metadata @> "
        '\'{"data_mode":"synthetic","model_mode":"mock"}\'::jsonb AND '
        "octet_length(itinerary_metadata::text) <= 524288))",
    )

    op.add_column("activities", sa.Column("candidate_id", sa.String(26)))
    op.add_column("activities", sa.Column("location_label", sa.String(200)))
    op.add_column("activities", sa.Column("cost_basis", sa.String(16)))
    op.add_column("activities", sa.Column("travel_mode", sa.String(16)))
    op.add_column("activities", sa.Column("travel_seconds", sa.Integer()))
    op.add_column("activities", sa.Column("travel_buffer_seconds", sa.Integer()))
    op.drop_constraint(op.f("ck_activities_origin"), "activities", type_="check")
    op.drop_constraint(
        op.f("ck_activities_cost_confidence"), "activities", type_="check"
    )
    op.create_check_constraint(
        op.f("ck_activities_origin"),
        "activities",
        "origin IN ('user_entered', 'synthetic')",
    )
    op.create_check_constraint(
        op.f("ck_activities_cost_confidence"),
        "activities",
        "(estimated_cost_minor IS NULL AND cost_confidence = 'unknown') OR "
        "(estimated_cost_minor IS NOT NULL AND ((origin = 'user_entered' AND "
        "cost_confidence = 'user') OR (origin = 'synthetic' AND "
        "cost_confidence IN ('confirmed', 'estimated'))))",
    )
    op.create_check_constraint(
        op.f("ck_activities_source"),
        "activities",
        "(origin = 'user_entered' AND candidate_id IS NULL AND cost_basis IS "
        "NULL AND location_label IS NULL AND travel_seconds IS NULL) OR "
        "(origin = 'synthetic' AND candidate_id IS NOT NULL AND candidate_id "
        "~ '^c_[a-z0-9]{8,24}$' AND cost_basis IS NOT NULL AND cost_basis IN "
        "('per_person','group') AND (location_label IS NULL OR "
        "length(btrim(location_label)) > 0))",
    )
    op.create_check_constraint(
        op.f("ck_activities_travel"),
        "activities",
        "(travel_seconds IS NULL AND travel_mode IS NULL AND "
        "travel_buffer_seconds IS NULL) OR (travel_seconds IS NOT NULL AND "
        "travel_seconds BETWEEN 0 AND 604800 AND travel_mode IS NOT NULL AND "
        "travel_mode IN ('walking','driving') AND travel_buffer_seconds IS "
        "NOT NULL AND travel_buffer_seconds BETWEEN 0 AND 86400)",
    )


def downgrade() -> None:
    # Prevent a concurrent insert between the safety check and the first DROP.
    op.execute("LOCK TABLE trips, planner_runs, activities IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT FROM planner_runs) OR "
            "EXISTS (SELECT FROM activities WHERE origin <> 'user_entered')"
        )
    ):
        raise RuntimeError("Refusing to discard planner runs or synthetic activities")

    for name in ("travel", "source", "cost_confidence", "origin"):
        op.drop_constraint(op.f(f"ck_activities_{name}"), "activities", type_="check")
    for column in (
        "travel_buffer_seconds",
        "travel_seconds",
        "travel_mode",
        "cost_basis",
        "location_label",
        "candidate_id",
    ):
        op.drop_column("activities", column)
    op.create_check_constraint(
        op.f("ck_activities_origin"), "activities", "origin = 'user_entered'"
    )
    op.create_check_constraint(
        op.f("ck_activities_cost_confidence"),
        "activities",
        "(estimated_cost_minor IS NULL AND cost_confidence = 'unknown') OR "
        "(estimated_cost_minor IS NOT NULL AND cost_confidence = 'user')",
    )
    op.drop_constraint("fk_trips_accepted_generation", "trips", type_="foreignkey")
    op.drop_constraint(op.f("ck_trips_itinerary"), "trips", type_="check")
    op.drop_column("trips", "itinerary_metadata")
    op.drop_column("trips", "accepted_generation_id")
    op.drop_table("planner_runs")
    op.drop_constraint("uq_trips_id_owner", "trips", type_="unique")
