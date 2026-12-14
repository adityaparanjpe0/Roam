# ADR 0020: Synthetic deterministic feasibility boundary

- Date: 2026-12-14
- Owner: user with Codex assistance
- Status: M1–M9 human-approved/committed; M8 af95e6d, M9 4d6e728;
  M10 implemented locally for final review, not committed
- Supersedes: PR #17 orchestration assignment in ADR 0019; PR #17 now owns the
  unified Docker environment and PR #18 owns orchestration and source rights.

## Decision and implemented scope

Final current interface and architecture are in the
[integration runbook](../runbooks/feasibility.md); the
[final review packet](../pr16-final-review.md) records all ten milestones, full
file inventory, current verification and remaining checks. Sections describing
individual milestones below retain their original review boundaries; references
to later work as planned describe the state at that milestone.

Milestone 1 adds immutable [domain contracts](../../backend/app/domain/feasibility.py),
bounded [input schemas](../../backend/app/schemas/feasibility.py), and
[prepare_feasibility](../../backend/app/services/feasibility.py). It returns either
an InvalidFeasibilityInput or a detached FeasibilitySnapshot explicitly marked
feasibility=not_checked. It does not run validators, classify feasibility, repair,
generate proposals, call providers, connect to a database, or expose an endpoint.
At M1, report/repair dataclasses described future contracts; M7/M8 now implement them.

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
  cost_source is user. Shared expenses have unique IDs and group basis. M6 rejects
  shared IDs colliding with any context candidate ID. Callers must still avoid
  representing the same economic expense under different IDs or both cost bases.
- BudgetSummary keeps confirmed and estimated group subtotals separate and derives
  their sum. M6 budget validation distinguishes BUDGET_EXCEEDED based on
  confirmed synthetic facts from ESTIMATED_BUDGET_EXCEEDED based on estimates.
  Both can violate the hard planning policy; neither proves actual expenditure.
- Availability is anchor-date-specific in the trip's one destination timezone.
  Known with no intervals means no openings anchored on that date; previous-day
  overnight openings can still carry into it. M5 clarifies the earlier shorthand
  "closed day": it does not cancel a separately supplied overnight window.
  Unknown/missing records are unknown, never unrestricted or confirmed closed.
  Unknown status cannot contain opening intervals.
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

### Milestone 2 temporal implementation (2026-12-14)

The pure [validate_temporal](../../backend/app/domain/feasibility_temporal.py)
function now consumes the M1-prepared snapshot and returns a frozen
TemporalValidation containing ResolvedActivity intervals and the existing typed
FeasibilityIssue values. This is temporal evidence only, not a FeasibilityReport or
overall trip certificate. It leaves the snapshot's not_checked marker unchanged.
No overlap detection, route/hours/budget validation, repair or aggregation is added.

The caller first runs prepare_feasibility and handles InvalidFeasibilityInput. The
domain function assumes that validated contract; it does not repeat HH:MM regex,
candidate-reference checks, exact requested-date coverage/order, duplicate-day
validation, empty-day checks or trip-range schema validation. PR #15 rejects
overnight/equal/reversed local clocks as INVALID_SCHEMA before temporal validation.
Do not interpret an end clock as tomorrow. A small domain containment guard returns
OUTSIDE_TRIP_DATES for an out-of-trip day, and a positive-elapsed-time guard rejects
nonpositive intervals even if a trusted snapshot was incorrectly assembled.

Temporal rules and diagnostics:

- Trip start/end dates are inclusive **destination-local** dates. UTC conversion
  may place a valid activity on the preceding/following UTC date.
- Each endpoint is resolved with the supplied IANA timezone and both fold choices,
  then converted to UTC and back. Only UTC instants that reproduce the original
  local date/hour/minute/second are retained. Zero distinct instants means a
  nonexistent local time; two means ambiguous; one means uniquely resolvable.
  Do not guess a fold or shift a nonexistent endpoint. INVALID_LOCAL_TIME messages
  identify start/end and the reason. UTC representational overflow is also an
  INVALID_LOCAL_TIME issue, without leaking a runtime exception.
- Compute elapsed duration by subtracting **UTC** endpoints, with integer timedelta
  division into seconds. Subtracting datetimes with the same local tzinfo can give
  wall-clock arithmetic across DST instead of elapsed time. Unambiguous endpoints
  spanning a transition are supported: New York 01:30–03:30 across spring-forward
  is one elapsed hour; 00:30–02:30 across fall-back is three. Half-hour transitions
  and skipped calendar dates are covered by synthetic tests.
- Duration policy bounds are inclusive. INVALID_TIME_RANGE includes actual_seconds
  and required_seconds (the failed minimum or maximum). Candidate estimated
  duration is not an authoritative policy limit.
- Daily start/end limits are inclusive containment bounds in local clock minutes:
  start >= daily_start and end <= daily_end. Daily windows are wall-clock predicates,
  not an attempt to guess an instant for an ambiguous/nonexistent window boundary.
  OUTSIDE_DAILY_WINDOW is independent of endpoint resolution/duration issues. The
  1440 daily-end sentinel means end-of-day; PR #15 still permits clocks only through
  23:59 and does not introduce 24:00 or overnight activities.
- Intervals use half-open [start_utc,end_utc) semantics. Positive, uniquely resolved,
  in-trip intervals remain in the output when duration/daily policy fails, allowing
  later independent checks to discover their own conflicts. Unresolvable,
  nonpositive or out-of-trip intervals are omitted. Empty issues means only that
  temporal checks passed; overlapping intervals intentionally pass this milestone.
