"""M13A: detached planning only. All reviewed venues and walks are fictional."""

from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from typing import Literal, cast
from uuid import UUID

import pytest

from app.core.llm_limits import GenerationLimitError
from app.providers.fake_llm import FakeLlmProvider
from app.providers.groq_llm import LlmProviderError
from app.services import feasibility_repair
from app.services import itinerary_generation as coordinator
from app.services.destination_resolution import DestinationResolver
from app.services.generation_admission import GENERATION_LEASE, GenerationReservation
from app.services.generation_preview import StoredPreview, StoredReviewedPreview
from app.services.itinerary_generation import ReviewedProfile
from app.services.proposal_context import PreparedReviewedProposal
from app.services.reviewed_discovery import discover_reviewed_candidates
from tests.test_reviewed_discovery import catalog_fixture
from tests.test_reviewed_places import NOW, destination_fixture, provenance, source_row
from tests.test_reviewed_routes import grant, observation, routes
from tests.test_synthetic_discovery import snapshot_for


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("LLM_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(
        coordinator, "get_engine", lambda: pytest.fail("Unexpected SQL")
    )


def profile_for(
    tmp_path: Path,
    *,
    days: int = 3,
    count: int = 18,
    dense: bool = False,
    group_cost: int | None = None,
    walk_seconds: int = 300,
    known_hours: bool = False,
    stale_routes: bool = False,
) -> tuple[GenerationReservation, ReviewedProfile]:
    destination = destination_fixture()
    resolver = DestinationResolver((destination,))
    catalog_path = tmp_path / "catalog.json"
    rows = []
    for i in range(count):
        name, category = (
            ("Gallery", "museum"),
            ("Garden", "park"),
            ("Cafe", "restaurant"),
        )[i % 3]
        row = source_row(
            f"stop-{i:02}",
            name=f"Fixture {name} {i:02}",
            source_category="fixture-" + category,
            coordinates={"latitude": 1.5, "longitude": 1.5 + i / 1000},
        )
        if known_hours or dense:
            row["hours"] = dict(
                provenance=provenance(f"hours-{i}"),
                days=[dict(date="2027-02-28", status="known", intervals=[])]
                + [
                    dict(
                        date=f"2027-03-{d:02}",
                        status="known",
                        intervals=[dict(start_minute=540, end_minute=1140)],
                    )
                    for d in range(1, days + 1)
                ],
            )
        if group_cost is not None or i in (0, 3):
            estimate = i == 3 and group_cost is None
            row["cost"] = dict(
                amount_minor=group_cost
                if group_cost is not None
                else (1200 if estimate else 0),
                currency="USD",
                basis="group" if group_cost is not None else "per_person",
                certainty="estimated" if estimate else "confirmed",
                provenance=provenance(
                    f"price-{i}",
                    "application_estimate" if estimate else "original_observation",
                ),
            )
        rows.append(row)
    review = catalog_fixture(catalog_path, destination, *rows)
    review = review.model_copy(
        update={
            "grants": tuple(
                g.model_copy(update={"uses": g.uses | {"display", "inference"}})
                if "coordinates" not in g.fields
                else g
                for g in review.grants
            )
        }
    )
    trip = replace(
        snapshot_for(days, ("culture", "sightseeing")),
        timezone=destination.timezone,
        destination_label=destination.display_name,
        budget_per_person_minor=40000,
    )
    claim = GenerationReservation(UUID(int=13), NOW + GENERATION_LEASE, trip)
    profile = ReviewedProfile(catalog_path, review, None, resolver=resolver)
    if dense or count < days:
        return claim, profile
    discovery = discover_reviewed_candidates(
        trip, catalog_path=catalog_path, review=review, resolver=resolver, as_of=NOW
    )
    # Supply a sparse fictional table keyed by stable IDs, not a routing fallback.
    ids = [item.place.candidate_id for item in discovery.shortlist]
    walk = grant()
    if stale_routes:
        walk = replace(walk, fresh_until=NOW)
    table = routes(
        tmp_path / "walks.json",
        discovery.catalog,
        *(observation((a, b, "walking"), walk_seconds) for a, b in pairwise(ids)),
        grants=(replace(walk, uses=walk.uses | {"display"}),),
    )
    return claim, replace(profile, routes=table)


