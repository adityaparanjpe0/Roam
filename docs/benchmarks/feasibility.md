# PR #16 Milestone 9: offline feasibility evaluation

Final Milestone 10 verification is recorded below in its own section. The original
M9 measurements are retained; current final status is in the
[integration runbook](../runbooks/feasibility.md).

Status: implemented locally for review, 2026-12-14; no commit by the agent.
M8 was verified committed at `af95e6d9c6f93126dabeb50fb4e1bda7829409eb`.
The engine and repair algorithms were not changed for these measurements.

## Reproduction and artifacts

From `backend`, using the existing locked environment, with no dependency sync:

```powershell
& .venv/Scripts/python.exe -m scripts.evaluate_feasibility --repetitions 40 --warmups 3 --output ../docs/benchmarks/feasibility-results.json
& .venv/Scripts/python.exe -m pytest tests/test_feasibility_evaluation.py -q
```

On POSIX use `.venv/bin/python` instead. The script is offline by construction:
only synthetic public models, direct engine/repair calls and a local Git revision
read; no environment credentials, provider adapters, HTTP, database or LLM calls.
The offline integration test denies socket connections. No new dependencies.
Reproduction overwrites the selected result file; save to another path to compare
runs. Correctness should repeat; timings and environment timestamps will differ.

- [Reusable evaluator](../../backend/scripts/evaluate_feasibility.py)
- [Synthetic generator](../../backend/scripts/feasibility_scenarios.py)
- [Automated metric tests](../../backend/tests/test_feasibility_evaluation.py)
- [Measured JSON results](feasibility-results.json), including every scenario,
  original budget certainty subtotals, failure codes, counts and per-case timings.

## Methodology and scenarios

The fixed corpus has **28 submissions**, not 28 randomly sampled real trips.
Fourteen named cases isolate or combine: feasible visits; cascading overlaps;
insufficient directed walking gaps; split opening windows; explicit closure;
overlap plus daily bounds; confirmed over-budget costs; estimated over-budget costs;
invalid duration; unknown cost; unknown hours; missing route; unsorted storage;
and a syntactically valid but ungrounded candidate rejected at the input boundary.
Two additional cases cover a fixed overlap and overlap with unknown cost. Twelve
size cases use 1, 4, 8, 16, 32 and 56 activities in feasible/overlapping variants.
The one-activity overlap variant necessarily has no conflict and is already feasible.

Visits are fictional hour-long museum/meal/walk stops in an invented district,
two travelers, USD minor units, destination-local America/New_York dates starting
2027-03-01. Typical directed walking evidence is 600 seconds plus 300 seconds
buffer. Default known opening windows span 08:00–20:00; split hours preserve a
midday gap. These are made-up inputs, not provider facts or real expenses.
All generated full itineraries respect PR #15's 14-day, 4-activity/day and 56-activity
bounds. Maximum-size trips stress the supported domain; no unbounded matrix.
Seed **1609** controls storage shuffling. Explicit edge scenarios are intentional,
not a representative distribution. Some cases repeat a configuration for scaling.

Corpus SHA-256 (canonical JSON inputs, including fixed IDs):
`486c4375fcf486d240217220bcc40d41394d7f76f405f1375961e1b3903c32b1`.
The JSON stores deterministic correctness separately from environment and timings.
Every returned candidate is independently revalidated through the actual unified
engine; a successful outcome must have a fully FEASIBLE final report. Failed
attempts' discarded prefixes never enter the delivered-candidate metrics. Their
original schedules remain in the before/after population. Complete unverified
candidates can reduce conflicts while remaining unsuccessful repairs.

Each callable is warmed up three times, then measured 40 times sequentially with
`perf_counter_ns`. Median uses the middle two samples; p95 is nearest rank
`ceil(0.95 * 40)`, the 38th sorted sample. Validation includes the validated boundary,
all checks and classification. Repair latency includes its boundary, initial
validation, greedy work when eligible, preservation checks and final validation
when a complete candidate exists. It is repair API latency, not isolated loop time.
Fixtures, preservation measurement and oracle assertions are outside those timings.

Recorded **2026-12-14T21:19:48.020145+00:00**, Windows 11 build 26300, AMD64,
Intel64 Family 6 Model 186 Stepping 2, Python 3.12.16 MSC v.1944,
Pydantic 2.14.3. Baseline revision is the M8 commit above; evaluator files were
uncommitted. No CPU affinity, governor, background-load isolation or confidence
intervals. A percentile from 40 samples describes this run only.

## Deterministic results and denominators

