"""Offline PR #16 evaluation. Run: python -m scripts.evaluate_feasibility --help."""

import argparse
import hashlib
import json
import math
import platform
import statistics
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns
from typing import Any

from app.domain.feasibility import (
    FeasibilityReport,
    InvalidFeasibilityInput,
    RepairResult,
)
from app.domain.feasibility_schedule import chronological_activities, validate_schedule
from app.domain.feasibility_temporal import ResolvedActivity, validate_temporal
from app.schemas.itinerary_proposals import ItineraryProposalModel
from app.services.feasibility import prepare_feasibility, validate_feasibility
from app.services.feasibility_repair import repair_schedule
from scripts.feasibility_scenarios import SEED, Scenario, scenarios


def candidate_model(result: RepairResult) -> ItineraryProposalModel | None:
    proposal = result.repaired_proposal
    if proposal is None:
        return None
    return ItineraryProposalModel.model_validate(
        {
            "days": [
                {
                    "date": day.date.isoformat(),
                    "activities": [
                        {
                            "candidate_id": a.candidate_id,
                            "start_time": a.start_time,
                            "end_time": a.end_time,
                        }
                        for a in day.activities
                    ],
                }
                for day in proposal.days
            ]
        }
    )


def preservation(s: Scenario, proposal: ItineraryProposalModel) -> dict[str, int]:
    """Compare delivered candidates by stable identity and resolved UTC duration.

    Extra/deleted/duplicated IDs are detected separately from duration equality.
    Unresolvable durations count as unmeasurable, never as preserved.
    """
    old_ids = [a.candidate_id for d in s.proposal.days for a in d.activities]
    new_ids = [a.candidate_id for d in proposal.days for a in d.activities]
    durations: list[dict[str, int]] = []
    for model in (s.proposal, proposal):
        snapshot = prepare_feasibility(model, s.context, s.evidence, s.policy)
        durations.append(
            {}
            if isinstance(snapshot, InvalidFeasibilityInput)
            else {
                a.candidate_id: a.duration_seconds
                for a in validate_temporal(snapshot).activities
            }
        )
    before, after = durations
    return dict(
        original_activities=len(old_ids),
        identity_preserved=int(Counter(old_ids) == Counter(new_ids)),
        durations_measurable=sum(cid in before and cid in after for cid in old_ids),
        durations_preserved=sum(
            cid in before and cid in after and before[cid] == after[cid]
            for cid in old_ids
        ),
    )


def issue_counts(report: FeasibilityReport) -> dict[str, int]:
    return dict(
        sorted(
            Counter(i.category for i in report.issues if i.severity == "error").items()
        )
    )


def evaluate(s: Scenario) -> dict[str, Any]:
    args = (s.proposal, s.context, s.evidence, s.policy)
    original = validate_feasibility(*args)
    result = repair_schedule(*args, fixed_candidate_ids=s.fixed_ids)
    if isinstance(original, InvalidFeasibilityInput):
        assert isinstance(result, InvalidFeasibilityInput)
        return dict(
            name=s.name,
            initial="INVALID",
            outcome="REJECTED",
            final="INVALID",
            before={},
            after={},
            returned_candidate=False,
        )
    assert isinstance(result, RepairResult)
    candidate = candidate_model(result)
    # A discarded prefix is never a repaired schedule. Failed attempts retain
    # the original in policy-level before/after measurements.
    final = (
        original
        if candidate is None
        else validate_feasibility(candidate, s.context, s.evidence, s.policy)
    )
    assert isinstance(final, FeasibilityReport)
    if result.outcome == "REPAIRED":
        assert candidate is not None and final.status == "FEASIBLE"
    return dict(
        name=s.name,
        initial=original.status,
        outcome=result.outcome,
        final=final.status,
        before=issue_counts(original),
        after=issue_counts(final),
        issue_codes=[i.code for i in original.issues],
        warning_codes=[i.code for i in original.issues if i.severity == "warning"],
        error_codes=[i.code for i in original.issues if i.severity == "error"],
        returned_candidate=candidate is not None,
        preservation=None if candidate is None else preservation(s, candidate),
        shifted=len(result.changes),
        displacement_seconds=sum(change.shift_seconds for change in result.changes),
        activities_considered=result.activities_considered,
        windows_considered=result.windows_considered,
        failure_code=result.failure_code,
        budget=None if original.budget is None else asdict(original.budget),
    )


