# PR #16 final review packet

2026-12-14, owner: user with Codex assistance. M1–M9 are human-approved and
committed; M9 commit `4d6e728` was verified before M10. M10 is implemented locally
for final review, not committed. No PR was created or modified remotely.

## Final implementation and ten milestones

The backend now accepts PR #15 proposals through bounded revalidation, evaluates
supported deterministic constraints, preserves uncertainty and cost certainty,
and offers one bounded greedy repair with full revalidation. All evidence remains
synthetic and provider-neutral. No live calls, persistence, endpoints or UI added.

| Milestone | Completed behavior / acceptance evidence |
| --- | --- |
| 1. Contracts and input boundary | Frozen domain values, strict bounded evidence/policy; reuses PR #15 acceptance; contract tests |
| 2. Temporal validation | Local dates/clocks, UTC elapsed duration, exact bounds, DST rejection; temporal tests |
| 3. Scheduling conflict detection | Canonical sort and maximum-end witnesses; seeded pairwise oracle and nested/touching tests |
| 4. Travel feasibility | Directed/mode hash indexes, integer seconds and buffer, missing/unavailable/zero distinction; travel tests |
| 5. Operating hours | Normalized dated UTC interval unions, overnight carry, full containment and explicit unknowns; availability tests |
| 6. Budget validation | Integer minor units, per-person/group totals, confirmed/estimated/unknown and duplicate identity checks; budget tests |
| 7. Aggregation and classification | Fixed execution/issue order, explicit coverage, error precedence, scoped FEASIBLE/INFEASIBLE/UNVERIFIED; service tests |
| 8. Greedy repair | Earliest-start/window jumping, fixed records, forward-only preservation, one pass and full revalidation; repair invariants/minute oracle tests |
| 9. Evaluation | 28 reproducible synthetic cases, six supported sizes, exact denominators, repeated timings, counts and oracle comparison; nine evaluation tests |
| 10. Final integration | 33 additional actual-contract/pipeline regressions, whole-PR review, complete backend gates, independent benchmark rerun and integration runbook |

M1–M9 commit history remains the evidence for reviewed milestones; see
[memory](memory.md) for individual commits and checks. M10 completion means
implemented and locally verified, not merged or human-approved.

## Full file inventory against local main

Final scope: **35 files**, counting committed M1–M9 and the four new M10 files.
This is the local main comparison, not a claim about a freshly fetched remote.
Only M10 tests/docs/measurement artifacts changed in this milestone.

Domain:

- [feasibility.py](../backend/app/domain/feasibility.py)
- [feasibility_temporal.py](../backend/app/domain/feasibility_temporal.py)
- [feasibility_schedule.py](../backend/app/domain/feasibility_schedule.py)
- [feasibility_travel.py](../backend/app/domain/feasibility_travel.py)
- [feasibility_availability.py](../backend/app/domain/feasibility_availability.py)
- [feasibility_budget.py](../backend/app/domain/feasibility_budget.py)
- [feasibility_repair.py](../backend/app/domain/feasibility_repair.py)

Boundary, services and evaluation:

- [feasibility schema](../backend/app/schemas/feasibility.py)
- [feasibility service](../backend/app/services/feasibility.py)
- [repair service](../backend/app/services/feasibility_repair.py)
- [evaluate_feasibility.py](../backend/scripts/evaluate_feasibility.py)
- [feasibility_scenarios.py](../backend/scripts/feasibility_scenarios.py)

Tests and fixtures:

- [feasibility_fixtures.py](../backend/tests/feasibility_fixtures.py)
- [test_feasibility_contracts.py](../backend/tests/test_feasibility_contracts.py)
- [test_feasibility_temporal.py](../backend/tests/test_feasibility_temporal.py)
- [test_feasibility_schedule.py](../backend/tests/test_feasibility_schedule.py)
- [test_feasibility_travel.py](../backend/tests/test_feasibility_travel.py)
- [test_feasibility_availability.py](../backend/tests/test_feasibility_availability.py)
- [test_feasibility_budget.py](../backend/tests/test_feasibility_budget.py)
- [test_feasibility_service.py](../backend/tests/test_feasibility_service.py)
- [test_feasibility_repair.py](../backend/tests/test_feasibility_repair.py)
- [test_feasibility_evaluation.py](../backend/tests/test_feasibility_evaluation.py)
- [test_feasibility_pipeline_regression.py](../backend/tests/test_feasibility_pipeline_regression.py) (M10 new)

Documentation and measured artifacts:

