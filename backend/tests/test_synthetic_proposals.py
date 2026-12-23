from dataclasses import replace
from datetime import timedelta
from typing import Never

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.llm_config import LlmConfigurationError
from app.providers.fake_llm import FakeLlmProvider, FixtureScheduleUnavailable
from app.providers.synthetic_activity_catalog import SYNTHETIC_ACTIVITIES
from app.schemas import itinerary_proposals
from app.schemas.feasibility import FeasibilityPolicyInput
from app.schemas.itinerary_proposals import PlanningContext, ProposalResult
from app.services import synthetic_discovery
from app.services.generation_snapshot import SCHEDULING_POLICY_V1
from app.services.itinerary_proposals import generate_proposal
from app.services.proposal_validation import ProposalRejected
from app.services.synthetic_discovery import (
    InsufficientSyntheticCandidates,
    SyntheticDiscoveryError,
)
from app.services.synthetic_proposals import generate_synthetic_proposal
from tests.test_synthetic_discovery import snapshot_for


@pytest.fixture(autouse=True)
def offline_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("LLM_LIVE_ACCESS_APPROVED", "false")
    monkeypatch.delenv("LLM_MODEL", raising=False)

    def unexpected_io(*args: object, **kwargs: object) -> Never:
        pytest.fail(
            "Offline proposal generation attempted HTTP or a database transaction"
        )

    monkeypatch.setattr(httpx.Client, "send", unexpected_io)
    monkeypatch.setattr(Session, "begin", unexpected_io)


@pytest.mark.parametrize("days", [1, 3, 14])
def test_deterministic_multi_stop_proposals(days: int) -> None:
    snapshot = replace(
        snapshot_for(days),
        traveler_count=3,
        free_text_constraints="Quiet venues preferred",
    )
    generated = generate_synthetic_proposal(snapshot)
    assert generated == generate_synthetic_proposal(snapshot)
    context = generated.discovery.context
    assert context.preferences == snapshot.to_proposal_preferences()
    assert generated.policy == SCHEDULING_POLICY_V1
    outcome = generated.generation
    assert (
        outcome.attempts == 0
        and outcome.usage is None
        and outcome.reasoning_tokens is None
    )
    assert outcome.result.mode == outcome.result.provider == "mock"
    assert outcome.result.model is None and outcome.result.feasibility == "not_checked"
    proposal = outcome.result.proposal
    assert [day.date for day in proposal.days] == [
        snapshot.start_date + timedelta(days=index) for index in range(days)
    ]
    assert all(len(day.activities) == 4 for day in proposal.days)
    used = [
        activity.candidate_id for day in proposal.days for activity in day.activities
    ]
    assert used == [
        candidate.candidate_id for candidate in context.candidates[: days * 4]
    ]
    assert len(set(used)) == len(used)
    for candidate in context.candidates:
        assert candidate.data_source == "synthetic"
        assert (
            candidate.estimated_cost_minor is None
            and candidate.availability == "unknown"
        )
        evidence = generated.discovery.evidence_by_candidate_id[candidate.candidate_id]
        assert evidence.cost is None and evidence.availability == ()
    assert [
        (stop.start_time, stop.end_time) for stop in proposal.days[0].activities
    ] == [
        ("09:00", "10:15"),
        ("10:30", "11:30"),
        ("11:45", "12:45"),
        ("13:00", "14:00"),
    ]


def test_policy_inputs_are_used_without_claiming_route_times() -> None:
    policy = FeasibilityPolicyInput.model_validate(
        SCHEDULING_POLICY_V1.model_dump()
        | {
            "daily_start_minute": 600,
            "daily_end_minute": 710,
            "max_activity_seconds": 2700,
        }
    )
    result = generate_synthetic_proposal(snapshot_for(), policy=policy)
    assert result.policy == policy
    stops = result.generation.result.proposal.days[0].activities
    assert [(stop.start_time, stop.end_time) for stop in stops] == [
        ("10:00", "10:45"),
        ("11:00", "11:45"),
    ]
    assert result.generation.result.feasibility == "not_checked"


def test_no_schedule_fails_instead_of_returning_an_empty_day() -> None:
    policy = FeasibilityPolicyInput.model_validate(
        SCHEDULING_POLICY_V1.model_dump() | {"daily_end_minute": 560}
    )
    with pytest.raises(FixtureScheduleUnavailable):
        generate_synthetic_proposal(snapshot_for(), policy=policy)


def test_candidate_shortage_fails_before_generation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        synthetic_discovery, "SYNTHETIC_ACTIVITIES", SYNTHETIC_ACTIVITIES[:1]
    )

    def unexpected_propose(*args: object, **kwargs: object) -> Never:
        pytest.fail("Candidate shortage must stop before proposal generation")

    monkeypatch.setattr(FakeLlmProvider, "propose", unexpected_propose)
    with pytest.raises(InsufficientSyntheticCandidates):
        generate_synthetic_proposal(snapshot_for(2))


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"candidate_id": "c_abcdefgh"}, "UNKNOWN_CANDIDATE"),
        ({"candidate_id": "provider:bad"}, "INVALID_SCHEMA"),
        ({"end_time": "09:00"}, "INVALID_SCHEMA"),
    ],
)
def test_fake_output_is_revalidated_without_retry(
    monkeypatch: pytest.MonkeyPatch, changes: dict[str, str], code: str
) -> None:
    propose = FakeLlmProvider.propose
    calls = 0

    def malformed(
        self: FakeLlmProvider,
        context: PlanningContext,
        *,
        fixture_policy: FeasibilityPolicyInput | None = None,
    ) -> ProposalResult:
        nonlocal calls
        calls += 1
        result = propose(self, context, fixture_policy=fixture_policy)
        day = result.proposal.days[0]
        invalid = day.activities[0].model_copy(update=changes)
        invalid_day = day.model_copy(
            update={"activities": (invalid, *day.activities[1:])}
        )
        return result.model_copy(
            update={
                "proposal": result.proposal.model_copy(update={"days": (invalid_day,)})
            }
        )

    monkeypatch.setattr(FakeLlmProvider, "propose", malformed)
    with pytest.raises(ProposalRejected) as error:
        generate_synthetic_proposal(snapshot_for())
    assert error.value.code == code
    assert calls == 1


def test_discovery_size_limit_is_inherited(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(itinerary_proposals, "MAX_CONTEXT_BYTES", 500)
    with pytest.raises(SyntheticDiscoveryError):
        generate_synthetic_proposal(snapshot_for())


def test_configured_live_mode_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODE", "live")
    with pytest.raises(LlmConfigurationError):
        generate_synthetic_proposal(snapshot_for())


def test_legacy_mock_remains_one_stop_per_day_and_policy_is_validated() -> None:
    result = generate_synthetic_proposal(snapshot_for(2))
    context = result.discovery.context
    legacy = generate_proposal(context).result.proposal
    assert [len(day.activities) for day in legacy.days] == [1, 1]
    invalid_policy = result.policy.model_copy(update={"travel_buffer_seconds": -1})
    with pytest.raises(ValidationError):
        generate_proposal(context, fixture_policy=invalid_policy)
