# ADR 0022: Review before save; separate synthetic and real-world planning

2026-12-22 · Owner: user with Codex assistance · Approved direction, PR #18
Milestone 1 (documentation only). Supersedes earlier roadmap assignments and
automatic saving on generation, **not** the restrictions in
[0017](0017-google-places-discovery.md), [0018](0018-routing-foundation.md),
[0019](0019-structured-itinerary-proposals.md) and
[0020](0020-deterministic-feasibility-engine.md).

## PR #18: offline vertical slice

An owner generates a preview from a saved trip, reviews the evidence and
explicitly accepts it. Only that acceptance can replace the saved itinerary.
Real destination-based AI planning is a required product objective assigned
to **PR #19**, not a claim about this demonstration.

Keep one synchronous FastAPI service and PostgreSQL. Use direct calls to the
existing provider interfaces and services, not HTTP calls to Roam itself.
One coordinator owns the work budget; small mapping functions handle these
boundaries. No new provider framework, dependencies, workers or queues.

1. **Snapshot:** authenticate, check CSRF on writes, authorize by trip and
   owner, check version and reserve the operation. Close the transaction.
2. **Discovery:** select the source on the server. Supply a deterministic
   multi-stop fictional catalog ranked by trip interests, not the four
   placeholder coordinates as geographic evidence. Map stable source IDs to
   unique proposal IDs and keep the reverse lookup private. Reject insufficient
   coverage; never repeat or invent places to fill dates.
3. **Proposal:** pass validated preferences and permitted candidate fields to
   [generate_proposal](../../backend/app/services/itinerary_proposals.py)
   without live access. Keep strict schema, date and ID checks. The proposal
   is still `not_checked`. Resolve labels, prices and locations from the
   trusted lookup, never from generated text.
4. **Evidence:** use only required directed same-day adjacent legs, deduplicated
   by endpoints and mode. Match synthetic route fixtures to the catalog.
   Carry local opening windows, provenance, observation time, cost basis,
   certainty and currency separately from model input. No guessed travel
   times, hours, exchange rates or zero prices.
5. **Validation:** call [repair_schedule](../../backend/app/services/feasibility_repair.py)
   once. It already validates, attempts at most one eligible deterministic
   shift and fully revalidates changes. No second repair, model retry or
   partial repair output. Record original and final classifications separately.
6. **Review:** return a normalized owner-only preview, not a canonical write.
   Show “Synthetic demonstration” and mock model provenance on preview and
   reload, even if every check passes. Never describe fixtures as real venues,
   directions, reservations or evidence of model quality.

For D inclusive days (1–14), use at most min(6D, 56) candidates, four local
searches, one mock proposal and four activities per day. For A activities
covering every date, at most A − D ≤ 42 directed legs; reuse them during repair.
No external planning requests or billable tokens. Keep the 64 KiB context
limit; reject rather than truncate. Initial policy v1: 09:00–19:00 trip local
time, 30–180 minute activities, walking, 15-minute buffer. Show these as
planning defaults, not user-supplied facts.

## Save policy v1

Use the **delivered proposal and its final report**, not repair eligibility or
the original report. Apply the first matching row. Rules are enforced on the
server; acknowledgement does not change a report.

| Evidence or outcome | Decision |
|---|---|
| Untrusted source, malformed/invalid input, missing proposal/report, failed repair, any error, failed check or INFEASIBLE | Reject; no save |
| Any unresolved time, overlap check or required leg, including `ROUTE_UNVERIFIED` | Block save; explain missing coverage. Travel and overlap can be not applicable only when no adjacent pair exists. |
| FEASIBLE, complete applicable coverage, no issues | Eligible for explicit acceptance, including a fully revalidated REPAIRED schedule |
| UNVERIFIED with only the warnings below and matching coverage gaps | Require explicit acknowledgement of this preview; keep “Partially verified” and all warnings after saving |
| Anything else, including unexplained incomplete coverage or an unknown warning | Block save by default |

Allowed warnings: hours → `HOURS_UNKNOWN`; budget → `BUDGET_UNKNOWN`,
`COST_UNKNOWN`, `COST_ESTIMATED`; preferences → `PREFERENCES_NOT_VERIFIED`.
Known closures, confirmed or estimated budget overruns and insufficient route
gaps are never waivable. Unknown cost remains null and excluded from the
known subtotal. A shift ending UNVERIFIED is not a verified repair.

## Consistency and retention boundaries

- Use the existing session/error conventions. Filter every trip/run lookup by
  owner and trip; cross-owner access returns the same 404 as missing. Never
  trust a submitted owner, provider, verdict or edited activity collection.
