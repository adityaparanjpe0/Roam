"""User-entered, synthetic and reviewed stops; travel belongs to the destination."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import AuditMixin, Base, IdentityMixin

if TYPE_CHECKING:
    from app.db.models.trip_day import TripDay


class Activity(IdentityMixin, AuditMixin, Base):
    __tablename__ = "activities"
    __table_args__ = (
        CheckConstraint("length(btrim(title)) > 0", name="title_nonempty"),
        CheckConstraint("starts_at < ends_at", name="time_range"),
        CheckConstraint("sort_order >= 0", name="sort_order_nonnegative"),
        CheckConstraint("estimated_cost_minor >= 0", name="cost_nonnegative"),
        CheckConstraint(
            "origin IN ('user_entered', 'synthetic', 'reviewed')",
            name="origin",
        ),
        CheckConstraint(
            "(estimated_cost_minor IS NULL AND cost_confidence = 'unknown') OR "
            "(estimated_cost_minor IS NOT NULL AND (cost_confidence = 'user' "
            "OR (origin IN ('synthetic','reviewed') AND "
            "cost_confidence IN ('confirmed', 'estimated'))))",
            name="cost_confidence",
        ),
        CheckConstraint(
            "(origin = 'user_entered' AND candidate_id IS NULL "
            "AND (cost_basis IS NULL OR (estimated_cost_minor IS NOT NULL "
            "AND cost_basis IN ('per_person','group'))) "
            "AND (location_label IS NULL OR location_label ~ '\\S') "
            "AND travel_seconds IS NULL) OR "
            "(origin IN ('synthetic','reviewed') AND candidate_id IS NOT NULL "
            "AND candidate_id ~ '^c_[a-z0-9]{8,24}$' AND cost_basis IS NOT NULL "
            "AND cost_basis IN "
            "('per_person','group') AND (location_label IS NULL OR "
            "length(btrim(location_label)) > 0))",
            name="source",
        ),
        CheckConstraint(
            """
            CASE WHEN origin <> 'reviewed' THEN reviewed_source IS NULL
            WHEN jsonb_typeof(reviewed_source) IS DISTINCT FROM 'object' THEN false
            ELSE (
                jsonb_typeof(reviewed_source) = 'object'
                AND octet_length(reviewed_source::text) <= 4096
                AND reviewed_source->>'origin' IN ('wikidata','original_observation')
                AND jsonb_typeof(reviewed_source->'source_id') = 'string'
                AND length(reviewed_source->>'source_id') BETWEEN 1 AND 64
                AND reviewed_source->>'source_id' ~ '^[a-z0-9]+([-_][a-z0-9]+)*$'
                AND jsonb_typeof(reviewed_source->'entity_id') = 'string'
                AND length(reviewed_source->>'entity_id') BETWEEN 1 AND 96
                AND reviewed_source->>'entity_id'
                    ~ '^[A-Za-z0-9]+([._:-][A-Za-z0-9]+)*$'
                AND (reviewed_source->>'origin' <> 'wikidata'
                     OR reviewed_source->>'entity_id' ~ '^Q[1-9][0-9]*$')
                AND jsonb_typeof(reviewed_source->'version') = 'string'
                AND length(reviewed_source->>'version') BETWEEN 1 AND 64
                AND reviewed_source->>'version' ~ '^[A-Za-z0-9]+([._-][A-Za-z0-9]+)*$'
                AND CASE WHEN travel_seconds IS NULL THEN
                    reviewed_source
                        - ARRAY['origin','source_id','entity_id','version']
                        = '{}'::jsonb
                ELSE
                    travel_mode = 'walking' AND travel_seconds > 0
                    AND reviewed_source->>'travel_classification'
                        IN ('observed','engine_estimate')
                    AND jsonb_typeof(reviewed_source->'travel_version') = 'string'
                    AND length(reviewed_source->>'travel_version') BETWEEN 1 AND 64
                    AND reviewed_source->>'travel_version'
                        ~ '^[A-Za-z0-9]+([._-][A-Za-z0-9]+)*$'
                    AND reviewed_source
                        - ARRAY['origin','source_id','entity_id','version',
                        'travel_classification','travel_version'] = '{}'::jsonb
                END
            ) IS TRUE END
            """,
            name="reviewed_source",
        ),
        CheckConstraint(
            "(travel_seconds IS NULL AND travel_mode IS NULL AND "
            "travel_buffer_seconds IS NULL) OR (travel_seconds IS NOT NULL AND "
            "travel_seconds BETWEEN 0 AND 604800 AND travel_mode IS NOT NULL AND "
            "travel_mode IN ('walking','driving') AND travel_buffer_seconds IS "
            "NOT NULL AND travel_buffer_seconds BETWEEN 0 AND 86400)",
            name="travel",
        ),
        CheckConstraint(
            "category IN ('sightseeing', 'food', 'culture', 'outdoors', "
            "'shopping', 'other')",
            name="category",
        ),
        Index(
            "ix_activities_day_start_order", "trip_day_id", "starts_at", "sort_order"
        ),
    )

    trip_day_id: Mapped[UUID] = mapped_column(
        ForeignKey("trip_days.id", ondelete="CASCADE")
    )
    origin: Mapped[str] = mapped_column(String(24), server_default="user_entered")
    candidate_id: Mapped[str | None] = mapped_column(String(26))
    reviewed_source: Mapped[dict[str, object] | None] = mapped_column(
        JSONB(none_as_null=True)
    )
    location_label: Mapped[str | None] = mapped_column(String(200))
    cost_basis: Mapped[str | None] = mapped_column(String(16))
    travel_mode: Mapped[str | None] = mapped_column(String(16))
    travel_seconds: Mapped[int | None]
    travel_buffer_seconds: Mapped[int | None]
    title: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(24))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sort_order: Mapped[int] = mapped_column(server_default="0")
    estimated_cost_minor: Mapped[int | None] = mapped_column(BigInteger)
    cost_confidence: Mapped[str] = mapped_column(String(24), server_default="unknown")
    notes: Mapped[str | None] = mapped_column(String(2000))
    locked: Mapped[bool] = mapped_column(server_default="false")
    day: Mapped["TripDay"] = relationship(back_populates="activities")
