"""Deterministic fictional scenarios using public contracts, never providers."""

from dataclasses import dataclass, replace
from datetime import date, timedelta
from random import Random
from typing import Any

from app.schemas.feasibility import FeasibilityEvidence, FeasibilityPolicyInput
from app.schemas.itinerary_proposals import ItineraryProposalModel, PlanningContext

SEED = 1609
SIZES = (1, 4, 8, 16, 32, 56)


@dataclass(frozen=True)
class Scenario:
    name: str
    proposal: ItineraryProposalModel
    context: PlanningContext
    evidence: FeasibilityEvidence
    policy: FeasibilityPolicyInput
    fixed_ids: frozenset[str] = frozenset()


def clock(minute: int) -> str:
    return f"{minute // 60:02}:{minute % 60:02}"


def scenario(name: str, count: int = 4, *, kind: str = "feasible") -> Scenario:
    """One to four activities/day, up to the real 14-day/56-activity limits.

    Fictional museum/meal/walk visits last 60 minutes; directed walking legs
    require ten minutes plus a five-minute policy buffer. No real prices/hours.
    """
    if not 1 <= count <= 56:
        raise ValueError("count must be within supported proposal limits")
    first = date(2027, 3, 1)
    day_count = (count + 3) // 4
    candidates: list[dict[str, Any]] = []
    facts: list[dict[str, Any]] = []
    routes: list[dict[str, Any]] = []
    days: list[dict[str, Any]] = []
    rng = Random(SEED)
    for d in range(day_count):
        current = first + timedelta(days=d)
        activities = []
        for slot in range(min(4, count - d * 4)):
            index = d * 4 + slot
            cid = f"c_{index:08x}"
            start = 540 + slot * (30 if kind in {"overlap", "combined"} else 90)
            if kind == "travel":
                start = 540 + slot * 65
            candidates.append(
                dict(
                    candidate_id=cid,
                    label=f"Fictional visit {index}",
                    category="culture",
                    estimated_duration_minutes=60,
                    estimated_cost_minor=None,
                    cost_source="unknown",
                    availability="unknown",
                    data_source="synthetic",
                )
            )
            activities.append(
                dict(
                    candidate_id=cid,
                    start_time=clock(start),
                    end_time=clock(start + 60),
                )
            )
            intervals = [{"start_minute": 480, "end_minute": 1200}]
            if kind == "split_hours":
                intervals = [
                    {"start_minute": 480, "end_minute": 540},
                    {"start_minute": 720, "end_minute": 1200},
                ]
            if kind == "closed":
                intervals = []
            availability = [
                dict(
                    date=(current - timedelta(days=1)).isoformat(),
                    status="known",
                    intervals=[],
                ),
                dict(date=current.isoformat(), status="known", intervals=intervals),
            ]
            certainty = "estimated" if kind == "estimated_budget" else "confirmed"
            amount = 6000 if kind in {"budget", "estimated_budget"} else 100
            cost: dict[str, Any] = dict(
                amount_minor=amount,
                currency="USD",
                basis="per_person",
                certainty=certainty,
                source="synthetic",
            )
            if kind == "unknown_cost":
                cost.update(amount_minor=None, certainty="unknown")
            facts.append(
                dict(
                    candidate_id=cid,
                    location_id=f"synthetic:{index}",
                    availability=[] if kind == "unknown_hours" else availability,
                    cost=cost,
                )
            )
            if slot and kind != "missing_route":
                routes.append(
                    dict(
                        origin_id=f"synthetic:{index - 1}",
                        destination_id=f"synthetic:{index}",
                        travel_mode="walking",
                        status="available",
                        distance_meters=500,
                        duration_seconds=600,
                        provider="mock",
                        mode="mock",
                        traffic_aware=False,
                        observed_at=None,
                        attribution={"google_maps_required": False},
                        warnings=["SIMULATED_ROUTE", "ESTIMATE_NOT_GUARANTEE"],
                    )
                )
        if kind == "unsorted":
            rng.shuffle(activities)
        days.append(dict(date=current.isoformat(), activities=activities))
    preferences = dict(
        destination_label="Fictional museum district",
        title=None,
        timezone="America/New_York",
        start_date=first.isoformat(),
        end_date=(first + timedelta(days=day_count - 1)).isoformat(),
        traveler_count=2,
        budget_per_person_minor=10000,
        currency="USD",
        interests=["culture", "food"],
        free_text_constraints=None,
    )
    policy = FeasibilityPolicyInput(
        daily_start_minute=480,
        daily_end_minute=660 if kind == "combined" else 1200,
        min_activity_seconds=60,
        max_activity_seconds=1800 if kind == "duration" else 14400,
        travel_buffer_seconds=300,
        travel_mode="walking",
    )
    proposal = ItineraryProposalModel.model_validate({"days": days})
    if kind == "invalid":
        # Syntactically valid PR #15 proposal, semantically ungrounded candidate.
        days[0]["activities"][0]["candidate_id"] = "c_ffffffff"
        proposal = ItineraryProposalModel.model_validate({"days": days})
    return Scenario(
        name,
        proposal,
        PlanningContext.model_validate(
            dict(schema_version="1", preferences=preferences, candidates=candidates)
        ),
        FeasibilityEvidence.model_validate(dict(candidates=facts, routes=routes)),
        policy,
    )


def scenarios() -> tuple[Scenario, ...]:
    base = [
        scenario(kind, kind=kind)
        for kind in (
            "feasible",
            "overlap",
            "travel",
            "split_hours",
            "closed",
            "combined",
            "budget",
            "estimated_budget",
            "duration",
            "unknown_cost",
            "unknown_hours",
            "missing_route",
            "unsorted",
            "invalid",
        )
    ]
    fixed = scenario("fixed_overlap", kind="overlap")
    base.append(
        Scenario(
            fixed.name,
            fixed.proposal,
            fixed.context,
            fixed.evidence,
            fixed.policy,
            frozenset({"c_00000001"}),
        )
    )
    uncertain = scenario("overlap_unknown_cost", kind="overlap")
    base.append(
        replace(uncertain, evidence=scenario("unknown", kind="unknown_cost").evidence)
    )
    for count in SIZES:
        for kind in ("feasible", "overlap"):
            base.append(scenario(f"size_{count}_{kind}", count, kind=kind))
    return tuple(base)