- [backend README](../backend/README.md)
- [DESIGN](DESIGN.md)
- [ADR 0019 assignment correction](adr/0019-structured-itinerary-proposals.md)
- [ADR 0020](adr/0020-deterministic-feasibility-engine.md)
- [instructions](instructions.md)
- [handoff](handoff.md)
- [memory](memory.md)
- [benchmark methodology/results](benchmarks/feasibility.md)
- [M9 measurements](benchmarks/feasibility-results.json)
- [M10 measurements](benchmarks/feasibility-final-results.json) (M10 new)
- [integration runbook](runbooks/feasibility.md) (M10 new)
- [this final review packet](pr16-final-review.md) (M10 new)

## Architecture and complexity

The [integration runbook](runbooks/feasibility.md) contains the final data-flow
diagram, exact public signatures, classification/outcome tables, supported/unsupported
constraints, policy, limits and PR #18 handoff. It is the maintained entry point.

Services depend on schemas/domain; domain modules import no HTTP, schema, service,
database or provider adapters (new AST regression checks that boundary). Pydantic
validates untrusted values; frozen dataclasses and tuples detach accepted input.
Shared PR #15 proposal/context/result models and acceptance code are unchanged.
Policy is explicit. No transaction or external I/O exists inside validators/repair.

Temporal validation is linear. Overlap uses O(n log n) sorting and a linear
maximum-end scan with O(n) space. Directed indexes build in expected O(c+r), followed
by chronological adjacent-leg checks. Availability sorts/merges opening intervals;
budget sums integer charges with canonical ordering. Conservative full public
validation/repair bounds are O(L+V log V) expected time and O(L+V) space, including
input preparation, evidence/windows and issues. At most one greedy pass and two
full validation calls occur inside repair_schedule. No minute search, all-pairs
route matrix or optimization framework. See ADR 0020 for variables and invariants.

## Final verification and benchmark

- Complete backend: **1,482 passed, 136 skipped, zero failed**, one pre-existing
  Starlette/httpx deprecation warning; all 33 new pipeline cases pass.
- Ruff lint and formatting pass (151 Python files); strict mypy app/scripts
  passes (80 sources); offline uv lock check confirms 41 packages unchanged.
- New-file editor diagnostics and diff whitespace checks pass.
- Ordinary tests block live HTTP. No opt-in PostgreSQL test was enabled and the
  development database was not accessed for destructive tests.
- Docker CLI is absent. Compose config was attempted and could not execute;
  unified-container compatibility and CI database results remain unverified.
- Tracked-file review finds only the intended .env.example and migration env.py
  filenames, no tracked real environment file. A targeted scan found no common
  private-key/Groq/Google/GitHub credential patterns. This is a limited check,
  not a claim of exhaustive security certification. No secret values are logged.

Final benchmark recorded 2026-12-14T22:54:24.893089+00:00 using unchanged APIs,
Python 3.12.16, Pydantic 2.14.3, Windows 11/AMD64 Intel Family 6 Model 186.
Every callable has 40 samples after three warmups; timings use perf_counter_ns,
median and nearest-rank p95. Complete correctness and corpus hash exactly match M9.

| Metric | Final actual result / denominator |
| --- | --- |
| Initial / post-policy feasibility | 9/28 / 17/28 total submissions |
| Accepted / rejected | 27 / 1 of 28 submissions |
| Correction attempts / actual greedy passes | 15 initially INFEASIBLE / 12 with activity visits |
| REPAIRED / FAILED / UNVERIFIED correction | 8/15 / 6/15 / 1/15 attempts |
| Other outcomes, never successful repairs | 9 already feasible, 3 initially unverified, 1 rejected |
| Overlap / travel error reduction | 99 -> 6 (93/99); 3 -> 0 (3/3) |
| Returned identity / duration preservation | 21/21 candidates; 270/270 original activities |
| Movement / displacement | 100 changes across nine candidates; 543,600 summed start-shift seconds |
| Actual greedy activity / window visits | 137 / 105 including failed prefixes |
| Maximum-size overlap validation | median 5.5083 ms, p95 8.0774 ms, 40 samples |
| Maximum-size overlap repair API | median 20.9920 ms, p95 25.7338 ms, 40 samples |

Only REPAIRED is successful. Complete unverified corrections may reduce conflicts
but remain unverified. Failed originals remain in before/after counts; rejected
inputs remain in feasibility denominators but not accepted error totals. Returned
candidate preservation excludes discarded prefixes. All durations are independently
resolved; unknown is never a preservation pass. Two budget failures remain one
confirmed and one estimated. Every metric definition, six-size latency table,
raw per-case measurement and reproduction command is in the
[benchmark report](benchmarks/feasibility.md).

The overlap oracle agrees for equivalent later-conflicted-ID detection; at 56
activities the derived scan predicate count is 42 versus 84 measured pair checks.
Production detection allocates structured witnesses and is slower here (median
0.1016 ms versus 0.0112 ms); no speedup claim or algorithm change follows. Four
activities/day cap pair counts. Timings do not prove asymptotic bounds, real-world
AI quality, global optimality or production SLAs.

## Review findings and limitations