| Metric | Actual result | Definition / denominator |
| --- | ---: | --- |
| Total / accepted / rejected | 28 / 27 / 1 | Corpus submissions / valid boundary inputs / rejected inputs |
| Initial feasibility | 9/28 = 32.14% | Initial FEASIBLE reports / all submissions, including rejection |
| Repair API submissions | 28 | One untimed correctness call per corpus item |
| Correction attempts | 15 | Initially INFEASIBLE accepted items, including unsupported errors |
| Actual greedy passes | 12 | Items with positive measured activity-visit counters |
| Successful correction | 8/15 = 53.33% | REPAIRED / correction attempts |
| Unsuccessful correction | 6/15 = 40.00% | FAILED / correction attempts |
| Unverified correction | 1/15 = 6.67% | UNVERIFIED / correction attempts |
| Already feasible | 9 | Separate ALREADY_FEASIBLE outcomes, never repair successes |
| All unverified outcomes | 4 | Three initially unverified plus one corrected-but-unverified |
| Post-policy feasibility | 17/28 = 60.71% | Delivered FEASIBLE or retained original FEASIBLE / all submissions |
| Overlap witness reduction | 99 → 6; 93/99 = 93.94% | Net fewer representative errors / initial representative errors |
| Travel violation reduction | 3 → 0; 3/3 = 100% | Net fewer insufficient-gap errors / initial insufficient-gap errors |
| Returned complete candidates | 21 | Includes unchanged already-feasible/unverified; excludes rejected/failed |
| Identity preservation | 21/21 = 100% | Equal candidate-ID multisets / returned candidates |
| Duration preservation | 270/270 = 100% | Same independently resolved UTC duration / original activities in returned candidates |
| Measurable durations | 270/270 | Both original and returned UTC durations resolved; unknown is never a pass |
| Shifted activities | 100 | Applied changes summed across nine changed delivered candidates |
| Scheduling displacement | 543,600 seconds (151 hours) | Sum of forward start shifts across those 100 changes, not added trip duration |
| Greedy activity / window visits | 137 / 105 | Actual existing repair counters, including failed prefixes |

The 8 successes, 6 failures and 1 unverified correction partition the **15**
attempts. The other 13 submissions are nine already feasible, three initially
unverified and one rejected. Rejection is never included in successful repairs.
Zero-denominator rates are JSON `null`, not fabricated zero percent.
Identity measurement detects extra/deleted/duplicate IDs; it is separate from
duration measurement. Unresolved durations remain in the denominator and fail
the preservation numerator. Failed attempts return no candidate and are explicitly
excluded rather than automatically credited with preserved activities.

| Error category | Before | After |
| --- | ---: | ---: |
| Temporal | 5 | 5 |
| Representative overlaps | 99 | 6 |
| Travel shortfalls | 3 | 0 |
| Operating hours | 6 | 4 |
| Budget | 2 | 2 |

Counts sum **error issues** over the 27 accepted corpus items, not itineraries or
all overlapping pairs. Budget has **one confirmed** `BUDGET_EXCEEDED` and **one
estimated** `ESTIMATED_BUDGET_EXCEEDED`, before and after. Estimated expense is not
a confirmed real-world charge. Initial warnings are one COST_ESTIMATED, two
COST_UNKNOWN, four HOURS_UNKNOWN and three ROUTE_UNVERIFIED issues. Unknown cost
is null and never added as zero. JSON preserves separate budget subtotals.
Overlap-dependent travel checks can be skipped initially: travel reduction is the
engine's reported shortfalls, not an estimate of every initially hidden bad leg.
All returned candidates undergo full travel revalidation.

## Latency and size growth

Milliseconds **median / p95**, **40 samples per cell**, three warmups per callable.
The full corpus has 1,120 timed validation calls and 1,120 timed repair API calls;
warmups add 84 calls of each. Correctness calls are separate from this accounting.

| Size / scenario | Validation ms | Repair API ms |
| --- | ---: | ---: |
| 1 feasible | 0.1726 / 0.2440 | 0.3059 / 0.4677 |
| 1 overlap variant (already feasible) | 0.1745 / 0.3072 | 0.2825 / 0.3730 |
| 4 feasible | 0.4539 / 0.4882 | 0.7201 / 0.7612 |
| 4 overlapping | 0.4842 / 0.6160 | 1.7496 / 2.0057 |
| 8 feasible | 0.8071 / 0.9689 | 1.3383 / 1.5764 |
| 8 overlapping | 0.8404 / 0.9951 | 3.1739 / 3.9129 |
| 16 feasible | 1.5892 / 3.0549 | 2.5086 / 2.7651 |
| 16 overlapping | 1.5509 / 1.7112 | 5.5730 / 6.0021 |
| 32 feasible | 2.6273 / 2.9089 | 4.4916 / 4.7875 |
| 32 overlapping | 2.8037 / 3.0201 | 10.3007 / 10.6896 |
| 56 feasible | 4.4090 / 4.8175 | 7.2951 / 9.0166 |
| 56 overlapping | 4.5940 / 4.8453 | 18.0760 / 32.0572 |

