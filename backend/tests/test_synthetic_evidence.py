from dataclasses import replace
from datetime import date, timedelta
from typing import Never

import httpx
import pytest
from sqlalchemy.orm import Session

from app.domain.feasibility import FeasibilitySnapshot
from app.domain.routing import RouteEstimate, TravelMode
from app.providers.synthetic_activity_routes import estimate_synthetic_activity_route
from app.schemas.itinerary_proposals import ItineraryProposalModel
from app.services import synthetic_evidence
from app.services.feasibility import prepare_feasibility
from app.services.synthetic_evidence import (
    SyntheticEvidenceError,
    resolve_synthetic_evidence,
)
from app.services.synthetic_proposals import (
    SyntheticProposal,
    generate_synthetic_proposal,
)
from tests.test_synthetic_discovery import snapshot_for


@pytest.fixture(autouse=True)
def offline_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("LLM_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("ROUTING_MODE", "google_demo")

    def unexpected_io(*args: object, **kwargs: object) -> Never:
        pytest.fail("Synthetic evidence must not open a transaction or send HTTP")

    monkeypatch.setattr(httpx.Client, "send", unexpected_io)
    monkeypatch.setattr(Session, "begin", unexpected_io)


def with_proposal(
    generated: SyntheticProposal, proposal: ItineraryProposalModel
) -> SyntheticProposal:
    outcome = generated.generation
    return replace(
        generated,
        generation=replace(
            outcome, result=outcome.result.model_copy(update={"proposal": proposal})
        ),
    )


def test_evidence_for_shuffled_multi_day_proposal_preserves_order_and_unknowns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, str, TravelMode]] = []

    def estimate(origin: str, destination: str, mode: TravelMode) -> RouteEstimate:
        calls.append((origin, destination, mode))
        return estimate_synthetic_activity_route(origin, destination, mode)

    monkeypatch.setattr(
        synthetic_evidence, "estimate_synthetic_activity_route", estimate
    )
    start = date(2027, 3, 14)  # DST transition in the snapshot's IANA timezone.
    generated = generate_synthetic_proposal(
        replace(snapshot_for(2), start_date=start, end_date=start + timedelta(days=1))
    )
    proposal = generated.generation.result.proposal
    reordered = proposal.model_copy(
        update={
            "days": tuple(
                day.model_copy(update={"activities": day.activities[::-1]})
                for day in proposal.days
            )
        }
    )
    evidence = resolve_synthetic_evidence(with_proposal(generated, reordered))
    assert [cost.candidate_id for cost in evidence.candidates[:4]] == [
        "c_loomhouse",
        "c_clockward",
        "c_glazevault",
        "c_quillarchive",
    ]
    assert calls == [
        ("synthetic:loomhouse", "synthetic:clockward", "walking"),
        ("synthetic:clockward", "synthetic:glazevault", "walking"),
        ("synthetic:glazevault", "synthetic:quillarchive", "walking"),
        ("synthetic:glassleaf", "synthetic:saffronink", "walking"),
        ("synthetic:saffronink", "synthetic:minnowpress", "walking"),
        ("synthetic:minnowpress", "synthetic:copperbake", "walking"),
    ]
    assert [route.duration_seconds for route in evidence.routes] == [
        240,
        330,
        420,
        None,
        None,
        None,
    ]
    assert all(
        route.status == "unavailable" and route.distance_meters is None
        for route in evidence.routes[3:]
    )
    assert all(
        route.provider == route.mode == "mock" and route.observed_at is None
        for route in evidence.routes
    )
    assert evidence.source == "synthetic"
    first, second, third, fourth = evidence.candidates[:4]
    assert first.cost is not None and first.cost.amount_minor == 1200
    assert (
        first.cost.currency,
        first.cost.basis,
        first.cost.certainty,
        first.cost.source,
    ) == ("USD", "per_person", "confirmed", "synthetic")
    assert second.cost is not None
    assert (second.cost.amount_minor, second.cost.basis, second.cost.certainty) == (
        1800,
        "group",
        "estimated",
    )
    assert third.cost is not None and third.cost.amount_minor == 0
    assert fourth.cost is None
    assert third.availability == fourth.availability == ()
    assert [item.date for item in first.availability] == [date(2027, 3, 13), start]
    assert first.availability[1].intervals[0].start_minute == 540
    assert generated.discovery.context.candidates[0].estimated_cost_minor is None
    prepared = prepare_feasibility(
        reordered, generated.discovery.context, evidence, generated.policy
    )
    assert isinstance(prepared, FeasibilitySnapshot)
    assert prepared.trip.timezone == "America/New_York"
    assert prepared.feasibility == "not_checked"


