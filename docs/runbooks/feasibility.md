# Deterministic feasibility and repair integration runbook

PR #16, Milestone 10; implemented locally for final review on 2026-12-14.
PR #15 contracts remain unchanged. This runbook documents a callable backend
interface, not an HTTP endpoint, saved-trip mutation or PR #18 orchestration.

## Architecture and public seam

```mermaid
flowchart TD
    P[PR 15 proposal and planning context] --> B[Validated input boundary]
    E[Synthetic evidence and explicit policy] --> B
    B -->|invalid| I[InvalidFeasibilityInput]
    B --> S[Detached immutable snapshot]
    S --> T[Temporal resolution]
    T --> O[Maximum-end overlap scan]
    T --> R[Directed travel gaps]
    T --> H[Operating-window containment]
    S --> M[Integer budget aggregation]
    O --> C[Ordered issues and coverage classification]
    R --> C
    H --> C
    M --> C
    T --> C
    C --> V[FEASIBLE / INFEASIBLE / UNVERIFIED]
    V --> G[Explicit repair_schedule call]
    G -->|eligible| F[One bounded forward pass with window jumps]
    F --> Q[Shared schema and preservation guard]
    Q --> W[Complete unified revalidation]
    W --> X[REPAIRED only if FEASIBLE]
    G --> Y[ALREADY_FEASIBLE / UNVERIFIED / FAILED]
    W --> Y
```

Arrows describe dependencies, not provider requests. Travel independently reuses
the overlap detector to suppress misleading dependent diagnostics; the engine
has a fixed temporal, overlap, travel, hours, budget, preferences execution order.
Temporal errors retain resolvable records for independent checks. Unresolved
multi-activity days do not invent adjacency through missing records. Coverage
tracks skipped work so absence of issues cannot certify a pass.

Import these public functions directly:

```python
from app.services.feasibility import prepare_feasibility, validate_feasibility
from app.services.feasibility_repair import repair_schedule
```

| Function | Inputs | Result |
| --- | --- | --- |
| prepare_feasibility | ItineraryProposalModel, PlanningContext, FeasibilityEvidence, FeasibilityPolicyInput | FeasibilitySnapshot or InvalidFeasibilityInput |
| validate_feasibility | Same four input models | FeasibilityReport or InvalidFeasibilityInput |
| repair_schedule | Same four input models; keyword-only fixed_candidate_ids: frozenset[str] | RepairResult or InvalidFeasibilityInput |