- Preserve proposal traversal order, identity and every original field. Outputs
  and issues are frozen/tuple-based. Results are deterministic for identical inputs
  under the same installed timezone rules, without reading a clock or server timezone.

Complexity is O(d+n) time for d days/n activities, treating the installed timezone
database as fixed. Each endpoint considers two folds, a constant amount of work;
there is no sorting, pair comparison or time-slot search. Output space is O(n)
(accepted contracts have nonempty days, so d <= n), with constant working state
per activity apart from the result lists and fixed timezone data. Future overlap
validation owns its separate sorting/maximum-end algorithm.

Tests: [test_feasibility_temporal](../../backend/tests/test_feasibility_temporal.py)
covers policy/date boundaries, duration, DST gaps/folds, half-hour changes, timezone
offsets, skipped dates, calendar extremes, invalid shared inputs, immutability,
determinism and maximum PR #15 schedules. M1 regression tests remain unchanged.
See memory for actual focused/full checks. M2 is human-approved/committed as a310e29.

### Milestone 3 interval conflict implementation (2026-12-14)

[validate_schedule](../../backend/app/domain/feasibility_schedule.py) consumes the
tuple of ResolvedActivity values from validate_temporal(snapshot).activities. It
returns a tuple of existing FeasibilityIssue values with ACTIVITY_OVERLAP,
category=overlap, severity=error, the destination-local day and both stable candidate
IDs. IssueDetails.actual_seconds is the positive intersection duration for that
witness pair, not a route estimate or count of conflicts. Temporal issues remain
separate and must not be discarded. M7 owns overall aggregation/classification.

The function expects M2's positive, uniquely identified, UTC-resolved intervals;
it does not repeat schema, date or timezone validation. Empty/singleton resolved
subsets return no overlap issues. PR #15 still rejects empty proposal days: an empty
resolved subset can instead mean M2 omitted unresolvable intervals. Neither this
case nor an empty issue tuple certifies a complete trip.

Algorithm and deterministic diagnostics:

1. Use sorted() to create a new list ordered by (local day, UTC start, UTC end,
   candidate ID). Preserve the original proposal and resolved tuple ordering.
2. Reset the maximum-end owner for each destination-local day.
3. For each later activity, compare its start with the maximum previous end.
   A strict start < maximum_end is overlap; equality is boundary-touching and valid.
4. Emit one representative pair (maximum owner, current activity) when overlapping.
5. Replace the owner only when the current end is strictly later. Equal ends retain
   the first owner in canonical order, making ties independent of input order.

For A=09:00–12:00, B=10:00–10:30 and C=11:00–11:30, A remains the owner after B.
The scan reports A/B and A/C. Comparing adjacent B/C alone would miss the second
conflict because B ends before C starts. Retaining the maximum end handles nested
intervals without comparing each new interval to every earlier interval.

Correctness invariant: before each step, the owner has the greatest end among all
previous intervals of that local day. Sorted starts ensure the owner's start is
no later than the current start. If the current start is below the greatest end,
both positive intervals share time, so the witness is real. Otherwise every prior
end is <= current start, so no earlier interval overlaps. Updating the maximum
preserves the invariant; reset establishes it on the next day. Each iteration
consumes one sorted record, so the scan terminates after n records.

This reports **representative conflicts**, not every overlapping pair: every later
activity overlapping any earlier activity gets exactly one witness. Four identical
intervals produce three issues, whereas their complete pairwise relation has six
pairs. More generally a nonempty day with n records yields at most n-1 witnesses;
enumerating every pair can require n(n-1)/2 output. Issue counts must not be labeled
as total overlapping-pair counts in later evaluation.

Sorting costs O(n log n); the maximum-end scan costs O(n). The separate sorted list
and bounded issue output require O(n) auxiliary/result space; scan state itself is
O(1). No pair matrix, active-set enumeration, network or database work is added.
Different local days are scanned independently under the existing no-overnight,
single-destination-timezone contract. This is conflict detection, not scheduling,
travel-time validation, repair, route optimization or full feasibility.

[Schedule tests](../../backend/tests/test_feasibility_schedule.py) exercise nested,
partial, identical, simultaneous, unsorted, touching and separate intervals, tie
owners, permutation invariance, preserved identity/order, local days crossing UTC
midnight, M2 policy errors and empty unresolved subsets. A test-only quadratic oracle
uses max(start) < min(end) on every same-day pair. Seeded generated cases verify
that every reported witness is a true pair, affected identities match, and every
canonical later endpoint of any oracle pair gets exactly one issue. Larger kernel
fixtures do not expand PR #15's four/day or 56/trip limits. No benchmark performance
claim is made; reproducible measurements remain M9. See memory for actual checks.

### Milestone 4 directed travel feasibility (2026-12-14)

M3 was verified committed as caeb3c5 before M4 work. The pure
[validate_travel](../../backend/app/domain/feasibility_travel.py) function consumes
an M1-prepared FeasibilitySnapshot and the matching M2 TemporalValidation. It opens
no database/client/provider and never makes a request. Existing synthetic-only
route/mapping/unit validation remains at M1; direct unchecked domain construction
is not a supported input boundary.

Reuse M3's [chronological_activities](../../backend/app/domain/feasibility_schedule.py)
helper to sort a new list by local day, UTC start/end and candidate ID. M3 now uses
that same helper with unchanged behavior. Build two hash indexes: candidate ID to
location ID, and (origin location ID, destination location ID, travel mode) to the
existing RouteEstimate. M1 guarantees unique route keys. Never reverse a route,
substitute another mode, infer a co-located zero, or derive time from distance.
No all-pairs matrix is constructed; only supplied estimates are indexed.

