"""Reviewed-path regressions using fictional dates, venues, prices and routes."""

import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Literal

import pytest
from pydantic import ValidationError

from app.domain.candidate_ranking import ComponentScores, RankedCandidate
from app.domain.feasibility import RepairResult
from app.domain.feasibility_availability import validate_availability
from app.domain.feasibility_budget import validate_budget
from app.domain.feasibility_temporal import validate_temporal
from app.providers.reviewed_places import PlaceSourceRecord, load_reviewed_places
from app.schemas.itinerary_proposals import ItineraryProposalModel
from app.services.feasibility import evaluate_snapshot
from app.services.reviewed_discovery import (
    ReviewedDiscovery,
    ReviewedSelection,
)
from app.services.reviewed_evidence import (
    ReviewedEvidence,
    repair_reviewed_schedule,
    resolve_reviewed_evidence,
)
from app.services.synthetic_review import _save_policy
from tests.test_reviewed_discovery import catalog_fixture
from tests.test_reviewed_places import NOW, destination_fixture, provenance, source_row
from tests.test_reviewed_routes import observation, routes
from tests.test_synthetic_discovery import snapshot_for

MONDAY = date(2027, 3, 1)
BUSINESS_HOURS = ((600, 720), (780, 960))


def hours(
    day: date,
    intervals: tuple[tuple[int, int], ...],
    *,
    previous: tuple[tuple[int, int], ...] | None = (),
) -> dict[str, object]:
    def row(anchor: date, windows: tuple[tuple[int, int], ...]) -> dict[str, object]:
        return {
            "date": anchor.isoformat(),
            "status": "known",
            "intervals": [
                {"start_minute": start, "end_minute": end} for start, end in windows
            ],
        }

    records = [row(day, intervals)]
    if previous is not None:
        records.append(row(day - timedelta(days=1), previous))
    return {"provenance": provenance("fixture-calendar"), "days": records}


def cost(
    amount: int,
    basis: Literal["per_person", "group"] = "per_person",
    *,
    estimated: bool = False,
) -> dict[str, object]:
    return {
        "amount_minor": amount,
        "basis": basis,
        "currency": "USD",
        "certainty": "estimated" if estimated else "confirmed",
        "provenance": provenance(
            "fixture-price",
            "application_estimate" if estimated else "original_observation",
        ),
    }


def resolve_fixture(
    path: Path,
    clocks: tuple[tuple[str, str], ...],
    *,
    day: date = MONDAY,
    opening_hours: dict[str, object] | None = None,
    prices: tuple[dict[str, object] | None, ...] = (),
    budget: int = 40_000,
    with_travel: bool = True,
) -> ReviewedEvidence:
    destination = destination_fixture()
    rows = [
        source_row(
            f"fixture-{index}",
            coordinates={"latitude": 1.5, "longitude": 1.51 + index / 100},
            hours=opening_hours,
            cost=prices[index] if index < len(prices) else None,
        )
        for index, _ in enumerate(clocks)
    ]
    catalog_path = path / "catalog.json"
    review = catalog_fixture(catalog_path, destination, *rows)
    trip = replace(
        snapshot_for(1),
        start_date=day,
        end_date=day,
        destination_label=destination.display_name,
        timezone=destination.timezone,
        traveler_count=3,
        budget_per_person_minor=budget,
    )
    catalog = load_reviewed_places(catalog_path, destination, review=review, as_of=NOW)
    # Fix the shortlist so ranking cannot filter out a deliberate constraint
    # violation before it reaches the independent validation boundary.
    by_index = {place.source.identity.entity_id: place for place in catalog.places}
    selected = [by_index[f"fixture-{index}"] for index, _ in enumerate(clocks)]
    discovery = ReviewedDiscovery(
        catalog.destination_id,
        catalog.catalog_version,
        tuple(
            ReviewedSelection(
                place,
                RankedCandidate(
                    place.candidate_id, rank, ComponentScores(0, 0, 0, 0, 0, 0)
                ),
            )
            for rank, place in enumerate(selected, start=1)
        ),
        trip,
        destination,
        catalog,
    )
    ids = [place.candidate_id for place in selected]
    proposal = ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": day.isoformat(),
                    "activities": [
                        {"candidate_id": key, "start_time": start, "end_time": end}
                        for key, (start, end) in zip(ids, clocks, strict=True)
                    ],
                }
            ]
        }
    )
    table = (
        routes(
            path / "routes.json",
            discovery.catalog,
            *(observation((a, b, "walking"), 300) for a, b in pairwise(ids)),
        )
        if with_travel and len(ids) > 1
        else None
    )
    return resolve_reviewed_evidence(
        proposal,
        trip,
        discovery,
        review=review,
        routes=table,
        as_of=NOW,
    )


