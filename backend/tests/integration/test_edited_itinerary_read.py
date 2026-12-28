"""Read directly seeded M2 rows through the real authenticated GET route."""

from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Activity, PlannerRun, Trip, TripDay
from app.services.generation_snapshot import SCHEDULING_POLICY_V1
from tests.integration.test_itinerary_api import expect_error
from tests.integration.test_planner_storage import (
    LEG,
    NOW,
    REVIEWED,
    SOURCE,
    manual_receipt,
    run_for,
)
from tests.integration.test_reviewed_generation import create
from tests.integration.test_trip_crud_api import auth_database as auth_database
from tests.integration.test_trip_crud_api import browsers as browsers

pytestmark = pytest.mark.database


@pytest.fixture(autouse=True)
def read_from_scratch_database(auth_database, monkeypatch):
    monkeypatch.setattr(
        "app.services.itinerary_acceptance.get_engine", lambda: auth_database
    )


def seed(db, url, *, empty=False):
    trip = db.get_one(Trip, UUID(url.rsplit("/", 1)[-1]))
    generation = run_for(trip)
    generation.status, generation.completed_at, generation.committed_version = (
        "committed",
        NOW,
        2,
    )
    generation.result_snapshot = REVIEWED
    db.add(generation)
    db.flush()
    trip.version = 2
    db.add(manual_receipt(trip))
    trip.version = 3
    trip.end_date += timedelta(days=1)
    day = TripDay(trip=trip, local_date=trip.start_date)
    db.add_all([day, TripDay(trip=trip, local_date=trip.end_date)])
    start = NOW.replace(year=2027, month=3, day=1, hour=15)
    stops = []
    if not empty:
        for index, origin in enumerate(("reviewed", "reviewed", "user_entered")):
            stop = Activity(
                day=day,
                origin=origin,
                title=f"Fixture {index}",
                category="culture",
                starts_at=start + timedelta(hours=2 * index),
                ends_at=start + timedelta(hours=2 * index + 1),
                sort_order=2 - index,
                locked=index == 0,
            )
            if origin == "reviewed":
                stop.candidate_id = f"c_0000000{index}"
                stop.reviewed_source = SOURCE if index == 0 else SOURCE | LEG
                stop.location_label = "Reviewed label"
                stop.cost_basis = "per_person" if index == 0 else "group"
                stop.estimated_cost_minor = 0 if index == 0 else 500
                stop.cost_confidence = "user" if index == 0 else "estimated"
                if index == 1:
                    (
                        stop.travel_mode,
                        stop.travel_seconds,
                        stop.travel_buffer_seconds,
                    ) = ("walking", 300, 900)
            else:
                stop.location_label = "User meeting point"
            stops.append(stop)
        db.add_all(reversed(stops))
    db.flush()
    issues = []
    coverage = {
        "temporal": "not_applicable" if empty else "passed",
        "overlap": "not_applicable" if empty else "passed",
        "travel": "not_applicable" if empty else "unverified",
        "hours": "not_applicable" if empty else "unverified",
        "budget": "passed" if empty else "unverified",
        "preferences": "not_applicable",
    }
    if stops:
        issues = [
            {
                "code": code,
                "activity_ids": [str(stop.id)],
                "severity": "warning",
                "message": message,
            }
            for code, stop, message in (
                ("ROUTE_UNVERIFIED", stops[2], "Travel is unknown."),
                ("HOURS_UNKNOWN", stops[2], "Hours are unknown."),
                ("COST_UNKNOWN", stops[2], "Group charge is unknown."),
                ("COST_ESTIMATED", stops[1], "Cost estimated."),
            )
        ]
    trip.itinerary_metadata = REVIEWED | {
        "manually_edited": True,
        "saved_at": NOW.isoformat(),
        "evidence_as_of": NOW.isoformat(),
        "evidence_fresh_until": (NOW + timedelta(days=1)).isoformat(),
        "policy": SCHEDULING_POLICY_V1.model_dump(mode="json"),
        "validation": {
            "status": "FEASIBLE" if empty else "UNVERIFIED",
            "coverage": [
                {"category": key, "status": value} for key, value in coverage.items()
            ],
            "issues": issues,
        },
        "activity_history": {
            str(stop.id): {
                "observed_at": NOW.isoformat(),
                "hours_status": "verified",
                "travel_observed_at": NOW.isoformat() if i else None,
            }
            for i, stop in enumerate(stops[:2])
        },
    }
    trip.accepted_generation_id = generation.id
    db.flush()
    return trip, stops


def persisted(db):
    return [
        [tuple(row) for row in db.execute(select(table.__table__).order_by(table.id))]
        for table in (Trip, TripDay, Activity, PlannerRun)
    ]


