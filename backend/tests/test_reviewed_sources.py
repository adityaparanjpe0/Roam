import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.domain.reviewed_sources import (
    EvidenceUse,
    ReviewedField,
    ReviewedProvenance,
    ReviewedUsePolicy,
    SourceAttribution,
    require_reviewed_use,
)
from app.schemas.feasibility import CostFactInput, FeasibilityEvidence
from app.schemas.itinerary_proposals import CandidateContext
from app.schemas.reviewed_sources import ReviewedCostInput, ReviewedProvenanceInput

OBSERVED = datetime(2026, 12, 20, 14, tzinfo=UTC)
EXPIRY = OBSERVED + timedelta(days=1)
NOTICE = SourceAttribution("Example contributor", "example review record")


def raw_source(**changes: object) -> dict[str, object]:
    return {
        "origin": "original_observation",
        "source_id": "example-observations",
        "entity_id": "museum-01",
        "version": "2026-12-20.v1",
        "observed_at": "2026-12-20T09:00:00-05:00",
        **changes,
    }


def parse_source(**changes: object) -> ReviewedProvenance:
    return ReviewedProvenanceInput.model_validate_json(
        json.dumps(raw_source(**changes))
    ).to_domain()


def parse_cost(
    amount_minor: object, certainty: str, provenance: dict[str, object] | None
) -> ReviewedCostInput:
    return ReviewedCostInput.model_validate_json(
        json.dumps(
            dict(
                amount_minor=amount_minor,
                currency="USD",
                basis="per_person",
                certainty=certainty,
                provenance=provenance,
            )
        )
    )


def test_identity_is_stable_and_observation_is_normalized() -> None:
    first = parse_source(origin="wikidata", source_id="wikidata", entity_id="Q42")
    second = replace(first, version="v2")
    assert first.identity == second.identity
    assert first != second
    assert first.observed_at == OBSERVED
    assert first.observed_at.tzinfo is UTC


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("origin", "google"),
        ("origin", "synthetic"),
        ("source_id", ""),
        ("source_id", "maps/path"),
        ("source_id", "a" * 65),
        ("entity_id", 42),
        ("entity_id", "venue\n"),
        ("entity_id", "../venue"),
        ("version", "-v1"),
        ("version", "v1/v2"),
        ("version", 1),
        ("observed_at", 1_766_245_600),
        ("observed_at", "2026-12-20"),
        ("observed_at", "2026-12-20T09:00:00"),
        ("observed_at", "2026-02-30T09:00:00Z"),
        ("observed_at", "0001-01-01T00:00:00+01:00"),
        ("unexpected", True),
        ("permissions", ["persist", "inference"]),
        ("fresh_until", "2099-01-01T00:00:00Z"),
    ],
)
def test_rejects_invalid_or_self_authorizing_input(field: str, bad: object) -> None:
    with pytest.raises(ValidationError):
        parse_source(**{field: bad})


@pytest.mark.parametrize("field", tuple(raw_source()))
def test_requires_all_provenance_fields(field: str) -> None:
    record = raw_source()
    del record[field]
    with pytest.raises(ValidationError, match="Field required"):
        ReviewedProvenanceInput.model_validate_json(json.dumps(record))


def test_wikidata_requires_a_qid() -> None:
    with pytest.raises(ValidationError, match="require a QID"):
        parse_source(origin="wikidata")


def test_permissions_are_per_record_revision_field_and_use() -> None:
    record = parse_source()
    grant = ReviewedUsePolicy(record, "cost", NOTICE, frozenset({"planning"}), EXPIRY)
    require_reviewed_use(record, "cost", "planning", policy=grant, as_of=OBSERVED)
    rejected: list[
        tuple[ReviewedProvenance, ReviewedField, EvidenceUse, ReviewedUsePolicy | None]
    ] = [
        (record, "cost", "planning", None),
        (record, "cost", "planning", replace(grant, uses=frozenset())),
        (record, "cost", "inference", grant),
        (record, "hours", "planning", grant),
        (replace(record, version="v2"), "cost", "planning", grant),
        (parse_source(entity_id="other"), "cost", "planning", grant),
        (parse_source(source_id="other"), "cost", "planning", grant),
        (parse_source(observed_at="2026-12-19T14:00:00Z"), "cost", "planning", grant),
    ]
    for evidence, field, use, policy in rejected:
        with pytest.raises(PermissionError):
            require_reviewed_use(evidence, field, use, policy=policy, as_of=OBSERVED)


def test_explicit_inference_and_historical_export_grants() -> None:
    record = parse_source(origin="wikidata", source_id="wikidata", entity_id="Q42")
    grant = ReviewedUsePolicy(
        record,
        "label",
        NOTICE,
        frozenset({"inference", "persist", "export"}),
        EXPIRY,
    )
    require_reviewed_use(record, "label", "inference", policy=grant, as_of=OBSERVED)
    require_reviewed_use(
        record, "label", "export", policy=grant, as_of=EXPIRY, historical=True
    )