def test_one_stop_per_day_never_calls_routing(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_route(*args: object) -> Never:
        pytest.fail("A single-stop day requires no route")

    monkeypatch.setattr(
        synthetic_evidence, "estimate_synthetic_activity_route", unexpected_route
    )
    generated = generate_synthetic_proposal(snapshot_for(2))
    proposal = generated.generation.result.proposal
    singletons = proposal.model_copy(
        update={
            "days": tuple(
                day.model_copy(update={"activities": day.activities[:1]})
                for day in proposal.days
            )
        }
    )
    evidence = resolve_synthetic_evidence(with_proposal(generated, singletons))
    assert len(evidence.candidates) == 2 and evidence.routes == ()


def test_reversing_stop_times_preserves_route_asymmetry_and_mode() -> None:
    generated = generate_synthetic_proposal(snapshot_for())
    proposal = generated.generation.result.proposal
    day = proposal.days[0]
    first, second = day.activities[:2]
    reversed_day = day.model_copy(
        update={
            "activities": (
                first.model_copy(update={"candidate_id": second.candidate_id}),
                second.model_copy(update={"candidate_id": first.candidate_id}),
            )
        }
    )
    swapped = with_proposal(
        generated, proposal.model_copy(update={"days": (reversed_day,)})
    )
    (reverse,) = resolve_synthetic_evidence(swapped).routes
    assert (reverse.origin_id, reverse.destination_id, reverse.duration_seconds) == (
        "synthetic:clockward",
        "synthetic:loomhouse",
        310,
    )
    driving = replace(
        swapped, policy=swapped.policy.model_copy(update={"travel_mode": "driving"})
    )
    (route,) = resolve_synthetic_evidence(driving).routes
    assert (route.travel_mode, route.status, route.duration_seconds) == (
        "driving",
        "unavailable",
        None,
    )


@pytest.mark.parametrize(
    "invalid", ["missing", "mismatch", "untrusted-context", "unknown-stop", "live"]
)
def test_invalid_references_are_rejected_before_routing(
    invalid: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected_route(*args: object) -> Never:
        pytest.fail("Reference validation must finish before any route lookup")

    monkeypatch.setattr(
        synthetic_evidence, "estimate_synthetic_activity_route", unexpected_route
    )
    generated = generate_synthetic_proposal(snapshot_for())
    discovery = generated.discovery
    first = discovery.context.candidates[0]
    if invalid in {"missing", "mismatch"}:
        lookup = dict(discovery.evidence_by_candidate_id)
        reference = lookup.pop(first.candidate_id)
        if invalid == "mismatch":
            lookup[first.candidate_id] = reference.model_copy(
                update={"location_id": "synthetic:other"}
            )
        generated = replace(
            generated, discovery=replace(discovery, evidence_by_candidate_id=lookup)
        )
    elif invalid == "untrusted-context":
        context = discovery.context.model_copy(
            update={
                "candidates": (
                    first.model_copy(update={"label": "Untrusted label"}),
                    *discovery.context.candidates[1:],
                )
            }
        )
        generated = replace(generated, discovery=replace(discovery, context=context))
    elif invalid == "live":
        outcome = generated.generation
        generated = replace(
            generated,
            generation=replace(
                outcome, result=outcome.result.model_copy(update={"mode": "live"})
            ),
        )
    else:
        proposal = generated.generation.result.proposal
        day = proposal.days[0]
        stop = day.activities[0].model_copy(update={"candidate_id": "c_unsupported"})
        generated = with_proposal(
            generated,
            proposal.model_copy(
                update={
                    "days": (
                        day.model_copy(
                            update={"activities": (stop, *day.activities[1:])}
                        ),
                    )
                }
            ),
        )
    with pytest.raises(SyntheticEvidenceError):
        resolve_synthetic_evidence(generated)


@pytest.mark.parametrize(
    "invalid", [{"duration_seconds": None}, {"destination_id": "synthetic:other"}]
)
def test_inconsistent_route_output_is_rejected_not_coerced_to_zero(
    invalid: dict[str, str | None], monkeypatch: pytest.MonkeyPatch
) -> None:
    def malformed(origin: str, destination: str, mode: TravelMode) -> RouteEstimate:
        return RouteEstimate(
            origin,
            str(invalid.get("destination_id", destination)),
            mode,
            "available",
            100,
            None if "duration_seconds" in invalid else 100,
            "mock",
            "mock",
            False,
            None,
            ("SIMULATED_ROUTE", "ESTIMATE_NOT_GUARANTEE"),
        )

    monkeypatch.setattr(
        synthetic_evidence, "estimate_synthetic_activity_route", malformed
    )
    with pytest.raises(SyntheticEvidenceError):
        resolve_synthetic_evidence(generate_synthetic_proposal(snapshot_for()))


def test_full_trip_has_at_most_42_unique_directed_legs() -> None:
    evidence = resolve_synthetic_evidence(generate_synthetic_proposal(snapshot_for(14)))
    keys = {
        (route.origin_id, route.destination_id, route.travel_mode)
        for route in evidence.routes
    }
    assert len(evidence.candidates) == 56 and len(evidence.routes) == len(keys) == 42