For each consecutive same-local-day pair in canonical order:

```text
available_seconds = next.start_utc - current.end_utc
required_seconds = route.duration_seconds + policy.travel_buffer_seconds
shortfall_seconds = max(0, required_seconds - available_seconds)
```

All quantities are integer seconds; use UTC timedelta division, never floating
point or rounded-down minute arithmetic. Equality passes. For A ending 10:00 and B
starting 10:15, 600 route seconds + 300 buffer seconds exactly fits the 900-second
gap. Starting B at 10:14 instead leaves a 60-second shortfall. Synthetic route
measurements are estimates, not guarantees of real travel or provider rights.

Return frozen TravelValidation with legs, issues and unresolved_days. Each TravelLeg
has local day, both candidate IDs, typed status and IssueDetails. Append-only optional
IssueDetails fields add shortfall_seconds, route_duration_seconds,
travel_buffer_seconds and travel_mode without changing earlier constructors.
For travel, existing actual_seconds means available UTC gap, and required_seconds
means route plus buffer. Known satisfied legs have shortfall 0. Unknown/skipped legs
keep required/route/shortfall null; do not report unknown travel as zero.

| Leg status | Meaning and issue behavior |
| --- | --- |
| satisfied | Known estimate plus buffer fits; no issue, not an overall trip verdict |
| insufficient | INSUFFICIENT_TRAVEL_TIME error with available/required/shortfall |
| missing_location | Candidate mapping absent/null; ROUTE_UNVERIFIED warning |
| missing_route | Exact directed/mode key absent; ROUTE_UNVERIFIED warning |
| unavailable | Supplied normalized estimate unavailable; ROUTE_UNVERIFIED warning |
| skipped_overlap | At least one endpoint participates in an M3 overlap; no duplicate travel issue |

An unavailable estimate does not prove permanent unreachability. An opposite-mode
or reverse-only estimate leaves the exact key missing. Explicit 0 duration is valid,
but a nonzero buffer can still fail a zero-length gap. Two candidates mapped to the
same location do not imply an authoritative zero leg: the existing contract forbids
self-routes, so such a leg remains unverified without a future explicit decision.
PR #14 owns provider duration rounding upward. Tests feed its existing pure converter
fictional strings such as 60.000000001s -> 61, then place that integer in synthetic
mock evidence; the domain adds no vendor parsing or provider call.

Avoid misleading travel diagnostics on an inconsistent schedule:

- Reuse M3 overlap witnesses and collect both IDs; their union covers all overlap
  participants (also checked against the M3 pairwise oracle). Skip legs touching
  any such participant, even if that particular adjacent gap is positive in a
  nested case. Record skipped_overlap, not an extra overlap/travel error or a pass.
  Unaffected consecutive legs on the same day still validate.
- If a multi-activity day has any activity omitted by M2, record it in unresolved_days
  and skip that day's travel. Do not join A to C after unresolved B disappears.
  This intentionally conservative day-level rule avoids guessing adjacency; it
  may defer otherwise resolvable legs until temporal errors are fixed.
- Empty/singleton subsets need no pair comparison; never create a cross-day leg.
  Single unresolved activities retain their M2 error without a travel requirement.
  Future M7 aggregation must retain temporal/overlap issues and inspect leg statuses
  and unresolved_days. Empty travel issues are not evidence that all legs passed.

Correctness: canonical sorting defines the intended consecutive pairs; pairwise
iteration visits each once, retaining direction. Exact hash keys prevent mode or
reverse substitution. After excluding invalid adjacency/overlap cases, the UTC gap
inequality is equivalent to origin.end + route + buffer <= destination.start.
Missing evidence branches never compute a required duration. Bounded loops consume
only supplied activities/evidence; no search, repair, retries or provider work occurs.

Let N be source proposal activities, m <= N resolved intervals, C candidate evidence
records and R supplied route estimates. Index construction is O(C+R) time/space;
resolved/overlap sets and source-day checks are O(N) space/time. M3 overlap reuse and
travel ordering currently perform two canonical sorts, still O(m log m) time and
O(m) space; retaining reuse is simpler than a second overlap implementation or a
new caller-controlled coverage contract. With expected O(1) hash operations, the
overall bound is O(C+R+N+m log m) time, O(C+R+N) space. Once ordered/indexed, leg
checks are O(m). No quadratic pair checks or all-pairs matrix belong in production.

[Travel tests](../../backend/tests/test_feasibility_travel.py) cover exact/insufficient
gaps, buffers, zero/null, directed asymmetry, mode selection, missing mappings/routes,
unavailable data, normalized units/ceil boundaries, unsorted input, overlap suppression,
unresolved adjacency, within-day-only travel, DST gaps, immutable/deterministic output,
synthetic-only enforcement and nonconsecutive evidence. M1–M3 and routing regressions
remain in the verification run. See memory for actual results. Operating hours,
budget, overall aggregation, repair and benchmarking remain subsequent milestones.

### Milestone 5 operating hours implementation (2026-12-14)

Verified M4 commit c7e0387 before work. The pure
[validate_availability](../../backend/app/domain/feasibility_availability.py) function
consumes the M1 snapshot and its matching M2 result. It returns frozen per-activity
checks, existing FeasibilityIssue values, normalized operating windows and explicit
unresolved activity IDs. No budget checks, aggregation, repair, provider request,
database access or new dependency is added. Evidence remains synthetic-only.