def plan(
    claim: GenerationReservation, profile: ReviewedProfile | None
) -> coordinator._Completion:
    return coordinator._plan(
        claim,
        coordinator._Measurements(lambda: 0.0, 0.0),
        reviewed=profile,
        now=lambda: NOW,
    )


def test_three_day_offline_preview(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    claim, profile = profile_for(tmp_path)
    prepared: list[PreparedReviewedProposal] = []
    propose = FakeLlmProvider.propose_reviewed

    def capture(self: FakeLlmProvider, context: PreparedReviewedProposal) -> str:
        prepared.append(context)
        return propose(self, context)

    monkeypatch.setattr(FakeLlmProvider, "propose_reviewed", capture)
    monkeypatch.setattr(
        feasibility_repair,
        "forward_shift",
        lambda *_: pytest.fail("The warning-only demo must not trigger repair"),
    )
    completion = plan(claim, profile)
    assert completion.status == "preview_ready"
    assert isinstance(completion.preview, StoredReviewedPreview)
    public = completion.preview.public_preview()
    assert (
        public.trip_id == claim.trip.trip_id
        and public.trip_version == claim.trip.base_version
    )
    assert public.generation_id == claim.generation_id
    assert public.expires_at == NOW + coordinator.PREVIEW_WINDOW
    assert public.timezone == "America/Chicago"
    assert (public.data_mode, public.provider, public.model_mode) == (
        "reviewed",
        "mock",
        "mock",
    )
    assert (
        public.validation.save_eligible and public.validation.acknowledgement_required
    )
    assert public.validation.status == "UNVERIFIED"
    assert public.validation.repair_outcome == "UNVERIFIED"
    assert public.budget.group_budget_minor == 80000
    assert public.budget.estimated_group_minor == 2400
    assert public.budget.unknown_cost_count == 7
    assert len(prepared) == 1
    context = prepared[0]
    assert len(context.candidate_lookup) == 18
    assert (
        set(completion.preview.candidate_ids.values())
        <= context.candidate_lookup.keys()
    )
    legs = [
        stop.travel_from_previous
        for day in public.days
        for stop in day.activities
        if stop.travel_from_previous
    ]
    assert len(legs) == 6 and all(leg.duration_seconds == 300 for leg in legs)
    assert all(leg.buffer_seconds == 900 for leg in legs)
    assert {issue.code for issue in public.validation.issues} == {
        "COST_UNKNOWN",
        "HOURS_UNKNOWN",
        "COST_ESTIMATED",
    }
    print(
        "Fictional demo:",
        len(context.candidate_lookup),
        context.input_bytes,
        context.conservative_token_reservation,
    )
    for day in public.days:
        print(
            day.date,
            [(item.title, item.starts_at.isoformat()) for item in day.activities],
        )
    synthetic = plan(claim, None)
    assert isinstance(synthetic.preview, StoredPreview)
    assert synthetic.preview.data_mode == "synthetic"


@pytest.mark.parametrize(
    ("case", "code"),
    [
        ("unsupported", "DESTINATION_UNSUPPORTED"),
        ("zone", "DESTINATION_TIMEZONE_MISMATCH"),
        ("absent", "INVALID_EVIDENCE"),
        ("provenance", "INVALID_EVIDENCE"),
        ("too_few", "INSUFFICIENT_CANDIDATES"),
        ("rights", "INSUFFICIENT_CANDIDATES"),
        ("dense", "GENERATION_CONTEXT_TOO_LARGE"),
        ("expired", "GENERATION_TIMEOUT"),
        ("disabled", "PROVIDER_CONFIGURATION"),
        ("bad_mode", "PROVIDER_CONFIGURATION"),
    ],
)
def test_before_inference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, code: str
) -> None:
    claim, profile = profile_for(
        tmp_path,
        days=14 if case == "dense" else 3,
        count=2 if case == "too_few" else 18,
        dense=case == "dense",
    )
    if case == "unsupported":
        claim = replace(claim, trip=replace(claim.trip, destination_label="Elsewhere"))
    elif case == "zone":
        claim = replace(claim, trip=replace(claim.trip, timezone="UTC"))
    elif case == "absent":
        profile = replace(profile, catalog_path=tmp_path / "missing.json")
    elif case == "provenance":
        profile = replace(
            profile,
            review=profile.review.model_copy(update={"source_sha256": "0" * 64}),
        )
    elif case == "rights":
        profile = replace(
            profile,
            review=profile.review.model_copy(
                update={
                    "grants": tuple(
                        g.model_copy(update={"uses": g.uses - {"inference"}})
                        for g in profile.review.grants
                    )
                }
            ),
        )
    elif case == "expired":
        claim = replace(claim, expires_at=NOW)
    elif case == "disabled":
        profile = replace(profile, model="groq")
    elif case == "bad_mode":
        profile = replace(profile, model=cast(Literal["mock"], "invalid"))
    monkeypatch.setattr(
        FakeLlmProvider,
        "propose_reviewed",
        lambda *_: pytest.fail("unexpected inference"),
    )
    monkeypatch.setattr(
        coordinator,
        "resolve_reviewed_evidence",
        lambda *_a, **_kw: pytest.fail("unexpected evidence"),
    )
    completion = plan(claim, profile)
    assert completion.preview is None and completion.code == code


