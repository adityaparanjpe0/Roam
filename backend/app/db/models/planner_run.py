"""Owner-scoped operation ledger. Snapshots are normalized wire data only."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdentityMixin


def itinerary_provenance(column: str) -> str:
    """Shared storage envelope; synthetic v1 omitted provider and model."""
    return f"""
        (jsonb_typeof({column}) = 'object' AND (
            ({column} @> '{{"data_mode":"synthetic","model_mode":"mock"}}'::jsonb
             AND (NOT ({column} ? 'provider')
                  OR {column} @> '{{"provider":"mock"}}'::jsonb)
             AND (NOT ({column} ? 'model') OR {column} @> '{{"model": null}}'::jsonb))
            OR
            ({column}->>'data_mode' = 'reviewed'
             AND jsonb_typeof({column}->'destination_id') = 'string'
             AND length({column}->>'destination_id') BETWEEN 1 AND 64
             AND {column}->>'destination_id' ~ '^[a-z0-9]+([-_][a-z0-9]+)*$'
             AND jsonb_typeof({column}->'catalog_version') = 'string'
             AND length({column}->>'catalog_version') BETWEEN 1 AND 64
             AND {column}->>'catalog_version' ~ '^[A-Za-z0-9]+([._-][A-Za-z0-9]+)*$'
             AND jsonb_typeof({column}->'attribution') = 'string'
             AND {column}->>'attribution' ~ '\\S'
             AND (
                {column} @>
                    '{{"model_mode":"mock","provider":"mock","model": null}}'::jsonb
                OR {column} @> '{{"model_mode":"live","provider":"groq",
                                 "model":"openai/gpt-oss-20b"}}'::jsonb
             ))
        )) IS TRUE
    """


class PlannerRun(IdentityMixin, Base):
    __tablename__ = "planner_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["trip_id", "owner_id"],
            ["trips.id", "trips.owner_id"],
            name="fk_planner_runs_owned_trip",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "owner_id",
            "operation_kind",
            "idempotency_key",
            name="uq_planner_runs_owner_operation_key",
        ),
        UniqueConstraint("trip_id", "id", name="uq_planner_runs_trip_id"),
        Index(
            "uq_planner_runs_active_generation",
            "trip_id",
            unique=True,
            postgresql_where=text(
                "operation_kind = 'generate' AND status = 'in_progress'"
            ),
        ),
        CheckConstraint(
            "octet_length(request_hash) = 32",
            name="request_hash_length",
        ),
        CheckConstraint(
            "operation_kind IN ('generate', 'accept', 'manual_edit')",
            name="operation",
        ),
        CheckConstraint(
            "status IN ('in_progress', 'preview_ready', 'committed', 'rejected', "
            "'failed', 'expired') AND (status <> 'preview_ready' OR "
            "operation_kind = 'generate')",
            name="status",
        ),
        CheckConstraint(
            "base_version >= 1 AND (status = 'committed') = (committed_version IS "
            "NOT NULL) AND (committed_version IS NULL OR "
            "committed_version::bigint = base_version::bigint + 1)",
            name="versions",
        ),
        CheckConstraint(
            "(status = 'in_progress') = (completed_at IS NULL) AND (completed_at "
            "IS NULL OR completed_at >= created_at) AND (status NOT IN "
            "('in_progress','preview_ready') OR expires_at IS NOT NULL) AND "
            "(expires_at IS NULL OR expires_at > created_at)",
            name="lifecycle",
        ),
        CheckConstraint(
            "(status IN ('failed','rejected','expired')) = (error_code IS NOT "
            "NULL) AND (error_code IS NULL OR error_code ~ '^[A-Z][A-Z0-9_]*$')",
            name="error_code",
        ),
        CheckConstraint(
            "(status <> 'preview_ready' OR result_snapshot IS NOT NULL) AND "
            "(result_snapshot IS NULL OR (status IN "
            "('preview_ready','committed','expired') AND "
            f"({itinerary_provenance('result_snapshot')}) AND "
            "octet_length(result_snapshot::text) <= 1048576))",
            name="snapshot",
        ),
        CheckConstraint(
            "jsonb_typeof(metrics) = 'object' AND octet_length(metrics::text) <= 8192",
            name="metrics",
        ),
        CheckConstraint(
            """
            operation_kind <> 'manual_edit' OR (
                status = 'committed' AND NOT replace_existing
                AND expires_at IS NULL AND result_snapshot IS NULL
                AND metrics->>'command' IN (
                    'add_activity', 'edit_activity', 'move_activity',
                    'remove_activity', 'set_activity_lock'
                )
                AND metrics - 'command' = '{}'::jsonb
            ) IS TRUE
            """,
            name="manual_receipt",
        ),
    )

    trip_id: Mapped[UUID]
    owner_id: Mapped[UUID]
    operation_kind: Mapped[str] = mapped_column(String(16))
    idempotency_key: Mapped[UUID]
    request_hash: Mapped[bytes] = mapped_column(LargeBinary)
    base_version: Mapped[int]
    committed_version: Mapped[int | None]
    status: Mapped[str] = mapped_column(String(16))
    replace_existing: Mapped[bool] = mapped_column(server_default="false")
    result_snapshot: Mapped[dict[str, object] | None] = mapped_column(
        JSONB(none_as_null=True)
    )
    metrics: Mapped[dict[str, object]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
