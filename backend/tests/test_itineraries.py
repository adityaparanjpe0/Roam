"""Offline PR #18 request and successful-response contracts."""

import json
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas.itineraries import (
    AcceptItineraryRequest,
    GenerateItineraryRequest,
    ItineraryPreview,
    SavedItinerary,
)


def uid(n: int) -> str:
    return str(UUID(int=n))


def test_requests_are_intent_only() -> None:
    assert not GenerateItineraryRequest(base_version=1).replace_existing
    request = AcceptItineraryRequest.model_validate(
        {"base_version": 1, "generation_id": uid(2)}
    )
    assert not request.acknowledge_warnings
    for model in (GenerateItineraryRequest, AcceptItineraryRequest):
        assert model.model_json_schema()["additionalProperties"] is False
    assert set(request.model_dump()) == {
        "base_version",
        "generation_id",
        "acknowledge_warnings",
    }


@pytest.mark.parametrize("invalid", [True, 0, -1, 2**31, 1.0, "1", None])
def test_strict_versions(invalid: object) -> None:
    with pytest.raises(ValidationError):
        GenerateItineraryRequest.model_validate({"base_version": invalid})
    with pytest.raises(ValidationError):
        AcceptItineraryRequest.model_validate(
            {"base_version": invalid, "generation_id": uid(1)}
        )


@pytest.mark.parametrize(
    "field", ["owner_id", "provider", "model", "days", "validation", "api_key"]
)
def test_no_client_authority(field: str) -> None:
    data = {"base_version": 1, field: "private-input"}
    with pytest.raises(ValidationError) as error:
        GenerateItineraryRequest.model_validate(data)
    assert "private-input" not in str(error.value)
    with pytest.raises(ValidationError):
        AcceptItineraryRequest.model_validate({**data, "generation_id": uid(1)})


def test_strict_consent_and_preview_reference() -> None:
    with pytest.raises(ValidationError):
        GenerateItineraryRequest.model_validate(
            {"base_version": 1, "replace_existing": 1}
        )
    for change in ({"generation_id": "invalid"}, {"acknowledge_warnings": "true"}):
        with pytest.raises(ValidationError):
            AcceptItineraryRequest.model_validate(
                {"base_version": 1, "generation_id": uid(1), **change}
            )


@pytest.fixture
def preview() -> dict[str, Any]:
    # UTC instants are on the previous date in this Tokyo morning fixture.
    return {
        "state": "preview",
        "trip_id": uid(1),
        "generation_id": uid(2),
        "trip_version": 3,
        "expires_at": "2027-01-01T01:00:00Z",
        "data_mode": "synthetic",
        "model_mode": "mock",
        "timezone": "Asia/Tokyo",
        "policy": {
            "daily_start_minute": 480,
            "daily_end_minute": 1140,
            "min_activity_seconds": 1800,
            "max_activity_seconds": 10800,
            "travel_buffer_seconds": 900,
            "travel_mode": "walking",
        },
        "budget": {
            "currency": "USD",
            "group_budget_minor": 10000,
            "confirmed_group_minor": 0,
            "estimated_group_minor": 0,
            "known_group_minor": 0,
            "unknown_cost_count": 0,
        },
        "validation": {
            "status": "FEASIBLE",
            "repair_outcome": "ALREADY_FEASIBLE",
            "save_eligible": True,
            "acknowledgement_required": False,
            "issues": [],
            "coverage": [
                {
                    "category": c,
                    "status": "not_applicable" if c == "preferences" else "passed",
                }
                for c in (
                    "temporal",
                    "overlap",
                    "travel",
                    "hours",
                    "budget",
                    "preferences",
                )
            ],
        },
        "days": [
            {
                "id": uid(3),
                "date": "2027-01-02",
                "activities": [
                    {
                        "id": uid(4 + i),
                        "title": "Fictional park",
                        "category": "outdoors",
                        "starts_at": start,
                        "ends_at": end,
                        "location_label": None,
                        "estimated_cost_minor": 0,
                        "cost_certainty": "confirmed",
                        "cost_basis": "group",
                        "travel_from_previous": None
                        if i == 0
                        else {
                            "mode": "walking",
                            "status": "available",
                            "duration_seconds": 600,
                            "buffer_seconds": 900,
                        },
                    }
                    for i, (start, end) in enumerate(
                        [
                            ("2027-01-01T23:00:00Z", "2027-01-02T00:00:00Z"),
                            ("2027-01-02T09:30:00+09:00", "2027-01-02T10:30:00+09:00"),
                        ]
                    )
                ],
            }
        ],
    }


