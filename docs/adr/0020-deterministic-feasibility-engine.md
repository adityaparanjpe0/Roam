# ADR 0020: Synthetic deterministic feasibility boundary

- Date: 2026-12-14
- Owner: user with Codex assistance
- Status: plan approved; Milestone 1 implemented locally for review, not committed
- Supersedes: PR #17 orchestration assignment in ADR 0019; PR #17 now owns the
  unified Docker environment and PR #18 owns orchestration and source rights.

## Decision and implemented scope

Milestone 1 adds immutable [domain contracts](../../backend/app/domain/feasibility.py),
bounded [input schemas](../../backend/app/schemas/feasibility.py), and
[prepare_feasibility](../../backend/app/services/feasibility.py). It returns either
an InvalidFeasibilityInput or a detached FeasibilitySnapshot explicitly marked
feasibility=not_checked. It does not run validators, classify feasibility, repair,
generate proposals, call providers, connect to a database, or expose an endpoint.
Output report/repair dataclasses describe future contracts, not implemented behavior.

Reuse PR #15's PlanningContext, ItineraryProposalModel, accept_proposal, and
to_domain conversion without changing them. Acceptance still checks schema,
exact ordered trip dates, membership and globally unique candidate references.
Candidate IDs identify proposal activities; persisted UUID assignment remains
PR #18 work. A structurally accepted overlapping itinerary is deliberately still
not_checked in M1.

The service revalidates internal model instances, including model_copy or
model_construct bypasses. Extract original values before JSON encoding: Pydantic's
schema-driven serializer can normalize a bypassed boolean integer into 1, hiding
an invalid input. Dates become ISO strings for the existing strict date parser.
Unknown copied keys remain present for extra=forbid. Invalid results contain only
fixed category/acceptance codes, never rejected content. These are typed Python
entry points; callers must supply instances of the declared input model classes.

Domain snapshots use frozen dataclasses and tuples, including copies of mutable
PR #15 interests and PR #14 route warnings. Domain construction alone is not runtime
validation. Keep untrusted callers behind this service. Domain values import no
FastAPI, database models, provider implementation or schema module.

## Evidence, units and bounds

- Evidence source is synthetic only. Route evidence reuses RouteEstimateResponse
  checks and requires mock provider/mode; conversion yields existing RouteEstimate
  domain values. Metadata is an input restriction, not proof that someone has not
  mislabelled real data. Fixtures must actually be synthetic.
- Route identity is (origin_id, destination_id, travel_mode). Preserve directed
  asymmetry, integer seconds/meters, available zero, unavailable null, and warnings.
  Endpoints must resolve through supplied candidate-to-location mappings. No
  coordinates, HTTP request or all-pairs route calculation is needed.
- Cost certainty is confirmed, estimated or unknown, independent of per_person or
  group basis. Amounts are strict nonnegative integer USD minor units; only unknown
  has null amount. Confirmed here means a confirmed fact **inside a synthetic
  scenario**, not a verified real-world purchase or reservation.
- Explicit candidate cost evidence replaces the context cost estimate. It is not
  added to it. Explicit unknown can replace an estimate. With no override, the
  existing estimated_cost_minor is per-person and remains estimated even when its
  cost_source is user. Shared expenses have unique IDs and group basis; fixture
  authors must not duplicate the same expense as both an activity and shared cost.
- BudgetSummary keeps confirmed and estimated group subtotals separate and derives
  their sum. Later budget validation must distinguish BUDGET_EXCEEDED based on
  confirmed synthetic facts from ESTIMATED_BUDGET_EXCEEDED based on estimates.
  Both can violate the hard planning policy; neither proves actual expenditure.
- Availability is date-specific in the trip's one destination timezone. Known with
  no intervals means closed; unknown with no intervals means unknown. Missing date
  evidence also remains unknown. Unknown status cannot contain opening intervals.
- Opening intervals are half-open wall-clock minute coordinates anchored to the
  availability date, not naive datetime objects or elapsed durations. For example,
  [1320,1560) represents 22:00 through next-day 02:00. Starts are in [0,1440),
  intervals last at most 1440 wall minutes, and availability dates may include the
  preceding trip date. Actual instant/DST interpretation belongs to M2/M5.
- Preserve PR #15's same-day activities; overnight opening windows do not authorize
  overnight activities. Unknown candidate estimated duration is not a hard limit.
- Policy inputs explicitly supply daily minute bounds, duration limits in seconds,
  travel buffer seconds and mode. M1 invents no product-wide scheduling defaults.
- Evidence bounds: 56 candidates, 15 availability dates/candidate, 24 intervals/date,
  112 directed mode-specific estimates, 56 shared expenses, and 256 KiB canonical
  serialized evidence. Reject duplicate keys, unsupported references/dates and
  excess size. The byte bound may reject a collection-valid maximal envelope;
  never silently truncate it. Existing proposal/context bounds remain unchanged.

## Approved later behavior, not implemented in M1

Invalid contracts are separate from feasibility. Future classification precedence
is INFEASIBLE (supported hard-policy violation), then UNVERIFIED (missing facts or
unsupported constraints), then FEASIBLE (all supported checks pass with sufficient
evidence). Report estimated budget conflicts as estimated, retain uncertainty
alongside errors, and never claim every natural-language preference was checked.
Reports have typed issues, day/candidate references, safe messages, numeric details,
check coverage, budget subtotals and repair eligibility. No is_valid shortcut may
turn an unknown-data report into certification.