No blocking production correctness/security issue was identified in this review.
The whole local-main diff was inventoried and reviewed for contract drift,
dependency direction, bounds, money/time semantics, error/coverage precedence,
identity preservation, unsafe I/O, credentials and unrelated scope. Independent
regressions now exercise the public composition rather than changing algorithms.

Intentional repeated validation and overlap sorting preserve safe standalone
interfaces and dependent-check suppression. They add constant-factor overhead;
there is no measured need for a cache or another abstraction. Direct proposal
reconstruction at service/test boundaries is small and explicit; no speculative
refactoring was introduced. AST import checks are focused architecture regression
guards, not a security sandbox for arbitrary Python.

Remaining limits: synthetic-only evidence; USD and selected/explicit expense scope;
no provider freshness guarantee; unknown free-text requirements; ambiguous DST
endpoints and unsupported overnight activities; conservative DST repair failure;
forward-only fixed-order greedy incompleteness; no saved locks/owner checks in
this in-memory seam. Failed greedy repair does not prove no feasible itinerary.
The current four-activity/day bound limits empirical asymptotic comparisons.

Review of protected paths shows no changes to dependencies/lockfile, PR #15
schemas/acceptance, frontend, database/migrations, CI or Compose. The ADR 0019
changes only correct PR #17/#18 assignment and preserve rights restrictions.
The unrelated untracked .vscode folder is untouched and unstaged.
No known static conflict with the existing Compose boundary was found; PR #17's
unified configuration is absent from the available refs, so compatibility with
that future branch/image must be checked there. No network fetch was performed.

## PR #18 integration handoff

Use validate_feasibility and repair_schedule with the existing shared models;
handle InvalidFeasibilityInput separately and preserve coverage/qualified warnings.
Only deliver a successful correction when outcome is REPAIRED. Never apply
attempted_changes on failure. Derive fixed IDs from authorized saved records;
callers must not self-authorize locks or source rights. Keep schema/version tags.

PR #18 owns source licensing/evidence normalization, unknown-result UX/persistence
policy, HTTP/error schemas, ownership, CSRF, idempotency, version checks, request
limits, provider budgets/deadlines and atomic final persistence. Current synthetic
contracts must not be relabeled to accept real data without a reviewed change.
Resolve field-level optimization/AI-transmission/storage/refresh/attribution/PDF
rights, including upstream restrictions, plus timezone, route freshness and price
certainty before real orchestration. See the runbook and ADRs 0017–0020.

## Ten interview questions

1. **Why validate Pydantic inputs again?** model_construct/model_copy can bypass
   validation; the public boundary checks actual stored values before domain work.
2. **Why frozen domain models?** They detach mutable transport structures and make
   validators predictable without coupling domain logic to HTTP or database models.
3. **Why maximum previous end rather than the adjacent interval?** A long enclosing
   interval can overlap later activities after a shorter adjacent interval ends.
4. **Does the detector enumerate every overlapping pair?** No; it returns one
   deterministic witness per later conflicted activity, keeping output linear.
5. **Why directed mode-specific route keys?** Reverse directions and transportation
   modes can have different durations; missing evidence is not a zero-time route.
6. **How are daylight-saving clocks validated?** Try both folds and UTC roundtrips;
   accept exactly one distinct instant, rejecting nonexistent/ambiguous endpoints.
7. **How do you prevent misleading affordability claims?** Integer cents, traveler
   basis, separate confirmed/estimated totals and null unknowns with qualified errors.
8. **What makes repair bounded and safe?** One forward pass, one candidate per known
   window, fixed-record/preservation guards and full revalidation before success.
9. **Does failed greedy repair prove impossibility?** No; earlier moves or reordering
   could solve schedules excluded by its deliberate fixed-order forward policy.
10. **What do these benchmarks establish?** Reproducible synthetic outcome accounting,
    oracle agreement and local timing; they do not establish real-world quality or SLAs.

## Three evidence-supported resume bullets

- Implemented a deterministic Python itinerary feasibility engine using immutable
  domain models, interval scans, directed route indexes and integer monetary checks,
  with 1,482 passing backend tests and 136 explicitly skipped database tests.
- Built bounded greedy scheduling repair with complete revalidation; evaluated 28
  synthetic scenarios, successfully repairing 8 of 15 initially infeasible inputs
  while separately reporting failures and uncertainty.
- Created a reproducible offline benchmark across six supported sizes through 56
  activities; verified identity preservation for 21 returned candidates and duration
  preservation for 270 activities, with 40-sample median/p95 latency measurements.

The test count is repository-wide, not a claim that all tests were newly authored
in this PR. Personal ownership wording must match the human's actual contribution.

## Suggested commit and PR title

Final milestone commit:
`test(feasibility): verify integration contracts and document final handoff`

PR title:
`Add deterministic itinerary feasibility validation and bounded scheduling repair`