Reuse M2's unchanged round-trip algorithm as public resolve_local_time, after
semantic references confirmed its only callers were the two M2 endpoint checks.
Opening endpoints now use exactly the same IANA timezone/DST behavior as activity
endpoints. M1 still owns hours shape/bounds and PR #15 still rejects overnight
activities. An overnight operating window does not authorize an overnight activity.

Representation and coverage decisions:

- OpeningInterval continues to contain minute offsets anchored to an explicit local
  date. [1320,1560) is 22:00 to next-day 02:00. Resolve each endpoint into a uniquely
  determined UTC instant before normalization; OperatingWindow is half-open UTC
  [start,end). Resolve 1440 as next-day 00:00, not an accepted activity clock 24:00.
- Only today's anchor and the preceding anchor can cover a same-day activity under
  M1's maximum 24-wall-hour interval bound. Ignore preceding intervals ending at or
  before 1440: they cannot reach this date. Project previous overnight windows in
  full, preserving local calendar semantics when UTC dates differ.
- A known empty anchor means no new opening interval starts there. Prior 22:00–02:00
  may therefore cover current 00:30–01:30 even when the current anchor is empty.
  This makes the earlier "closed day" shorthand precise without changing M1's
  wire fields. Explicit known-empty current AND previous anchors confirm no opening.
- Missing/unknown current or previous records leave potentially relevant hours
  incomplete. Without a known window covering the entire activity, return HOURS_UNKNOWN,
  not PLACE_CLOSED. In particular, a known-empty current record and missing previous
  record cannot rule out overnight carry. Tests/default closed fixtures explicitly
  supply both anchors; PR #18 must establish this coverage in real-data adapters.
- A valid known window covering the complete activity is sufficient positive
  evidence even if other windows/anchors are unknown. The normalized result retains
  complete=false and unknown_reasons so callers can inspect the distinction between
  full activity coverage and complete calendar evidence. Unknown hours outside an
  already proven interval do not erase that proof.
- Ambiguous/nonexistent opening endpoints, nonpositive resolved windows or calendar/
  UTC overflow are unresolved evidence, not grounds to shift an opening time or
  claim a venue is closed. Skip those windows and mark coverage incomplete. Another
  independently valid window can still prove containment. At date.min, the previous
  anchor is unrepresentable and remains unknown rather than being invented closed.
  This conservative whole-window policy can defer genuine conflicts until better
  evidence is supplied. It does not attempt partial inference from invalid endpoints.

Normalization and containment:

1. Sort a new list of proven UTC windows by (start,end).
2. Merge overlapping or touching windows, retaining the greatest end. Never join
   windows separated by a positive gap. The normalized union is sorted, disjoint,
   non-touching, immutable and idempotent; it represents exactly the supplied
   proven-open instants.
3. Use bisect_right on starts to find the last normalized window starting no later
   than the activity. Require positive activity duration and end <= window.end.
   Opening/closing equality passes. No earlier disjoint window can cover the
   activity if this selected window cannot, which justifies the binary search.

For 09:00–12:00 and 13:00–17:00, an 11:00–14:00 activity fails despite both endpoints
falling during opening hours: the whole interval crosses lunch closure. In contrast,
09:00–12:00 plus 12:00–17:00 merges into one continuous window, permitting that visit.

Per-activity outcomes are available (full known containment), closed (complete
relevant coverage proves at least part is outside opening hours), or unknown.
Closed emits PLACE_CLOSED/error; unknown emits HOURS_UNKNOWN/warning. The closed
label is an activity constraint result, not necessarily a claim the venue never
opens that day. Issues retain the existing hours category, local day and stable ID.
Activities omitted by M2 are recorded in unresolved_candidate_ids, without an extra
hours error based on nonexistent instants. Preserve M2/M3/M4 issues for later M7;
no result here constitutes a complete feasibility certificate.

Reusable helpers normalize_availability, merge_opening_windows and
contains_operating_interval expose proven UTC windows/coverage for M8. A future
repair can reuse these immutable windows and make O(log h) containment queries,
but must still enforce trip/day/duration constraints and revalidate everything.
M5 implements no shifting, earliest-start search or repair success classification.

Complexity: merging h windows costs O(h log h) time/O(h) space; containment in the
normalized union costs O(log h) time/O(1) auxiliary space. For N selected activities,
C candidate evidence records, D availability records and H relevant windows,
validation indexes candidates in O(C), processes records/endpoints in O(D+H),
normalizes windows and sorts resolved activities canonically. A conservative total
bound is O(C+D+(N+H) log(N+H)) time and O(C+D+N+H) space with fixed timezone data.
PR #15's globally unique candidate references mean each candidate's record set is
processed once per validation, not once for every possible visit or time slot.

[Availability tests](../../backend/tests/test_feasibility_availability.py) cover
exact boundaries, before/after hours, split midday closures, merged/touching windows,
explicit closure versus missing coverage, current/prior overnight intervals, missing
anchors, local/UTC date differences, DST gaps/folds/half-hour changes, skipped dates,
calendar extremes, deterministic immutable results and seeded union-oracle checks.
See memory for actual checks. Existing live Places retrieval still supplies no hours
or prices; no real-world availability, data rights or provider coverage is verified.

### Milestone 6 integer budget validation (2026-12-14)

