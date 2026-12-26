"""Allow bounded reviewed itinerary provenance without rewriting legacy rows."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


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


REVIEWED_SOURCE = """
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
            - ARRAY['origin','source_id','entity_id','version'] = '{}'::jsonb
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
"""


def _replace_checks(reviewed: bool) -> None:
    generated = (
        "origin IN ('synthetic','reviewed')" if reviewed else "origin = 'synthetic'"
    )
    origins = (
        "'user_entered', 'synthetic', 'reviewed'"
        if reviewed
        else "'user_entered', 'synthetic'"
    )
    legacy = """{column} @> '{{"data_mode":"synthetic","model_mode":"mock"}}'::jsonb"""
    trip = (
        itinerary_provenance("itinerary_metadata")
        if reviewed
        else legacy.format(column="itinerary_metadata")
    )
    run = (
        itinerary_provenance("result_snapshot")
        if reviewed
        else legacy.format(column="result_snapshot")
    )
    checks = (
        (
            "trips",
            "itinerary",
            "(accepted_generation_id IS NULL) = (itinerary_metadata IS NULL) AND "
            f"(itinerary_metadata IS NULL OR (({trip}) AND "
            "octet_length(itinerary_metadata::text) <= 524288))",
        ),
        (
            "planner_runs",
            "snapshot",
            "(status <> 'preview_ready' OR result_snapshot IS NOT NULL) AND "
            "(result_snapshot IS NULL OR (status IN "
            "('preview_ready','committed','expired') "
            f"AND ({run}) AND octet_length(result_snapshot::text) <= 1048576))",
        ),
        ("activities", "origin", f"origin IN ({origins})"),
        (
            "activities",
            "cost_confidence",
            "(estimated_cost_minor IS NULL AND cost_confidence = 'unknown') OR "
            "(estimated_cost_minor IS NOT NULL AND ((origin = 'user_entered' AND "
            f"cost_confidence = 'user') OR ({generated} AND "
            "cost_confidence IN ('confirmed', 'estimated'))))",
        ),
        (
            "activities",
            "source",
            "(origin = 'user_entered' AND candidate_id IS NULL AND cost_basis IS "
            "NULL AND location_label IS NULL AND travel_seconds IS NULL) OR "
            f"({generated} AND candidate_id IS NOT NULL "
            "AND candidate_id ~ '^c_[a-z0-9]{8,24}$' AND cost_basis IS NOT NULL "
            "AND cost_basis IN "
            "('per_person','group') AND (location_label IS NULL OR "
            "length(btrim(location_label)) > 0))",
        ),
    )
    for table, suffix, predicate in checks:
        name = op.f(f"ck_{table}_{suffix}")
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, predicate)


def upgrade() -> None:
    op.execute("LOCK TABLE trips, planner_runs, activities IN ACCESS EXCLUSIVE MODE")
    op.add_column("activities", sa.Column("reviewed_source", JSONB(), nullable=True))
    _replace_checks(True)
    op.create_check_constraint(
        op.f("ck_activities_reviewed_source"), "activities", REVIEWED_SOURCE
    )


def downgrade() -> None:
    # Fence concurrent inserts before preflight; no DDL until all three pass.
    op.execute("LOCK TABLE trips, planner_runs, activities IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(
        sa.text("""
        SELECT EXISTS (SELECT FROM activities WHERE origin = 'reviewed'
                       OR reviewed_source IS NOT NULL)
            OR EXISTS (SELECT FROM planner_runs
                       WHERE result_snapshot->>'data_mode' = 'reviewed')
            OR EXISTS (SELECT FROM trips
                       WHERE itinerary_metadata->>'data_mode' = 'reviewed')
    """)
    ):
        raise RuntimeError(
            "Refusing downgrade to 0003: reviewed itinerary records exist. "
            "Keep 0004 or restore a verified pre-upgrade backup."
        )
    op.drop_constraint(
        op.f("ck_activities_reviewed_source"), "activities", type_="check"
    )
    _replace_checks(False)
    op.drop_column("activities", "reviewed_source")
