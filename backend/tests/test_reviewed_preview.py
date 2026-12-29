"""Reviewed-preview contracts with fictional offline evidence, not Chicago data."""

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.main import app
from app.schemas.itineraries import ReviewedItineraryPreview, ReviewedSavedItinerary
from app.schemas.itinerary_proposals import ProposalResult
from app.services.generation_admission import GenerationReservation
from app.services.generation_preview import (
    StoredReviewedPreview,
    build_reviewed_preview,
)
from app.services.reviewed_evidence import ReviewedEvidence
from tests.test_reviewed_constraints import CLOCKS, cost, resolve_fixture


def material(
    path: Path,
    mode: Literal["mock", "live"] = "mock",
    *,
    missing: bool = False,
    prices: tuple[dict[str, object] | None, ...] = (),
) -> tuple[GenerationReservation, ProposalResult, ReviewedEvidence]:
    evidence = resolve_fixture(
        path,
        CLOCKS[:3],
        prices=prices or (cost(0), cost(250, estimated=True), None),
        with_travel=not missing,
    )
    expiry = evidence.as_of + timedelta(minutes=30)
    claim = GenerationReservation(UUID(int=27), expiry, evidence.trip)
    inference = ProposalResult(
        schema_version="1",
        mode=mode,
        provider="mock" if mode == "mock" else "groq",
        model=None if mode == "mock" else "openai/gpt-oss-20b",
        feasibility="not_checked",
        proposal=evidence.proposal,
    )
    return (
        claim,
        inference,
        replace(
            evidence,
            policies=tuple(
                replace(policy, uses=policy.uses | {"display"})
                for policy in evidence.policies
            ),
        ),
    )


@pytest.mark.parametrize("mode", ["mock", "live"])
def test_reviewed_round_trip_and_public_allowlist(
    tmp_path: Path, mode: Literal["mock", "live"]
) -> None:
    claim, inference, evidence = material(tmp_path, mode)
    stored = build_reviewed_preview(claim, inference, evidence)
    assert StoredReviewedPreview.model_validate_json(stored.model_dump_json()) == stored
    public = stored.public_preview()
    assert (
        ReviewedItineraryPreview.model_validate_json(public.model_dump_json()) == public
    )
    assert public.model_mode == mode and public.provider == inference.provider
    assert public.model == inference.model
    assert (
        public.generation_id == claim.generation_id
        and public.expires_at == claim.expires_at
    )
    assert public.evidence_as_of == evidence.as_of
    assert public.evidence_fresh_until == min(
        p.fresh_until for p in evidence.policies if p.fresh_until is not None
    )
    assert "Synthetic fixture" in public.attribution
    assert (
        public.validation.save_eligible and public.validation.acknowledgement_required
    )
    a, b, c = public.days[0].activities
    assert a.estimated_cost_minor == 0 and a.cost_certainty == "confirmed"
    assert b.estimated_cost_minor == 250 and b.cost_certainty == "estimated"
    assert c.estimated_cost_minor is None and c.cost_certainty == "unknown"
    assert b.travel_from_previous is not None
    assert b.travel_from_previous.classification == "observed"
    assert b.travel_from_previous.duration_seconds == 300
    assert b.travel_from_previous.buffer_seconds == 900
    assert a.hours_status == "unknown"
    wire = public.model_dump_json()
    for private in (
        "candidate_ids",
        "entity_id",
        "source_refs",
        "latitude",
        "catalog_sha256",
        "api_key",
        "policies",
        "request_hash",
        "reserved_units",
    ):
        assert private not in wire
    saved_data = json.loads(wire)
    saved_data.pop("expires_at")
    saved_data.update(state="saved", saved_at=evidence.as_of.isoformat())
    saved = ReviewedSavedItinerary.model_validate(saved_data)
    assert ReviewedSavedItinerary.model_validate_json(saved.model_dump_json()) == saved


@pytest.mark.parametrize(
    "case",
    [
        "provider",
        "missing_model",
        "missing_catalog",
        "bad_source",
        "future_evidence",
        "bad_travel",
        "short_gap",
        "overlong_expiry",
        "forged_hours",
        "forged_ack",
    ],
)
def test_inconsistent_wire_rejected(tmp_path: Path, case: str) -> None:
    data = json.loads(
        build_reviewed_preview(*material(tmp_path)).public_preview().model_dump_json()
    )
    if case == "provider":
        data["provider"] = "groq"
    elif case == "missing_model":
        data.pop("model")
    elif case == "missing_catalog":
        data.pop("catalog_version")
    elif case == "bad_source":
        data["days"][0]["activities"][0]["source"]["origin"] = "google_places"
    elif case == "future_evidence":
        data["days"][0]["activities"][0]["source"]["observed_at"] = (
            "2028-01-01T00:00:00Z"
        )
    elif case == "bad_travel":
        data["days"][0]["activities"][1]["travel_from_previous"]["classification"] = (
            None
        )
    elif case == "short_gap":
        data["days"][0]["activities"][1]["travel_from_previous"]["duration_seconds"] = (
            301
        )
    elif case == "overlong_expiry":
        data["expires_at"] = "2028-01-01T00:00:00Z"
    elif case == "forged_hours":
        data["days"][0]["activities"][0]["hours_status"] = "verified"
    else:
        data["validation"]["acknowledgement_required"] = False
    with pytest.raises(ValidationError):
        ReviewedItineraryPreview.model_validate(data)


