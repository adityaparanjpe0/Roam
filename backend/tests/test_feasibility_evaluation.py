"""Metric denominators, reproducibility and real offline benchmark integration."""

from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from random import Random

import pytest

from app.domain.feasibility import InvalidFeasibilityInput
from app.domain.feasibility_temporal import validate_temporal
from app.services.feasibility import prepare_feasibility
from scripts.evaluate_feasibility import (
    benchmark,
    detected,
    evaluate,
    measure,
    oracle,
    preservation,
    summarize,
)
from scripts.feasibility_scenarios import SEED, scenario, scenarios


def test_fixture_reproducibility_and_supported_bounds() -> None:
    assert scenarios() == scenarios()
    for s in scenarios():
        assert 1 <= len(s.proposal.days) <= 14
        assert all(1 <= len(d.activities) <= 4 for d in s.proposal.days)
        assert len(s.context.candidates) <= 56


def test_hand_calculated_denominators_and_retained_failures() -> None:
    cases = tuple(
        scenario(k, kind=k)
        for k in ("feasible", "overlap", "closed", "unknown_hours", "invalid")
    )
    rows = [evaluate(s) for s in cases]
    assert [r["outcome"] for r in rows] == [
        "ALREADY_FEASIBLE",
        "REPAIRED",
        "FAILED",
        "UNVERIFIED",
        "REJECTED",
    ]
    summary = summarize(rows)
    assert summary["total"] == 5 and summary["accepted"] == 4
    assert summary["repair_api_submissions"] == 5
    assert summary["repair_attempts"] == 2
    assert summary["successful_repair"] == dict(numerator=1, denominator=2, rate=0.5)
    assert summary["unsuccessful_repair"]["numerator"] == 1
    assert summary["initial_feasibility"]["numerator"] == 1
    assert summary["post_feasibility"]["numerator"] == 2
    assert summary["post_feasibility"]["denominator"] == 5
    assert rows[2]["before"] == rows[2]["after"]
    assert summary["reductions"]["overlap"]["numerator"] == 3
    assert summary["shifted_activities"] == 3
    assert summary["displacement_seconds"] == 16200
    assert summary["identity_preservation"]["denominator"] == 3
    assert summary["duration_preservation"]["denominator"] == 12


def test_uncertainty_after_actual_repair_is_never_success() -> None:
    s = scenario("overlap", kind="overlap")
    evidence = scenario("unknown", kind="unknown_cost").evidence
    row = evaluate(replace(s, evidence=evidence))
    assert row["outcome"] == "UNVERIFIED" and row["shifted"] == 3
    summary = summarize([row])
    assert summary["successful_repair"]["numerator"] == 0
    assert summary["unverified_repair"]["rate"] == 1
    assert summary["post_feasibility"]["numerator"] == 0


def test_preservation_detects_changed_duration_and_missing_identity() -> None:
    s = scenario("feasible")
    raw = s.proposal.model_dump(mode="json")
    raw["days"][0]["activities"][0]["end_time"] = "10:01"
    changed = type(s.proposal).model_validate(raw)
    assert preservation(s, changed)["identity_preserved"] == 1
    assert preservation(s, changed)["durations_preserved"] == 3
    raw["days"][0]["activities"].pop()
    missing = type(s.proposal).model_validate(raw)
    result = preservation(s, missing)
    assert result["identity_preserved"] == 0
    assert result["original_activities"] == 4


def test_repeated_correctness_is_deterministic_and_inputs_immutable() -> None:
    cases = scenarios()
    before = deepcopy(cases)
    assert [evaluate(s) for s in cases] == [evaluate(s) for s in cases]
    assert cases == before


def test_overlap_equivalent_task_and_operation_counts() -> None:
    s = scenario("maximum", 56, kind="overlap")
    snapshot = prepare_feasibility(s.proposal, s.context, s.evidence, s.policy)
    assert not isinstance(snapshot, InvalidFeasibilityInput)
    activities = validate_temporal(snapshot).activities
    expected, comparisons = oracle(activities)
    assert len(expected) == 42 and comparisons == 84
    assert detected(activities) == expected
    # Fixed-seed nested, identical, touching and unsorted interval kernels.
    rng = Random(SEED)
    anchor = activities[0]
    explicit = tuple(
        replace(
            anchor,
            candidate_id=f"c_{index:08x}",
            start_utc=anchor.start_utc + timedelta(minutes=start),
            end_utc=anchor.start_utc + timedelta(minutes=end),
        )
        for index, (start, end) in enumerate(((0, 10), (1, 2), (1, 2), (10, 11)))
    )
    assert detected(tuple(reversed(explicit))) == {"c_00000001", "c_00000002"}
    assert detected(explicit) == oracle(explicit)[0]
    for count in (0, 1, 4, 16, 56):
        generated = []
        for index in range(count):
            start = rng.randrange(10)
            end = start + rng.randrange(1, 12)
            generated.append(
                replace(
                    anchor,
                    candidate_id=f"c_{index:08x}",
                    start_utc=anchor.start_utc + timedelta(minutes=start),
                    end_utc=anchor.start_utc + timedelta(minutes=end),
                )
            )
        rng.shuffle(generated)
        assert detected(tuple(generated)) == oracle(tuple(generated))[0]


def test_benchmark_offline_and_samples_without_timing_thresholds(monkeypatch) -> None:
    import socket

    def deny(*args, **kwargs):
        raise AssertionError("Evaluation must not access the network")

    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    result = benchmark((scenario("size_4_overlap", kind="overlap"),), 2, 0)
    assert result["correctness"]["summary"]["successful_repair"]["rate"] == 1
    assert result["timings"][0]["repair"]["samples"] == 2
    assert result["overlap_comparison"][0]["oracle_pair_checks"] == 6


def test_budget_certainty_is_preserved_in_evaluation() -> None:
    confirmed = evaluate(scenario("confirmed", kind="budget"))
    estimated = evaluate(scenario("estimated", kind="estimated_budget"))
    assert confirmed["error_codes"] == ["BUDGET_EXCEEDED"]
    assert estimated["error_codes"] == ["ESTIMATED_BUDGET_EXCEEDED"]
    assert estimated["budget"]["confirmed_group_minor"] == 0
    assert estimated["budget"]["estimated_group_minor"] == 48000
    assert summarize([confirmed, estimated])["successful_repair"]["numerator"] == 0


def test_percentiles_and_warmups_use_expected_samples(monkeypatch) -> None:
    ticks = iter((0, 1_000_000, 0, 3_000_000, 0, 2_000_000))
    monkeypatch.setattr(
        "scripts.evaluate_feasibility.perf_counter_ns", lambda: next(ticks)
    )
    calls = []
    assert measure(lambda: calls.append(1), 3, 2) == dict(
        samples=3, median_ms=2.0, p95_ms=3.0
    )
    assert len(calls) == 5
    with pytest.raises(ValueError):
        measure(lambda: None, 0, 0)
    summary = summarize([])
    assert summary["successful_repair"]["rate"] is None