Verified M5 commit 93b2750 before work. The pure
[validate_budget](../../backend/app/domain/feasibility_budget.py) consumes the
M1-prepared snapshot and returns immutable BudgetValidation, BudgetCharge entries,
the existing BudgetSummary and existing FeasibilityIssue values. No unified
constraint aggregation or overall feasibility status is produced. Do not interpret
an empty budget issue tuple as proof of a complete real-world trip's affordability.

Monetary representation and scope:

- Reuse strict integer USD minor units (cents), existing per-value 100,000,000 bound,
  traveler count 1–20 and positive numeric per-person budget or legacy null.
  Python integer multiplication/addition is exact; no floats, division, rounding,
  Decimal conversion or currency service is used in production calculations.
- Group budget = budget_per_person_minor * traveler_count. A null budget stays
  null and emits BUDGET_UNKNOWN. This is a pooled group cap, not an allocation of
  individual travelers' actual payments or unequal personal spending limits.
  Budget and shared amounts cover the entire supplied trip, not a per-day/night
  allowance; any intended night/quantity pricing must be totaled by the caller.
- Each selected activity contributes its one M1 effective CostFact. A per_person
  fact is multiplied by traveler count once; a group fact is counted once. Unknown
  remains None in the group charge. Confirmed and estimated group subtotals stay
  separate; unknown_cost_count counts cost facts, not travelers or zero-price items.
- Include every explicitly supplied shared group expense once, even if it has no
  activity mapping. Do not charge unused candidates. The explicit scope is
  selected_activities_and_explicit_shared_expenses. Activity admission/meal/fee
  amounts are covered only when included in those facts. Lodging, transport, meals,
  taxes, tips, fees and other categories are NOT automatically discovered or
  assumed free; callers must supply any such intended expenses explicitly. There
  is no claim of completeness for unlisted costs or a full travel budget.

Duplicate prevention is identity-based:

1. PR #15 rejects duplicate selected candidate references.
2. M1 already rejects repeated candidate evidence and shared expense IDs.
3. M1 chooses explicit sidecar cost over context estimated_cost_minor. Budget
   validation reads only effective facts, never adds the context and override.
4. M6 extends prepare_feasibility to reject any shared expense ID equal to any
   candidate ID in the context (including unused candidates), returning safe
   INVALID_EVIDENCE. Use distinct stable IDs such as group:hotel.
5. Different expense IDs with equal amounts are both legitimate charges. Do not
   deduplicate by amount or text. The model cannot identify one real expense
   submitted under two different IDs; canonical identity and category completeness
   remain the trusted caller's responsibility, not a heuristic claim.

Budget results and certainty:

| Condition | Result |
| --- | --- |
| Confirmed group subtotal > group budget | BUDGET_EXCEEDED/error |
| Otherwise confirmed + estimated > group budget | ESTIMATED_BUDGET_EXCEEDED/error |
| Known subtotal equals budget | No over-budget error; uncertainty warnings remain |
| Any unknown cost | COST_UNKNOWN/warning, even if known costs already exceed budget |
| Any estimated cost, including an estimated zero | COST_ESTIMATED/warning |
| Numeric budget absent | BUDGET_UNKNOWN/warning; do not perform a budget comparison |

The two over-budget codes are mutually exclusive, with confirmed-subtotal precedence.
Estimated excess violates the existing hard planning-budget policy but is not a
confirmed real expense. Confirmed in this PR means confirmed **inside synthetic
evidence**, not actual spending, a guaranteed price or a paid reservation. Unknown
nonnegative costs cannot invalidate a known confirmed excess; do not suppress it.

Issues carry group-level confirmed/estimated/budget amounts. Optional appended
IssueDetails.expense_ids locates shared expenses without mislabelling them as
candidate IDs; excess_minor is the confirmed or estimate-qualified excess for
the particular code. Only positive contributors appear in over-budget issue
references, so free activities are not blamed. Unknown/estimated warnings identify
their affected cost records, including estimated zero. BudgetCharge preserves
original basis, certainty and source alongside group amount for explainability.
Results and references are canonically ordered and immutable; original proposal
order and not_checked marker remain unchanged.

Example: three travelers with $100 each have a $300 group budget. A confirmed
$20-per-person activity costs $60 for the group; a confirmed shared taxi costs $30;
an estimated $50-per-person activity adds $150. Confirmed subtotal is $90, estimated
subtotal $150, known subtotal $240. An additional unknown meal stays unknown, so
affordability is unverified. Raising the estimate to $71 per person yields $303
known costs and a $3 ESTIMATED_BUDGET_EXCEEDED; confirmed costs remain $90.

Correctness invariant: each selected effective fact and explicit shared expense
creates one charge with the correct group multiplier. The certainty partitions
are disjoint/exhaustive, so each known charge enters exactly one subtotal and each
unknown charge enters only the unknown record count. All arithmetic is integer and
nonnegative; exact comparisons establish the described precedence. Shared costs
are never divided into rounded per-person shares, so a 1-cent remainder cannot
disappear. No silent saturation or 32-bit accumulator is used.

For N selected activities, C candidate facts, S shared expenses and K=N+S charges,
selection/index membership and arithmetic take O(N+C+S) expected time. Canonical
charge ordering adds O(K log K), so total time is O(N+C+S+K log K), with O(N+K)
auxiliary/output space. The numeric accumulation itself is linear; do not describe
the whole sorted result construction as strictly linear. Inputs/counts are bounded.