def test_freshness_and_historical_retrieval_have_separate_boundaries() -> None:
    record = parse_source()
    grant = ReviewedUsePolicy(
        record, "cost", NOTICE, frozenset({"planning", "display", "persist"}), EXPIRY
    )
    tick = timedelta(microseconds=1)
    for now in (OBSERVED, EXPIRY - tick):
        require_reviewed_use(record, "cost", "planning", policy=grant, as_of=now)
    for now in (OBSERVED - tick, EXPIRY, EXPIRY + tick):
        with pytest.raises(PermissionError):
            require_reviewed_use(record, "cost", "planning", policy=grant, as_of=now)
    require_reviewed_use(
        record, "cost", "display", policy=grant, as_of=EXPIRY, historical=True
    )
    for use in ("planning", "export"):
        with pytest.raises(PermissionError):
            require_reviewed_use(
                record, "cost", use, policy=grant, as_of=EXPIRY, historical=True
            )
    with pytest.raises(PermissionError):
        require_reviewed_use(
            record,
            "cost",
            "display",
            policy=replace(grant, uses=frozenset({"display"})),
            as_of=EXPIRY,
            historical=True,
        )
    with pytest.raises(PermissionError, match="not fresh"):
        require_reviewed_use(
            record,
            "cost",
            "planning",
            policy=replace(grant, fresh_until=None),
            as_of=OBSERVED,
        )
    with pytest.raises(ValueError, match="aware timestamp"):
        require_reviewed_use(
            record,
            "cost",
            "planning",
            policy=grant,
            as_of=OBSERVED.replace(tzinfo=None),
        )


def test_invalid_server_grants_cannot_be_constructed() -> None:
    record = parse_source()
    with pytest.raises(ValueError, match="license reference"):
        SourceAttribution("Example contributor", " ")
    with pytest.raises(ValueError, match="follow observation"):
        ReviewedUsePolicy(record, "cost", NOTICE, fresh_until=OBSERVED)
    with pytest.raises(ValueError, match="aware timestamp"):
        ReviewedUsePolicy(
            record, "cost", NOTICE, fresh_until=EXPIRY.replace(tzinfo=None)
        )
    cases: tuple[tuple[ReviewedProvenance, ReviewedField], ...] = (
        (record, "walking_leg"),
        (parse_source(origin="osm"), "label"),
    )
    for evidence, field in cases:
        with pytest.raises(ValueError, match="must remain local"):
            ReviewedUsePolicy(evidence, field, NOTICE, frozenset({"inference"}), EXPIRY)


def test_known_zero_unknown_and_estimated_remain_distinct() -> None:
    zero = parse_cost(0, "confirmed", raw_source()).to_domain()
    unknown = parse_cost(None, "unknown", None).to_domain()
    estimate = parse_cost(
        1200, "estimated", raw_source(origin="application_estimate")
    ).to_domain()
    assert (zero.amount_minor, zero.certainty) == (0, "confirmed")
    assert (unknown.amount_minor, unknown.provenance) == (None, None)
    assert (estimate.amount_minor, estimate.certainty) == (1200, "estimated")


@pytest.mark.parametrize(
    ("amount", "certainty", "source"),
    [
        (0, "unknown", None),
        (None, "unknown", raw_source()),
        (None, "confirmed", raw_source()),
        (0, "confirmed", None),
        (0, "confirmed", raw_source(origin="application_estimate")),
        (1200, "estimated", raw_source()),
        (True, "confirmed", raw_source()),
        (-1, "confirmed", raw_source()),
    ],
)
def test_rejects_contradictory_costs(
    amount: object, certainty: str, source: dict[str, object] | None
) -> None:
    with pytest.raises(ValidationError):
        parse_cost(amount, certainty, source)


def test_reviewed_inputs_do_not_widen_synthetic_contracts() -> None:
    assert FeasibilityEvidence().source == "synthetic"
    with pytest.raises(ValidationError):
        FeasibilityEvidence.model_validate({"source": "reviewed"})
    with pytest.raises(ValidationError):
        CostFactInput.model_validate(
            dict(
                amount_minor=0,
                currency="USD",
                basis="per_person",
                certainty="confirmed",
                source="original_observation",
            )
        )
    candidate = dict(
        candidate_id="c_example00",
        label="Example",
        category="culture",
        estimated_duration_minutes=None,
        estimated_cost_minor=None,
        cost_source="unknown",
        availability="unknown",
        data_source="synthetic",
    )
    assert CandidateContext.model_validate(candidate).data_source == "synthetic"
    with pytest.raises(ValidationError):
        CandidateContext.model_validate(candidate | {"data_source": "reviewed"})