def save(data: dict[str, Any]) -> SavedItinerary:
    data.pop("expires_at")
    data.update(state="saved", trip_version=4, saved_at="2027-01-01T00:45:00Z")
    return SavedItinerary.model_validate(data)


def test_distinct_wire_states_and_utc_round_trip(preview: dict[str, Any]) -> None:
    result = ItineraryPreview.model_validate_json(json.dumps(preview))
    assert result.days[0].activities[1].starts_at.hour == 0
    assert ItineraryPreview.model_validate_json(result.model_dump_json()) == result
    with pytest.raises(ValidationError):
        SavedItinerary.model_validate(preview)
    saved = save(preview)
    assert saved.days == result.days
    assert "expires_at" not in saved.model_dump()
    assert SavedItinerary.model_validate_json(saved.model_dump_json()) == saved
    with pytest.raises(ValidationError):
        ItineraryPreview.model_validate(preview)


def partial(data: dict[str, Any], code: str, category: str) -> None:
    report = data["validation"]
    report.update(
        status="UNVERIFIED", repair_outcome="UNVERIFIED", acknowledgement_required=True
    )
    report["issues"] = [
        {
            "severity": "warning",
            "code": code,
            "activity_ids": [uid(5)],
            "message": "Synthetic warning",
        }
    ]
    next(c for c in report["coverage"] if c["category"] == category)["status"] = (
        "unverified"
    )


def test_unknown_cost_survives_save(preview: dict[str, Any]) -> None:
    partial(preview, "COST_UNKNOWN", "budget")
    preview["budget"]["unknown_cost_count"] = 1
    preview["days"][0]["activities"][1].update(
        estimated_cost_minor=None, cost_certainty="unknown"
    )
    assert ItineraryPreview.model_validate(preview).validation.acknowledgement_required
    saved = save(preview)
    assert saved.validation.status == "UNVERIFIED"
    assert saved.days[0].activities[1].estimated_cost_minor is None


def test_repaired_multiday_schedule_and_limits(preview: dict[str, Any]) -> None:
    preview["validation"]["repair_outcome"] = "REPAIRED"
    template = ItineraryPreview.model_validate(preview).days[0]
    days = []
    for index in range(15):
        offset = timedelta(days=index)
        day = template.model_dump()
        day.update(id=uid(100 + index), date=template.date + offset)
        for position, activity in enumerate(day["activities"]):
            activity["id"] = uid(200 + 2 * index + position)
            activity["starts_at"] += offset
            activity["ends_at"] += offset
        days.append(day)
    preview["days"] = days[:14]
    result = ItineraryPreview.model_validate(preview)
    assert len(result.days) == 14
    assert ItineraryPreview.model_validate_json(result.model_dump_json()) == result
    for invalid in (days, days[::2], [days[0], days[0]]):
        with pytest.raises(ValidationError):
            ItineraryPreview.model_validate({**preview, "days": invalid})


def test_single_stop_has_no_travel_or_overlap_check(preview: dict[str, Any]) -> None:
    preview["days"][0]["activities"].pop()
    with pytest.raises(ValidationError):
        ItineraryPreview.model_validate(preview)
    for check in preview["validation"]["coverage"]:
        if check["category"] in {"travel", "overlap"}:
            check["status"] = "not_applicable"
    assert save(preview).days[0].activities[0].travel_from_previous is None


