"""Fictional reviewed-source fixtures only; no real venue or route claims."""

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

import pytest

from app.domain.feasibility import InvalidFeasibilityInput, RepairResult
from app.domain.feasibility_temporal import validate_temporal
from app.domain.feasibility_travel import validate_travel
from app.providers.reviewed_places import CatalogReview
from app.providers.reviewed_routes import RouteKey, RouteLookup
from app.providers.synthetic_activity_routes import estimate_synthetic_activity_route
from app.schemas.itinerary_proposals import ItineraryProposalModel
from app.services.destination_resolution import DestinationResolver
from app.services.feasibility import evaluate_snapshot
from app.services.reviewed_discovery import (
    ReviewedDiscovery,
    discover_reviewed_candidates,
)
from app.services.reviewed_evidence import (
    ReviewedEvidenceError,
    repair_reviewed_schedule,
    resolve_reviewed_evidence,
)
from app.services.synthetic_discovery import discover_synthetic_candidates
from app.services.synthetic_review import _save_policy
from tests.test_reviewed_discovery import catalog_fixture
from tests.test_reviewed_places import NOW, destination_fixture, provenance, source_row
from tests.test_reviewed_routes import estimate, grant, observation, routes
from tests.test_synthetic_discovery import snapshot_for


def setup_discovery(
    path: Path,
    days: int = 1,
) -> tuple[ReviewedDiscovery, CatalogReview, list[str]]:
    destination = destination_fixture()
    rows = [
        source_row(name, coordinates={"latitude": 1.5, "longitude": 1.51 + index / 100})
        for index, name in enumerate("abcde")
    ]
    rows[0]["cost"] = dict(
        amount_minor=0,
        currency="USD",
        basis="per_person",
        certainty="confirmed",
        provenance=provenance("free"),
    )
    rows[1]["cost"] = dict(
        amount_minor=300,
        currency="USD",
        basis="group",
        certainty="estimated",
        provenance=provenance("lunch", "application_estimate"),
    )
    rows[1]["visit_duration"] = dict(
        minutes=45, provenance=provenance("duration", "application_estimate")
    )
    rows[1]["hours"] = dict(
        provenance=provenance("windows"),
        days=[
            dict(
                date="2027-03-01",
                status="known",
                intervals=[dict(start_minute=540, end_minute=1140)],
            )
        ],
    )
    review = catalog_fixture(path, destination, *rows)
    snapshot = replace(
        snapshot_for(days),
        destination_label=destination.display_name,
        timezone=destination.timezone,
        budget_per_person_minor=1000,
    )
    discovery = discover_reviewed_candidates(
        snapshot,
        catalog_path=path,
        review=review,
        as_of=NOW,
        resolver=DestinationResolver((destination,)),
    )
    by_source = {
        item.place.source.identity.entity_id: item.place.candidate_id
        for item in discovery.shortlist
    }
    return discovery, review, [by_source[name] for name in "abcde"]


def proposal_for(*days: list[str]) -> ItineraryProposalModel:
    return ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": f"2027-03-0{index}",
                    "activities": [
                        dict(
                            candidate_id=key,
                            start_time=f"{9 + offset:02}:00",
                            end_time=f"{9 + offset:02}:40",
                        )
                        for offset, key in enumerate(keys)
                    ],
                }
                for index, keys in enumerate(days, start=1)
            ]
        }
    )


def test_only_chronological_same_day_legs_and_one_buffer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    discovery, review, ids = setup_discovery(tmp_path / "catalog", 2)
    a, b, c, d, e = ids
    keys: list[RouteKey] = [(a, b, "walking"), (b, c, "walking"), (d, e, "walking")]
    table = routes(
        tmp_path / "table", discovery.catalog, *(observation(k, 300) for k in keys)
    )
    calls: list[RouteKey] = []
    lookup = table.lookup

    def record(key: RouteKey, *, as_of: datetime) -> RouteLookup:
        calls.append(key)
        return lookup(key, as_of=as_of)

    monkeypatch.setattr(table, "lookup", record)
    proposal = proposal_for([a, b, c], [d, e])
    day = proposal.days[0]
    reversed_day = day.model_copy(
        update={"activities": tuple(reversed(day.activities))}
    )
    proposal = proposal.model_copy(update={"days": (reversed_day, proposal.days[1])})
    resolved = resolve_reviewed_evidence(
        proposal, discovery.snapshot, discovery, review=review, routes=table, as_of=NOW
    )
    assert calls == keys
    assert [leg.key for leg in resolved.legs] == keys
    snapshot = resolved.snapshot
    travel = validate_travel(snapshot, validate_temporal(snapshot))
    assert len(travel.legs) == 3
    assert all(
        leg.status == "satisfied" and leg.details.required_seconds == 1200
        for leg in travel.legs
    )
    facts = {item.candidate_id: item for item in snapshot.candidates}
    assert facts[a].cost.amount_minor == 0 and facts[a].cost.certainty == "confirmed"
    assert facts[b].estimated_duration_minutes == 45
    assert facts[b].cost.certainty == "estimated"
    assert (
        facts[c].cost.amount_minor is None
        and facts[c].estimated_duration_minutes is None
    )
    report = evaluate_snapshot(snapshot)
    assert report.scope == "reviewed_supported_constraints_v1"
    assert report.status == "UNVERIFIED" and report.budget.estimated_group_minor == 300
    assert report.budget.unknown_cost_count == 3
    assert {issue.code for issue in report.issues} >= {
        "HOURS_UNKNOWN",
        "COST_ESTIMATED",
        "COST_UNKNOWN",
    }
    assert not any(
        issue.code == "HOURS_UNKNOWN" and issue.candidate_ids == (b,)
        for issue in report.issues
    )
    assert any(policy.field == "walking_leg" for policy in resolved.policies)
    assert resolved.catalog_sha256 == review.source_sha256


