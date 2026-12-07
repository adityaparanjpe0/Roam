"""Shared PR #16 fixtures and maximum-size contracts; no provider calls."""

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.core.llm_config import LlmConfigurationError, load_llm_settings
from app.providers.fake_llm import FakeLlmProvider
from app.schemas.itinerary_proposals import (
    ItineraryProposalModel,
    PlanningContext,
    ProposalResult,
)


def context_data(days: int = 1, count: int = 1, *, maximum: bool = False) -> dict:
    return {
        "schema_version": "1",
        "preferences": {
            "destination_label": "🧭" * 200 if maximum else "Synthetic city",
            "title": "🧭" * 120 if maximum else None,
            "timezone": "America/New_York",
            "start_date": "2027-03-01",
            "end_date": (date(2027, 3, 1) + timedelta(days=days - 1)).isoformat(),
            "traveler_count": 20 if maximum else 1,
            "budget_per_person_minor": 100_000_000 if maximum else 10000,
            "currency": "USD",
            "interests": ["food", "culture"],
            "free_text_constraints": "🧭" * 4000 if maximum else None,
        },
        "candidates": [
            {
                "candidate_id": f"c_{index:08x}",
                "label": "🧭" * 120 if maximum else "Synthetic venue",
                "category": "🧭" * 40 if maximum else "culture",
                "estimated_duration_minutes": None,
                "estimated_cost_minor": None,
                "cost_source": "unknown",
                "availability": "unknown",
                "data_source": "synthetic",
            }
            for index in range(count)
        ],
    }


def test_maximum_context_preserves_existing_trip_limits() -> None:
    data = context_data(14, 56, maximum=True)
    context = PlanningContext.model_validate(data)
    assert len(context.preferences.free_text_constraints) == 4000
    assert len(context.candidates) == 56
    assert len(context.model_dump_json().encode()) <= 65536
    assert PlanningContext.model_validate_json(context.model_dump_json()) == context


def test_maximum_output_has_56_activities_and_is_not_feasibility_checked() -> None:
    context = PlanningContext.model_validate(context_data(14, 56))
    raw = {
        "days": [
            {
                "date": (date(2027, 3, 1) + timedelta(days=d)).isoformat(),
                "activities": [
                    {
                        "candidate_id": context.candidates[d * 4 + a].candidate_id,
                        "start_time": f"{9 + a:02}:00",
                        "end_time": f"{10 + a:02}:00",
                    }
                    for a in range(4)
                ],
            }
            for d in range(14)
        ]
    }
    proposal = ItineraryProposalModel.model_validate(raw)
    assert sum(len(day.activities) for day in proposal.to_domain().days) == 56
    assert len(proposal.model_dump_json().encode()) < 8192


def test_fake_is_deterministic_grounded_and_explicitly_a_proposal() -> None:
    context = PlanningContext.model_validate(context_data(3, 3))
    result = FakeLlmProvider().propose(context)
    assert result == FakeLlmProvider().propose(context)
    assert result.mode == "mock" and result.feasibility == "not_checked"
    assert [a.candidate_id for d in result.proposal.days for a in d.activities] == [
        c.candidate_id for c in context.candidates
    ]
    assert all(c.estimated_cost_minor is None for c in context.candidates)


@pytest.mark.parametrize("days,count", [(0, 1), (15, 15), (2, 1), (1, 0), (14, 57)])
def test_incompatible_collection_sizes(days: int, count: int) -> None:
    with pytest.raises(ValidationError):
        PlanningContext.model_validate(context_data(days, count))


@pytest.mark.parametrize(
    "change", ["google", "duplicate", "unknown_cost", "extra", "constraints"]
)
def test_unapproved_or_inconsistent_context(change: str) -> None:
    data = context_data(1, 2)
    if change == "google":
        data["candidates"][0]["data_source"] = "google_places"
    if change == "duplicate":
        data["candidates"][1]["candidate_id"] = data["candidates"][0]["candidate_id"]
    if change == "unknown_cost":
        data["candidates"][0]["estimated_cost_minor"] = 0
    if change == "extra":
        data["candidates"][0]["provider_id"] = "forbidden"
    if change == "constraints":
        data["preferences"]["free_text_constraints"] = "x" * 4001
    with pytest.raises(ValidationError):
        PlanningContext.model_validate(data)


@pytest.mark.parametrize(
    "start,end",
    [
        ("9:00", "10:00"),
        ("24:00", "25:00"),
        ("09:00Z", "10:00"),
        ("10:00", "09:00"),
        ("09:00", "09:00"),
    ],
)
def test_invalid_time_contract(start: str, end: str) -> None:
    with pytest.raises(ValidationError):
        ItineraryProposalModel.model_validate(
            {
                "days": [
                    {
                        "date": "2027-03-01",
                        "activities": [
                            {
                                "candidate_id": "c_00000000",
                                "start_time": start,
                                "end_time": end,
                            }
                        ],
                    }
                ]
            }
        )


@pytest.mark.parametrize(
    "days",
    [
        [],
        [{"date": "2027-03-01", "activities": []}],
        [{"date": "March 1", "activities": []}],
    ],
)
def test_empty_or_malformed_days(days: object) -> None:
    with pytest.raises(ValidationError):
        ItineraryProposalModel.model_validate({"days": days})


def test_schema_rejects_extras_and_requires_all_model_fields() -> None:
    schema = ItineraryProposalModel.model_json_schema()
    assert schema["additionalProperties"] is False
    for item in schema["$defs"].values():
        if item.get("type") == "object":
            assert item["additionalProperties"] is False
            assert set(item["required"]) == set(item["properties"])
    result = (
        FakeLlmProvider()
        .propose(PlanningContext.model_validate(context_data()))
        .model_dump(mode="json")
    )
    with pytest.raises(ValidationError):
        ProposalResult.model_validate(result | {"feasibility": "validated"})
    with pytest.raises(ValidationError):
        ProposalResult.model_validate(result | {"mode": "live"})


def test_config_ignores_key_and_refuses_live(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("LLM_MODE", "LLM_MODEL", "LLM_LIVE_ACCESS_APPROVED"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "PRIVATE_KEY")
    assert load_llm_settings().mode == "mock"
    monkeypatch.setenv("LLM_MODE", "groq")
    with pytest.raises(LlmConfigurationError) as error:
        load_llm_settings()
    assert "PRIVATE_KEY" not in str(error.value)
