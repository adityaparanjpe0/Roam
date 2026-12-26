"""Expand saved itinerary storage without rewriting existing rows."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_PRIOR_COST = (
    "(estimated_cost_minor IS NULL AND cost_confidence = 'unknown') OR "
    "(estimated_cost_minor IS NOT NULL AND ((origin = 'user_entered' AND "
    "cost_confidence = 'user') OR (origin IN ('synthetic','reviewed') AND "
    "cost_confidence IN ('confirmed', 'estimated'))))"
)
_COST = (
    "(estimated_cost_minor IS NULL AND cost_confidence = 'unknown') OR "
    "(estimated_cost_minor IS NOT NULL AND (cost_confidence = 'user' "
    "OR (origin IN ('synthetic','reviewed') AND "
    "cost_confidence IN ('confirmed', 'estimated'))))"
)
_GENERATED_SOURCE = (
    "(origin IN ('synthetic','reviewed') AND candidate_id IS NOT NULL "
    "AND candidate_id ~ '^c_[a-z0-9]{8,24}$' AND cost_basis IS NOT NULL "
    "AND cost_basis IN "
    "('per_person','group') AND (location_label IS NULL OR "
    "length(btrim(location_label)) > 0))"
)
_PRIOR_SOURCE = (
    "(origin = 'user_entered' AND candidate_id IS NULL AND cost_basis IS "
    "NULL AND location_label IS NULL AND travel_seconds IS NULL) OR "
    + _GENERATED_SOURCE
)
_SOURCE = (
    "(origin = 'user_entered' AND candidate_id IS NULL "
    "AND (cost_basis IS NULL OR (estimated_cost_minor IS NOT NULL "
    "AND cost_basis IN ('per_person','group'))) "
    "AND (location_label IS NULL OR location_label ~ '\\S') "
    "AND travel_seconds IS NULL) OR " + _GENERATED_SOURCE
)
_MARKER = (
    "NOT (itinerary_metadata ? 'manually_edited') OR "
    "itinerary_metadata @> '{\"manually_edited\": true}'::jsonb"
)
_RECEIPT = """
    operation_kind <> 'manual_edit' OR (
        status = 'committed' AND NOT replace_existing
        AND expires_at IS NULL AND result_snapshot IS NULL
        AND metrics->>'command' IN (
            'add_activity', 'edit_activity', 'move_activity',
            'remove_activity', 'set_activity_lock'
        )
        AND metrics - 'command' = '{}'::jsonb
    ) IS TRUE
"""


def _replace(table: str, suffix: str, predicate: str) -> None:
    name = op.f(f"ck_{table}_{suffix}")
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, predicate)


def upgrade() -> None:
    op.execute("LOCK TABLE trips, planner_runs, activities IN ACCESS EXCLUSIVE MODE")
    _replace("activities", "cost_confidence", _COST)
    _replace("activities", "source", _SOURCE)
    _replace(
        "planner_runs",
        "operation",
        "operation_kind IN ('generate', 'accept', 'manual_edit')",
    )
    op.create_check_constraint(
        op.f("ck_planner_runs_manual_receipt"), "planner_runs", _RECEIPT
    )
    op.create_check_constraint(
        op.f("ck_trips_manual_itinerary_marker"), "trips", _MARKER
    )


def downgrade() -> None:
    op.execute("LOCK TABLE trips, planner_runs, activities IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(
        sa.text(f"""
            SELECT EXISTS (
                SELECT FROM activities
                WHERE (({_PRIOR_COST}) AND ({_PRIOR_SOURCE})) IS FALSE
            ) OR EXISTS (
                SELECT FROM planner_runs WHERE operation_kind = 'manual_edit'
            ) OR EXISTS (
                SELECT FROM trips WHERE itinerary_metadata ? 'manually_edited'
            )
        """)
    ):
        raise RuntimeError(
            "Refusing downgrade to 0004: manual itinerary records exist. "
            "Keep 0005 or restore a verified pre-upgrade backup."
        )
    op.drop_constraint(op.f("ck_trips_manual_itinerary_marker"), "trips", type_="check")
    op.drop_constraint(
        op.f("ck_planner_runs_manual_receipt"), "planner_runs", type_="check"
    )
    _replace("planner_runs", "operation", "operation_kind IN ('generate', 'accept')")
    _replace("activities", "source", _PRIOR_SOURCE)
    _replace("activities", "cost_confidence", _PRIOR_COST)