@pytest.mark.parametrize(
    "response",
    [
        "not-json",
        '{"days":[]}',
        '{"days":[{"date":"2027-03-01","activities":[{"candidate_id":"c_invented01","start_time":"10:00","end_time":"11:00"}]}]}',
    ],
)
def test_malformed_or_invented_proposal_stops_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, response: str
) -> None:
    claim, profile = profile_for(tmp_path, days=1, count=3)
    calls = []

    def invalid(self: FakeLlmProvider, prepared: PreparedReviewedProposal) -> str:
        calls.append(prepared)
        return response

    monkeypatch.setattr(FakeLlmProvider, "propose_reviewed", invalid)
    monkeypatch.setattr(
        coordinator,
        "resolve_reviewed_evidence",
        lambda *_a, **_kw: pytest.fail("unexpected evidence"),
    )
    completion = plan(claim, profile)
    assert completion.code == "INVALID_PROPOSAL" and completion.preview is None
    assert len(calls) == 1


def test_missing_routes_are_not_waivable(tmp_path: Path) -> None:
    claim, profile = profile_for(tmp_path)
    result = plan(claim, replace(profile, routes=None))
    assert isinstance(result.preview, StoredReviewedPreview)
    assert not result.preview.validation.save_eligible
    assert not result.preview.validation.acknowledgement_required
    assert any(
        issue.code == "ROUTE_UNVERIFIED" for issue in result.preview.validation.issues
    )


def test_expired_route_evidence_stops_before_preview(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    claim, profile = profile_for(tmp_path, stale_routes=True)
    monkeypatch.setattr(
        coordinator,
        "build_reviewed_preview",
        lambda *_: pytest.fail("No preview from expired evidence"),
    )
    result = plan(claim, profile)
    assert result.code == "INVALID_EVIDENCE" and result.preview is None


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (LlmProviderError("TIMEOUT"), "PROVIDER_TIMEOUT"),
        (GenerationLimitError("ALLOWANCE_EXHAUSTED"), "ALLOWANCE_EXHAUSTED"),
    ],
)
def test_provider_failure_never_falls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: Exception, code: str
) -> None:
    claim, profile = profile_for(tmp_path)

    def fail(*args: object, **kwargs: object) -> None:
        raise failure

    monkeypatch.setattr(coordinator, "generate_reviewed_proposal", fail)
    result = plan(claim, replace(profile, model="groq"))
    assert result.preview is None and result.code == code


def test_repair_and_failure_paths(tmp_path: Path) -> None:
    claim, profile = profile_for(
        tmp_path, days=1, count=2, known_hours=True, group_cost=1000, walk_seconds=15000
    )
    completed = plan(claim, profile)
    assert isinstance(completed.preview, StoredReviewedPreview)
    assert completed.preview.validation.repair_outcome == "REPAIRED"
    assert completed.preview.validation.status == "FEASIBLE"
    assert completed.preview.days[0].activities[1].starts_at.hour == 20
    claim, profile = profile_for(
        tmp_path, days=1, count=2, known_hours=True, group_cost=1000, walk_seconds=34000
    )
    failed = plan(claim, profile)
    assert failed.preview is None and failed.code == "NO_FITTING_WINDOW"
    claim, profile = profile_for(tmp_path, days=1, count=2, group_cost=40001)
    over = plan(claim, profile)
    assert over.preview is None and over.code == "BUDGET_EXCEEDED"