def test_missing_or_reverse_only_is_not_waivable(tmp_path: Path) -> None:
    discovery, review, ids = setup_discovery(tmp_path / "catalog")
    a, b = ids[:2]
    table = routes(
        tmp_path / "table", discovery.catalog, observation((b, a, "walking"))
    )
    for source in (table, None):
        resolved = resolve_reviewed_evidence(
            proposal_for([a, b]),
            discovery.snapshot,
            discovery,
            review=review,
            routes=source,
            as_of=NOW,
        )
        assert not resolved.legs
        result = repair_reviewed_schedule(resolved)
        assert isinstance(result, RepairResult)
        assert any(i.code == "ROUTE_UNVERIFIED" for i in result.original_report.issues)
        assert _save_policy(result, preferences_applicable=False) == (False, False)


def test_engine_estimate_and_single_activity(tmp_path: Path) -> None:
    discovery, review, ids = setup_discovery(tmp_path / "catalog")
    a, b = ids[:2]
    single = resolve_reviewed_evidence(
        proposal_for([a]),
        discovery.snapshot,
        discovery,
        review=review,
        routes=None,
        as_of=NOW,
    )
    assert single.legs == ()
    assert not validate_travel(single.snapshot, validate_temporal(single.snapshot)).legs
    row = estimate() | {"origin_id": a, "destination_id": b}
    table = routes(tmp_path / "table", discovery.catalog, row)
    result = resolve_reviewed_evidence(
        proposal_for([a, b]),
        discovery.snapshot,
        discovery,
        review=review,
        routes=table,
        as_of=NOW,
    )
    assert result.legs[0].classification == "engine_estimate"
    repaired = repair_reviewed_schedule(result)
    assert isinstance(repaired, RepairResult)
    gap = next(
        i
        for i in repaired.original_report.issues
        if i.code == "INSUFFICIENT_TRAVEL_TIME"
    )
    assert gap.details.shortfall_seconds == 120
    assert repaired.final_report is not None
    assert repaired.final_report.status == "UNVERIFIED"
    assert not any(
        i.code == "INSUFFICIENT_TRAVEL_TIME" for i in repaired.final_report.issues
    )
    assert repaired.changes[0].shift_seconds == 120


def test_complete_reviewed_inputs_pass_at_exact_gap(tmp_path: Path) -> None:
    destination = destination_fixture()
    path = tmp_path / "catalog"
    rows = [
        source_row(
            key,
            coordinates={"latitude": 1.5, "longitude": longitude},
            cost=dict(
                amount_minor=250,
                currency="USD",
                basis="per_person",
                certainty="confirmed",
                provenance=provenance(key + "-price"),
            ),
            hours=dict(
                provenance=provenance(key + "-hours"),
                days=[
                    dict(
                        date="2027-03-01",
                        status="known",
                        intervals=[dict(start_minute=540, end_minute=1140)],
                    )
                ],
            ),
        )
        for key, longitude in (("a", 1.51), ("b", 1.52))
    ]
    review = catalog_fixture(path, destination, *rows)
    trip = replace(
        snapshot_for(1),
        destination_label=destination.display_name,
        timezone=destination.timezone,
        budget_per_person_minor=500,
    )
    discovery = discover_reviewed_candidates(
        trip,
        catalog_path=path,
        review=review,
        as_of=NOW,
        resolver=DestinationResolver((destination,)),
    )
    a, b = (item.place.candidate_id for item in discovery.shortlist)
    table = routes(
        tmp_path / "routes", discovery.catalog, observation((a, b, "walking"), 300)
    )
    evidence = resolve_reviewed_evidence(
        proposal_for([a, b]), trip, discovery, review=review, routes=table, as_of=NOW
    )
    report = evaluate_snapshot(evidence.snapshot)
    assert report.status == "FEASIBLE"
    assert report.budget.confirmed_group_minor == 1000
    assert not report.issues
    # Reordering stops cannot carry forward the old direction's evidence.
    changed = replace(evidence, proposal=proposal_for([b, a]))
    assert repair_reviewed_schedule(changed) == InvalidFeasibilityInput(
        "INVALID_EVIDENCE"
    )


