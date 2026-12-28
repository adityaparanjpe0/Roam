import pytest
from pydantic import RootModel, ValidationError

from app.schemas.edited_itineraries import (
    CanonicalSavedItineraryResponse,
    EditedItineraryActivity,
)
from app.schemas.itineraries import ItineraryPreviewResponse, SavedItineraryResponse

ACTIVITY = {
    "id": "e51b77fd-7049-4d59-94f0-03a47a4384db",
    "origin": "user_entered",
    "title": "Museum",
    "category": "culture",
    "starts_at": "2027-04-10T14:00:00Z",
    "ends_at": "2027-04-10T15:00:00Z",
    "location_label": "North entrance",
    "cost_certainty": "user",
    "cost_basis": None,
    "estimated_cost_minor": 0,
    "hours_status": "unknown",
    "locked": True,
    "source": None,
    "travel_from_previous": None,
}


def test_legacy_manual_basis_and_zero_remain_distinct():
    stop = EditedItineraryActivity.model_validate(ACTIVITY)
    assert stop.cost_basis is None and stop.estimated_cost_minor == 0
    assert stop.locked and stop.cost_certainty == "user"


@pytest.mark.parametrize(
    "change",
    [
        {"origin": "reviewed"},
        {"cost_certainty": "unknown"},
        {"cost_certainty": "confirmed"},
        {"estimated_cost_minor": None},
        {"hours_status": "verified"},
        {"locked": 1},
        {
            "travel_from_previous": {
                "status": "available",
                "duration_seconds": 0,
                "mode": "walking",
                "buffer_seconds": 900,
            }
        },
    ],
)
def test_edited_activity_does_not_fabricate_evidence(change):
    with pytest.raises(ValidationError):
        EditedItineraryActivity.model_validate(ACTIVITY | change)


def test_only_canonical_get_contract_accepts_manual_discriminator():
    def modes(schema):
        return set(schema["discriminator"]["mapping"])

    assert modes(RootModel[CanonicalSavedItineraryResponse].model_json_schema()) == {
        "synthetic",
        "reviewed",
        "manual",
    }
    assert modes(RootModel[SavedItineraryResponse].model_json_schema()) == {
        "synthetic",
        "reviewed",
    }
    assert modes(RootModel[ItineraryPreviewResponse].model_json_schema()) == {
        "synthetic",
        "reviewed",
    }
