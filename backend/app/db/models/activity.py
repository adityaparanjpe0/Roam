"""User-entered and synthetic stops; incoming travel belongs to the destination."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String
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
            "origin IN ('user_entered', 'synthetic')",
            name="origin",
        ),
        CheckConstraint(
            "(estimated_cost_minor IS NULL AND cost_confidence = 'unknown') OR "
            "(estimated_cost_minor IS NOT NULL AND ((origin = 'user_entered' AND "
            "cost_confidence = 'user') OR (origin = 'synthetic' AND "
            "cost_confidence IN ('confirmed', 'estimated'))))",
            name="cost_confidence",
        ),
        CheckConstraint(
            "(origin = 'user_entered' AND candidate_id IS NULL AND cost_basis IS "
            "NULL AND location_label IS NULL AND travel_seconds IS NULL) OR "
            "(origin = 'synthetic' AND candidate_id IS NOT NULL AND candidate_id "
            "~ '^c_[a-z0-9]{8,24}$' AND cost_basis IS NOT NULL AND cost_basis IN "
            "('per_person','group') AND (location_label IS NULL OR "
            "length(btrim(location_label)) > 0))",
            name="source",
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