@pytest.mark.parametrize(
    ("clock", "intervals", "previous", "expected"),
    [
        (("10:00", "12:00"), BUSINESS_HOURS, (), "available"),
        (("13:00", "16:00"), BUSINESS_HOURS, (), "available"),
        (("09:59", "10:40"), BUSINESS_HOURS, (), "closed"),
        (("15:20", "16:01"), BUSINESS_HOURS, (), "closed"),
        (("11:40", "13:20"), BUSINESS_HOURS, (), "closed"),
        (("10:00", "10:40"), (), (), "closed"),
        (("10:00", "10:40"), (), None, "unknown"),
        (("09:30", "10:00"), (), ((1320, 2040),), "available"),
        (("09:30", "10:01"), (), ((1320, 2040),), "closed"),
    ],
)
def test_dated_hours_and_sunday_carry(
    tmp_path: Path,
    clock: tuple[str, str],
    intervals: tuple[tuple[int, int], ...],
    previous: tuple[tuple[int, int], ...] | None,
    expected: str,
) -> None:
    evidence = resolve_fixture(
        tmp_path, (clock,), opening_hours=hours(MONDAY, intervals, previous=previous)
    )
    snapshot = evidence.snapshot
    (match,) = validate_availability(snapshot, validate_temporal(snapshot)).checks
    assert match.status == expected
    if previous:
        (window,) = match.windows.intervals
        assert window.start_utc == datetime(2027, 3, 1, 4, tzinfo=UTC)
        assert window.end_utc == datetime(2027, 3, 1, 16, tzinfo=UTC)
    if expected == "closed":
        result = repair_reviewed_schedule(
            evidence, fixed_candidate_ids=frozenset({evidence.places[0].candidate_id})
        )
        assert isinstance(result, RepairResult)
        assert result.original_report.status == "INFEASIBLE"
        assert _save_policy(result, preferences_applicable=False) == (False, False)


@pytest.mark.parametrize(
    ("day", "clock", "reason"),
    [
        (date(2027, 3, 14), ("02:10", "03:10"), "does not exist"),
        (date(2027, 11, 7), ("01:10", "02:10"), "ambiguous"),
    ],
)
def test_dst_gap_and_fold_preserve_hard_temporal_errors(
    tmp_path: Path, day: date, clock: tuple[str, str], reason: str
) -> None:
    evidence = resolve_fixture(tmp_path, (clock,), day=day)
    temporal = validate_temporal(evidence.snapshot)
    assert not temporal.activities
    assert any(
        i.code == "INVALID_LOCAL_TIME" and reason in i.message for i in temporal.issues
    )
    assert {issue.code for issue in temporal.issues} == {
        "OUTSIDE_DAILY_WINDOW",
        "INVALID_LOCAL_TIME",
    }
    report = evaluate_snapshot(evidence.snapshot)
    assert report.status == "INFEASIBLE"
    assert not any(issue.code == "PLACE_CLOSED" for issue in report.issues)


@pytest.mark.parametrize(
    ("day", "end_hour"),
    [
        (date(2027, 3, 14), 0),
        (date(2027, 11, 7), 1),
    ],
)
def test_local_end_of_day_with_seasonal_offsets(
    tmp_path: Path,
    day: date,
    end_hour: int,
) -> None:
    evidence = resolve_fixture(
        tmp_path,
        (("18:30", "19:00"),),
        day=day,
        opening_hours=hours(day, ((1110, 1140),)),
    )
    temporal = validate_temporal(evidence.snapshot)
    assert not temporal.issues
    (activity,) = temporal.activities
    assert activity.day == day and activity.duration_seconds == 1800
    assert activity.end_utc.date() == day + timedelta(days=1)
    assert activity.end_utc.hour == end_hour


@pytest.mark.parametrize(
    "clock", [("22:00", "01:00"), ("12:00", "12:00"), ("10:00+00:00", "11:00")]
)
def test_invalid_activity_ranges_cannot_roll_to_another_day(
    tmp_path: Path, clock: tuple[str, str]
) -> None:
    with pytest.raises(ValidationError):
        resolve_fixture(tmp_path, (clock,))


def test_invalid_reviewed_costs_and_estimated_hours_stay_out_of_catalog() -> None:
    suspect_hours = hours(MONDAY, BUSINESS_HOURS)
    suspect_hours["provenance"] = provenance("estimated-hours", "application_estimate")
    for fields in (
        {"cost": cost(101) | {"currency": "EUR"}},
        {"cost": cost(101) | {"amount_minor": 1.01}},
        {"cost": cost(0) | {"certainty": "unknown", "provenance": None}},
        {"hours": suspect_hours},
    ):
        with pytest.raises(ValidationError):
            PlaceSourceRecord.model_validate_json(json.dumps(source_row() | fields))