- Reserve by owner, operation and key, hashing the normalized request including
  trip ID and base version. After authorization, replay matching outcomes
  before testing a stale version; reject mismatched hashes. Allow one active
  generation per trip. Expire abandoned attempts under lock; fence late
  completions and never restart an external call automatically.
- Recheck owner/version when finalizing a preview. Proposed acceptance window:
  30 minutes. Enforce expiry on access independently of cleanup. Separate
  acceptance eligibility from replay: never regenerate on a replay or let a
  replay revive an expired preview. For M3, separate the 30-minute acceptance
  window from the lifetime of the bounded replay record. Retain the original
  permitted outcome and key for the owning trip's lifetime; cascade on trip
  deletion, including replaced runs. No TTL-based key reuse or worker. This
  bounds individual payloads, not cumulative trip storage. Revisit the retention
  policy before real data; a source must permit the entire retention period.
- On acceptance lock the owned trip first. Recheck version, preview identity,
  expiry, policy, acknowledgement, replacement intent and locks. Reject
  replacement of protected records. Commit days, stable activity UUIDs,
  permitted evidence, report, version increment and acceptance outcome together.
  Use a separate idempotent acceptance operation. Failure leaves the previous
  itinerary intact. Retrieval reads saved records without provider calls.
- Store only permitted normalized fields and bounded metrics. Never keep raw
  prompts, completions, vendor payloads, login material or sensitive log text.
  Reuse existing trip/day/activity tables; a database run record is justified
  for cross-request replay and concurrency, not a new infrastructure service.

### M3 storage decision (2026-12-23)

[Revision 0003](../../backend/migrations/versions/0003_itinerary_generation.py)
adds only the operation ledger and extends existing trips and activities.
The two composite foreign keys prevent cross-owner runs and cross-trip
references. The trip pointer is added after the ledger to break the DDL
cycle. Save eligibility and checking that the referenced run is a committed
generation still belong to the acceptance transaction. A preview is not a
second canonical itinerary. Store incoming leg fields on the destination
because this slice needs one predecessor at most, not a reusable route cache.
Downgrade refuses to lose any run or synthetic activity; it is not a data
cleanup mechanism.

### M4 generation admission (2026-12-23)

The [admission service](../../backend/app/services/generation_admission.py)
locks the owned trip first, then checks the generation key before the version.
The digest includes the canonical trip UUID, base version and normalized
replacement intent. Only a new, committed reservation returns planning inputs.
An identical active key returns its existing run; a different active key is
blocked. Across trips, the owner/operation/key unique constraint decides races;
the losing transaction rolls back without changing the prior reservation.

The active lease is one minute from PostgreSQL wall time, independent of the
preview acceptance window. Under the trip lock, an abandoned run becomes
terminal on matching replay or admission of a fresh key. Its original key is
never reused, and replay of an expired preview retains the original outcome
and expiry while flagging it as expired. Future completion writers must use
the owner/version/active-lease fence in their write transaction, not during
planning. Admission never changes the accepted itinerary; replacement and
activity-lock checks still belong to acceptance.

### M5 trip snapshot and scheduling policy

Generation admission validates the locked trip against the existing proposal
preference contract before committing. The returned snapshot carries the trip
ID and base version separately from proposal preferences and owns its immutable
interest tuple. Only fields defined by the existing trip contract are projected:
the reserved JSON preferences envelope and provider IDs are not planner inputs.
A missing budget or free-text constraint stays null; invalid required inputs
fail admission rather than being filled with defaults.

The reservation carries the validated v1 policy separately. Its local-day
window bounds scheduling, the duration limits bound individual stops, and
walking plus the buffer define checks for adjacent stops. These defaults do
not assert venue hours, route availability, or the traveler's preferred mode.

### M6 offline candidate discovery

The [synthetic catalog](../../backend/app/providers/synthetic_activity_catalog.py)
contains 56 authored activities, interleaved across all eight trip interests.
Discovery takes one local pass: deduplicate by stable fixture key, put
interest matches first, then supplement from the remaining catalog up to
`min(6D, 56)`. Identical duplicate rows collapse; conflicting definitions or
fewer than one distinct candidate per day fail without fabricating coverage.
Trip destination, free text and budget are not treated as geographic or
availability evidence.

The proposal context contains the allowlisted fields and stable candidate IDs.
The reverse lookup keeps synthetic location IDs private and represents
missing cost and opening-hours evidence as unknown. The existing proposal
contract enforces its byte bound; discovery never truncates preference text to
fit. This catalog does not replace the standalone Places adapter or authorize
real-source use.

