import pytest
from pydantic import ValidationError

from app.schemas.itinerary_mutations import (
    AddActivity,
    EditActivity,
    ManualAcknowledgementDetails,
    ManualItineraryMutationRequest,
    ManualOperation,
    MoveActivity,
    RemoveActivity,
    SetActivityLock,
)

ACTIVITY = "2de7d26a-8cee-4db0-a275-efd9be879076"
SCHEDULE = {"date": "2027-04-10", "start_time": "14:00", "end_time": "15:00"}
ADD = {"type": "add_activity", "title": "Gallery", "category": "culture", **SCHEDULE}
EDIT = {"type": "edit_activity", "activity_id": ACTIVITY}
REMOVE = {"type": "remove_activity", "activity_id": ACTIVITY}
LOCK = {"type": "set_activity_lock", "activity_id": ACTIVITY, "locked": False}


def parse(operation: dict[str, object]) -> ManualOperation:
    return ManualItineraryMutationRequest.model_validate(
        {"base_version": 7, "operation": operation}
    ).operation


@pytest.mark.parametrize(
    ("operation", "model"),
    [
        (ADD, AddActivity),
        (EDIT | {"changes": {"title": "New name"}}, EditActivity),
        ({"type": "move_activity", "activity_id": ACTIVITY, **SCHEDULE}, MoveActivity),
        (REMOVE, RemoveActivity),
        (LOCK, SetActivityLock),
    ],
)
def test_single_discriminated_operation(operation, model):
    assert isinstance(parse(operation), model)


def test_edit_distinguishes_omission_clearing_and_zero_cost():
    cleared = parse(EDIT | {"changes": {"location_label": None, "cost": None}})
    assert isinstance(cleared, EditActivity)
    assert cleared.changes == {"location_label": None, "cost": None}

    zero = parse(EDIT | {"changes": {"cost": {"amount_minor": 0, "basis": "group"}}})
    assert isinstance(zero, EditActivity)
    assert "location_label" not in zero.changes
    assert zero.changes["cost"] is not None
    assert zero.changes["cost"].amount_minor == 0


@pytest.mark.parametrize(
    "operation",
    [
        {},
        {"type": "replace_itinerary"},
        {"type": "add_activity", **SCHEDULE},
        {"type": "move_activity", **SCHEDULE},
        ADD | {"date": "2027-02-29"},
        ADD | {"date": 1800000000},
        ADD | {"start_time": "4:00"},
        ADD | {"start_time": "14:00Z"},
        ADD | {"end_time": "24:00"},
        ADD | {"end_time": "14:00"},
        ADD | {"category": "other category"},
        ADD | {"title": " "},
        ADD | {"cost": {"amount_minor": 1}},
        ADD | {"cost": {"amount_minor": -1, "basis": "group"}},
        ADD | {"cost": {"amount_minor": True, "basis": "group"}},
        ADD | {"activity_id": ACTIVITY},
        EDIT | {"changes": {}},
        EDIT | {"changes": {"title": None}},
        EDIT | {"changes": {"category": None}},
        EDIT | {"changes": {"date": "2027-04-10"}},
        EDIT | {"activity_id": "not a UUID", "changes": {"cost": None}},
        REMOVE | {"confirm_empty_itinerary": 1},
        {"type": "set_activity_lock", "activity_id": ACTIVITY},
        LOCK | {"locked": "false"},
    ],
)
def test_invalid_and_incomplete_command_shapes(operation):
    with pytest.raises(ValidationError):
        parse(operation)


@pytest.mark.parametrize(
    "field",
    [
        "locked",
        "owner_id",
        "trip_id",
        "origin",
        "candidate_id",
        "reviewed_source",
        "coordinates",
        "travel_from_previous",
        "hours_status",
        "cost_certainty",
        "validation",
        "sort_order",
        "provider",
        "notes",
    ],
)
def test_client_cannot_set_server_fields(field):
    with pytest.raises(ValidationError):
        parse(ADD | {field: "untrusted"})
    with pytest.raises(ValidationError):
        parse(EDIT | {"changes": {field: "untrusted"}})


@pytest.mark.parametrize(
    "body",
    [
        {"operation": ADD},
        {"base_version": 7},
        {"base_version": True, "operation": ADD},
        {"base_version": "7", "operation": ADD},
        {"base_version": 0, "operation": ADD},
        {"base_version": 7, "operation": [ADD]},
        {"base_version": 7, "operation": ADD, "acknowledgement_token": "hours"},
        {"base_version": 7, "operation": ADD, "acknowledge_warnings": True},
        {"base_version": 7, "operation": ADD, "acknowledged_warning_codes": []},
    ],
)
def test_request_rejects_missing_metadata_and_blanket_acknowledgement(body):
    with pytest.raises(ValidationError):
        ManualItineraryMutationRequest.model_validate(body)


def test_acknowledgement_round_trip_and_discriminator():
    details = ManualAcknowledgementDetails.model_validate(
        {
            "base_version": 7,
            "acknowledgement_token": "a" * 64,
            "findings": [
                {
                    "code": "ROUTE_UNVERIFIED",
                    "date": SCHEDULE["date"],
                    "activity_ids": [ACTIVITY],
                    "includes_new_activity": True,
                }
            ],
        }
    )
    request = ManualItineraryMutationRequest.model_validate(
        {
            "base_version": details.base_version,
            "operation": ADD,
            "acknowledgement_token": details.acknowledgement_token,
        }
    )
    assert request.acknowledgement_token == details.acknowledgement_token
    properties = request.model_json_schema()["properties"]
    assert properties["operation"]["discriminator"]["propertyName"] == "type"
    assert len(properties["operation"]["oneOf"]) == 5