From 4 to 56 overlapping activities, input count grows 14×, validation median
about 9.49× and repair median about 10.33×. These are measured endpoint ratios,
not extrapolations, speedup claims, or proof of asymptotic complexity. One-activity
API calls do no repair work and should not serve as a greedy-loop baseline.

## Equivalent overlap detection and operation counts

Both wrappers sort canonically and return the **set of later conflicted IDs**.
The production wrapper calls the unchanged maximum-end detector, constructing
its structured witnesses before reducing to that set. The straightforward oracle
compares every same-day pair and records later IDs directly; it does not build
the production diagnostics. Both include sorting, exclude temporal resolution,
and agree in all 12 size cases and seeded interval tests (nested, identical,
boundary-touching and shuffled intervals). This compares equivalent detection
results; it is not a fair microcomparison of identical output allocation work.

Overlapping size family, milliseconds median / p95, 40 samples per callable:

| Activities | Scan model / measured oracle predicates | Production detector ms | Pairwise oracle ms |
| --- | ---: | ---: | ---: |
| 1 | 0 / 0 | 0.0005 / 0.0006 | 0.0004 / 0.0006 |
| 4 | 3 / 6 | 0.0095 / 0.0099 | 0.0013 / 0.0014 |
| 8 | 6 / 12 | 0.0186 / 0.0807 | 0.0025 / 0.0027 |
| 16 | 12 / 24 | 0.0336 / 0.0355 | 0.0040 / 0.0042 |
| 32 | 24 / 48 | 0.0648 / 0.1170 | 0.0076 / 0.0079 |
| 56 | 42 / 84 | 0.1353 / 0.1494 | 0.0151 / 0.0154 |

The scan counts are **derived** `n - days` overlap predicates, not instrumented
measurements; sorting comparisons and max-end update predicates are excluded.
Oracle counts are incremented inside the actual pair loop: sum `k*(k-1)/2` per
day. At 56 activities, 14 days give 42 vs 84 overlap predicates; directed route
indexes contain 42 entries, without an all-pairs matrix. Actual maximum-size
repair visits 56 activities and 42 opening-window candidates, shifting 42 visits.
Window counters count candidate-loop visits, not normalization or all validator
work. The JSON includes counts/timings for the feasible family as well.

The oracle is faster on these overlap-heavy small inputs because it allocates
fewer diagnostic objects; no production optimization or crossover claim follows.
The four-activity/day cap bounds same-day pair work, so these size tests cannot
demonstrate quadratic growth as days increase. In a general unbounded single-day
kernel pairwise work is quadratic; the production sort-plus-scan remains
O(n log n) time and O(n) space, reporting representatives, not every pair.

## Complexity, invariants and limitations

For the engine, use the existing [ADR 0020](../adr/0020-deterministic-feasibility-engine.md)
bounds: O(L + V log V) time and O(L + V) space, where L is serialized input length
and V counts candidates, activities, route/evidence/expense records, opening
intervals and resulting issues (bounded per-record date lookups). Preparation and
normalization are included; hash-index construction is linear in entries, while
chronological ordering and interval union require sorting. Hash lookups use expected
constant-time dictionary operations. The greedy pass visits each activity and
candidate window at most once after preprocessing. Its public API does at most
two validations plus preparation, preservation checks and one bounded forward
pass, retaining the same total asymptotic bound, with larger constants. Early
unsupported/uncertain/already-feasible outcomes skip greedy work but still validate
the supplied input. The evaluator adds independent before/after validation and
preservation checks; its cost is not the isolated algorithm's cost. Repetition
count multiplies timed work. No routine CI test asserts a wall-clock threshold.

Invariants: deterministic fixed inputs and order; IDs/durations preserved; only
fully revalidated FEASIBLE candidates count as repaired; failure keeps original;
uncertainty never becomes proof. No earlier shifts, reorder, deletion, shortened
activity or relaxed constraint is allowed. Greedy failure does not prove that no
feasible schedule exists, and no global optimum is claimed. Fixed conflicts,
unknown facts, budget errors and DST representability remain existing limitations.

