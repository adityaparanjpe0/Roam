"""Manual itinerary HTTP contract on real sessions and disposable PostgreSQL."""

from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import session_security
from app.main import app
from app.schemas.itinerary_mutations import ManualItineraryMutationResponse
from app.services import itinerary_acceptance, manual_itinerary_persistence
from tests.integration.test_edited_itinerary_read import persisted, seed
from tests.integration.test_itinerary_api import expect_error, key_header
from tests.integration.test_reviewed_generation import create
from tests.integration.test_trip_crud_api import NOW, ORIGIN
from tests.integration.test_trip_crud_api import auth_database as auth_database
from tests.integration.test_trip_crud_api import browsers as browsers

pytestmark = pytest.mark.database


@pytest.fixture
def saved_trip(browsers, auth_database, monkeypatch):
    for service in (manual_itinerary_persistence, itinerary_acceptance):
        monkeypatch.setattr(service, "get_engine", lambda: auth_database)
    trip_url = create(browsers[0])
    with Session(auth_database) as db, db.begin():
        trip, stops = seed(db, trip_url)
        return trip_url + "/itinerary", trip.end_date.isoformat(), str(stops[0].id)


def operation(client, url, version, command, *, acknowledge=False):
    body = {"base_version": version, "operation": command}
    headers = key_header()
    response = client.patch(url, json=body, headers=headers)
    if acknowledge:
        expect_error(response, 409, "ACKNOWLEDGEMENT_REQUIRED")
        details = response.json()["error"]["details"]
        assert details["base_version"] == version and details["findings"]
        assert len(details["acknowledgement_token"]) == 64
        if command["type"] == "add_activity":
            (finding,) = details["findings"]
            assert finding == {
                "code": "HOURS_UNKNOWN",
                "date": command["date"],
                "activity_ids": [],
                "includes_new_activity": True,
            }
        body["acknowledgement_token"] = details["acknowledgement_token"]
        headers = key_header()
        response = client.patch(url, json=body, headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    result = ManualItineraryMutationResponse.model_validate(response.json())
    assert not result.replayed and result.applied_version == version + 1
    assert response.json()["itinerary"] == client.get(url).json()
    return result, body, headers


def test_all_operations_and_replay_current_itinerary(browsers, saved_trip):
    alice, _ = browsers
    url, day, _ = saved_trip
    created, body, headers = operation(
        alice,
        url,
        3,
        {
            "type": "add_activity",
            "title": "New stop",
            "category": "food",
            "date": day,
            "start_time": "10:00",
            "end_time": "11:00",
        },
        acknowledge=True,
    )
    day_id = created.itinerary.days[-1].id
    activity_id = str(created.itinerary.days[-1].activities[0].id)
    edit = {
        "type": "edit_activity",
        "activity_id": activity_id,
        "changes": {"cost": {"amount_minor": 50, "basis": "group"}},
    }
    edited, _, _ = operation(alice, url, 4, edit)
    assert edited.itinerary.days[-1].activities[0].estimated_cost_minor == 50
    moved, _, _ = operation(
        alice,
        url,
        5,
        {
            "type": "move_activity",
            "activity_id": activity_id,
            "date": day,
            "start_time": "11:00",
            "end_time": "12:00",
        },
        acknowledge=True,
    )
    assert str(moved.itinerary.days[-1].activities[0].id) == activity_id
    lock = {"type": "set_activity_lock", "activity_id": activity_id, "locked": True}
    locked, _, _ = operation(alice, url, 6, lock)
    assert locked.itinerary.days[-1].activities[0].locked
    operation(alice, url, 7, lock | {"locked": False})
    removed, _, _ = operation(
        alice, url, 8, {"type": "remove_activity", "activity_id": activity_id}
    )
    assert removed.itinerary.days[-1].id == day_id
    assert removed.itinerary.days[-1].activities == ()
    retry = alice.patch(url, headers=headers, json=body)
    assert retry.status_code == 200 and retry.headers["cache-control"] == "no-store"
    assert retry.json() == {
        "applied_version": 4,
        "replayed": True,
        "itinerary": alice.get(url).json(),
    }
    expect_error(
        alice.patch(url, headers=headers, json=body | {"base_version": 9}),
        409,
        "IDEMPOTENCY_CONFLICT",
    )


def test_auth_csrf_origin_and_owner_scope(
    browsers, saved_trip, auth_database, monkeypatch
):
    alice, bob = browsers
    url, _, locked_id = saved_trip
    data = {
        "base_version": 3,
        "operation": {
            "type": "set_activity_lock",
            "activity_id": locked_id,
            "locked": False,
        },
    }
    with TestClient(app, base_url=ORIGIN) as guest:
        expect_error(
            guest.patch(url, headers=key_header(), json=data),
            401,
            "AUTHENTICATION_REQUIRED",
        )
    foreign = bob.patch(url, headers=key_header(), json=data)
    missing = bob.patch(
        f"/api/v1/trips/{uuid4()}/itinerary", headers=key_header(), json=data
    )
    for response in (foreign, missing):
        expect_error(response, 404, "RESOURCE_NOT_FOUND")
    assert foreign.json()["error"]["message"] == missing.json()["error"]["message"]
    for extra_headers in ({"Origin": "https://other.invalid"}, {"X-CSRF-Token": "bad"}):
        denied = alice.patch(url, headers=key_header() | extra_headers, json=data)
        expect_error(denied, 403, "CSRF_FAILED")
    foreign_trip = create(bob)
    with Session(auth_database) as db, db.begin():
        _, foreign_stops = seed(db, foreign_trip)
        foreign_id = str(foreign_stops[0].id)
    for activity_id in (foreign_id, str(uuid4())):
        foreign_target = alice.patch(
            url,
            headers=key_header(),
            json=data | {"operation": data["operation"] | {"activity_id": activity_id}},
        )
        expect_error(foreign_target, 404, "RESOURCE_NOT_FOUND")
    assert alice.get(url).json()["trip_version"] == 3
    monkeypatch.setattr(session_security, "utc_now", lambda: NOW + timedelta(days=8))
    expect_error(
        alice.patch(url, headers=key_header(), json=data),
        401,
        "AUTHENTICATION_REQUIRED",
    )


def test_rejected_requests_leave_rows_and_receipts_unchanged(
    browsers, saved_trip, auth_database
):
    alice, _ = browsers
    url, day, locked_id = saved_trip
    lock = {"type": "set_activity_lock", "activity_id": locked_id, "locked": False}
    body = {"base_version": 3, "operation": lock}
    with Session(auth_database) as db:
        before = persisted(db)
    for headers in (
        {},
        {"Idempotency-Key": "PRIVATE-INPUT"},
        list(key_header().items()) * 2,
    ):
        response = alice.patch(url, headers=headers, json=body)
        expect_error(response, 422, "VALIDATION_FAILED")
        assert "PRIVATE-INPUT" not in response.text
    for invalid in (
        body | {"base_version": "3"},
        body | {"owner_id": str(uuid4())},
        body | {"operation": lock | {"reviewed_source": "PRIVATE-INPUT"}},
        body | {"operation": {"type": "unsupported"}},
    ):
        response = alice.patch(url, headers=key_header(), json=invalid)
        expect_error(response, 422, "VALIDATION_FAILED")
        assert "PRIVATE-INPUT" not in response.text
    stale = alice.patch(url, headers=key_header(), json=body | {"base_version": 2})
    expect_error(stale, 409, "VERSION_CONFLICT")
    assert stale.json()["error"]["details"] == {"current_version": 3}
    denied = alice.patch(
        url,
        headers=key_header(),
        json=body
        | {
            "operation": {"type": "remove_activity", "activity_id": locked_id},
        },
    )
    expect_error(denied, 409, "LOCKED_ACTIVITY")
    infeasible = alice.patch(
        url,
        headers=key_header(),
        json=body
        | {
            "operation": {
                "type": "add_activity",
                "title": "Expensive stop",
                "category": "food",
                "date": day,
                "start_time": "10:00",
                "end_time": "11:00",
                "cost": {"amount_minor": 999999, "basis": "group"},
            }
        },
    )
    expect_error(infeasible, 422, "ITINERARY_INFEASIBLE")
    assert infeasible.json()["error"]["details"] == {"conflict": "BUDGET_EXCEEDED"}
    with Session(auth_database) as db:
        assert persisted(db) == before