[Budget tests](../../backend/tests/test_feasibility_budget.py) cover below/equal/above
limits, travelers, per-person/group basis, shared expenses, known zero, unknowns,
certainty/precedence, null budgets, exact cents and large totals, unused candidates,
override precedence, duplicate/cross-namespace IDs, malformed values/currencies,
immutable deterministic output and seeded Decimal-oracle comparisons. M1 owns
rejection of negative/float/bool/non-integer, inconsistent certainty and unsupported
currency input; direct unchecked domain construction is not a supported boundary.
No conversion is performed for mismatched currencies. See memory for actual runs.
Unified aggregation, repair and subsequent milestones remain unimplemented.

### Milestone 7 unified validation (2026-12-14)

Verified M6 commit a97fa08 before implementation. The reusable internal entry point
[validate_feasibility](../../backend/app/services/feasibility.py) accepts the actual
PR #15 ItineraryProposalModel and PlanningContext plus existing FeasibilityEvidence
and FeasibilityPolicyInput. It returns InvalidFeasibilityInput OR the existing frozen
FeasibilityReport. It registers no endpoint, calls no providers and writes nothing.
M8 repair proposals and PR #18 orchestration should reuse this same entry point;
do not bypass preparation merely because a domain dataclass is frozen.

Execution order is explicit, synchronous and stable:

```text
PR #15 models + synthetic evidence/policy
  -> M1 preparation (invalid contract -> return, no domain checks)
  -> M2 temporal resolution
  -> M3 overlap scan on resolved intervals
  -> M4 travel checks on snapshot + temporal result (reuses M3 internally)
  -> M5 hours checks on snapshot + temporal result
  -> M6 budget on the original complete prepared proposal
  -> free-text preference warning, coverage, issue ordering and classification
```

Temporal resolution is a dependency of overlap/travel/hours, not of budget. A domain
conflict does not short-circuit later independent checks. Preserve all discoverable
issues without a second implementation of any constraint. Reuse M4 skipped legs/
unresolved days and M5 unresolved activity IDs rather than inventing routes or
hours errors for unresolvable times. M4's internal M3 results are not appended a
second time; only M3's service result supplies overlap issues.

Coverage is always reported in temporal, overlap, travel, hours, budget, preferences
order. Each category is failed when it has an error, unverified when warning-bearing
or incomplete, passed when fully evaluated without issues, or not_applicable when
no constraint instance is required. Failed coverage may still contain uncertainty;
the complete issue tuple retains all warnings. In particular:

- Temporal coverage checks resolved count against the source activity count.
- Overlap/travel are not applicable when every day has one activity. A singleton
  with an invalid local endpoint still fails temporal validation; it does not gain
  a spurious missing-route requirement.
- Unresolved multi-activity days make overlap coverage incomplete. Travel also
  checks its expected sum(day activity count - 1) leg count and skipped/unknown leg
  statuses. An empty travel issue tuple with skipped work cannot become passed.
- Hours coverage inspects unresolved IDs, result count and unknown outcomes.
  A proven window covering an entire activity passes per M5 even if unrelated
  calendar hours are incomplete; required activity coverage is what matters.
- Budget retains certainty warnings/unknown count and verifies expected charge
  count (selected activities plus explicit shared expenses). Timing failures do
  not silently remove costs from the supplied proposal.
- Nonempty free_text_constraints emits PREFERENCES_NOT_VERIFIED/warning without
  copying the private text. Blank text is normalized away by M1. Required broad
  interest labels remain nonbinding planning hints, not mechanically enforced hard
  constraints. With no free text, this check is not_applicable; do not claim those
  interest hints were satisfied.

Classification precedence:

| Condition | Outcome |
| --- | --- |
| Invalid context/proposal/evidence/policy | Existing InvalidFeasibilityInput, no report or partial validation |
| Any error-severity supported policy violation | INFEASIBLE, retaining uncertainty warnings |
| Otherwise any warning OR unverified coverage | UNVERIFIED |
| Otherwise all applicable checks passed | FEASIBLE |

ESTIMATED_BUDGET_EXCEEDED remains an error under the hard planning-cap policy, so
it yields INFEASIBLE while preserving its estimate-qualified code/details and
COST_ESTIMATED warning. This does not turn an estimate into confirmed real spending.
Invalid input is not labelled unknown or infeasible; it is a distinct result type.

FeasibilityReport now has append-only scope=synthetic_supported_constraints_v1.
FEASIBLE means consistency under supplied synthetic facts and supported checks.
It is not a guarantee of real travel, actual prices, reservations, exhaustive expense
categories, natural-language preference satisfaction, ownership, persistence, locks
or replan scope. Budget remains scoped to selected effective activity facts and
explicit shared expenses; route estimates retain their limitations. PR #15's
ProposalResult and M1 snapshot continue to say not_checked; the separate report
is authoritative for this validation run, without mutating original inputs.

Issues are sorted by category execution priority, errors before warnings within
category, local day (trip-level None last), candidate IDs, shared expense IDs, code
and safe message. Source issue contents/amounts are preserved. Fixed tie-breakers
remove dependence on validator traversal or equivalent input ordering. Do not
deduplicate different genuine findings merely because they share an activity ID.

repair_eligible is only a supported-error hint: at least one hard error, all hard
codes among ACTIVITY_OVERLAP, INSUFFICIENT_TRAVEL_TIME, OUTSIDE_DAILY_WINDOW and
PLACE_CLOSED, and every activity resolved temporally. Budget/duration/local-time
errors exclude eligibility. Warnings remain; eligibility does not promise a usable
window, sufficient evidence, fixed-activity compatibility or eventual FEASIBLE
output. M7 performs no repair/search/preflight or LLM call. M8 must enforce its own
bounds/invariants and fully revalidate any proposed correction.