### M7 offline multi-stop proposal

After admission commits, the [synthetic proposal service](../../backend/app/services/synthetic_proposals.py)
uses the discovery context with the existing PR #15 generation and acceptance
pipeline. Only the offline path accepts a fixture policy. The fake proposes
up to four distinct stops per date in shortlist order, reserving candidates
for later dates. Proposed local times use bounded duration hints and the policy
buffer; that buffer is not route evidence. A day without a stop is a failure,
not a partial proposal or a retry. Existing PR #15 callers that do not supply
a fixture policy keep their one-stop mock.

The result stays `not_checked`; the private discovery lookup and policy travel
alongside it for later evidence resolution, not in model input. No provider
requests, database transactions, route checks, or itinerary writes occur in
this service.

### M8 offline evidence resolution

The [resolver](../../backend/app/services/synthetic_evidence.py) rechecks
the accepted mock proposal, shortlist and private location references against
the fictional catalog before resolving routes. It copies cost amounts in USD
minor units with the authored basis and certainty. Only fixtures with authored
daily hours get local-date records (activity day and its predecessor, for
overnight windows). Missing hours and prices are unknown; an explicitly
authored zero price is distinct.

Resolve only consecutive, chronological stops on the same local date, once per
directed location pair and mode. The sparse catalog-specific route fixtures use
the existing mock routing adapter; unsupported pairs or modes remain
unavailable with null measurements. There is no reverse fallback, distance
inference, external request, or transaction. The result is PR #16 input, not a
feasibility check or repair.

### M9 offline feasibility review

The [review service](../../backend/app/services/synthetic_review.py) consumes
an accepted mock proposal and its normalized evidence. It calls PR #16's repair
entry point once, retaining the original proposal, original and final reports,
and repair diagnostics. PR #16 preserves dates, IDs, order and duration, then
fully revalidates a changed schedule using the same directed route and dated
opening-hours evidence. No provider is called again. Synthetic routes are
timeless fixtures; observed or live route data remains outside this contract.

Eligibility uses the delivered schedule's final report and the M2
`save_eligible` and `acknowledgement_required` flags. Failed repairs and hard
violations never deliver a partial schedule. Missing required travel blocks
saving; only the listed hours, budget and preference warnings with matching
coverage can require acknowledgement. This service records no acknowledgement
and performs no acceptance or persistence. The offline checkpoint composes the
existing stages in tests, not in a production coordinator.

### M10 offline generation coordinator

[Generation](../../backend/app/services/itinerary_generation.py) receives the
authenticated principal ID from its caller. Admission commits before discovery.
Only a fresh reservation runs the offline stages. Finalization locks the owned
trip first, checks the active run, lease and version, and writes one terminal
outcome or a validated preview. A stale version records a rejection, not a
preview. An interrupted or rolled-back completion remains subject to the
original lease; no automatic regeneration. Replays retain the original expiry.

The one-minute monotonic budget starts before admission. Stage checks are
cooperative, not preemption of a running synchronous function. The database
lease is independently checked at finalization and after flushing a preview.
Acceptance expiry is 30 minutes from finalization. The ledger stores the M2
preview plus the private mapping from generation-scoped activity UUIDs to
candidate IDs; only the preview is returned. Nothing replaces accepted data.

Offline metrics report elapsed milliseconds through preparation of the final
write (not commit latency), stage durations, counts, review outcomes and zero
external requests. There is no token measurement for the mock. The food
fixtures add three directed walks and three local opening windows so a
default-policy schedule can exercise bounded repair and warning acknowledgement.
Prices remain unknown. Unsupported legs still block saving.

### M11 explicit acceptance and canonical reads

[Acceptance](../../backend/app/services/itinerary_acceptance.py) locks the
owned trip before checking the acceptance ledger or version. A matching
successful key replays its original saved response, even after replacement;
the owner/operation/key uniqueness constraint also covers races across trips.
New acceptance validates the stored preview and its final policy flags,
rechecks its schedule, travel gaps and budget from retained facts, and requires
acknowledgement or replacement intent where applicable. The prior hours
assessment is retained in the final report; acceptance does not refetch
evidence or infer missing hours. Any locked activity blocks replacement.

The transaction replaces days and activities with their preview UUIDs, updates
the trip pointer/report/version, and commits both the generation and acceptance
ledger rows. The generation row keeps its original preview for generation-key
replay. The acceptance row keeps the normalized saved outcome for acceptance-key
replay. Canonical reads use the current trip and its day/activity rows in one
owner-scoped statement, not either ledger snapshot, with no provider calls.