## Paste-ready GitHub PR description

### Problem and resulting behavior

PR #15 produces typed proposals but does not establish scheduling feasibility.
This PR adds an offline deterministic backend engine for temporal, overlap,
directed travel, operating-hours and monetary constraints. It returns ordered
issues, coverage and scoped FEASIBLE/INFEASIBLE/UNVERIFIED reports; invalid input
is a separate typed result. Estimates and missing facts remain qualified.

An explicit repair API offers one bounded forward-shifting pass using earliest
starts and opening-window jumps. It preserves activity IDs, dates, durations,
storage/intended order and trusted fixed references. Only complete candidates
passing schema, preservation and full engine revalidation become REPAIRED.
Already-feasible, unverified and failed results remain separate; failed prefixes
are discarded. For example, an overlap can shift later visits while retaining
each visit's identity and duration, provided known routes, hours and day bounds fit.

### Approach and alternatives

Reuse PR #15 proposal/context contracts; validate evidence/policy with strict bounded
schemas and use detached frozen domain values. Sort then scan maximum prior ends,
use directed mode-specific hash indexes, normalize opening unions and aggregate
integer minor units. Direct earliest-start/window jumping avoids minute scanning
and solver dependencies. This greedy policy deliberately excludes earlier moves
and reordering; failure is not proof of unsatisfiability or global optimization.

### Tests and measured evidence

Local final backend: 1,482 passed, 136 PostgreSQL opt-in skips, zero failed; one
existing Starlette/httpx warning. Ruff lint/format and strict mypy app/scripts pass;
offline lock and whitespace checks pass. Includes 33 final pipeline cases plus
seeded overlap and repair oracles, immutability/preservation, exact bounds, DST,
unknown evidence, qualified budgets and negative final-revalidation tests.

Unchanged offline benchmark: 28 synthetic submissions; 15 initially infeasible
attempts yield eight successful, six failed and one unverified correction.
Initial/post-policy feasibility is 9/28 and 17/28. Identity is preserved in 21/21
returned complete candidates and duration in 270/270 activities. At 56 overlapping
activities, 40 samples after three warmups give validation median/p95
5.5083/8.0774 ms and repair API 20.9920/25.7338 ms. These are machine-dependent
synthetic measurements, not real-world AI quality or SLAs.

See [benchmark report](benchmarks/feasibility.md),
[integration runbook](runbooks/feasibility.md) and
[ADR 0020](adr/0020-deterministic-feasibility-engine.md) for denominators,
reproduction, algorithms, unsupported cases and rights requirements.

### Security, data, cost and compatibility

Strict synthetic-only evidence; no external API/LLM calls, paid services, new
dependencies or database access in the engine. No credentials, vendor dumps or
user data added. Safe invalid-input codes do not echo payloads. Existing PR #15
contracts, frontend, dependencies, CI, database and Compose definitions are unchanged.
No UI screenshots apply. The unrelated untracked .vscode directory is excluded.

PR #18 must resolve source rights for optimization, LLM transmission, storage,
refresh, attribution and PDF exports before enabling real evidence. It also owns
authorization, unknown-result handling, version/idempotency semantics and atomic
persistence. PR #17 owns unified Docker; its future image is not certified here.

### Migration, rollback and remaining verification

No database migration, persisted-data change, endpoint or feature activation.
Before external consumers exist, rollback is removal/revert of the added callable
modules and tests; later consumers require coordinated rollback. Existing CI's
isolated PostgreSQL job and teammate review remain pre-merge requirements.
Docker config/build could not run locally because Docker CLI is absent. No normal
development database was used. No live-data or production-deployment claim.

## Pre-merge verification checklist

- [x] Verify M9 commit before M10; inventory complete diff against local main.
- [x] Reuse unchanged actual PR #15 schemas/result/acceptance contracts.
- [x] Validate all repair outcomes, complete revalidation and preservation guards.
- [x] Run complete applicable database-free backend suite and 33 pipeline cases.
- [x] Run Ruff lint/format, strict mypy app/scripts and offline lock check.
- [x] Run offline benchmark; compare corpus hash and entire correctness section.
- [x] Qualify all denominators, certainty, operation counts and timing limitations.
- [x] Review tracked credentials/environment patterns and unrelated changes.
- [x] Update ADR, architecture, memory, handoff, runbook and benchmark evidence.
- [x] Keep .vscode untouched; index empty; no agent commit/push/merge.
- [ ] Human final review and final milestone commit on the feature branch.
- [ ] Observe required CI, including disposable PostgreSQL/migration checks.
- [ ] Check Compose/config/image when Docker and PR #17 configuration are available.
- [ ] Recheck base-main drift and resolve any actual integration conflicts before merge.
- [ ] Confirm PR #18 real-data paths remain gated on rights/evidence and integration policy.