Correctness invariants: one M1-vetted detached snapshot supplies every validator;
dependent checks use only M2-resolved intervals and explicit skip metadata; budget
retains every selected charge; every emitted issue enters the report once; missing
required work cannot be a passed category; any hard error dominates uncertainty;
and FEASIBLE requires no issues or unverified applicable categories. Frozen domain
values and tuples preserve original proposal/context/evidence/policy inputs.

Complexity is the sum of existing validators, plus linear coverage/classification
and O(I log I) ordering for I issues. Include M1 JSON revalidation and its canonical
sorting: a conservative total is O(L + V log V) expected time, O(L+V) space, where
L is serialized input size and V counts candidate/activity/hour-record/window/route/
shared-expense/issue records. Counts and text are bounded by existing contracts.
Repeated canonical sorts from reused validators change constants, not this bound;
there is no quadratic pair enumeration, optimizer, queue or plugin framework.

[Service tests](../../backend/tests/test_feasibility_service.py) cover a full known
plan, each failure category, combined failures/uncertainty, estimate-qualified
budget outcomes, invalid-input fail-fast, dependent omissions, stable execution/
issue order, input immutability, repeated/permuted inputs, eligibility hints and
missing-output coverage. A maximum actual PR #15 14-day/56-activity case passes with
42 supplied within-day routes and no fabricated inter-day requirements. These are
offline software tests, not benchmarks or real-world plan-quality evidence. See
memory for actual executed checks. M8 is recorded below; M9–M10 remain unimplemented.

### Milestone 8 bounded deterministic repair (2026-12-14)

Verified M7 commit 794b144 before work. The internal
[repair_schedule](../../backend/app/services/feasibility_repair.py) accepts the M7
input models and optional fixed_candidate_ids: frozenset[str]. Invalid inputs keep
M1 codes; invalid/unselected fixed IDs or mutable fixed sets return the separate
INVALID_REPAIR_CONSTRAINTS result. This is a trusted fixed-reference seam, not a
saved lock, authorization mechanism, editing API or PR #19 UI.

The pure [forward_shift](../../backend/app/domain/feasibility_repair.py) reuses M2
resolution, M3 canonical order, M5 windows and a small shared M4
index_travel_evidence helper. It emits a complete immutable proposal or a failed
draft; it never invokes a provider, LLM, database or optimizer.

#### Algorithm selection and steps

1. Prepare M1 inputs and obtain the original M7 report. Already FEASIBLE returns
   ALREADY_FEASIBLE unchanged. UNVERIFIED without hard conflicts returns UNVERIFIED
   unchanged: shifting cannot manufacture evidence. Unsupported errors, including
   budget excess, invalid durations or unresolved times, fail without a greedy pass.
2. Sort a copy by original (day,start,end,ID), preserving the intended order. For
   each activity set earliest=max(original start, daily start, corrected previous
   end + directed route seconds + buffer); previous-leg constraints apply within
   the same day only. Missing/unavailable/wrong-mode routes are never zero.
3. Keep a fixed activity identical or fail FIXED_ACTIVITY_CONFLICT. A flexible
   original slot that already fits stays unchanged. Unchanged unknown hours may
   remain unknown; they never authorize moving to an invented opening window.
4. Otherwise visit proven normalized windows in order. Take max(earliest,
   window.start), round upward to a local minute, add the original UTC duration,
   and require end <= min(window.end,daily end). Skip directly to the next window
   when too late. Pick the first fitting representable candidate, never shorten it.
5. Reconstruct the proposal in original **storage order** using the same IDs/dates.
   Validate shared schema, independently check preservation invariants, then run
   the entire M7 engine again. Only final FEASIBLE returns REPAIRED; final uncertainty
   returns UNVERIFIED, never repaired success. Any remaining errors reject it.

Minute-by-minute searching is bounded (1440 possible starts per activity/day) and
serves as a test-only oracle. Direct calculation/window jumping is simpler for
fixed durations and time-independent routes: the earliest end in a window is its
best possible end, so later starts cannot rescue a window already too short.
No production minute loop, backtracking, solver or empirical speedup claim is added.

Example: A=09:00–10:00, B=09:30–10:30, C=10:00–11:00, with 10-minute travel plus
5-minute buffer. Keep A; move B to 10:15–11:15; then C to 11:30–12:30. If C crosses
a noon closure, jump to the next proven opening window. An arrival at 10:15:01
rounds up to 10:16. All moves are tentative until preservation and M7 checks pass.

#### Invariants, outcomes and diagnostics

Processed-prefix invariant: IDs, dates, count, original chronological order and
durations are unchanged; starts never move earlier; fixed records are identical;
moved activities fit known opening/day windows; adjacent processed records satisfy
the exact directed route plus buffer. Unknown unchanged hours stay uncertain.
The maximum release bound and first fitting window establish each supported greedy
decision. Independent preservation checks compare both full storage structure and
M2-derived UTC intervals; M7 then validates every supported constraint again.

Preserve both UTC elapsed duration and the original same-day wall-clock span.
Endpoints must have minute precision, remain on the source date and resolve
uniquely. Ambiguous clocks, unsupported span changes across DST or unrepresentable
bounds fail UNSUPPORTED_LOCAL_TIME; do not guess or scan later minutes in the same
window. Unchanged unique spans across a transition and later ordinary slots on a
DST date can be supported. Policy end=1440 is clipped to PR #15's last possible
end, 23:59, which is equivalent under its existing HH:MM contract. Overflow produces
a typed failure. This conservative policy may decline a later feasible slot.