Use the actual shared [PR #15 models](../../backend/app/schemas/itinerary_proposals.py)
and [evidence/policy schemas](../../backend/app/schemas/feasibility.py). The public
services revalidate model storage, including bypassed model_copy/model_construct
values. Schema validity alone is not feasibility. Keep the separate PR #15
ProposalResult.feasibility=`not_checked`; never rewrite it to imply a certificate.
The immutable [domain contracts](../../backend/app/domain/feasibility.py) are
internal values; direct dataclass construction does not validate inputs.

The snapshot is detached, immutable and still `not_checked`. Reports contain
ordered issues, coverage, qualified budget subtotals, scoped status and a
repair_eligible hint. Do not construct a second custom validator or infer validity
from an empty issue list in an individual check.

## Outcome and uncertainty policy

| Result | Meaning / consumer obligation |
| --- | --- |
| InvalidFeasibilityInput | Invalid context/proposal/evidence/policy/fixed IDs; separate from an infeasible itinerary. Safe code and optional PR #15 rejection code, no echoed payload. |
| INFEASIBLE | At least one supported error. Errors dominate warnings; retain useful independent results. |
| UNVERIFIED | No errors, but warnings or incomplete required coverage. Never certify or count as repair success. |
| FEASIBLE | Supported synthetic checks pass; not a real-world guarantee or complete-trip affordability claim. |
| ALREADY_FEASIBLE | Original passes; zero greedy work and no correction credit. |
| REPAIRED | Complete candidate passes PR #15 schema, independent preservation and full unified revalidation. Only successful repair outcome. |
| UNVERIFIED repair | Unchanged uncertain original or complete corrected-but-uncertain candidate; inspect changes/final_report. |
| FAILED repair | Unsupported error, failed pass or invalid final candidate. No delivered partial proposal; attempted_changes are diagnostic only. |

Inspect the tagged result before accessing report fields. Required evidence cannot
be replaced with zeros or unrestricted hours. Preserve warnings with errors. A
missing route, unavailable route, wrong transportation mode and valid zero-duration
route have distinct behavior. Route keys are directed `(origin, destination, mode)`.
An insufficient gap reports available/required/shortfall seconds, including buffer.
Legs involving overlap participants are skipped rather than diagnosed twice.

Money is strict nonnegative integer USD minor units. Selected effective activity
costs and explicit shared expenses are counted once; per-person costs multiply by
travelers, group costs do not. The cap is per-person budget times travelers across
the whole trip. Explicit evidence overrides an activity's context estimate.
Confirmed subtotal alone exceeding the cap gives BUDGET_EXCEEDED; including
estimates exceeding it gives ESTIMATED_BUDGET_EXCEEDED. Estimates remain estimates,
even when the planning constraint fails. Unknown amounts remain null; unlisted
flights, lodging, meals or other categories are not implicitly covered or free.
Equal prices under distinct expense IDs do not establish economic duplication;
PR #18 must supply each expense once with stable identity.

## Supported constraints and bounds

- Exact PR #15 date coverage/order, unique selected IDs and supplied candidate refs.
- Destination-local IANA timezone endpoints; ambiguous/nonexistent clocks rejected
  without offsets/fold guessing; elapsed UTC duration and local scheduling bounds.
- Half-open intervals: touching endpoints pass; nested/identical/unsorted intervals
  produce deterministic representative overlap witnesses, not all overlapping pairs.
- Consecutive same-day directed walking/driving evidence plus integer-second buffer.
  No cross-day, hotel, airport or inferred co-location legs.
- Dated opening-window unions, split hours, previous-day overnight carry, inclusive
  opening/exact closing containment. Negative closure needs complete relevant
  anchors; DST-unresolved hours remain unknown.
- Selected activity/shared-expense integer budgets with explicit certainty.
- Optional fixed selected candidate IDs for in-memory repair; these are not saved
  authorization, ownership enforcement or persistence locks.

Public limits remain 14 days, 4 activities/day, 56 activities/candidates, 112 routes,
56 shared expenses, 15 anchor dates/candidate, 24 intervals/anchor, 256 KiB evidence,
and existing PR #15 context/output bounds. Policy is explicit, not a guessed default.
Minute clocks cannot express 24:00; 23:59 is the final representable activity end.
Overnight activities are unsupported although overnight opening hours are supported.
Natural-language requirements are not mechanically verified; nonempty free text
leaves explicit uncertainty. Interest labels are nonbinding hints.

## Algorithms, correctness and complexity

Let n be activity count, c candidate count, r routes, h relevant opening windows,
s shared expenses, L serialized input size and V total records/windows/issues.
Installed timezone rules are treated as fixed; deterministic input results require
the same timezone database and policy.

| Component | Time | Auxiliary/result space |
| --- | --- | --- |
| Temporal resolution | O(n + days) | O(n) |
| Maximum-end overlap | O(n log n) sorting + O(n) scan | O(n) |
| Route indexing / gap checks | O(c + r + n log n) expected | O(c + r + n) |
| Availability | Index records, O(h log h) union, O(log h) containment per query | Linear in records/windows/results |
| Budget | Linear accumulation plus canonical charge ordering O((c+s) log(c+s)) upper bound | O(c+s+n) |
| Complete public validation / repair | Conservative O(L + V log V) expected | O(L + V) |

The maximum-end scan retains the latest end in the preceding same-day prefix;
checking only the immediately preceding activity misses enclosing intervals.
Hash lookup uses expected constant time; sorting and diagnostic construction still
cost work. Reusing a detector in multiple checks adds a constant number of scans,
not a pair matrix. No refactor to cache those scans was justified in final review.

Repair computes max(original start, daily start, corrected predecessor end + directed
travel + buffer), rounds upward to a representable minute and visits known opening
windows in order. Unlike minute scanning, it tries at most one start per normalized
window, never scans every minute or invokes a solver. Missing evidence blocks
movement; unknown unchanged facts stay uncertain. Each activity and its candidate
windows are visited at most once after preprocessing. There is one greedy pass
and at most two unified validation calls in repair_schedule. Counters cover greedy
visits, not all preprocessing, validation or normalization work.

Preservation guards require stable IDs/counts, original storage and intended
chronological order, dates, elapsed UTC duration AND original wall-clock span,
forward-only shifts and unchanged fixed records. The service never delivers a
failed prefix, removes activities, shortens them, or relaxes evidence or policy.
Complete candidates undergo schema, preservation and full feasibility checks.

The algorithm is incomplete: A 09:00–10:00 followed by fixed B 09:30–10:30 can fail
although moving A earlier to 08:30–09:30 would work. Reordering is also excluded.
An ambiguous direct DST candidate can fail even if a later unique clock would fit.
Budget/duration errors cannot be repaired by permitted shifting. Failed does not
prove unsatisfiability; REPAIRED does not imply a globally optimal itinerary.

## Final checks and benchmark reproduction

From `backend`, use the existing locked environment, no sync or installation:

```powershell
& .venv/Scripts/python.exe -m pytest tests/test_feasibility_pipeline_regression.py -q
& .venv/Scripts/python.exe -m pytest -q
& .venv/Scripts/python.exe -m ruff check .
& .venv/Scripts/python.exe -m ruff format --check .
& .venv/Scripts/python.exe -m mypy app scripts
& .venv/Scripts/python.exe -m scripts.evaluate_feasibility --repetitions 40 --warmups 3 --output ../docs/benchmarks/feasibility-final-results.json
```

On POSIX substitute `.venv/bin/python`. From the repository root run
`git diff --check` and inspect the index before staging. The benchmark writes only
its explicitly selected output; choose another filename to retain prior evidence.
[Methodology and both measured runs](../benchmarks/feasibility.md) define populations,
derived/measured operation counts, percentiles, sample counts and timing limitations.
The original M9 results remain intact; the final M10 JSON is separate.

Final backend run: **1,482 passed, 136 skipped, zero failed**, one existing
Starlette/httpx deprecation warning. All 33 M10 pipeline cases pass in that suite.
Ruff lint passes; format checks 151 files; strict mypy app/scripts checks 80 sources;
offline uv lock check confirms 41 unchanged packages. No live HTTP in ordinary
tests; explicit fake transports are required. New pipeline editor diagnostics pass.

Database skips are deliberate. Do not set TEST_DATABASE_ADMIN_URL to the development
database. Existing CI provisions disposable PostgreSQL and runs the opt-in marker;
that CI result has not been observed here. Docker CLI is absent, so local Compose
config/build was not verified. The checkout contains only its existing database
Compose definition, not PR #17's future unified application configuration. Static
review shows no PR #16 environment, dependency, frontend, database, migration,
workflow, port, image or Compose changes. This avoids known configuration conflicts
but cannot certify an unseen PR #17 branch or image. Do not install infrastructure
or start the development database to clear this review limitation.

## PR #18 handoff and rights gate

PR #18 should consume these functions without duplicating validation or mutating
reports. It owns HTTP contracts/error mapping, candidate/evidence acquisition,
source-controlled policy, stable identity mapping and trusted fixed IDs derived
from authorized saved records. It must explicitly decide how to present/reject
UNVERIFIED outcomes; PR #16 grants no permission to persist them as verified.

PR #18 also owns owner-filtered access, CSRF/idempotency/version handling, bounded
generation orchestration, provider deadlines/quotas, final version recheck and
atomic persistence of a complete authorized revision. No transaction spans LLM or
provider requests. Revalidate the final canonical candidate with matching evidence
and policy. Applying tentative failure diagnostics is forbidden.

All current evidence contracts deliberately accept **synthetic only**. Enabling
real provider evidence requires a reviewed contract/architecture change, not merely
changing a source label. Resolve [ADR 0017](../adr/0017-google-places-discovery.md),
[ADR 0018](../adr/0018-routing-foundation.md),
[ADR 0019](../adr/0019-structured-itinerary-proposals.md) and
[ADR 0020](../adr/0020-deterministic-feasibility-engine.md): field-level rights for
deterministic scheduling/optimization, LLM transmission, storage/refresh/retention,
attribution and PDF redistribution, including upstream location restrictions.
An adapter switch, paraphrasing or attribution alone does not establish permission.
Do not transmit ordinary Google Places/Routes content to an LLM without documented
permission. Do not scrape or ingest unlicensed travel material.

Before real-data orchestration, prove timezone/date/overnight-hours coverage,
mode/direction/freshness of routes, price certainty/currency/basis, and an explicit
unknown-data policy. Until then retain a fake-backed path and the strict $0 boundary.
Future improvements need evidence: wider DST search, richer locks, additional
currencies, complete expense coverage and optimization are not implemented here.