def fraction(numerator: int, denominator: int) -> dict[str, int | float | None]:
    return dict(
        numerator=numerator,
        denominator=denominator,
        rate=None if denominator == 0 else numerator / denominator,
    )


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    accepted = [r for r in rows if r["outcome"] != "REJECTED"]
    # Only initially infeasible submissions are correction attempts. Calls for
    # already-feasible/unverified inputs and rejected inputs are counted apart.
    attempts = [r for r in accepted if r["initial"] == "INFEASIBLE"]
    returned = [r for r in accepted if r["returned_candidate"]]
    changed = [r for r in returned if r["shifted"]]
    before = Counter[str]()
    after = Counter[str]()
    for r in accepted:
        before.update(r["before"])
        after.update(r["after"])
    return dict(
        total=total,
        accepted=len(accepted),
        rejected=total - len(accepted),
        repair_api_submissions=total,
        repair_attempts=len(attempts),
        greedy_passes=sum(r["activities_considered"] > 0 for r in accepted),
        initial_feasibility=fraction(
            sum(r["initial"] == "FEASIBLE" for r in rows), total
        ),
        post_feasibility=fraction(sum(r["final"] == "FEASIBLE" for r in rows), total),
        outcomes=dict(sorted(Counter(r["outcome"] for r in rows).items())),
        initial_error_codes=dict(
            sorted(Counter(code for r in accepted for code in r["error_codes"]).items())
        ),
        initial_warning_codes=dict(
            sorted(
                Counter(code for r in accepted for code in r["warning_codes"]).items()
            )
        ),
        successful_repair=fraction(
            sum(r["outcome"] == "REPAIRED" for r in attempts), len(attempts)
        ),
        unsuccessful_repair=fraction(
            sum(r["outcome"] == "FAILED" for r in attempts), len(attempts)
        ),
        unverified_repair=fraction(
            sum(r["outcome"] == "UNVERIFIED" for r in attempts), len(attempts)
        ),
        before_errors=dict(sorted(before.items())),
        after_errors=dict(sorted(after.items())),
        reductions={
            category: fraction(before[category] - after[category], before[category])
            for category in ("overlap", "travel")
        },
        returned_candidates=len(returned),
        identity_preservation=fraction(
            sum(r["preservation"]["identity_preserved"] for r in returned),
            len(returned),
        ),
        duration_preservation=fraction(
            sum(r["preservation"]["durations_preserved"] for r in returned),
            sum(r["preservation"]["original_activities"] for r in returned),
        ),
        measurable_durations=sum(
            r["preservation"]["durations_measurable"] for r in returned
        ),
        shifted_activities=sum(r["shifted"] for r in returned),
        displacement_seconds=sum(r["displacement_seconds"] for r in returned),
        changed_candidates=len(changed),
        repair_activity_visits=sum(r["activities_considered"] for r in accepted),
        repair_window_visits=sum(r["windows_considered"] for r in accepted),
    )


def oracle(activities: tuple[ResolvedActivity, ...]) -> tuple[set[str], int]:
    """Quadratic detection oracle: later conflicted IDs, not all-pair output.

    Both implementations include canonical sorting and produce the same set.
    Count every same-day pair predicate, including non-overlapping pairs.
    """
    ordered = chronological_activities(activities)
    conflicted: set[str] = set()
    comparisons = 0
    prior: list[ResolvedActivity] = []
    for current in ordered:
        if prior and prior[0].day != current.day:
            prior = []
        for previous in prior:
            comparisons += 1
            if current.start_utc < previous.end_utc:
                conflicted.add(current.candidate_id)
        prior.append(current)
    return conflicted, comparisons