def test_missing_travel_blocks_save_without_acknowledgement(tmp_path: Path) -> None:
    public = build_reviewed_preview(*material(tmp_path, missing=True)).public_preview()
    assert (
        not public.validation.save_eligible
        and not public.validation.acknowledgement_required
    )
    leg = public.days[0].activities[1].travel_from_previous
    assert leg is not None and leg.status == "unavailable"
    assert leg.duration_seconds is None
    assert leg.classification is None
    data = json.loads(public.model_dump_json())
    data["validation"]["save_eligible"] = True
    data["validation"]["acknowledgement_required"] = True
    with pytest.raises(ValidationError, match="Unverified travel"):
        ReviewedItineraryPreview.model_validate(data)


@pytest.mark.parametrize("denied_use", ["display", "persist"])
def test_permission_denial_expiry_and_hard_conflict(
    tmp_path: Path,
    denied_use: Literal["display", "persist"],
) -> None:
    claim, inference, evidence = material(tmp_path)
    denied = replace(
        evidence,
        policies=tuple(
            replace(policy, uses=policy.uses - {denied_use})
            for policy in evidence.policies
        ),
    )
    with pytest.raises(PermissionError):
        build_reviewed_preview(claim, inference, denied)
    with pytest.raises(ValidationError, match="expire"):
        build_reviewed_preview(
            replace(claim, expires_at=evidence.as_of), inference, evidence
        )
    with pytest.raises(ValueError, match="No delivered"):
        build_reviewed_preview(*material(tmp_path, prices=(cost(120_001, "group"),)))


def test_new_identity_and_expiry_are_not_caller_editable(tmp_path: Path) -> None:
    claim, inference, evidence = material(tmp_path)
    with pytest.raises(ValueError, match="match"):
        build_reviewed_preview(
            replace(claim, trip=replace(claim.trip, base_version=27)),
            inference,
            evidence,
        )
    old = evidence.policies[0]
    limit = evidence.as_of + timedelta(seconds=20)
    evidence = replace(
        evidence, policies=(replace(old, fresh_until=limit), *evidence.policies[1:])
    )
    result = build_reviewed_preview(claim, inference, evidence)
    assert result.expires_at == result.evidence_fresh_until == limit


def test_openapi_lists_public_discriminated_variants() -> None:
    openapi = app.openapi()
    prefix = "/api/v1/trips/{trip_id}"
    for route, method, reviewed in (
        ("/generate", "post", "ReviewedItineraryPreview"),
        ("/itinerary/accept", "post", "ReviewedSavedItinerary"),
        ("/itinerary", "get", "ReviewedSavedItinerary"),
    ):
        response = openapi["paths"][prefix + route][method]["responses"]["200"]
        schema = response["content"]["application/json"]["schema"]
        discriminator = schema["discriminator"]
        assert discriminator["propertyName"] == "data_mode"
        modes = {"synthetic", "reviewed"}
        if method == "get":
            # M3 extended canonical reads, not generated previews or acceptance.
            modes.add("manual")
            assert discriminator["mapping"]["manual"].endswith("/EditedSavedItinerary")
        assert set(discriminator["mapping"]) == modes
        assert discriminator["mapping"]["reviewed"].endswith("/" + reviewed)
    models = openapi["components"]["schemas"]
    assert "provider" not in models["ItineraryPreview"]["properties"]
    assert "attribution" in models["ReviewedItineraryPreview"]["required"]
    assert "model" in models["ReviewedItineraryPreview"]["required"]
    assert "source_refs" not in models["ReviewedItineraryPreview"]["properties"]
    assert {
        branch["properties"]["provider"]["const"]
        for branch in models["ReviewedItineraryPreview"]["oneOf"]
    } == {"mock", "groq"}
    amount = models["ReviewedItineraryActivity"]["properties"]["estimated_cost_minor"]
    assert {option["type"] for option in amount["anyOf"]} == {"integer", "null"}


def test_manual_patch_openapi_contract() -> None:
    spec = app.openapi()
    patch = spec["paths"]["/api/v1/trips/{trip_id}/itinerary"]["patch"]
    schemas = spec["components"]["schemas"]
    (key,) = [
        parameter for parameter in patch["parameters"] if parameter["in"] == "header"
    ]
    assert key["name"] == "Idempotency-Key" and key["required"]
    assert key["schema"]["format"] == "uuid"
    assert patch["requestBody"]["required"]
    command = schemas["ManualItineraryMutationRequest"]["properties"]["operation"]
    assert set(command["discriminator"]["mapping"]) == {
        "add_activity",
        "edit_activity",
        "move_activity",
        "remove_activity",
        "set_activity_lock",
    }
    responses = patch["responses"]
    assert {"200", "401", "403", "404", "409", "422", "500", "503"} <= responses.keys()
    success = schemas["ManualItineraryMutationResponse"]["properties"]
    assert set(success["itinerary"]["discriminator"]["mapping"]) == {
        "manual",
        "reviewed",
        "synthetic",
    }
    conflict = responses["409"]["content"]["application/json"]["schema"]
    assert {item["$ref"].rsplit("/", 1)[-1] for item in conflict["anyOf"]} == {
        "ErrorResponse",
        "ManualAcknowledgementErrorResponse",
    }
    details = schemas["ManualAcknowledgementErrorDetail"]["properties"]["details"]
    assert details["$ref"].endswith("/ManualAcknowledgementDetails")