def test_unresolvable_hours_endpoint_is_not_a_closure(tmp_path: Path) -> None:
    spring = date(2027, 3, 14)
    evidence = resolve_fixture(
        tmp_path,
        (("10:00", "10:40"),),
        day=spring,
        opening_hours=hours(spring, ((135, 720),)),
        prices=(cost(0),),
    )
    temporal = validate_temporal(evidence.snapshot)
    assert not temporal.issues
    (match,) = validate_availability(evidence.snapshot, temporal).checks
    assert match.status == "unknown"
    assert match.windows.unknown_reasons == ("unresolved_window",)
    result = repair_reviewed_schedule(evidence)
    assert isinstance(result, RepairResult)
    assert [issue.code for issue in result.original_report.issues] == ["HOURS_UNKNOWN"]
    assert _save_policy(result, preferences_applicable=False) == (True, True)


CLOCKS = (
    ("09:00", "09:40"),
    ("10:00", "10:40"),
    ("11:00", "11:40"),
    ("12:00", "12:40"),
)


@pytest.mark.parametrize("estimated", [False, True])
def test_mixed_costs_preserve_group_basis_and_unknown_total(
    tmp_path: Path,
    estimated: bool,
) -> None:
    evidence = resolve_fixture(
        tmp_path,
        CLOCKS,
        prices=(
            cost(2500),
            cost(15000, "group"),
            None,
            cost(4000, estimated=estimated),
        ),
    )
    budget = validate_budget(evidence.snapshot)
    assert budget.summary.group_budget_minor == 120_000
    assert budget.summary.known_group_minor == 34_500
    assert budget.summary.confirmed_group_minor == (22_500 if estimated else 34_500)
    assert budget.summary.estimated_group_minor == (12_000 if estimated else 0)
    assert budget.summary.unknown_cost_count == 1
    charges = {
        charge.reference_id: charge.group_amount_minor for charge in budget.charges
    }
    assert [charges[place.candidate_id] for place in evidence.places] == [
        7500,
        15000,
        None,
        12000,
    ]
    report = evaluate_snapshot(evidence.snapshot)
    assert report.status == "UNVERIFIED"
    assert ("COST_ESTIMATED" in {issue.code for issue in report.issues}) is estimated
    result = repair_reviewed_schedule(evidence)
    assert isinstance(result, RepairResult)
    assert _save_policy(result, preferences_applicable=False) == (True, True)


@pytest.mark.parametrize(
    ("group_cents", "estimate", "hard_code"),
    [
        (119_997, False, None),
        (119_998, False, "BUDGET_EXCEEDED"),
        (119_998, True, "ESTIMATED_BUDGET_EXCEEDED"),
    ],
)
def test_exact_pennies_and_overruns_are_not_waived_by_unknown_cost(
    tmp_path: Path,
    group_cents: int,
    estimate: bool,
    hard_code: str | None,
) -> None:
    evidence = resolve_fixture(
        tmp_path,
        CLOCKS,
        prices=(cost(1), cost(group_cents, "group", estimated=estimate), None, cost(0)),
    )
    budget = validate_budget(evidence.snapshot)
    assert budget.summary.known_group_minor == group_cents + 3
    assert budget.summary.unknown_cost_count == 1
    by_id = {charge.reference_id: charge for charge in budget.charges}
    assert by_id[evidence.places[-1].candidate_id].group_amount_minor == 0
    assert by_id[evidence.places[-2].candidate_id].group_amount_minor is None
    errors = [issue for issue in budget.issues if issue.severity == "error"]
    assert [issue.code for issue in errors] == ([hard_code] if hard_code else [])
    if errors:
        assert errors[0].details.excess_minor == 1
    result = repair_reviewed_schedule(evidence)
    assert isinstance(result, RepairResult)
    assert _save_policy(result, preferences_applicable=False) == (
        (False, False) if hard_code else (True, True)
    )


def test_missing_travel_cannot_be_acknowledged_with_other_uncertainties(
    tmp_path: Path,
) -> None:
    evidence = resolve_fixture(tmp_path, CLOCKS[:2], with_travel=False)
    result = repair_reviewed_schedule(evidence)
    assert isinstance(result, RepairResult)
    assert {issue.code for issue in result.original_report.issues} == {
        "ROUTE_UNVERIFIED",
        "HOURS_UNKNOWN",
        "COST_UNKNOWN",
    }
    assert _save_policy(result, preferences_applicable=False) == (False, False)