RepairResult keeps ALREADY_FEASIBLE, REPAIRED, UNVERIFIED and FAILED. Completed
warning-bearing candidates retain their full proposal/report and changes under
UNVERIFIED. Unfinished or still-infeasible attempts are FAILED, with no delivered
partial proposal and empty changes. attempted_changes explicitly records tentative
prefix work; blocked_candidate_id locates the stop. final_report is absent before
a complete candidate exists, and may describe a rejected completed candidate after
revalidation. No partial attempt is called success.

ScheduleChange appends shift_seconds and typed DAILY_BOUNDARY, PREVIOUS_ACTIVITY,
TRAVEL_GAP and OPENING_HOURS reasons. RepairResult appends tentative changes,
blocker and work counters. Failure codes distinguish missing evidence, no fitting
window, fixed conflict, unsupported timezone, unsupported repair and failed
revalidation. Existing constructor arguments and four outcomes remain intact.
Missing hours cannot certify movement; no fitting window with incomplete coverage
is MISSING_EVIDENCE, whereas complete coverage gives NO_FITTING_WINDOW.

#### Termination, complexity and limitations

Exactly one forward pass visits each activity once and each normalized window at
most once for that activity. activities_considered and windows_considered count
those greedy visits, not normalization/validation operations. Public M1 bounds are
56 activities, 56 candidates, 112 routes and at most 48 relevant raw opening windows
per candidate. There is no retry, recursive search or LLM repair. At most two M7
validation runs occur (original and completed candidate).

Best case has zero greedy work (already feasible, unchanged unverified or unsupported
error), but still pays for original validation. Post-preprocessing traversal is
O(N) with one merged window per activity and fitting original slots. In general
it includes O(sum log(h_i+1)) original containment queries, bounded by O(N+H);
worst-case candidate-window visits are O(N+H). Including indexing,
sorting and normalization, the pass costs O(C+R+D+N log N+H log H) expected time and
O(C+R+D+N+H) space, where C/R/D are candidate/route/hours records and H relevant
windows. Including M1 preparation, preservation guards and at most two M7 runs,
conservative public best/worst bounds remain O(L+V log V) expected time and O(L+V)
space in M7 notation; constants differ. Do not claim O(1) public validation.

Greedy failure is not proof no feasible schedule exists. Tests verify A=09:00–10:00,
fixed B=09:30–10:30 with zero travel fails forward-only, but A=08:30–09:30 is feasible.
Reordering can also unlock excluded solutions. On fall-back day, the direct start
may be ambiguous even though a later 02:00 slot in the same window is feasible;
tests validate that alternative too. No global optimality/completeness is claimed.

[Repair tests](../../backend/tests/test_feasibility_repair.py) cover outcomes, overlap/
travel/cascades, hours/window jumps, fixed records, rounding/exact bounds, missing
evidence, budget failure, immutable IDs/dates/durations, tentative-prefix discard,
guard/revalidation rejection, DST/overflow, determinism, maximum contracts and
16 seeded minute-oracle/invariant cases. See memory for actual results. Work-count
unit assertions are not the comprehensive benchmark suite: M9 remains unimplemented.
No orchestration, persistence, manual editing, real data or new dependency is added.

### Remaining milestones

Invalid contracts are separate from feasibility. M7 implements classification precedence:
INFEASIBLE (supported hard-policy violation), then UNVERIFIED (missing facts or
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

M8 selected direct earliest-start calculation plus opening-window jumping after
comparison with bounded minute scanning; its implementation and limits are above.
Preserve identity, count, dates, duration, fixed references and permitted bounds;
perform one bounded repair attempt and full revalidation. Outcomes remain
ALREADY_FEASIBLE, REPAIRED, UNVERIFIED, FAILED. Only REPAIRED counts as a successful
correction; rejected/unverified inputs never do. Explain termination, complexity
and greedy incompleteness without claiming global optimization. Do not add a solver.

M9 now implements [offline evaluation](../../backend/scripts/evaluate_feasibility.py)
and [fixed synthetic scenarios](../../backend/scripts/feasibility_scenarios.py).
See [measured results and reproduction](../benchmarks/feasibility.md) for the
28-case corpus, six supported sizes, correctness population definitions, 40-sample
median/p95 latency and equivalent-task overlap oracle comparison. The algorithms
were unchanged. Production diagnostic allocation remains included in detector
latency; the simpler oracle does less output allocation, explicitly limiting the
timing comparison. Same-day pair counts are bounded by four activities/day in
full proposals, so increasing trip days cannot empirically establish quadratic
single-day growth. Scan predicate counts are derived, not instrumented. Existing
repair activity/window counters measure bounded pass work, not all validation.
M8 commit af95e6d was verified before M9; M9 remains local review, M10 pending.

M10 supersedes that review status: M9 commit 4d6e728 was verified before proceeding.
No production algorithm or public signature needed modification in final review.
Added 33 public-contract/pipeline regression cases, including actual PR #15 result
roundtrip, all corpus outcomes, complete revalidation, fixed/date/identity/UTC and
wall-duration preservation, repeated repaired-input idempotence, safe invalid
policy handling and adapter-independent domain imports. Full local backend gates
pass; Docker CLI and isolated PostgreSQL verification remain unavailable/unrun.
The separate final benchmark run matches M9's complete correctness and corpus hash;
see the report for actual machine-dependent rerun timings. PR #17/#18 are not begun.

M9 preserves reproducible synthetic scenarios and actual results: precise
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