def detected(activities: tuple[ResolvedActivity, ...]) -> set[str]:
    return {i.candidate_ids[1] for i in validate_schedule(activities)}


def measure(
    function: Callable[[], object], repetitions: int, warmups: int
) -> dict[str, int | float]:
    if not 1 <= repetitions <= 1000 or not 0 <= warmups <= 100:
        raise ValueError("repetitions 1..1000; warmups 0..100")
    for _ in range(warmups):
        function()
    samples = []
    for _ in range(repetitions):
        start = perf_counter_ns()
        function()
        samples.append((perf_counter_ns() - start) / 1_000_000)
    ordered = sorted(samples)
    return dict(
        samples=repetitions,
        median_ms=statistics.median(samples),
        p95_ms=ordered[math.ceil(0.95 * repetitions) - 1],
    )


def benchmark(
    cases: tuple[Scenario, ...], repetitions: int, warmups: int
) -> dict[str, Any]:
    correctness = [evaluate(s) for s in cases]
    fixture_bytes = json.dumps(
        [
            dict(
                name=s.name,
                proposal=s.proposal.model_dump(mode="json"),
                context=s.context.model_dump(mode="json"),
                evidence=s.evidence.model_dump(mode="json"),
                policy=s.policy.model_dump(mode="json"),
                fixed_ids=sorted(s.fixed_ids),
            )
            for s in cases
        ],
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    timings = []
    overlaps = []
    for s in cases:
        args = (s.proposal, s.context, s.evidence, s.policy)
        timings.append(
            dict(
                name=s.name,
                validation=measure(
                    lambda: validate_feasibility(*args), repetitions, warmups
                ),
                repair=measure(
                    lambda: repair_schedule(*args, fixed_candidate_ids=s.fixed_ids),
                    repetitions,
                    warmups,
                ),
            )
        )
        if s.name.startswith("size_"):
            snapshot = prepare_feasibility(*args)
            assert not isinstance(snapshot, InvalidFeasibilityInput)
            activities = validate_temporal(snapshot).activities
            expected, comparisons = oracle(activities)
            assert detected(activities) == expected
            overlaps.append(
                dict(
                    name=s.name,
                    activities=len(activities),
                    days=len(s.proposal.days),
                    conflicted_later_ids=sorted(expected),
                    oracle_pair_checks=comparisons,
                    scan_comparisons_model=len(activities) - len(s.proposal.days),
                    route_index_entries=len(s.evidence.routes),
                    scan=measure(lambda: detected(activities), repetitions, warmups),
                    oracle=measure(lambda: oracle(activities), repetitions, warmups),
                )
            )
    return dict(
        schema_version=1,
        environment=dict(
            recorded_at_utc=datetime.now(UTC).isoformat(),
            python=sys.version,
            platform=platform.platform(),
            machine=platform.machine(),
            processor=platform.processor(),
            pydantic=version("pydantic"),
            seed=SEED,
            repetitions=repetitions,
            warmups=warmups,
            clock="perf_counter_ns",
            timing_unit="milliseconds",
            corpus_sha256=hashlib.sha256(fixture_bytes).hexdigest(),
            source_revision=source_revision(),
        ),
        correctness=dict(summary=summarize(correctness), scenarios=correctness),
        timings=timings,
        overlap_comparison=overlaps,
    )


def source_revision() -> str | None:
    """Record the local baseline commit; worktree changes are documented separately."""
    root = Path(__file__).resolve().parents[2]
    try:
        result = subprocess.run(
            ["git", "-c", f"safe.directory={root.as_posix()}", "rev-parse", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=40)
    parser.add_argument("--warmups", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = benchmark(scenarios(), args.repetitions, args.warmups)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["correctness"]["summary"], indent=2))


if __name__ == "__main__":
    main()