@pytest.mark.parametrize(
    "change",
    [
        {"activity_ids": [uid(99)]},
        {"severity": "error"},
        {"code": "BUDGET_EXCEEDED"},
        {"code": "COST_UNKNOWN"},
        {"code": "UNKNOWN_WARNING"},
    ],
)
def test_warning_references_and_coverage(
    preview: dict[str, Any], change: dict[str, Any]
) -> None:
    partial(preview, "HOURS_UNKNOWN", "hours")
    ItineraryPreview.model_validate(preview)
    preview["validation"]["issues"][0].update(change)
    with pytest.raises(ValidationError):
        ItineraryPreview.model_validate(preview)


def test_unavailable_travel_is_preview_only(preview: dict[str, Any]) -> None:
    partial(preview, "ROUTE_UNVERIFIED", "travel")
    preview["days"][0]["activities"][1]["travel_from_previous"].update(
        status="unavailable", duration_seconds=None
    )
    with pytest.raises(ValidationError):
        ItineraryPreview.model_validate(preview)
    preview["validation"].update(save_eligible=False, acknowledgement_required=False)
    ItineraryPreview.model_validate(preview)
    with pytest.raises(ValidationError):
        save(preview)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("data_mode", "live"),
        ("model_mode", "groq"),
        ("timezone", "Invalid/Zone"),
        ("expires_at", "2027-01-01T00:00:00"),
        ("expires_at", 123456),
        ("days", []),
        ("days.0.date", "2027-01-01"),
        ("days.0.activities.1.id", uid(4)),
        ("days.0.activities.1.starts_at", "2027-01-01T23:30:00Z"),
        ("days.0.activities.1.ends_at", "2027-01-02T00:30:00Z"),
        ("days.0.activities.1.estimated_cost_minor", None),
        ("days.0.activities.1.cost_certainty", "estimated"),
        ("days.0.activities.1.travel_from_previous", None),
        ("days.0.activities.1.travel_from_previous.duration_seconds", None),
        ("days.0.activities.1.travel_from_previous.mode", "driving"),
        ("budget.known_group_minor", 1),
        ("budget.group_budget_minor", None),
        ("budget.currency", "EUR"),
        ("validation.status", "INFEASIBLE"),
        ("validation.repair_outcome", "FAILED"),
        ("validation.coverage.1.status", "unverified"),
        ("validation.coverage.1.category", "travel"),
        ("validation.acknowledgement_required", True),
    ],
)
def test_inconsistent_responses_rejected(
    preview: dict[str, Any], path: str, value: object
) -> None:
    *keys, field = path.split(".")
    target: Any = preview
    for key in keys:
        target = target[int(key) if key.isdigit() else key]
    target[field] = value
    with pytest.raises(ValidationError):
        ItineraryPreview.model_validate(preview)


def test_legacy_stored_preview_round_trip(preview: dict[str, Any]) -> None:
    from uuid import uuid5

    from app.services.generation_preview import StoredPreview

    candidate_ids: dict[str, str] = {}
    activity_ids: dict[str, str] = {}
    for day in preview["days"]:
        for stop in day["activities"]:
            candidate = f"c_{len(candidate_ids):08d}"
            identifier = str(uuid5(UUID(preview["generation_id"]), candidate))
            activity_ids[stop["id"]] = identifier
            stop["id"] = identifier
            candidate_ids[identifier] = candidate
    for warning in preview["validation"]["issues"]:
        warning["activity_ids"] = [activity_ids[key] for key in warning["activity_ids"]]
    stored = StoredPreview.model_validate(preview | {"candidate_ids": candidate_ids})
    assert StoredPreview.model_validate_json(stored.model_dump_json()) == stored
    assert stored.public_preview() == ItineraryPreview.model_validate(preview)