Use sorting plus maximum-prior-end overlap scanning with a pairwise test oracle.
Use directed hash lookups for consecutive within-day travel plus explicit buffer.
Resolve dates/times with IANA timezone, rejecting nonexistent or ambiguous times
when the proposal lacks disambiguating information. Preserve original inputs.

M8 must compare direct earliest-start calculation plus opening-window jumping
against bounded minute scanning, selecting the simplest correct implementation.
Preserve identity, count, dates, duration, fixed references and permitted bounds;
perform one bounded repair attempt and full revalidation. Outcomes remain
ALREADY_FEASIBLE, REPAIRED, UNVERIFIED, FAILED. Only REPAIRED counts as a successful
correction; rejected/unverified inputs never do. Explain termination, complexity
and greedy incompleteness without claiming global optimization. Do not add a solver.

M9 must preserve reproducible synthetic scenarios and actual results: precise
denominators, operation counts, validation and repair latency, conflict reduction,
and activity preservation. Timing is measured evidence, not deterministic report
content. Synthetic performance is not real-world itinerary-quality evidence.

## Ten implementation/review boundaries

Every milestone includes focused automated tests and an evidence update in memory.
Stop after each milestone; the human reviews and commits. No automatic progression.

| Milestone | Tests and objective acceptance | Suggested commit |
| --- | --- | --- |
| 1. Contracts/input boundary | test_feasibility_contracts: PR #15 compatibility, safe rejections, detached snapshot, synthetic/cost/hour/route bounds; no feasibility verdict | feat(feasibility): define contracts and validated input boundary |
| 2. Temporal boundaries | test_feasibility_temporal: local/DST times, daily windows, durations; reject invalid instants without server-local assumptions | feat(feasibility): validate local times and activity boundaries |
| 3. Overlap scan | test_feasibility_schedule: pairwise oracle, nested/unsorted/touching intervals; deterministic maximum-end witnesses | feat(feasibility): detect scheduling conflicts with interval scans |
| 4. Travel gaps | test_feasibility_travel: directed/mode-specific legs, exact seconds/buffer, zero/null; no route invention | feat(feasibility): validate directed travel gaps |
| 5. Availability | test_feasibility_availability: split/closed/unknown/overnight hours; full containment in known windows | feat(feasibility): validate dated opening windows |
| 6. Budget | test_feasibility_budget: confirmed/estimated/unknown, per-person/group, exact limits; honest totals and conflict certainty | feat(feasibility): validate integer monetary budgets |
| 7. Aggregation | test_feasibility_service: coverage, mixed errors/unknowns, precedence/order; never certify incomplete evidence | feat(feasibility): aggregate constraint reports and uncertainty |
| 8. Repair | test_feasibility_repair: feasible/repaired/unverified/failed, preservation, fixed references, bounds and termination; complete revalidation | feat(feasibility): add bounded deterministic schedule repair |
| 9. Evaluation | test_feasibility_evaluation: fixed scenarios, correct denominators/counts; record actual reproducible results | perf(feasibility): add reproducible offline evaluation |
| 10. Integration readiness | test_feasibility_pipeline_regression: real shared proposal to report/repair; full gates and PR #18 handoff documented | docs(feasibility): document integration contract and verification |

M1 acceptance tests are [test_feasibility_contracts](../../backend/tests/test_feasibility_contracts.py)
with [synthetic fixtures](../../backend/tests/feasibility_fixtures.py).
See [memory](../memory.md) for actual executed checks. No benchmark numbers or
later milestone results are claimed here.

## PR #18 rights and orchestration gate

Maintain ADR [0017](0017-google-places-discovery.md), [0018](0018-routing-foundation.md)
and [0019](0019-structured-itinerary-proposals.md) restrictions. PR #18 must document
field-level permission for deterministic scheduling/optimization, AI transmission,
storage/refresh/retention, attribution and PDF redistribution, including upstream
location-data restrictions. A provider switch or attribution alone resolves none
of these automatically. Verify provenance, availability timezone/DST/coverage,
price certainty/basis/currency, route mode/freshness and unknown-data acceptance
policy before real orchestration. Source selection is server-controlled; a caller's
permitted-source flag is not permission. No terms reapproval is implied by this ADR.

All PR #16 validation, repair, tests, evaluation and CI remain offline and synthetic.
No live provider requests, billing changes, keys, dependencies or paid services.
PR #18 owns authorized version-checked atomic persistence; this PR owns none.
PR #17 Docker/environment files are untouched.

## Alternatives and tradeoffs

Frozen domain dataclasses plus strict Pydantic boundary models add a small explicit
conversion layer, but keep algorithms independent of transport validation and
avoid mutable nested inputs. Reusing shared proposal/route contracts prevents drift.
Passing Pydantic context directly to future validators would be shorter but retain
mutable interests/warnings. Duplicating proposal schemas would duplicate semantic
checks and invite divergence. Evidence sidecars support hours and group expenses
without expanding model-visible PR #15 data or assuming existing providers supply it.