@pytest.mark.parametrize("legacy_basis", [False, True])
def test_mixed_edited_itinerary_round_trips_without_writes(
    browsers, auth_database, legacy_basis
):
    alice, bob = browsers
    url = create(alice)
    with Session(auth_database) as db, db.begin():
        trip, stops = seed(db, url)
        if legacy_basis:
            stops[0].estimated_cost_minor = 100
            stops[2].estimated_cost_minor = 200
            stops[2].cost_confidence = "user"
            db.flush()
        user_total = 100 * trip.traveler_count if legacy_basis else 0
        ids, generation = (
            [str(stop.id) for stop in stops],
            str(trip.accepted_generation_id),
        )
        before = persisted(db)
    response = alice.get(url + "/itinerary")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["data_mode"] == "manual" and data["state"] == "saved"
    assert data["trip_version"] == 3 and data["generation_id"] == generation
    assert data["historical_generation"]["attribution"] == REVIEWED["attribution"]
    assert data["historical_generation"]["data_mode"] == "reviewed"
    assert data["validation"]["status"] == "UNVERIFIED"
    first, second, manual = data["days"][0]["activities"]
    assert [first["id"], second["id"], manual["id"]] == ids
    assert first["origin"] == "reviewed" and first["locked"]
    assert first["cost_certainty"] == "user"
    assert first["estimated_cost_minor"] == (100 if legacy_basis else 0)
    assert first["cost_basis"] == "per_person" and second["cost_basis"] == "group"
    assert (
        first["hours_status"] == "verified" and first["source"]["version"] == "test-v1"
    )
    assert first["travel_from_previous"] is None
    assert second["travel_from_previous"]["classification"] == "engine_estimate"
    assert second["travel_from_previous"]["duration_seconds"] == 300
    assert (
        manual["origin"] == "user_entered"
        and manual["location_label"] == "User meeting point"
    )
    assert manual["estimated_cost_minor"] == (200 if legacy_basis else None)
    assert manual["cost_certainty"] == ("user" if legacy_basis else "unknown")
    assert manual["cost_basis"] is None
    assert manual["travel_from_previous"]["status"] == "unavailable"
    assert manual["travel_from_previous"]["duration_seconds"] is None
    assert data["budget"]["known_group_minor"] == 500 + user_total
    assert data["budget"]["user_group_minor"] == user_total
    assert data["budget"]["unknown_cost_count"] == 1
    assert data["days"][1]["activities"] == []
    assert "candidate_id" not in first and "source_id" not in first["source"]
    expect_error(bob.get(url + "/itinerary"), 404, "RESOURCE_NOT_FOUND")
    with Session(auth_database) as db:
        assert persisted(db) == before


@pytest.mark.parametrize("retain_days", [True, False])
def test_empty_saved_distinguished_from_never_saved(
    browsers, auth_database, retain_days
):
    alice, _ = browsers
    url = create(alice)
    expect_error(alice.get(url + "/itinerary"), 404, "ITINERARY_NOT_FOUND")
    with Session(auth_database) as db, db.begin():
        trip, _ = seed(db, url, empty=True)
        if not retain_days:
            db.execute(delete(TripDay).where(TripDay.trip_id == trip.id))
            trip.itinerary_metadata = {
                key: value
                for key, value in trip.itinerary_metadata.items()
                if key != "activity_history"
            }
    response = alice.get(url + "/itinerary")
    assert response.status_code == 200, response.text
    assert response.json()["data_mode"] == "manual"
    days = response.json()["days"]
    assert len(days) == (2 if retain_days else 0)
    assert all(not day["activities"] for day in days)


@pytest.mark.parametrize(
    "corruption", ["unmarked", "bad_report", "missing_history", "first_leg"]
)
def test_invalid_storage_fails_closed(browsers, auth_database, corruption):
    alice, _ = browsers
    url = create(alice)
    with Session(auth_database) as db, db.begin():
        trip, stops = seed(db, url)
        metadata = dict(trip.itinerary_metadata)
        if corruption == "unmarked":
            del metadata["manually_edited"]
        elif corruption == "bad_report":
            metadata["validation"] = metadata["validation"] | {"status": "FEASIBLE"}
        elif corruption == "missing_history":
            del metadata["activity_history"]
        else:
            stops[0].reviewed_source = SOURCE | LEG
            stops[0].travel_mode = "walking"
            stops[0].travel_seconds, stops[0].travel_buffer_seconds = 300, 900
            metadata["activity_history"][str(stops[0].id)]["travel_observed_at"] = (
                NOW.isoformat()
            )
        trip.itinerary_metadata = metadata
    expect_error(alice.get(url + "/itinerary"), 503, "DATABASE_UNAVAILABLE")