def test_unknown_duplicate_wrong_date_and_model_facts_rejected(tmp_path: Path) -> None:
    discovery, review, ids = setup_discovery(tmp_path / "catalog")
    a, b = ids[:2]
    forged = proposal_for([a])
    activity = (
        forged.days[0]
        .activities[0]
        .model_copy(update={"duration_seconds": 1, "estimated_cost_minor": 0})
    )
    day = forged.days[0].model_copy(update={"activities": (activity,)})
    forged = forged.model_copy(update={"days": (day,)})
    for proposal in (
        proposal_for(["c_unknown01"]),
        proposal_for([a, a]),
        proposal_for([a], [b]),
        forged,
    ):
        with pytest.raises(ReviewedEvidenceError):
            resolve_reviewed_evidence(
                proposal,
                discovery.snapshot,
                discovery,
                review=review,
                routes=None,
                as_of=NOW,
            )


def test_wrong_direction_response_and_mixed_snapshot_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    discovery, review, ids = setup_discovery(tmp_path / "catalog")
    a, b = ids[:2]
    table = routes(
        tmp_path / "table",
        discovery.catalog,
        observation((a, b, "walking")),
        observation((b, a, "walking")),
    )
    proposal = proposal_for([a, b])
    resolved = resolve_reviewed_evidence(
        proposal, discovery.snapshot, discovery, review=review, routes=table, as_of=NOW
    )
    synthetic = estimate_synthetic_activity_route(
        "synthetic:loomhouse", "synthetic:clockward", "walking"
    )
    with pytest.raises(ValueError, match="Mixed feasibility"):
        replace(resolved.snapshot, routes=(synthetic,))
    with pytest.raises(ValueError, match="Mixed feasibility"):
        replace(resolved.snapshot, schema_version="1")
    reverse = table.lookup((b, a, "walking"), as_of=NOW)
    monkeypatch.setattr(table, "lookup", lambda key, *, as_of: reverse)
    with pytest.raises(ReviewedEvidenceError, match="directed"):
        resolve_reviewed_evidence(
            proposal,
            discovery.snapshot,
            discovery,
            review=review,
            routes=table,
            as_of=NOW,
        )


def test_catalog_binding_and_mixed_context(tmp_path: Path) -> None:
    discovery, review, ids = setup_discovery(tmp_path / "catalog")
    first = discovery.shortlist[0]
    forged = replace(first, place=discovery.shortlist[1].place)
    for invalid in (
        replace(discovery, shortlist=(forged,)),
        replace(discovery, shortlist=(first, first)),
        replace(discovery, destination_id="other-city"),
        replace(discovery, catalog_version="other-version"),
        replace(discovery, snapshot=replace(discovery.snapshot, base_version=99)),
        cast(ReviewedDiscovery, discover_synthetic_candidates(discovery.snapshot)),
    ):
        with pytest.raises(ReviewedEvidenceError):
            resolve_reviewed_evidence(
                proposal_for([ids[0]]),
                discovery.snapshot,
                invalid,
                review=review,
                routes=None,
                as_of=NOW,
            )


def test_expired_unauthorized_and_foreign_routes(tmp_path: Path) -> None:
    discovery, review, ids = setup_discovery(tmp_path / "catalog")
    a, b = ids[:2]
    row = observation((a, b, "walking"))
    expired = routes(
        tmp_path / "table",
        discovery.catalog,
        row,
        grants=(replace(grant(), fresh_until=NOW),),
    )
    other = routes(
        tmp_path / "other",
        discovery.catalog.model_copy(update={"catalog_version": "v2"}),
        row,
    )
    for table in (expired, other):
        with pytest.raises(ReviewedEvidenceError):
            resolve_reviewed_evidence(
                proposal_for([a, b]),
                discovery.snapshot,
                discovery,
                review=review,
                routes=table,
                as_of=NOW,
            )
    denied = review.model_copy(update={"grants": review.grants[:1]})
    for manifest, now in ((denied, NOW), (review, NOW + timedelta(days=32))):
        with pytest.raises(ReviewedEvidenceError):
            resolve_reviewed_evidence(
                proposal_for([a]),
                discovery.snapshot,
                discovery,
                review=manifest,
                routes=None,
                as_of=now,
            )