## PR #19: required real-world integration roadmap

**No live access is approved.** A source must pass each use separately;
missing evidence means deny that use. This is a design assessment, not a
license grant. Recheck official terms, region and account before a pilot.

| Source and fields | Discovery and scheduling | External LLM | Storage, display and future PDF |
|---|---|---|---|
| Roam fictional catalog and routes | Offline only in #18 | Mock only in #18 | Normalized facts with synthetic label; preserve label in any future export |
| Owner-entered trip preferences | Use authorized trip snapshot | Only minimized, approved fields; no identity/session data; review free text separately | Existing owner-only records; no automatic inclusion of private notes in exports |
| Ordinary Google Places and Routes | Preserve existing authorized standalone uses; no planner reuse without clearance | Do not transmit, including paraphrases | Existing attributed displays only. Place ID caching exceptions do not authorize saved place details, route times or PDFs. |
| Reviewed Wikidata CC0 structured facts and original team observations | Candidate pilot after provenance and coverage review | Only cleared labels/categories and necessary facts | Only cleared fields; record provenance and any notices through saved UI and future PDF |
| Model-selected IDs and times | Validate independently; not evidence of hours, cost or travel | No recursive prompting | Save only resolved, accepted fields if upstream and model terms permit; never raw output |

1. **Prove one destination first.** Review a small versioned snapshot of
   [Wikidata structured facts](https://www.wikidata.org/wiki/Wikidata:Licensing)
   (entity ID, label, category, coordinates, locality). Check each item's
   origin; exclude linked prose, media and vendor-derived content. Resolve
   destination ambiguity and timezone before discovery. For a small walking
   pilot evaluate dated, independently measured team observations for each
   directed leg and first-hand hours/prices. No scraping. Coverage will be
   limited; reject unsupported destinations or missing required legs.
2. **Record evidence before enabling a source.** For each field document
   source/version, license link, permitted transformations, LLM transfer,
   retention/refresh deadline, attribution, UI and redistribution rights.
   Exclude expired or prohibited fields from previews, replay storage and
   saved data. Future PDF must read only export-cleared canonical fields.
   [Places policies](https://developers.google.com/maps/documentation/places/web-service/policies),
   [Routes policies](https://developers.google.com/maps/documentation/routes/policies)
   and [Google service terms, §§10, 20](https://cloud.google.com/maps-platform/terms/maps-service-terms)
   do not establish this whole workflow. Agent Tools' linked grounded output
   and limited retention exceptions are not clearance to extract, modify and
   redistribute editable rows. Changing routers cannot clear upstream data.
3. **Version the boundary, not the engine.** Reuse the Places and Routes
   protocols. Add reviewed-source variants to the synthetic-only
   [candidate context](../../backend/app/schemas/itinerary_proposals.py)
   and [feasibility inputs](../../backend/app/schemas/feasibility.py), domain
   provenance and route checks. Keep v1 rejection tests. Validate current
   and previous-day hours, local timezone/DST, route direction/mode/freshness,
   and USD cost certainty/basis. Preserve the deterministic checks; unknown
   is not success. Version the report scope and persisted provenance. Separate
   data source from model mode: live Groq on fictional inputs is still synthetic.
4. **Qualify a free model run.** Recheck [Groq terms](https://console.groq.com/docs/legal/services-agreement),
   [retention](https://console.groq.com/docs/your-data), [limits](https://console.groq.com/docs/rate-limits)
   and actual account eligibility. Keep Compose and CI offline. Require separate
   human approval and confirmed zero-cost access; no billing activation. Reuse
   explicit Groq access and the existing guard: one attempt, no retries, 4,096
   completion tokens including reasoning, prepared input bytes + 512 + 4,096
   reserved against 8,000, one in flight, two attempts/minute and ten/day or
   stricter account limits. Reservation is conservative, not actual token usage.
   Process-local counters are not billing guarantees. Oversize inputs fail
   before transmission. Enforce an overall deadline, not just HTTP phase limits.
5. **Verify before claiming real grounding.** Pilot local approved catalog and
   route data first (zero external discovery/routing requests, at most one
   approved Groq request). If a network router is later cleared, cap at five
   attempts or the smaller remaining shared allowance, preflight the leg count
   and charge failures. Test mixed/expired sources, failed providers, privacy,
   no silent fake fallback, saved provenance and export exclusions offline.
   Only after approval compare a live result with independently checked facts,
   measure calls/tokens/latency and verify owner-only reload. Report unsupported
   coverage explicitly. Lack of a free permitted route keeps that pilot blocked.