This corpus does not measure AI quality, real travel-time reliability, real prices,
user satisfaction, live provider latency, database throughput or production SLAs.
It covers correctness accounting and supported-scale synthetic performance only.
DST and other extensive invariants remain in M1–M8 regression suites, not a claim
of exhaustive scenario coverage here. PR #18 must resolve field-level licensing,
AI transmission, storage/refresh, attribution, export rights and evidence freshness
before real orchestration; see ADR 0020. M10 final verification is recorded below.

## Automated evidence

M9 adds **9 metric tests**, all passing in the final full backend regression:
**1,449 passed, 136 skipped**, one existing Starlette/httpx deprecation warning.
The focused M9 run also passed all nine tests. An independent untimed rerun exactly
matched all 28 saved correctness rows and their aggregate summary.
Skipped tests require opt-in isolated PostgreSQL; database checks were not enabled.
Final Ruff, formatting, strict typing and lock checks are recorded in
[project memory](../memory.md). Tests exercise hand-calculated rates/displacement,
separate outcome populations, unverified correction, negative preservation cases,
repeatability/immutability, seeded oracle comparisons, network denial and precise
percentile/sample accounting with a fake clock. Timings are evidence, not CI gates.

## Milestone 10 final rerun, 2026-12-14

Verified M9 committed as `4d6e72850b503d9ac58451582b71509071625298` before work.
Ran the unchanged evaluator with the same 40 repetitions and three warmups, writing
[separate final measured results](feasibility-final-results.json). The complete
correctness section and corpus SHA-256 exactly match M9. The original timing data
above were not replaced or selected for a better result.

Final run recorded at **2026-12-14T22:54:24.893089+00:00**, Python 3.12.16,
Pydantic 2.14.3, Windows 11 build 26300, AMD64 Intel Family 6 Model 186 Stepping 2.
The source baseline is the M9 commit; M10 tests/docs were uncommitted. Timing
differences reflect machine/run variability, not algorithm changes.

| Activities, overlapping family | Validation median / p95 ms | Repair API median / p95 ms |
| --- | ---: | ---: |
| 1, already feasible | 0.1851 / 0.5452 | 0.3132 / 0.8135 |
| 4 | 0.5525 / 1.0692 | 2.7739 / 4.1250 |
| 8 | 0.8094 / 1.8547 | 6.3572 / 8.1048 |
| 16 | 1.8980 / 3.0298 | 6.3342 / 9.5452 |
| 32 | 3.0428 / 4.4523 | 12.7278 / 16.6924 |
| 56 | 5.5083 / 8.0774 | 20.9920 / 25.7338 |

Forty samples per cell; median and nearest-rank p95 definitions above still apply.
From four to 56 overlapping activities, 14x input count produced about 9.97x
validation median and 7.57x repair API median. Nonuniform intermediate growth is
another reason these timings do not prove complexity or define production SLAs.
At 56, production overlap detection median/p95 was **0.1016/0.1961 ms** and the
equivalent-result oracle **0.0112/0.0115 ms**, with the same allocation caveat.
Operation counts remain 42 derived scan overlap predicates versus 84 measured
oracle predicates and 42 directed route-index entries.

Unchanged correctness: 28 submissions, 27 accepted, one rejected; initial FEASIBLE
9/28 and post-policy 17/28. Fifteen initially infeasible attempts give eight
REPAIRED, six FAILED and one UNVERIFIED; 12 enter a greedy pass. Separate nine
already-feasible and three initially unverified submissions are never successes.
Errors remain overlap 99 -> 6, travel 3 -> 0, hours 6 -> 4, temporal 5 -> 5,
budget 2 -> 2 (one confirmed, one estimated). Returned candidate identity is
21/21 and UTC duration preservation 270/270. One unverified delivered correction
is included in conflict reduction and movement totals, never successful repairs.
All denominator and discarded-prefix policies above remain unchanged.

Final full backend regression: **1,482 passed, 136 skipped, zero failed**, including
33 M10 pipeline cases; one existing Starlette/httpx deprecation warning. Ruff lint,
formatting (151 files), strict mypy app/scripts (80 sources), offline lock check,
editor diagnostics and whitespace checks pass. PostgreSQL opt-in checks were
skipped; Docker CLI is unavailable. See the [final review](../pr16-final-review.md)
for review findings, remaining checks and PR #18 handoff.
