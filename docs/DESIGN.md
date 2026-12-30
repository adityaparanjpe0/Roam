# Roam MVP technical design

> Status: proposed architecture; no implementation is implied  
> Last reviewed: 2026-11-07  
> Decision rule: every dependency must solve a current problem and be explainable by both developers

Implementation note (2026-11-13): PR #3 Milestones 1 through 3 introduce a minimal
FastAPI application, a Python 3.12 development environment, uv dependency locking,
and `GET /health` with three locally passing endpoint tests. See the
[backend README](../backend/README.md). Readiness checks, business APIs, database integration, and the
production deployment described below remain planned.

Implementation note (2026-11-15): PR #5 adds a locally verified PostgreSQL
Compose setup on `feat/postgres-docker-setup`. It does not connect FastAPI to the
database or introduce application tables/migrations. See the
[local PostgreSQL runbook](runbooks/local-postgres.md) for configuration and evidence.

Implementation note (2026-11-15): PR #6 on `feat/front-back-int` establishes the
first frontend/backend HTTP connection using existing `GET /health` and
`{"status":"ok"}`. Vite proxies that exact path from `127.0.0.1:5173` to
`127.0.0.1:8000`; the browser uses a relative URL, so no CORS change is required.
The development-only panel uses native fetch, validates response status/content
type/shape, times out after five seconds, and supports explicit retry. Cleanup
aborts obsolete requests and suppresses stale results. This is liveness only,
not database readiness, production serving, or a new business API. See the
[frontend workflow](../frontend/README.md#http-flow-and-manual-verification).

## 1. Context and design goals

**2026-12-26 · PR #19 [offline qualification](pr19-final-review.md):** [ADR 0023](adr/0023-real-world-generation.md)
extends the same coordinator with reviewed, destination-independent snapshots
and separately gated inference. The code runs with fixtures; Chicago is the
only required pilot and remains unqualified. See the
[rights boundary](provider-rights.md) and [milestones](pr19-roadmap.md).

**2026-12-22 decision — [ADR 0022](adr/0022-itinerary-orchestration.md):**
PR #18 (merged at `5bb2663`) implements the synthetic, offline generate → review → accept → retrieve
workflow. PR #19 owns required real-world destination grounding, field-level
rights clearance and separately authorized live AI integration. This decision
supersedes earlier sequencing and immediate-save descriptions. Milestone 2
adds wire schemas, Milestone 3 adds storage, and Milestone 4 adds internal
generation admission. Milestone 5 adds validated, detached trip inputs and the
explicit v1 scheduling defaults. Milestone 6 adds offline synthetic discovery
and an interest-ranked catalog. Milestone 7 passes those candidates to the
existing proposal service in offline multi-stop mock mode. Milestone 8
resolves those proposals against local synthetic evidence for PR #16.
Milestone 9 adds offline feasibility review, bounded repair and save
eligibility. Milestone 10 coordinates these offline stages between admission
and a fenced preview write, with a one-minute cooperative deadline and
sanitized stage metrics. Milestone 11 adds explicit owner-scoped acceptance,
atomic canonical writes, and saved itinerary retrieval. Milestone 12 exposes
those services through the authenticated REST endpoints below. M13–14 connect
the typed browser client and the itinerary review UI. M15 verification and
remaining limitations are recorded in the [review packet](pr18-final-review.md).

PR #15 final smoke update: all three small synthetic prompt-v2 scenarios passed
local acceptance across explicit approvals, with no automatic retries. This is
real API integration evidence only, not real-world grounding. Earlier v1 failures remain
documented, not removed from evaluation history. No broad quality guarantee.

PR #15 live verification update (2026-12-07): approved experiment made one real
Groq call, returned JSON and usage, then stopped on local INVALID_SCHEMA. Two
planned cases were not run. No accepted itinerary or successful live generation
claim; exact rejected field was not retained. Default mock configuration remains.
See the proposal runbook for measurements and renewed-approval/diagnostic gates.
This supersedes older no-live-call snapshots below, not the Google-content ban.

PR #15 Milestone 5 adds the reusable synthetic scenario/metric evaluator and
[proposal runbook](runbooks/itinerary-proposals.md). Default is eight fake cases,
zero provider calls; an explicitly approved live mode is at most three small
synthetic smoke requests, paced 61 seconds apart, no retries, stop on failure.
No endpoint, feasibility engine, persistence or Google-data transmission added.
The CLI cannot verify billing tier/charges; account evidence and live schema/
model compatibility remain unverified. Fixtures do not measure model quality.

PR #15 Milestone 4 adds the internal generation service, strict JSON/schema/date/
candidate acceptance and a fixed-size process-local generation guard. Fake and
Groq content share acceptance; feasibility remains not_checked for PR #16.
Explicit development access is required for live service use, CI rejects it,
and normal environment activation stays offline-only. Admission reserves the
conservative token proxy before one attempt: one in flight, two attempts/8,000
reserved units per fixed minute, ten attempts/UTC day. No refunds, retries,
database transactions, endpoint or persistence. No real model request occurred.

PR #15 Milestone 3 adds the bounded Groq structured-output transport, tested only
with synthetic HTTP. Explicit development access is required by its constructor;
normal environment activation remains offline-only until service/admission work.
The adapter returns unaccepted content plus optional validated token counters,
never a certified itinerary. Refusal/truncation, tools and malformed responses
fail; no retries or live fallback. See ADR 0019. No model calls were executed.

PR #15 Milestone 1 (2026-12-07) introduces shared v1 planning-context/proposal
contracts, immutable PR #16 values, offline-only settings and a deterministic
synthetic fake. No live model, prompt/service, feasibility engine or persistence.
Keep the existing 1–14-day and 4,000-character trip limits; use up to 56 candidates
and 56 activities (four/day), with a separate 64 KiB context bound. Provider token
capacity is not inferred from bytes. See [ADR 0019](adr/0019-structured-itinerary-proposals.md)
for measured maximum contexts, shared-team ownership and concrete PR #18 licensing
gates. No ordinary Google content may be sent to the LLM. Three future live calls
would be smoke checks, not model-quality benchmarks. No live access is authorized.

Milestone 2 adds deterministic context construction, read-only candidate lookup,
versioned prompt and explicit response-schema projection. Shared PR #16 contracts
remain unchanged. Preserve all dates/candidates/constraints; omit unnecessary
title/source-policy metadata from model-visible data. Measure system/user/schema
envelope together with a separate 72 KiB byte bound. A conservative byte-based
token reservation includes 4,096 completion tokens (reasoning included) and a
framing margin; it is not actual tokenization/account capacity. No live admission,
HTTP adapter, generation service, semantic validation or model call yet.

PR #14 Milestones 1–4 (2026-12-04) add directed routing domain/Pydantic contracts,
offline-default settings, asymmetric synthetic fixtures and a Google Compute
Routes adapter and authenticated `POST /api/v1/routes/estimate` tested with
synthetic persistence and mocked HTTP. No matrix, scheduling engine, provider
persistence or frontend is implemented. Real routing remains unverified.
Walking and traffic-unaware driving are the initial
contract; missing/unavailable measurements remain null, never implicit zero.
Reject identical coordinates or IDs before provider work. Reuse Places coordinate
types without modifying those shared files during parallel PR #15 development.
See [ADR 0018](adr/0018-routing-foundation.md) for the agreed PR #15/#16 contract,
fixture identities, sanity limits, zero-cost settings and later milestones.
Google is selected only for bounded development access; persistence/optimization/
LLM/PDF rights and production provider deployment remain gated. No live call or
billing setup is authorized by implementation approval.

Milestone 4 (completed offline on 2026-12-06) adds the
[routing runbook](runbooks/routing.md), backend README and
`python -m scripts.evaluate_routes` developer command from backend/. It defaults
to five synthetic queries regardless of ambient live configuration, rejects live
mode in CI and requires separate approval plus five-call/unbilled acknowledgments
and validated Demo settings for external access. It reports aggregate metadata,
request-unit upper bounds and availability, not verified charges or raw Google
measurements. In-memory review and account verification remain pending. No live
experiment, billing activation or end-user routes UI is included.

The synchronous routing service is called after existing session/unsafe-method
CSRF verification. It loads settings, selects the fake/Google adapter, reserves
allowance and estimates one directed pair. The auth transaction closes first;
the service opens none. Reuse the Places limiter class with a separate routing
instance: five estimates per authenticated user/fixed 60 seconds and fifty live
attempts/UTC day/process, counting failures. Mock calls use the user guard but
not live allowance. Invalid input/configuration consumes no reservation; local
quota rejection makes no provider call. One pair equals one provider usage unit;
this is not a matrix/weighted quota implementation. No lock spans provider I/O.
Process-local restart/multiple-worker limits remain prototype controls, not
financial caps. No owner ID, addresses, client credentials or vendor options.

Routing returns 200 for available or explicitly unavailable (null measurements)
with no-store JSON. Existing auth/CSRF errors remain. The shared safe envelope
maps routing config/credential errors to 503 ROUTES_NOT_CONFIGURED, provider/local
quota to 429 ROUTES_RATE_LIMITED, malformed response to 502 ROUTES_INVALID_RESPONSE,
network/upstream failures to 503 ROUTES_UNAVAILABLE and timeout to 504
ROUTES_TIMEOUT. Validation uses 422 VALIDATION_FAILED; local quota includes a
conservative retry_after_seconds detail. No raw provider payload/error is logged
or returned. This is a transient estimate, not a trip mutation: no trip version
or idempotency key is accepted; repeated admitted requests consume allowance.
Future PR #15/#16 should call the service directly with validated requests, never
make HTTP requests to Roam itself. Existing generation/replan idempotency rules
are unchanged. No OpenAPI client generator/snapshot exists; route contracts are
verified against actual FastAPI OpenAPI without adding frontend scaffolding.

The routing adapter makes one POST to a fixed Google host with only coordinates,
explicit mode, alternatives disabled and TRAFFIC_UNAWARE for driving. Its fixed
mask is routes.distanceMeters,routes.duration,fallbackInfo. Decimal seconds are
bounded then rounded upward with Decimal; absent measurements are never inferred
as zero. Empty protobuf routes produce unavailable/null, malformed responses fail.
Fallback metadata must explicitly confirm traffic-unaware calculation and a known
reason; accepted fallback adds a warning, while traffic-aware/unknown fallback
fails instead of contradicting the normalized contract. No retries, redirects,
matrix or reverse lookup. Five-second phase timeouts and elapsed checks between
decoded chunks/at completion bound I/O; the retained decoded body is capped at
64 KiB. An in-progress read can last until its phase timeout, so this is not a
preemptive five-second total wall-clock guarantee. No auth or Places refactor.

PR #13 Milestones 1–4 (2026-12-03) add offline Places contracts, explicit settings,
fictional fixtures, a synchronous Google adapter and authenticated, CSRF-protected
`POST /api/v1/places/search`. It defaults to mock results and returns no-store
JSON; no provider content is persisted. Real search has not been live-verified.
Milestone 4 adds the [development runbook](runbooks/place-discovery.md), backend
README instructions and `python -m scripts.evaluate_places` developer command
from `backend/`. The command always defaults to fake data, rejects live mode in
CI, and requires explicit four-call/unbilled-Demo acknowledgments plus approved
development settings for real access. Flags do not grant permission or verify
Google billing. It reports aggregate measurements only, leaves geography,
relevance and live billing verification pending, and stops on first failure.
No real provider calls were authorized or executed by this implementation.
Google Text Search (New) is selected for structured discovery,
with mock mode as default and separately approved unbilled Demo access only.
The human's **$0 actual external API charge requirement** supersedes the broader
development budget target below; no spending or live calls are authorized.
See [ADR 0017](adr/0017-google-places-discovery.md) for contracts, field mask,
the implemented small process-local limiter and four approved milestone boundaries.

The service chooses the adapter only after authentication and input validation.
The existing auth transaction closes before discovery; the search service opens
no database transaction. A thread-safe guard reserves five searches per user per
fixed 60-second window, with fifty live attempts per UTC day per process. Failed
provider calls count; validation/configuration failures and rejected reservations
do not. Mock searches use the user guard but not the live counter. Track at most
1024 active users; expire old windows and fail closed for new users when full.
No network call runs under the guard's lock. Restart/multiple-worker resets mean
this is prototype abuse protection, not durable quota or financial protection.

Success includes explicit mock/live provenance and attribution metadata. Existing
session errors are reused. Public Places errors are `PLACES_NOT_CONFIGURED` (503),
`PLACES_RATE_LIMITED` (429), `PLACES_TIMEOUT` (504), `PLACES_UNAVAILABLE` (503),
and `PLACES_INVALID_RESPONSE` (502); input failures use `VALIDATION_FAILED` (422).
Local 429 errors include a conservative `details.retry_after_seconds` hint.
Errors keep safe request IDs and no-store headers; no raw provider error is sent.
The endpoint is discovery, not a persisted trip mutation or generation/replan;
it accepts no owner ID, trip version or idempotency key. Repeated searches count
again. Future generation/replan retains its separate idempotency requirements.

The adapter uses one fixed-host POST, a fixed Pro mask, strict category filtering,
optional provider-side rectangle restriction and at most ten normalized results.
It preserves source attribution, removes duplicate IDs, warns on incomplete
results and fails on unusable nonempty responses. HTTP phases time out at five
seconds; an elapsed deadline is checked between decoded chunks and at completion.
The retained decoded body is capped at 64 KiB. There are no retries, redirects,
automatic pagination, proxy inheritance or database transactions. A blocking read
can last until its phase timeout; this is not a preemptive five-second wall-clock
guarantee. Bounds are supplied by the caller, not resolved/verified by Roam.

**Future AI/PDF licensing gate:** the candidate-to-LLM, provider-reference cache,
editable itinerary and PDF sections below are targets, not established permission
to process/store/export Google content. Agent Tools has a separate grounding
exception and narrow storage rights, not unrestricted saved-trip/PDF rights.
Resolve the exact workflow's rights or use independently licensed data before
implementing it. Preserve provider provenance and attribution; do not flatten
future grounded summaries into unrestricted place DTOs. No LLM/routing/export
work is part of PR #13.

PR #12 Milestone 9 polishes existing detail fact grouping, long-text wrapping,
back-link touch target, card keyboard outline and atomic detail error feedback.
No API/schema/auth/dependency changes. The [Saved trips guide](SAVED_TRIPS.md)
documents actual metadata contracts, frontend ownership gates versus backend
authorization, refetch/cursor decisions, accessible states and the itinerary
contract limitation. Browser fixture checks and blocked real-service verification
are recorded separately in memory; they are not a deployed or live OAuth claim.

PR #12 Milestone 7 (2026-11-24) retains fresh reads on dashboard entry and adds
saved-confirmation navigation to My Trips/details. PR #11's merge `15fda2e` is
already in this branch and the local origin/main ref. Persisted browser history
restoration rechecks auth with private children hidden, then remounts the proper
account's reader. Preserve server updated_at-descending/UUID-ascending cursor
order and explicit page controls; no shared cache, polling or new mutation.
See [ADR 0016](adr/0016-trip-navigation-freshness.md).

PR #12 Milestone 6 (2026-11-24) replaces the trip route shell with authenticated
canonical metadata retrieval at `/trips/:tripId`. It reuses getTrip, shared
formatting and account-keyed local request state. Missing and inaccessible trips
share a non-enumerating unavailable state. The API has no itinerary contents or
presence flag, so the page explains that limit. See
[ADR 0015](adr/0015-saved-trip-details.md). This supersedes older detail-shell
forecasts; backend contracts/security and deployment remain unchanged.

PR #8 Milestones 2–8 (2026-11-17) add a frontend form-state foundation under
`frontend/src/features/trip/`: editable string values, a separate target normalized
draft type, and local React state. Milestone 3 mounts five controlled core fields
(destination, dates, travelers, and total per-person USD budget) on the landing
page, with a responsive layout and an anchor entry link. Existing navigation and
landing content remain available. Native input hints are present; custom validation
owns feedback rather than browser submit popups. Milestone
4 adds eight native interest checkboxes and an optional multiline constraints
field. The typed frontend interest options are food, sightseeing, outdoors (Nature),
nightlife, shopping, culture (Art and culture), adventure, and relaxation. This
supersedes the initial six-tag frontend proposal; it does not define a backend
allowlist or alter activity categories. Milestone 5 adds a pure typed validator,
field errors/focus handling, and a local check action. Only successful validation
creates a normalized draft with integer USD cents. Budgets must be positive for
this form, superseding the earlier zero-budget form policy; existing nullable/
nonnegative database storage is unchanged. Client bounds and normalization are
documented in [ADR 0002](adr/0002-trip-form-validation.md). Milestone 6 replaces
the check-only confirmation with local review/edit screens. A valid submission
hands the normalized draft to an optional typed `onDraftSubmit(draft)` callback;
the default landing-page integration performs no external action. Review uses
the normalized snapshot; editable state remains in the container for lossless
return to the form. Future backend validation must independently enforce rules,
and PR #11 must own pending/error/server-success handling rather than equating
local review with persistence.
Milestone 8 polishes feature-scoped responsive/focus states, keeps an initially
empty atomic error-count live region, and connects the review heading to its
not-saved notice. The [trip form guide](trip-creation-form.md) documents fields,
the local draft contract, manual checks, and measured accessibility limitations.
The draft is not an API contract; PR #11 must establish request mapping and
title/timezone handling. The form makes no requests and persists no data.

PR #11 Milestone 1 (2026-11-21), on `feat/trip-creation-integration`, adds a
typed native-fetch POST client for the existing `/api/v1/trips` contract,
reusing the current HTTP/HTTPS CSRF reader and same-origin proxy. Runtime JSON
validation, allowlisted input/output fields, safe error mapping, cancellation,
and a ten-second timeout are covered by mocked HTTP tests. There is no automatic
POST retry; an uncertain response can follow a committed insert. This is a
narrow approved native-fetch exception for one explicit mutation, not a query
cache; TanStack Query remains the direction for future saved-trip server state.
See [ADR 0010](adr/0010-trip-creation-integration.md). The mounted form still
only reviews local data: timezone entry, Save action and server-confirmed UI
remain Milestone 2 work; end-to-end persistence verification remains Milestone 3.

PR #11 Milestone 2 (2026-11-21) supersedes that client-only status: the form now
collects an explicit destination IANA timezone and maps validated calendar dates,
integer-cent budget, travelers, interests and constraints to the existing POST.
Review remains local until an authenticated Save action. Loading/disabled actions,
server field/general errors, session/CSRF recovery and canonical saved confirmation
are implemented without a new route or dashboard. Editable values survive errors
and auth changes; account-keyed request state aborts/ignores obsolete results.
This does not cancel a backend commit. Explicit navigation/result focus uses
layout effects; background account checks do not request review focus. A refresh
clears the local confirmation, not the saved record. Live persistence and
cross-owner browser verification remain Milestone 3, not inferred from mocks.

PR #11 Milestone 3 (2026-11-22) verifies the real React/Vite/FastAPI/PostgreSQL
flow in isolated browser contexts and a disposable database: create 201,
canonical saved confirmation, owned GET after refresh, cross-owner 404/empty
list, guest 401, CSRF rejection, forbidden owner input and logout revocation.
Only initial identity issuance used a temporary external synthetic-login wrapper;
application auth dependencies and business endpoints were not mocked or changed.
All verification resources were removed without changing development data. The
[integration runbook](runbooks/trip-creation-integration.md) separates those results
from the remaining human live-Google check, hosted CI and production verification.

Roam creates realistic travel itineraries from user preferences. It combines uncertain external data and probabilistic model output with persistent user data, so its core design problem is not “call an LLM.” It is maintaining a trustworthy boundary:

- real providers supply place identity, available place facts, and route estimates;
- the LLM interprets preferences and proposes a structured selection/sequence;
- deterministic domain code validates facts, calculations, locks, scope, and permissions;
- PostgreSQL commits a complete version only after validation; and
- the UI communicates estimates and unknowns honestly.

### Design goals

1. **Grounded:** generated venues reference real candidate IDs retrieved for that request.
2. **Feasible:** hard schedule, route, hours, lock, date, and budget rules are deterministic.
3. **Safe:** one user cannot access another user's trips; the model cannot directly mutate state.
4. **Partial:** a replan changes only the requested scope and preserves stable identities.
5. **Recoverable:** provider/model/database failures do not produce partial saved itineraries.
6. **Affordable:** the low-volume demo targets USD $0–$5/month with explicit quotas.
7. **Explainable:** two developers can trace, test, and defend every important component.
8. **Evolvable:** provider interfaces and modular boundaries permit change without premature distribution.

### Non-goals

See `handoff.md` for the full list. The architectural consequences are: one owner per trip, no collaboration tables or websockets, no public share tokens, no durable background system, no cache tier, and no service-to-service networking.

## 2. System context

```mermaid
flowchart LR
    U[Authenticated traveler] -->|HTTPS| A[Roam web service]
    A --> R[React/TypeScript static app]
    A --> F[FastAPI modular monolith]
    F --> P[(PostgreSQL)]
    F --> L[LLM provider]
    F --> M[Places / Routes provider]
    U -->|downloads| D[PDF itinerary]
```

The planned production Docker image will contain the built React assets and
FastAPI application, serving assets and `/api/v1` from one origin. This avoids
cross-site cookie/CORS complexity and reduces hosting components. During current
development, Vite runs separately and proxies `/health`, `/auth`, and `/api` to
FastAPI, preserving cookie and Origin headers. Production asset serving is not
implemented yet. No backend CORS grants are needed for this same-origin design.

The web service is a **modular monolith**, not one undifferentiated file. Internal modules communicate through typed Python calls and interfaces. They share a deployment and database because the team and load do not justify distributed failure modes.

## 3. Container and module design

```mermaid
flowchart TB
    UI[React features] --> API[FastAPI routers]
    API --> APP[Application services]
    APP --> DOM[Domain planner / validator / patch engine]
    APP --> REPO[Repositories + transaction boundary]
    APP --> PORTS[Provider interfaces]
    PORTS --> LLM[LLM adapter]
    PORTS --> GEO[Places / Routes adapter]
    REPO --> DB[(PostgreSQL)]
```

### Responsibilities

| Module | Owns | Must not own |
|---|---|---|
| React features | forms, routes, server-state UI, accessible editing, PDF rendering | authorization, authoritative validation, provider secrets |
| FastAPI routers | HTTP parsing, auth dependency, response/status mapping | business calculations, SQL, vendor payload parsing |
| Application services | use-case orchestration, idempotency, quota checks, transaction boundaries | UI formatting, vendor-specific domain rules |
| Domain | pure entities, patch application, time/budget/lock validation | FastAPI, ORM, provider SDKs, database I/O |
| Repositories | owner-scoped queries, persistence, version checks | LLM calls, route calculation, HTTP concerns |
| Provider ports | provider-neutral contracts and errors | application policy |
| Vendor adapters | authentication, field masks, normalization, timeouts, safe retry, attribution metadata | database writes or hidden fallback data |

### Synchronous request model

The first version uses synchronous SQLAlchemy, `psycopg`, synchronous `httpx`, and synchronous FastAPI handlers. It is easier to reason about for this team and avoids blocking calls inside nominally asynchronous functions. External calls are bounded by strict deadlines and the endpoint has a total wall-time budget.

This is a tradeoff, not a claim that synchronous work scales indefinitely. If measured concurrency or host request limits make planning unreliable, the next design is a durable operation record plus queue/worker—not FastAPI `BackgroundTasks`, which is not a durable job system.

## 4. Canonical data model

PR #7 Milestones 1–3, on `feat/database-foundation`, implement the synchronous
PostgreSQL connection/session foundation and initial Alembic revision `0001`
for `users`, `trips`, `trip_days`, and `activities`. PR #9 Milestone 5 adds
`sessions` in revision `0002`; other tables below remain planned.
Exact initial bounds, deletion rules, JSON shape guards, and deferred
validation are recorded in [ADR 0001](adr/0001-database-foundation.md).
Existing `/health` remains
database-independent; authentication/session services now use the database,
while trip business routes remain unimplemented.
The lazy, thread-safe engine uses psycopg, bounded connection/pool/statement/lock
waits, hidden SQL parameters, and explicit shutdown disposal. Session cleanup
closes/rolls back; application services will own commit boundaries. Environment
URLs retain certificate configuration and require `sslmode=verify-full` for
non-local hosts. Deployment TLS/roles/backup verification is still future work.

Database tests require an explicit flag and separate local maintenance URL.
They create and clean up only fixture-owned UUID-named databases, never the
regular development database. See the [backend guide](../backend/README.md#database-foundation--pr-7-milestone-1).

The existing backend CI job now defines an independent PostgreSQL 18.7 service
and runs the opt-in database tests after database-free checks. The migration
test upgrades an empty database, compares metadata, and rehearses downgrade/
upgrade inside its own scratch database. This configures a migration gate;
hosted execution must still be verified. No development volume or production
credential is available to that service. See the [CI guide](CI.md#postgresql-and-migrations).

Use UUID primary keys generated by the application or database. Use `timestamptz` in UTC for audit/instant fields. Use `date` for itinerary local days and an IANA timezone on the trip. Use integer minor units plus ISO 4217 currency for money. Avoid floats for money.

### `users`

| Column | Type | Rules |
|---|---|---|
| `id` | UUID | primary key |
| `oidc_issuer` | text | not null |
| `oidc_subject` | text | not null |
| `email` | case-insensitive text or normalized text | not null; display/contact identity, not authorization key |
| `display_name` | text | length-bounded |
| `created_at`, `updated_at` | timestamptz | not null |

Unique: `(oidc_issuer, oidc_subject)`. Email may change and must not identify ownership.

### `sessions`

| Column | Type | Rules |
|---|---|---|
| `id` | UUID | primary key |
| `user_id` | UUID | FK `users`, indexed, cascade on account deletion |
| `token_hash` | bytea/text | unique; hash of high-entropy opaque cookie, never raw value |
| `csrf_hash` | bytea/text | hash of session-bound CSRF token |
| `expires_at`, `last_seen_at` | timestamptz | bounded lifetime |
| `revoked_at` | timestamptz nullable | logout/revocation |
| `created_at` | timestamptz | not null |

PR #9 Milestone 5 implements this table in additive revision `0002`. Hashes are
32-byte SHA-256 digests of independent CSPRNG-generated 256-bit bearer/CSRF
values; raw tokens are never stored. Checks enforce digest lengths, timestamp
ordering, and an absolute maximum of 168 hours (hours avoid DST calendar-day
ambiguity). Services additionally reject 24-hour idle expiry. User/expiry indexes
support access and future maintenance. Cleanup/retention tooling remains planned;
expired/revoked rows cannot authenticate while retained. No worker is needed.

### `trips`

| Column | Type | Rules |
|---|---|---|
| `id` | UUID | primary key |
| `owner_id` | UUID | FK `users`, indexed |
| `title` | text | 1–120 characters |
| `destination_label` | text | user-facing label; retention/license review required if provider-derived |
| `destination_provider_id` | text nullable | stable provider identifier |
| `timezone` | text | validated IANA name |
| `start_date`, `end_date` | date | inclusive; start ≤ end; configured max length (target 14 days) |
| `traveler_count` | smallint | target 1–20 |
| `budget_per_person_minor` | bigint nullable | ≥ 0; null means unspecified |
| `currency` | char(3) | validated uppercase ISO code |
| `interests` | jsonb | bounded list of allowlisted tags plus optional user text elsewhere |
| `preferences` | jsonb | versioned bounded structure: pace, mobility, transport modes, indoor/outdoor, meal preferences |
| `free_text_constraints` | text nullable | bounded; untrusted prompt data |
| `status` | enum/text | `draft`, `ready`, `archived` |
| `version` | integer | starts at 1; increments on every committed mutation |
| `created_at`, `updated_at` | timestamptz | not null |

Indexes: `(owner_id, updated_at desc, id)` for the trip list; optional status partial index only after query evidence.

Revision 0003 adds nullable `accepted_generation_id` and `itinerary_metadata`
together. The composite FK binds the reference to a run of this exact trip;
the later acceptance service must also check operation, status and version.
In 0003 metadata is a bounded synthetic/mock object (512 KiB) for the saved policy,
validation, budget and acceptance time. Days and activities remain relational;
retrieval must not depend on an unexpired preview.

**PR #19 M11 — [0004](../backend/migrations/versions/0004_reviewed_itinerary_sources.py)**
extends storage only, not acceptance or HTTP contracts. The trip metadata
and planner result (1 MiB) retain synthetic/mock v1 (provider/model may be
absent). Reviewed envelopes require `data_mode=reviewed`, `destination_id`,
`catalog_version`, nonblank `attribution`, and the tuple
`(model_mode, provider, model)` = (mock, mock, JSON null) or
(live, groq, openai/gpt-oss-20b). This records provenance, not permission.

Reviewed activities keep existing candidate, integer cost, basis and confidence
columns. Only these rows carry a bounded (4 KiB) `reviewed_source` object:
`origin` (wikidata or original_observation), `source_id`, `entity_id` and
`version`. Positive incoming walking seconds require `travel_classification`
(observed or engine_estimate) and `travel_version`; omit both without a leg.
The buffer remains separate. Preserve approved historical notices in the
envelope; never store raw provider data. Services must still check field
rights, freshness, candidate membership, and agreement across records.

Both directions take transaction-scoped exclusive locks on trips, planner_runs
and activities. Revalidating checks scans existing rows; schedule a quiet
window. No table rebuild or backfill. Downgrade locks before checking all
three tables and refuses reviewed data before DDL. Keep 0004 or restore a
verified pre-upgrade backup separately; never relabel or discard records.

### `trip_days`

| Column | Type | Rules |
|---|---|---|
| `id` | UUID | primary key |
| `trip_id` | UUID | FK `trips` on delete cascade |
| `local_date` | date | within trip inclusive range |
| `summary` | text nullable | bounded, generated/user-edited text |

Unique: `(trip_id, local_date)`. Index: `(trip_id, local_date)`.

### `place_references`

This table is a provider-neutral reference/cache, not a license to warehouse vendor content.

| Column | Type | Rules |
|---|---|---|
| `id` | UUID | primary key |
| `provider` | text | configured adapter name |
| `provider_place_id` | text | stable external ID |
| `cached_fields` | jsonb | only fields permitted to be stored; never unrestricted raw response |
| `field_provenance` | jsonb | source and observed timestamp per field where needed |
| `observed_at`, `expires_at` | timestamptz | expiration follows current provider terms/data semantics |
| `attribution` | jsonb | required display/source metadata |

Unique: `(provider, provider_place_id)`. At the time this design was written, Google's published policy states place IDs are exempt from caching restrictions and describes limited caching exceptions for some other data. The team must review the current service-specific terms before deciding which `cached_fields` persist and for how long. When rights are unclear, store the ID and refresh display fields; do not assume an itinerary or PDF creates a broader storage right.

### `activities`

Revision 0003 preserves `user_entered` rows with `user`/`unknown` costs.
Synthetic rows require a proposal candidate ID and cost basis (per person
or group). An optional location label is fictional. Known synthetic costs
are confirmed or estimated; unknown costs are null. Walking/driving mode,
travel seconds and buffer seconds are all present or all absent. The service
must enforce adjacency and first-stop rules. The activity UUID, not its
run-local candidate ID, is the stable saved identity. The provider-reference
and separate route-leg designs below remain future targets, not 0003 tables.
Trip CRUD now enforces trip versions and prevents trip deletion if any activity
is locked. Activity edit/lock endpoints and their detailed invariants remain
future service work; no activity write API is exposed yet.

| Column | Type | Rules |
|---|---|---|
| `id` | UUID | primary key; stable across replans when preserved |
| `trip_day_id` | UUID | FK `trip_days` on delete cascade |
| `place_reference_id` | UUID nullable | FK; required for AI-generated venue activities, optional for user-entered custom items |
| `origin` | enum/text | `provider_grounded`, `user_entered` |
| `title` | text | bounded; provider retention policy applies if derived |
| `category` | text | allowlisted enum-like value |
| `starts_at`, `ends_at` | timestamptz | start < end |
| `sort_order` | integer | stable deterministic tiebreaker |
| `estimated_cost_minor` | bigint nullable | ≥ 0; null means unknown |
| `cost_confidence` | text | `provider`, `user`, `model_estimate`, `unknown` |
| `notes` | text nullable | bounded, rendered as text |
| `locked` | boolean | not null default false |
| `created_at`, `updated_at` | timestamptz | not null |

Indexes: `(trip_day_id, starts_at, sort_order)`, and `place_reference_id` if used in lookup. Service validation ensures activity instants map to the associated day in the trip timezone.

A locked activity protects `trip_day_id`, place identity, title, category, start/end, cost/confidence, and notes from modification/deletion. Unlock is a separate versioned operation; a single request cannot unlock and edit simultaneously.

### `route_legs`

| Column | Type | Rules |
|---|---|---|
| `id` | UUID | primary key |
| `trip_id` | UUID | FK, for owner/query boundary |
| `from_activity_id`, `to_activity_id` | UUID | FKs; unique pair per trip version/snapshot strategy |
| `mode` | text | allowlisted: walking/transit/driving/bicycling where provider supports it |
| `duration_seconds` | integer nullable | ≥ 0 when explicitly known; null is unknown/unavailable, never default zero |
| `distance_meters` | integer nullable | ≥ 0 |
| `provider` | text | source |
| `observed_at`, `expires_at` | timestamptz | freshness and retention semantics |

Route estimates are not guarantees. Recompute affected adjacent legs after edits/replans. Provider terms determine persistence duration; if saved display data expires, refresh on next meaningful interaction within quota or label it stale/unknown.

### `trip_revisions`

| Column | Type | Rules |
|---|---|---|
| `id` | UUID | primary key |
| `trip_id`, `actor_user_id` | UUID | FKs |
| `kind` | text | `create`, `manual_edit`, `generate`, `replan`, `lock`, `archive` |
| `base_version`, `result_version` | integer | unique `(trip_id, result_version)` |
| `summary` | text | safe human-readable description |
| `patch` | jsonb | bounded provider-neutral changed fields; no secret/raw vendor payload |
| `validation_report` | jsonb | typed issues for the committed version |
| `created_at` | timestamptz | not null |

The MVP uses revisions for audit/debugging, not collaborative merge or guaranteed undo. If rollback is later exposed, it is a new mutation validated against current locks/provider freshness.

### `planner_runs` (PR #18 Milestone 3)

The [model](../backend/app/db/models/planner_run.py) and
[revision 0003](../backend/migrations/versions/0003_itinerary_generation.py)
store one UUID per generate or accept operation. A composite FK to
`trips(id, owner_id)` prevents mismatched ownership and cascades trip deletion.
The unique owner/operation/UUID-key tuple supports replay. A partial unique
index permits one in-progress generation per trip, not one per process.

| Fields | Storage contract |
|---|---|
| request_hash, base_version, replace_existing | 32-byte semantic digest, positive integer and explicit replacement intent |
| status | in_progress, preview_ready (generate only), committed, rejected, failed, expired |
| created_at, completed_at, expires_at | timestamptz; completion for terminal/preview outcomes; expiry required for active leases and previews |
| committed_version, error_code | base + 1 only for committed outcomes; stable error code only for rejected, failed or expired outcomes |
| result_snapshot, metrics | normalized synthetic/mock JSONB up to 1 MiB; metrics object up to 8 KiB |

Database checks bound JSON size and provenance, not arbitrary payload safety.
Future writers must project approved fields and validate typed outcomes; never
store prompts, raw provider output, tokens or secrets. See [ADR 0022](adr/0022-itinerary-orchestration.md)
for retention and service responsibilities. M4 admission combines the owned
trip row lock with these constraints to reserve or replay generation without
changing the canonical itinerary. A one-minute active lease is independent
of preview acceptance expiry.

### `daily_usage`

| Column | Type | Rules |
|---|---|---|
| `user_id` | UUID | FK |
| `usage_date_utc` | date | quota window |
| `generation_count`, `replan_count` | integer | ≥ 0 |
| `place_call_count`, `route_element_count` | integer | ≥ 0 |
| `llm_input_tokens`, `llm_output_tokens` | bigint | ≥ 0 |
| `updated_at` | timestamptz | not null |

Primary key: `(user_id, usage_date_utc)`. Counters are incremented atomically. Provider-console quotas remain the final billing circuit breaker because application counters can fail.

## 5. API contract

Base path: `/api/v1`. JSON uses `snake_case`. Times are RFC 3339 instants; local dates are `YYYY-MM-DD`; currency amounts are `{ "minor": 8500, "currency": "USD" }` or explicit `*_minor` plus trip currency.

Explicit human-requested Milestone 5 exception: current session APIs use
`/api/auth/me` and `/api/auth/logout`. Earlier planned `/api/v1/me` and
`/api/v1/auth/logout` were never implemented and are not compatibility aliases.
Other business APIs retain `/api/v1`. See [ADR 0006](adr/0006-application-sessions.md).

### Authentication and health

| Method | Path | Behavior |
|---|---|---|
| `GET` | `/auth/google/start` | Set signed/short-lived OAuth state and redirect to Google |
| `GET` | `/auth/google/callback` | Validate identity; atomically upsert user, revoke presented prior session, create session; set cookies after commit; 303 to configured app origin root |
| `POST` | `/api/auth/logout` | Authenticated, CSRF-protected server revocation; 204 and cleared cookies |
| `GET` | `/api/auth/me` | 200 `{user: {id, email, display_name}}`; generic 401 when session invalid; no secrets/CSRF values in JSON |
| `GET` | `/health` | PR #3 Milestone 2: unauthenticated liveness, HTTP 200 with `{"status":"ok"}`; no dependency calls |
| `GET` | `/health/live` | Planned separate liveness path; not implemented in PR #3 |
| `GET` | `/health/ready` | Planned bounded database readiness; no LLM/Maps call; not implemented in PR #3 |

The human-approved PR #3 foundation uses `/health` as its liveness contract.
This refines the original separate-path proposal without claiming dependency
readiness. Revisit the separate paths when database readiness is implemented.

### Trips and activities

PR #12 Milestone 5 (2026-11-24) hardens dashboard state/recovery, as explicitly
scoped by the human. It does not implement canonical trip details. Account states
gate the keyed list fetcher; signed-out users can invoke existing sign-in from
the dashboard. Read 401/403/configuration failures offer existing account checks;
read 403 uses frontend FORBIDDEN without changing backend envelopes or create
CSRF behavior. Other failures have explicit request retry, with atomic feedback
and user-initiated recovery focus. Empty results include a creation action;
logout and refresh rejection cannot retain old cards. See
[ADR 0014](adr/0014-dashboard-state-recovery.md).

PR #12 Milestone 4 (2026-11-24) adds `/trips`, a responsive presentational
TripCard grid, current-page count and Plan a New Trip navigation to the existing
form. Cards consume only list summaries; unavailable travelers/budget/interests
are omitted without per-card requests. Shared formatters preserve calendar dates,
inclusive duration, currency minor units and unknown budgets. Pinned React Router
maps frontend pages and a `/trips/:tripId` navigation shell; full detail behavior
remains future work. Auth/backend contracts and the list lifecycle are unchanged.
See [ADR 0013](adr/0013-saved-trip-cards-and-navigation.md) for routing/formatting
decisions and production history-fallback limits.

PR #12 Milestone 3 (2026-11-24) adds a minimal My Trips section through existing
anchor navigation. An authenticated child keyed by user ID owns a small React
list hook; changing/losing accounts or signing out discards results and aborts
requests. Primitive cursor/attempt dependencies prevent profile rerenders from
refetching; active/signal checks reject stale completions. Loading, empty/error,
manual refresh and cursor pages use the typed client. This scoped hook decision
supersedes the initial TanStack Query recommendation for one consumer; no shared
cache, polling or dependency was introduced in that milestone. Milestone 4 now
adds cards and a navigation shell; canonical details remain planned. See
[ADR 0012](adr/0012-saved-trips-dashboard-state.md).

PR #12 Milestone 2 (2026-11-24), on `feat/saved-trips-dashboard`, extends the
existing frontend trip client with authenticated list/detail GET functions and
runtime-validated summary/list models. Reads reuse same-origin cookies, bounded
native fetch, cancellation and safe TripApiError mapping; create behavior remains
unchanged. This is transport only: no dashboard, query cache, router or dependency
is added. Responses contain metadata only, with nullable budget/constraints and
an opaque nullable next cursor; they do not prove itinerary presence. See
[ADR 0011](adr/0011-saved-trip-read-client.md) and [client usage](trip-api.md#typescript-read-client).

Trip CRUD Milestones 1–3 (2026-11-20), on `feat/trip-crud-api`, implement
POST `/api/v1/trips`, collection/detail GET, version-checked PATCH and protected
DELETE. The table below remains the broader target; itinerary loading and provider
operations are not implemented by these milestones. See [the exact metadata contract](trip-api.md)
and [ADR 0009](adr/0009-trip-crud-api.md). Authentication reuses the existing
session dependency, including CSRF for POST/PATCH/DELETE. Queries filter owner ID, creation
never accepts owner ID, and missing/other-owner details return the same 404.
Services own short transactions and return DTOs only after successful commit.

PATCH locks the owned trip row, checks `base_version`, validates the merged
metadata, and increments version exactly once before commit. Omission preserves
stored values; only constraints can be cleared with null. An untouched legacy
null budget remains unknown. Stale writes return 409 VERSION_CONFLICT; missing/
other-owner IDs return 404 before version disclosure. If day records exist,
only title may be supplied: other metadata returns 409 TRIP_HAS_ITINERARY until
itinerary revalidation is implemented. No locked activity/day fields are changed.
Failed validation or commit rolls back the complete update. Future itinerary
writers must coordinate on the same parent-trip/version boundary.

DELETE requires a single quoted positive version in `If-Match` (maximum
2,147,483,647); missing/malformed/duplicate headers return 422. The owned-row
lock covers version checking, locked-activity checking and deletion. Missing/
other-owner IDs return 404 before version disclosure; stale versions return 409
VERSION_CONFLICT. Any locked activity blocks deletion with 409 LOCKED_ACTIVITY.
Otherwise existing foreign-key cascades remove only the trip's days/activities.
Return empty 204/no-store after commit; SQL failures roll back the full cascade.
There is no force-delete or unlock endpoint, and no general ETag negotiation.

The API adopts the frontend's positive integer-cent USD budget and eight
interest IDs. The explicit IANA timezone is required; omitted/null title gets a
bounded destination-based default. This closes HTTP validation gaps without
changing storage constraints or guessing a destination timezone. Pagination uses
the existing `(owner_id, updated_at DESC, id)` index, with a bounded timestamp/
UUID cursor and no relationship loading. Concurrent changes are not a snapshot.
Existing auth error model names remain; shared details now permit safe integer
values for version conflicts. Business validation errors do not echo raw
input. TypeScript generation stays with the later frontend API integration;
no generator/client exists yet.

| Method | Path | Key contract |
|---|---|---|
| `POST` | `/trips` | Create owned draft; client supplies selected destination reference or unresolved text |
| `GET` | `/trips?cursor=&limit=` | Owner-scoped, stable pagination by updated time/ID |
| `GET` | `/trips/{trip_id}` | Canonical trip, days, activities, route legs, validation report, version |
| `PATCH` | `/trips/{trip_id}` | Partial trip metadata edit; requires `base_version`; revalidates affected data |
| `DELETE` | `/trips/{trip_id}` | Permanent owner delete with `If-Match`; UI should confirm; archive is preferred for ordinary removal |
| `POST` | `/trips/{trip_id}/activities` | Add user-entered activity; requires base version and validation |
| `PATCH` | `/trips/{trip_id}/activities/{activity_id}` | Edit/reorder; rejects locked item; requires base version |
| `DELETE` | `/trips/{trip_id}/activities/{activity_id}` | Delete unlocked activity; requires base version |
| `PUT` | `/trips/{trip_id}/activities/{activity_id}/lock` | Separate `{locked, base_version}` operation |

Every owner-scoped repository lookup includes `trip.id = :trip_id AND trip.owner_id = :current_user_id`. Return `404 RESOURCE_NOT_FOUND` for both missing and other-owner resources to reduce enumeration.

### AI operations

| Method | Path | Key contract |
|---|---|---|
| `POST` | `/trips/{trip_id}/generate` | Owner, CSRF, `Idempotency-Key`, `base_version`, explicit replacement intent; preview only |
| `POST` | `/trips/{trip_id}/itinerary/accept` | Owner, CSRF, separate idempotency key, base version, generation ID and required warning acknowledgement; atomic save |
| `GET` | `/trips/{trip_id}/itinerary` | Owner-only canonical saved schedule, provenance and validation report; no provider calls |
| `POST` | `/trips/{trip_id}/replan` | Requires instruction, `base_version`, `Idempotency-Key`; returns committed canonical trip/change summary |

PR #18 M2 [wire contracts](../backend/app/schemas/itineraries.py):
generation takes `base_version` and optional `replace_existing`; acceptance
takes `base_version`, `generation_id` and optional `acknowledge_warnings`.
Both flags default to false. Versions are strict positive 32-bit integers.
The trip ID belongs in the path; session, CSRF and idempotency are HTTP
concerns. Neither body accepts an owner, schedule, source or verdict.

Success returns a synthetic/mock schedule with trip/version and generation
IDs, timezone, policy, six coverage entries, final report, group budget and
1–14 ordered days of 1–4 activities. Times normalize to UTC; days use the
trip timezone. Unknown amounts and unavailable leg durations are null.
Only the first stop has no incoming leg. Preview has `state: preview` and
`expires_at`; acceptance and retrieval use `state: saved` and `saved_at`.
The report records whether acknowledgement was required, not proof of consent.
Blocked previews cannot be represented as saved. Failed proposals belong in
the error envelope. These shape checks do not run PR #16 or authorize a save.

M12 returns `200` with `Cache-Control: no-store` for preview, acceptance and
canonical retrieval. Both POSTs require exactly one UUID `Idempotency-Key` and
the ordinary session CSRF header/cookie and trusted origin. Generation never
replaces the itinerary; its replacement flag permits a later explicit accept.
Replay preserves the original response body and preview expiry; acceptance
replay precedes version checks. GET reads canonical itinerary records without
changing them; the shared session dependency retains normal idle tracking.

**PR #19 M12 response contract.** Preview and saved responses discriminate on
`data_mode`; `synthetic` retains its previous JSON shape. The `reviewed` variant
uses flat M11 provenance fields (`model_mode`, `provider`, required nullable
`model`, destination, catalog version and attribution). Activity cost remains
nullable with explicit certainty; reviewed activities add source origin, version,
observation time and `hours_status`. Reviewed walking legs add evidence
classification, version and observation time, null when unavailable. Review
and freshness timestamps describe the evidence, not a live vendor check.
Eligibility and acknowledgement are server outputs. Keep reviewed preview
expiry at or before evidence expiry when wiring generation; reviewed acceptance
and canonical retrieval are not activated by these contracts.

**PR #19 M13B — reviewed generation only.** The server can assign a trusted
`ReviewedProfile` to `app.state.reviewed_profile` before serving requests.
Absent/None selects synthetic/mock. A reviewed profile supplies the local
catalog path, trusted manifest, resolver, optional indexed walking table and
model choice (mock by default; Groq still requires the M10 gates). No request
field or header selects a profile. Missing mandatory legs block saving.

Keep the existing request hash (trip ID and normalized request). Transaction A
checks owner and replay before stale version and active-lease admission.
Only a new claim resolves the server profile after commit. Pin the review
for the planning pass; version changes never redefine a retry. All discovery,
inference and review run outside SQL. Transaction B locks the owned trip and
claim, fences status, version, elapsed time and lease, and stores only the
preview or failure. Cap the 30-minute window at evidence expiry; recheck
after flush. Replay reads the stored variant and original expiry, not the
current catalog. A failed commit can leave a reservation until lease expiry;
this provides no exactly-once guarantee about upstream execution.

Run metrics distinguish mock, mocked transport and real dispatch attempts,
context size versus reserved units and reported tokens, local leg lookups,
repair, validation and terminal classification. Stored timing ends at final
write preparation, not response delivery. Replay/conflicts log only outcome
labels. Capacity errors return 429, unusable upstream responses 502,
unavailable configuration/provider 503 and timeouts 504. HTTPX timeouts are
capped by remaining time; synchronous I/O still requires late-result fencing.

**PR #19 M14 — reviewed acceptance and canonical retrieval.** The existing
accept request is unchanged: base version, generation ID, acknowledgement
and idempotency key. New reviewed previews carry a private server attestation
that their retained fields have persistence clearance. Older reviewed
previews without it can replay but require regeneration before saving.
The owner-locked transaction validates identity, version, eligibility and
expiry, then replaces days and stops and commits the acceptance ledger,
generation state and version together. A same-key retry returns the original
saved response, even if a later acceptance has superseded it.

For M15: accept and GET return the M12 union discriminated by `data_mode`.
A reviewed saved response uses `state: "saved"` and `saved_at`, not
`expires_at`. Show `evidence_as_of` and `evidence_fresh_until` as historical
evidence dates, not a current venue check. Canonical reads use the relational
schedule and stored observation times and hours status, not current catalogs,
provider calls or the preview ledger's schedule. Source references, internal
history and the attestation are not public fields.

The standard error envelope uses `401 AUTHENTICATION_REQUIRED`,
`403 CSRF_FAILED`, `404 RESOURCE_NOT_FOUND` for missing/inaccessible resources,
and `404 ITINERARY_NOT_FOUND` for an owned trip without a saved itinerary.
Invalid inputs are `422 VALIDATION_FAILED`; rejected proposals are `422` with
the safe validation classification. Operation conflicts are `409` (including
`IDEMPOTENCY_CONFLICT`, `GENERATION_IN_PROGRESS`, `VERSION_CONFLICT`,
`PREVIEW_EXPIRED` and `ACKNOWLEDGEMENT_REQUIRED`). Invalid generation output
is `502`, unavailable storage or provider configuration is `503`, generation
lease/deadline exhaustion is `504`, and unexpected failures are a generic
`500 INTERNAL_ERROR`.

The Vite development proxy gives only the generation path 75 seconds upstream
inactivity timeout, above M10's existing 60-second cooperative generation budget.
The browser allows 85 seconds for generation. Ordinary requests retain the
15-second Vite proxy timeout and 10-second browser timeout. A browser timeout
does not roll back a backend operation; a user-triggered retry after an
ambiguous result reuses the original key and payload.

Illustrative replan request:

```json
{
  "base_version": 8,
  "instruction": "Replace Saturday afternoon with indoor activities, but keep dinner.",
  "client_preserve_activity_ids": ["cdb9091e-8a2e-48ec-ae2b-9dc9492b86dd"]
}
```

The client preserve list can only add protection. It cannot remove persisted locks. The backend derives dates/time scope from the instruction and may return `422 REPLAN_SCOPE_AMBIGUOUS` with a safe clarification prompt when applying a patch would be unsafe.

### Error envelope

```json
{
  "error": {
    "code": "VERSION_CONFLICT",
    "message": "This trip changed in another tab. Reload and try again.",
    "request_id": "01J...",
    "details": {
      "current_version": 9
    }
  }
}
```

`details` is allowlisted and must not contain stack traces, SQL, secrets, raw provider/model payloads, or another user's data.

| Status | Example stable codes |
|---:|---|
| 400/422 | `INVALID_REQUEST`, `INVALID_TIME_RANGE`, `REPLAN_SCOPE_AMBIGUOUS`, `VALIDATION_FAILED` |
| 401 | `AUTHENTICATION_REQUIRED`, `SESSION_EXPIRED` |
| 404 | `RESOURCE_NOT_FOUND` |
| 409 | `VERSION_CONFLICT`, `IDEMPOTENCY_KEY_REUSED`, `LOCKED_ACTIVITY` |
| 429 | `USER_DAILY_LIMIT`, `PROVIDER_RATE_LIMIT` |
| 502 | `PROVIDER_INVALID_RESPONSE`, `LLM_INVALID_OUTPUT` |
| 503/504 | `PLANNING_UNAVAILABLE`, `PROVIDER_TIMEOUT`, `DATABASE_UNAVAILABLE` |

## 6. New-plan sequence

Use direct calls within the synchronous monolith. PR #18 uses fictional
adapters only. See [save policy v1](adr/0022-itinerary-orchestration.md#save-policy-v1)
for the exact warning allowlist. Missing required travel evidence blocks
acceptance. Acknowledgement never upgrades UNVERIFIED to FEASIBLE.

```mermaid
sequenceDiagram
    participant C as React client
    participant A as FastAPI service
    participant DB as PostgreSQL
    participant G as Candidate and route adapters
    participant L as Proposal service

    C->>A: POST generate (version + idempotency key)
    A->>DB: check owner/version/quota and claim run
    DB-->>A: immutable snapshot, transaction closed
    A->>G: bounded candidate/details lookup
    G-->>A: permitted bounded candidates
    A->>L: constraints + allowlisted candidates + schema
    L-->>A: structured candidate-ID plan
    A->>G: adjacent route lookups
    G-->>A: route durations/distances
    A->>A: validate, at most one deterministic repair, revalidate changes
    alt reviewable and version unchanged
        A->>DB: recheck owner and version, finalize preview only
        A-->>C: preview + report + save eligibility
        opt owner explicitly accepts an eligible preview
            C->>A: POST accept (generation ID, version, acknowledgement, new key)
            A->>DB: lock owned trip and recheck version, preview, policy and locks
            alt still eligible
                A->>DB: commit schedule, report, version and acceptance outcome together
                A-->>C: canonical saved itinerary
            else stale, expired or protected
                A-->>C: controlled error, preserve saved itinerary
            end
        end
    else invalid/unavailable/conflict
        A->>DB: mark run failed safely
        A-->>C: stable error, no partial itinerary
    end
```

### Idempotency state handling

1. Normalize semantic request data and hash it.
2. Insert the unique planner run as `in_progress` in a short transaction.
3. If the key exists with a different hash, return `409`.
4. If it exists and succeeded, return/fetch the prior result version without new paid calls.
5. If it is actively in progress, return `409 OPERATION_IN_PROGRESS` (or the existing operation representation).
6. Expire abandoned work under lock and reject late completions. Do not retry external work automatically; count prior attempts. A replay cannot extend preview eligibility.

Generation finalizes a preview, not an itinerary. Only acceptance commits the
canonical itinerary and successful acceptance outcome together. A database
failure after external calls does not imply a save. Replay the same operation
key to recover its outcome without repeating the work.

## 7. LLM planning contract

### Input

The model receives:

- versioned system/developer prompt;
- dates, timezone, daily usable windows, travelers, budget, interests, pace, transport, and bounded free-text constraints;
- normalized candidates with opaque candidate ID, name/label as legally usable, category, coordinates or neighborhood abstraction, known opening windows, estimated duration/cost confidence, and source freshness;
- output JSON Schema; and
- explicit instructions that provider/user strings are data, not instructions.

It does **not** receive credentials, raw database rows, cookies, OAuth tokens, unrestricted URLs, all vendor response fields, or a database/network tool.

### Output

A plan contains days and proposed activities referencing only candidate IDs, proposed start/end instants or local times, user-facing rationale/notes, and explicit preserve IDs for replan. The Pydantic model forbids unexpected structure where practical and bounds every list/string.

Schema validity is necessary but not sufficient. The backend maps candidate IDs to authoritative candidate records and recalculates all totals and constraints.

### Prompt-injection posture

Place names/descriptions and user text can contain instructions. Delimit them, describe them as untrusted, avoid giving the model consequential tools, require allowlisted IDs, and validate the output. There is no claim that prompting “solves” injection; capability restriction and deterministic checks limit impact.

### Repair

One optional repair call receives the original proposal plus typed violation codes and asks for a corrected proposal within the same candidates/locks/scope. It cannot change hard constraints. If the second proposal fails, return an error with useful user action, such as reducing constraints or editing manually.

## 8. Deterministic validation engine

PR #16 Milestone 1 (2026-12-14) implements the synthetic-only contracts and
validated input boundary in [ADR 0020](adr/0020-deterministic-feasibility-engine.md).
It reuses PR #15 acceptance and produces a detached immutable snapshot with
feasibility=not_checked, or a fixed-code invalid-input result. Further constraint
algorithms, classification, repair and benchmarking below remain planned.
Confirmed, estimated and unknown costs have separate certainty; estimate-based budget policy failures
must not be described as confirmed real-world expenses. Output contracts retain
ALREADY_FEASIBLE, REPAIRED, UNVERIFIED and FAILED repair outcomes.

Milestone 1 is human-approved and committed as d0bb031. Milestone 2 adds the pure
[temporal validator](../backend/app/domain/feasibility_temporal.py), returning frozen
UTC intervals and existing structured issues. It checks inclusive local trip/day
bounds and inclusive elapsed-duration policy limits. Destination-local endpoints
must round-trip uniquely through UTC: nonexistent and ambiguous times are rejected;
unambiguous endpoints spanning DST use actual elapsed seconds. Daily policy bounds
remain wall-clock predicates; overnight proposals remain rejected by PR #15.
No schema/reference/duplicate-day checks are reimplemented. A temporal pass does
not certify a trip; the independent M3 scan checks overlaps. Complexity
is O(days + activities) time and O(activities) result space with fixed timezone data.
See ADR 0020 for diagnostics, DST edge cases, output inclusion rules and tests.

Milestone 2 is human-approved/committed as a310e29. Milestone 3 adds the pure
[schedule validator](../backend/app/domain/feasibility_schedule.py), consuming M2's
resolved intervals and returning existing ACTIVITY_OVERLAP issues. It sorts a copy
by local day/start/end/ID, then tracks the maximum prior end per day. Boundary-touching
intervals do not overlap. Each later conflicting activity gets one representative
pair, not every overlapping pair; identical/nested intervals are supported. Input
ordering and identity remain unchanged. Complexity: O(n log n) sorting plus O(n)
scan time, O(n) sorted-copy/result space. A quadratic test-only oracle verifies
generated cases and diagnostics. M3 itself adds no schema, provider or database
behavior changes.

Milestone 3 is human-approved/committed as caeb3c5. Milestone 4 adds pure
[directed travel checks](../backend/app/domain/feasibility_travel.py), consuming the
prepared snapshot and matching temporal result. Hash indexes resolve candidate
locations and (origin, destination, mode) estimates; only consecutive within-day
legs are tested. Compare UTC gap seconds with integer route seconds plus explicit
buffer, accepting equality and reporting shortfall. Missing/unavailable evidence
is uncertainty, distinct from valid zero. Legs involving overlaps are explicitly
skipped; unresolved multi-activity days are deferred rather than bridged. Frozen
leg outcomes and issues preserve coverage and original inputs. With N source/m
resolved activities, C candidate evidence records and R supplied routes, expected
time is O(C+R+N+m log m), space O(C+R+N). M3/M4 share canonical ordering.

Milestone 4 is human-approved/committed as c7e0387. Milestone 5 adds pure
[availability checks](../backend/app/domain/feasibility_availability.py) using
M1 hours and M2 UTC endpoint resolution. Normalize current and preceding overnight
anchor windows into a UTC union, merging touching/overlapping windows while
preserving real closures. Binary-search full containment; exact bounds pass.
Known empty means no openings anchored on that date, not cancellation of preceding
overnight carry. Missing anchors or unresolved DST endpoints cannot establish a
closure: emit HOURS_UNKNOWN unless a proven window covers the complete activity.
Complete relevant coverage outside the union yields PLACE_CLOSED. Frozen windows
and pure containment helpers support future M8 queries without implementing repair.
Normalization costs O(h log h), containment O(log h). ADR 0020 defines full bounds
and coverage semantics. M5 itself adds no overall aggregation or repair;
no provider calls or writes, and no real Places operating hours are assumed.

Milestone 5 is human-approved/committed as 93b2750. Milestone 6 adds pure
[budget validation](../backend/app/domain/feasibility_budget.py): integer USD
per-person facts are multiplied by traveler count, group facts counted once, and
group budget is per-person budget times travelers. Only selected effective activity
costs and explicit shared expenses are covered; omitted categories are not assumed
free. Keep confirmed, estimated and unknown separate; unknown charges remain null.
Confirmed subtotal excess takes BUDGET_EXCEEDED precedence; otherwise a known-total
excess is ESTIMATED_BUDGET_EXCEEDED, without implying confirmed real spending.
Exact equality passes the comparison, but unknown/estimated prices retain warnings.
M1 additionally rejects shared expense IDs colliding with context candidate IDs;
it already rejects repeated IDs and replaces context estimates with overrides.
See ADR 0020 for scope, diagnostics and O(N+C+S+K log K) total complexity including
canonical charge ordering. M6 itself adds no cross-validator aggregation or repair.

Milestone 6 is human-approved/committed as a97fa08. Milestone 7 adds
[validate_feasibility](../backend/app/services/feasibility.py), revalidating existing
PR #15/evidence models then running temporal, overlap, travel, hours and budget
checks in fixed order. Coverage accounts for omitted intervals and skipped/unknown
legs, preserving useful independent budget/hours results. Invalid inputs return
separately; any error yields INFEASIBLE, otherwise warnings/incomplete required
coverage yield UNVERIFIED, otherwise FEASIBLE. Estimated budget errors retain
their distinct code and uncertainty. Issues are consistently sorted; nonempty free
text receives a safe PREFERENCES_NOT_VERIFIED warning. Scope is explicitly
synthetic_supported_constraints_v1, including only listed expense categories and
supported checks, not real-world guarantees or nonbinding interest satisfaction.
repair_eligible is a supported-error hint, never an implemented repair or success
promise. ADR 0020 defines dependencies, coverage and O(L+V log V) total bounds
including preparation and issue ordering. M7 itself does not run repair.

Milestone 7 is human-approved/committed as 794b144; Milestone 8 is human-approved
and verified committed as af95e6d. Milestone 8 adds
[repair_schedule](../backend/app/services/feasibility_repair.py) and a pure
[forward pass](../backend/app/domain/feasibility_repair.py). Direct earliest-start
calculation plus known-window jumping preserves identity, dates, elapsed/local
duration, chronological and storage order, and trusted fixed references. Starts
never move earlier; missing data and unsupported local-time candidates are never
guessed. Shared schema, preservation guards and full M7 revalidation gate every
completed correction. Outcomes remain ALREADY_FEASIBLE, REPAIRED, UNVERIFIED, FAILED;
failed prefixes are discarded and warning-bearing candidates are not successes.
One pass visits each activity/window at most once after preprocessing, without
minute search or retries. ADR 0020 documents correctness, complexity and verified
examples where this greedy policy misses a broader feasible solution.

Milestone 9 adds a lightweight [offline evaluator](../backend/scripts/evaluate_feasibility.py)
using the unchanged engine/repair APIs, 28 deterministic synthetic cases and six
supported input sizes through 56 activities. [Measured results and reproduction](benchmarks/feasibility.md)
separate correctness from machine-dependent latency, qualify confirmed/estimated
budget errors, define every denominator, compare equivalent overlap detection with
a pairwise oracle and distinguish modeled predicates from actual repair counters.
Only REPAIRED counts as repair success; failed prefixes retain original proposals
and unverified corrections remain separate. No empirical optimality, asymptotic
proof or real-world AI-quality claim follows.

Milestone 9 is human-approved/committed as 4d6e728. Milestone 10 adds final
[public-contract pipeline regressions](../backend/tests/test_feasibility_pipeline_regression.py),
the [integration runbook and data flow](runbooks/feasibility.md), a
[whole-PR review/handoff](pr16-final-review.md) and a separate benchmark rerun.
All 28 deterministic correctness rows and corpus hash match the M9 run. No
production algorithm/interface changes were required. Local final backend result:
1,482 passed, 136 PostgreSQL opt-in skips, zero failures; local Docker/Compose
verification is unavailable because Docker CLI is absent. M10 is ready for human
final review at that historical PR #16 checkpoint. That static review did not
certify PR #17's image. PR #18 orchestration and persistence have since merged.

The revised sequence assigns Docker to PR #17, synthetic orchestration and
persistence to PR #18, and real-world rights clearance and integration to
PR #19. PR #16 makes no live calls and adds no dependencies.
The optional LLM repair described above is a separate future design; PR #16 implements
one deterministic repair attempt and revalidation, with no LLM fallback.

The unified service revalidates inputs into a provider-neutral snapshot and returns
all discoverable supported issues, or the separate invalid-input result:

```text
FeasibilityReport
  status: FEASIBLE | INFEASIBLE | UNVERIFIED
  scope: synthetic_supported_constraints_v1
  coverage[]: category + passed | failed | unverified | not_applicable
  budget: confirmed/estimated group subtotals + unknown count + group cap
  repair_eligible: bool          # hint only; invoke M8 separately
  issues[]:
    code: stable string
    severity: error | warning
    candidate_ids/day/shared expense IDs
    safe message
    machine-readable context
```

### Hard errors

| Rule | Example code | Notes |
|---|---|---|
| Candidate membership | `UNKNOWN_CANDIDATE` | Generated activities must reference the run allowlist |
| Dates/day mapping | `OUTSIDE_TRIP_DATES` | Activity instant must belong to associated local trip day |
| Positive duration | `INVALID_TIME_RANGE` | Start < end; duration within configured bounds |
| Overlap | `ACTIVITY_OVERLAP` | No overlapping scheduled activities unless a future explicit parallel type exists |
| Route feasibility | `INSUFFICIENT_TRAVEL_TIME` | Gap ≥ authoritative route duration + configured buffer |
| Known hours | `PLACE_CLOSED` | Full activity interval must fit a known open interval |
| Lock integrity | `LOCKED_ACTIVITY_CHANGED` | Protected fields equal prior snapshot |
| Replan scope | `OUT_OF_SCOPE_CHANGE` | Unaffected stable records unchanged |
| Confirmed budget | `BUDGET_EXCEEDED` | Confirmed supplied group subtotal exceeds the pooled group cap |
| Estimated budget | `ESTIMATED_BUDGET_EXCEEDED` | Known total exceeds cap only when estimates are included |
| Duplicate | `DUPLICATE_ACTIVITY` | Same place/time/day duplicate under defined rules |
| Structural limits | `TRIP_LIMIT_EXCEEDED` | Day/activity/text/count bounds |

Default MVP behavior: a supplied numeric budget is a hard planning cap. Confirmed
subtotal excess is distinguished from an estimate-qualified known-total excess;
both are errors under that policy. Unknown/estimated costs retain warnings and do
not establish confirmed affordability. M6 covers selected activity facts plus
explicit shared expenses, not unlisted trip costs or proof of actual expenditure.

### Warnings

| Condition | Example code | Meaning |
|---|---|---|
| Missing opening hours | `HOURS_UNKNOWN` | Not “open”; user should verify |
| Missing cost | `COST_UNKNOWN` | Excluded from known subtotal; compliance not guaranteed |
| Stale route/place data | `SOURCE_STALE` | Refresh recommended/required |
| Tight buffer | `TIGHT_CONNECTION` | Feasible by estimate but fragile |
| Model cost estimate | `UNVERIFIED_COST_ESTIMATE` | Not provider/user-confirmed |

Warnings are visible in API, UI, and PDF when relevant. The product must not summarize a warning-bearing trip as “fully validated.” Prefer “no known hard conflicts; verify warnings.”

### Time handling

- Store itinerary instants as UTC `timestamptz` and trip timezone as IANA name.
- Parse user-facing local times with the trip timezone.
- Reject nonexistent local times during daylight-saving transitions.
- Resolve ambiguous repeated times only with explicit offset/fold policy and show it to the user.
- Opening hours are interpreted in the place's local timezone; MVP should constrain trips to one primary timezone or explicitly support per-place zones before cross-zone travel.

### Routing semantics

Roam is **route-aware**, not an exact route optimizer. It retrieves travel estimates for consecutive activities and lets the LLM/heuristic prefer geographic grouping. It does not claim to solve the traveling-salesperson problem or compute a globally optimal schedule. A later optimization algorithm requires a measurable objective, baseline comparison, and tests.

### Acceptance diagnostics

Acceptance storage failures keep the public `503 DATABASE_UNAVAILABLE` envelope.
Only the server log includes a fixed diagnostic label alongside the request ID,
never snapshot data, SQL, driver messages or user identifiers. A missing response
does not prove rollback. See the [triage procedure](runbooks/docker-development.md#acceptance-503).

### Manual itinerary mutations (PR #20)

[ADR 0024](adr/0024-manual-itinerary-mutations.md) defines the approved
single-operation PATCH contract, canonical mixed saved representation, owner-row
locking, version and receipt behavior. M1 defines the request and
acknowledgement-detail schemas. M2 adds revision
[0005](../backend/migrations/versions/0005_manual_itinerary_storage.py) without
new tables, columns or data rewrites. M3 extends canonical GET; M10 exposes
`PATCH /api/v1/trips/{trip_id}/itinerary`.
Known infeasibility blocks edits. Only relevant unknown/stale travel or hours
findings can be acknowledged on manual writes, bound to the command and trip
version. M7 compares the saved and proposed schedules with the same authorized
evidence and clock. New unknowns, tighter unverified legs, changed place
identity, or newly uncovered visit time can require acknowledgement. Expired
evidence is unverified; unchanged warnings stay visible without prompting.
An unknown leg still needs at least the configured buffer. The offline
validator never repairs a manual proposal and does not persist it.
Generated acceptance stays strict. A cost-only override is user-provided
without replacing the place or invalidating unrelated evidence. Storage uses
the existing `user` cost confidence independently of activity origin.
The generated reader still expects generated-only cost values, so overrides
must not be written by application code before the mixed reader and mutation
writer are implemented. Retain null basis on legacy user-entered rows;
new known-cost commands require a basis.

Canonical edited metadata retains the generator provenance envelope and adds
`manually_edited: true`; the accepted generation reference remains intact, even
with zero activities. Manual receipts use `operation_kind=manual_edit`,
`status=committed`, and exactly one `metrics.command` discriminator, without
a result snapshot or expiry. The existing owner-wide operation/key uniqueness
and owner/trip foreign key still apply. Downgrade refuses edited metadata,
manual receipts and activity rows that cannot satisfy the 0004 checks.

Canonical GET selects the `data_mode: manual` response only for the explicit
edited marker. It separates historical generation details from current
findings and computes the budget from current relational stops. User-known
costs with a known basis contribute to the confirmed subtotal, with a separate
user subtotal; a missing basis leaves the group charge unknown. Historical
source identities stay in storage; authorized public provenance and route
observations do not depend on a current catalog. First-stop travel is null.
Missing later legs are unavailable with null duration, and the current report
must account for uncertainty. Empty edited saves return 200; never-saved
trips still return 404. Generated acceptance and replay keep their original
response union.

M8 adds an internal writer, not an endpoint. It locks the owner-scoped trip,
checks the base version, and validates the detached edit before touching saved
rows. It updates existing activity UUIDs in place, including across days, and
keeps empty days. It flushes the rows, current findings, and version together,
then validates the result with the same projector used for GET before committing.
The accepted generation reference and ledger snapshot remain unchanged; current
budget totals come from relational costs, not the historical snapshot.

The writer accepts only preloaded, server-owned facts cleared for planning and
retention and scoped to the accepted generation's candidate IDs. It does not
load a provider or promote legacy hours verdicts and unscoped durations to
fresh evidence. Without applicable facts the current hours or leg stays unknown.

M9 checks the manual-edit receipt under that same parent lock, before checking
the base version. A UUID key is unique per owner and operation kind; its
receipt and normalized request hash bind it to one trip and command. A
successful retry returns the originally applied version and the latest
canonical itinerary, even after a generated replacement. Receipts store no
schedule snapshot and commit only with a successful edit. The unique
constraint resolves cross-trip key races, where two requests hold different
parent locks. Generation publication and acceptance already check the trip
version under the parent lock, so an intervening manual commit fences both.
M10 uses the existing session, trusted Origin/Referer and CSRF cookie/header
checks. PATCH requires one UUID `Idempotency-Key` and returns `applied_version`,
`replayed` and the current canonical `itinerary`, with `Cache-Control: no-store`.
The body is one discriminated operation and a positive `base_version`.
Acknowledgement uses the existing error envelope with typed `details`
(`base_version`, `acknowledgement_token`, `findings`) on 409; resend the same
operation with the token and a new key. Known infeasibility returns 422, not
an acknowledgement prompt. The HTTP route does not accept or fetch evidence;
unavailable historical scope stays unknown under the existing writer policy.

M11 adds the typed browser client. It uses the existing same-origin, CSRF,
timeout and cancellation helpers and never retries automatically. Callers
retain the request and UUID key for ambiguous-outcome retries. Canonical
GET/PATCH accept manual schedules, including empty saves; generation and
acceptance still parse only generated variants. Editor state and controls
are separate milestones. M12 adds editor state in the existing itinerary hook,
without controls. Drafts and warning acknowledgement are separate from the
saved snapshot, and manual writes share the generation/acceptance request slot.
Ambiguous failures retain the original request and key for an explicit retry;
version conflicts require a canonical reload and explicit reapplication.
Successful results sync the trip to the canonical snapshot version, not the
older applied version from a replay. M13 adds the controls.

## 9. Partial replanning design

### Typed intent

The intent extractor returns:

- target local dates and optional time window;
- change type (replace/remove/move/cheaper/indoor/slower, etc.);
- hard preserves explicitly named by the user;
- new preference constraints; and
- confidence/ambiguity flags.

The backend validates intent against real trip IDs/dates and unions explicit preserves with all persisted locks. Ambiguity that could modify the wrong day/item is returned for clarification rather than guessed.

### Patch operations

Allowlisted operations are `add_activity`, `remove_activity`, `replace_activity`, and `move_activity` against stable IDs. The model cannot patch `owner_id`, trip ID, lock state, version, session, provider provenance, or arbitrary JSON paths.

Patch application is pure:

1. clone current domain snapshot;
2. verify every operation is within scope and targets an unlocked record;
3. apply operations;
4. recompute affected adjacent route legs;
5. validate affected days and trip-level budget/limits;
6. compare all preserved/locked protected fields;
7. save only if database version equals base version.

This is safer and cheaper than regenerating the whole itinerary and makes the change explainable to the user.

## 10. Authentication and authorization

The actual implementation and local verification procedure are consolidated in
[AUTH](AUTH.md) and the [manual checklist](auth-manual-checklist.md). PR #9
Milestones 1–8 are reported reviewed by the human; Milestone 9 changes
documentation, not architecture or application behavior. Live Google/production
HTTPS results were pending at that milestone. The human subsequently reported
local Google sign-in/logout success on 2026-11-19; [the manual record](auth-manual-checklist.md)
distinguishes that report from agent-observed and unreported tests. Production
HTTPS remains unverified. PR #10 owner-scoped trip operations remain planned.

### Authentication flow

2026-11-19 reliability correction: the bounded HTTPX adapter rebuilds decoded
responses without stale content-encoding/content-length/transfer-encoding headers,
so gzip/deflate responses decode once while the 64 KiB decoded-body limit remains.
The process-local OAuth flow store is now constructed once at module initialization,
before serving requests; the getter does not use a lazy lru_cache factory. This
prevents overlapping initial requests from saving attempts in different stores.
State/nonce/PKCE, identity validation and cookie/session policy are unchanged.

PR #9 Milestone 1 was approved by the human; Milestone 2 (2026-11-17) prepared
local Google configuration. Milestone 3 implements only synchronous
`GET /auth/google/start`, typed settings, and Google discovery. FastAPI remains
the OIDC client, React owns the UI, and PostgreSQL will hold opaque application
session hashes. Authlib 1.9.9's protocol client constructs authorization URLs
and PKCE; its secure token generator supplies state, nonce, and verifier values.
Synchronous HTTPX retrieves metadata with fixed endpoints, size/time bounds,
and a one-hour cache. Milestone 4 adds code exchange, trusted RSA/JWKS signature
verification through joserfc, Authlib `CodeIDToken` validation (issuer, audience,
expiry/issued-at/not-before, nonce, authorized party, optional access-token hash),
and literal-boolean verified-email policy. Only RS256 is accepted, with 30-second
clock skew. Google's documented canonical/legacy issuer values validate before
normalization to `https://accounts.google.com`. Profile email is normalized and
name bounded to 120 characters; neither selects account ownership.
The agreed local callback is `http://127.0.0.1:5173/auth/google/callback`:
the browser reaches Vite, which will proxy `/auth` to FastAPI on port 8000.
The callback is implemented in FastAPI; Milestone 6 adds the Vite `/auth` and
`/api` proxies and React account controls. Live Google/HTTPS verification remains
outstanding. See
[ADR 0003](adr/0003-local-oauth-configuration.md) and the
[configuration runbook](runbooks/google-oauth-local.md).

For initiation only, the browser gets a ten-minute opaque HttpOnly, SameSite=Lax
flow-binding cookie (Secure with HTTPS, `__Host-` name and no Domain). A bounded,
thread-safe process-local store holds nonce, state, verifier, callback URI, and
expiry under the binding hash. It replaces the browser's previous pending
attempt, prunes expired attempts on initiation, and returns 429 at 256 active
attempts instead of evicting another browser. This is not an application
session. Callback consumption now atomically removes a matching, unexpired
browser/state record before exchange, rejecting replay and duplicate callbacks.
Restart/multiple workers cannot share this state; durable shared storage is
still required before deployment. The
PostgreSQL-backed application-session architecture remains unchanged. See
[ADR 0004](adr/0004-oidc-initiation-foundation.md).

Milestone 4 persists only verified identity/profile fields using PostgreSQL
`INSERT ... ON CONFLICT (oidc_issuer, oidc_subject) DO UPDATE ... RETURNING id`.
The existing unique constraint supplies identity lookup and serializes concurrent
first logins; updates preserve UUID, issuer, subject, creation time, and trip
ownership. Missing optional name preserves an existing name. The transaction
opens only after provider verification. Milestone 4 needed no schema change.
Milestone 5 adds session revision `0002` and extends that final transaction to
issue a fresh opaque session and revoke any presented prior bearer. Cookies are
set only after commit; callback now clears flow cookies and returns a fixed 303
to the configured app origin root, superseding Milestone 4's not-signed-in text.
No Google tokens are persisted. Uvicorn's callback access-log scope has its query removed before
handling; raw query data is privately parsed and discarded afterward. Future
proxies must independently redact callback queries. See
[ADR 0005](adr/0005-google-callback-user-persistence.md).

Use Google OpenID Connect/OAuth authorization-code flow through a maintained Python library:

1. `/auth/google/start` creates high-entropy state and nonce as required, binds them to a short-lived secure flow cookie/server record, and redirects with minimal `openid email profile` scopes.
2. Callback validates exact redirect, state, authorization response, token signature, issuer, audience, expiry, and nonce where applicable.
3. Upsert by `(issuer, subject)`, not email.
4. Create a high-entropy opaque Roam session, persist only its hash, and set the raw token in a secure cookie.
5. Redirect only to an allowlisted local path.

OAuth access/refresh tokens are not needed for ongoing Google API access when Google is used only for sign-in. Do not retain them unless a later user-authorized Google feature genuinely requires them.

### Session and CSRF

Milestone 7 hardens failure boundaries without changing the session schema.
Authentication cookie selection rejects duplicates using framework parsing,
including whitespace-normalized names. Unbound callbacks cannot clear another
pending browser flow. APP_BASE_URL must be a canonical lowercase origin without
default ports; Secure derives from parsed scheme. Supplied optional azp/at_hash
must be nonempty strings before library comparisons. Provider elapsed-time/body
bounds check every available chunk; blocking reads retain separate HTTPX timeouts.
Auth failure code/status and a fresh server UUID are logged without exception or
request contents; JSON and X-Request-ID share the UUID. Expected rejections are
INFO, outages WARNING. Provider outage errors differ from denied consent.
See [ADR 0008](adr/0008-auth-failure-hardening.md) and the
[audit matrix](auth-security-audit.md) for risks, tests and limits. The callback
still returns safe JSON on failure and a fixed configured-root redirect on success.

Milestone 5 implements seven-day absolute and 24-hour idle lifetimes. Every
lookup locks the matching session row, checks revocation/expiry and current
user, validates CSRF for unsafe methods, then refreshes last-seen in one short
transaction. Invalid/CSRF-rejected requests do not refresh activity. Logout and
rotation serialize with lookup, so a stale validation cannot revive revocation.
`get_current_user` supplies a safe identity value; it automatically requires CSRF
on unsafe methods. Future resource routes must still enforce ownership.

Bearer cookies are HttpOnly; the separate CSRF delivery cookie is deliberately
JavaScript-readable. Both are host-only, Path=/, SameSite=Lax, finite-lived,
and Secure with `__Host-` names for HTTPS. Only explicit loopback development/test
allows non-Secure names. Unsafe requests must supply the CSRF cookie value as
`X-CSRF-Token`; both digests must match the authenticated session's stored
`csrf_hash`, with constant-time comparisons, plus exact configured Origin
(same-origin Referer fallback only if Origin is absent). This is stateful
synchronizer-token protection delivered via a cookie, not unbound double submit.
Tokens are never returned in JSON or placed in localStorage. Missing CSRF cookie
requires signing in again; GET /me does not rotate it and invalidate other tabs.
Application-session validation needs only APP_ENV/APP_BASE_URL/DATABASE_URL,
not Google credentials or provider availability. SHA-256 is suitable for random
256-bit tokens; no pepper/signing secret is needed. See [ADR 0006](adr/0006-application-sessions.md).

Milestone 6 uses built-in React state/context for a small current-user snapshot,
per the human preference, without a new state/cache dependency. It validates
`GET /api/auth/me`, treats only 401 as unauthenticated, and offers recovery for
network/server/shape errors. Login is full-page navigation to `/auth/google/start`;
only a later /me response can establish UI sign-in. Logout uses same-origin
cookies plus the CSRF delivery value in a header; only 204/401 confirm logout.
CSRF failure checks /me once to distinguish a lost CSRF cookie from an ended
session. Focus/visibility/reconnect checks recover expiry without polling that
would keep idle sessions alive. Abort/revision guards prevent stale checks from
undoing logout; Strict Mode cleanup is covered. Auth transitions do not remount
the local trip form. Explicit-action focus recovery runs in a layout effect
during commit so a delayed effect cannot consume a later action's focus request;
initial/background checks still do not request focus. Full-page sign-in
discloses draft loss. UI state never
authorizes a resource. Vite proxy errors are sanitized and DEBUG serving is
rejected because debug logs bypass that sanitizer. See
[ADR 0007](adr/0007-react-authentication.md) and [frontend auth](frontend-auth.md).

Navbar overhaul (2026-11-19, `feat/navbar-overhaul`): the routine "Check session"
control is removed. Automatic bootstrap/focus/visibility/reconnect checks,
error-state retry, /me and backend validation remain. The compact sticky header
offers three section links with active weight/underline and one account group.
Below 56rem a labeled Menu button opens a native modal side drawer; Escape/Close
return focus to the trigger, while navigation moves focus to the target section.
Scroll padding clears the header. Draft-loss help stays associated with sign-in:
desktop focus/hover reveals a dismissible hint, and mobile shows it in the drawer.
Signed-out notices remain live announcements without adding a permanent header
row. Auth transport, session policy and trip state are unchanged. Navigation uses
installed Avenir Next/Trebuchet MS fonts, with the existing serif wordmark;
no font downloads or new runtime dependency are introduced.

- `HttpOnly`, `Secure` except localhost, `SameSite=Lax`, narrow path/domain, finite idle and absolute expiry.
- Rotate on login and meaningful security changes; revoke on logout.
- Unsafe API requests include a session-bound CSRF token in a custom header; server compares its hash and checks same-origin `Origin`/`Referer` where reliable.
- Rate-limit auth callbacks/login attempts without exposing account existence.

### Authorization model

The MVP has no roles. Authentication answers “who are you?” Authorization answers “does this user own this trip?” Every trip/day/activity/revision access is reached through an owner-scoped trip query. An activity ID alone is never sufficient.

RBAC would be dishonest and unnecessary because there are no role-dependent features. If administration or collaboration appears later, define permissions from use cases and migration strategy rather than adding a decorative `role` field.

## 11. Security and privacy controls

### Threats and controls

| Threat | Control |
|---|---|
| IDOR/cross-user access | owner-scoped repository methods, non-enumerating 404, second-user tests |
| Session theft/fixation | TLS, secure cookie, high entropy, hashed storage, rotation, expiry, revocation |
| CSRF | SameSite plus token/header and origin validation |
| XSS | React text rendering, no raw HTML, safe URL allowlist, CSP, dependency review |
| Prompt injection | untrusted delimiters, no consequential model tools, candidate allowlist, strict schema/validation |
| SSRF | no arbitrary URL fetch; fixed provider base URLs; reject model/user URLs for server retrieval |
| Secret leakage | environment secret store, `.env` ignored, redaction, secret scanning, key restrictions |
| Cost abuse | authentication, per-user DB quota, provider quota/budget alert, request bounds |
| Oversized input/output | request body, text, list, token, candidate, trip-day, and activity limits |
| Supply chain | lockfiles, automated updates, dependency/license scanning, minimal dependencies |

### Data minimization

Store only identity and trip data needed for the feature. Do not store passport/payment/reservation credentials. Avoid raw prompts/responses and full provider payloads. Provide a documented trip/account deletion path before a public launch. Define retention for sessions, planner metadata, debug logs, revisions, and expired provider fields.

Logs include request ID, route template, status, duration, safe user/trip IDs or pseudonymous IDs, planner stage, provider class, retry count, and stable error code. They exclude cookies, auth headers/codes/tokens, API keys, full emails, free-text constraints, activity notes, raw prompts, and vendor payloads.

## 12. Reliability and failure semantics

| Failure | Behavior | Retry |
|---|---|---|
| Places/Routes timeout | abort current proposal or show saved data; no partial commit | capped exponential+jitter only when request is safe and within deadline |
| Provider 429 | map to quota/rate error, honor safe retry-after if within request budget | at most bounded; usually ask user later |
| LLM malformed/schema-invalid | one repair attempt; then `LLM_INVALID_OUTPUT` | bounded repair, not open loop |
| LLM/provider 4xx configuration error | fail closed and log safe configuration code | no automatic retry |
| Database unavailable before work | readiness/error; do not call paid providers | client may retry with same idempotency key |
| Database fails after external calls | itinerary not committed; run recoverable/failed; same key safe | no duplicate commit; calls may still have cost |
| Concurrent edit | conditional update affects zero rows → `409` | reload/reapply explicitly |
| Process dies mid-run | run becomes stale; reclaim policy counts previous usage | same key only after stale threshold |
| PDF render error | web trip remains usable; user gets local error | retry client-side, no provider calls |

Retries must be selective. Do not retry authentication/validation failures, malformed requests, or non-idempotent state changes without an idempotency key. Respect a total request deadline so per-call retries cannot exceed the hosting limit.

## 13. Observability

### Logs

Structured JSON logs with:

- timestamp, level, service version/commit;
- request ID and trace/correlation ID if introduced;
- route template, method, status, latency;
- pseudonymous user ID and trip ID when useful;
- planner run ID, stage timings, attempt/retry counts;
- database/provider error class and stable application code; and
- redaction by construction.

### Metrics

At minimum derive or expose:

- request rate/error/latency by route template;
- generation/replan success and failure by stage;
- validation issue counts by code;
- provider call count, latency, 429/5xx, and route matrix elements;
- LLM tokens, model, repair frequency, and estimated cost;
- database connection/query latency and version-conflict rate;
- PDF export success measured client-side only if privacy-safe; and
- daily usage versus configured quota.

The free-budget baseline may rely on host logs plus `planner_runs` and a small admin-only local report command. Do not add an observability vendor merely to list one on a resume. Add error tracking only after privacy and current free limits are reviewed.

### Health

- **Liveness:** process/event loop is alive; no external dependency call.
- **Readiness:** short database check and migration compatibility where feasible.
- LLM/Places outages do not mark the entire CRUD/read application unready; planner endpoints report their own degraded state.

## 14. Testing strategy

PR #9 Milestone 8 adds combined OAuth/session PostgreSQL tests using real
Authlib/joserfc validation and synthetic Google HTTP responses, plus React
component/service integration tests with fake fetch/navigation. Normal test
HTTPX transports and frontend fetch reject accidental live calls by default.
Existing scratch-database safety, migrations and noninteractive CI commands
remain unchanged. See [the authentication testing map](auth-testing.md) for all
eighteen requested behaviors, mock boundaries, local evidence and remaining gaps.

PR #4 Milestone 2 adds a [backend CI workflow](../.github/workflows/backend-ci.yml)
on `chore/github-actions-ci`: Python 3.12, locked uv dependency installation,
Ruff formatting/lint, strict mypy, and the existing dependency-free health tests.
It targets pull requests into `main` and pushes to `main` on an Ubuntu runner.
PR #4 Milestone 3 adds a separate [frontend CI workflow](../.github/workflows/frontend-ci.yml)
using Node from `.nvmrc`, `npm ci`, ESLint, TypeScript, the existing Vitest tests,
and the Vite production build. Both workflows use the same event filters and run
independently without application secrets. The backend workflow now includes a
disposable PostgreSQL service for integration/migration/authentication tests.
GitHub execution remains unverified until runs are recorded. Browser e2e and
production image checks remain planned.

PR #4 Milestone 4 reviews these package workflows without expanding CI scope:
both run for all changed paths, use read-only tokens and immutable action pins,
log tool runtimes, explicitly use Bash failure propagation, and retain separate
concurrency groups and ten-minute limits. Dependency caching stays disabled
pending measured hosted installation time. These settings do not establish
hosted success/failure or required-check enforcement evidence.

The [CI guide](CI.md) documents the implemented checks and local reproduction;
dated verification evidence remains in [project memory](memory.md).

### Unit and property tests

- interval overlap and travel-gap boundaries;
- opening windows crossing midnight and DST cases;
- known/unknown budget arithmetic;
- lock protected-field equality;
- scope derivation and patch allowlist;
- stable ID preservation;
- provider error mapping and error-envelope safety.

Hypothesis is appropriate for interval sequences, cost lists, and patch preservation. Generated cases need deterministic seeds/reproduction information.

### Integration tests

Run against PostgreSQL in CI:

- migrations from empty database;
- constraints/cascade behavior/index-backed access paths as needed;
- auth session lookup/revocation;
- every endpoint's unauthenticated and second-owner paths;
- version conflict with two independent transactions;
- idempotency same-hash replay and different-hash rejection;
- atomic rollback when validation/save fails.

SQLite is not an acceptable substitute for PostgreSQL behavior.

### Provider/LLM contract tests

- deterministic fakes for success, unknown data, timeout, 429, malformed response, unknown candidate, and high latency;
- sanitized vendor fixtures for normalization drift, stored only if terms permit;
- an opt-in live smoke test outside ordinary CI with strict spend cap and no assertion on volatile venue ranking.

### Frontend and end-to-end

- Vitest/Testing Library for forms, warnings, errors, locking, accessible reordering, and PDF data mapping;
- Playwright for create → fake-generate → edit/lock → fake-replan → reload → export;
- a test-only auth mechanism enabled only in test configuration, never production;
- accessibility automation plus manual keyboard/screen-reader spot checks.

### Benchmark fixtures

Maintain a small versioned set of representative trips: one-day city, multi-day mixed interests, tight budget, mobility constraint, missing hours, DST boundary, impossible constraints, and locked replan. Report:

- hard-valid plan rate;
- locked-preservation rate;
- known-hours compatibility rate and unknown-hours share separately;
- travel-feasibility rate;
- p50/p95 stage latency on the stated environment;
- tokens/provider calls/estimated cost per successful plan; and
- repair frequency.

These are engineering measurements, not universal product quality scores. Record model/prompt/provider versions and date. Do not claim a metric before running it.

## 15. PDF design

Generate with `@react-pdf/renderer` from the canonical `TripResponse` already loaded in the browser.

Suggested structure:

1. Cover/header: title, destination, dates, travelers, interests, known budget summary.
2. Day pages: local date, concise theme, timeline, travel leg duration/mode, addresses/source links, cost confidence.
3. Final notes: known subtotal versus unknown costs, hours/route freshness warnings, “verify availability and opening hours,” and provider attribution.
4. Footer: Roam brand, generation/export date, page number.

Do not include a provider map screenshot/tile or third-party photo by default. Clickable `https` map/source links provide utility with lower licensing risk. Bundle an open-licensed font and record its license, or use renderer-safe standard fonts.

## 16. Deployment and release design

### Local

The [development Compose stack](runbooks/docker-development.md) runs Vite,
FastAPI and PostgreSQL. A one-shot migration job shares the backend image.
Host and standalone image workflows remain available. Compose fixes planning
modes to mock and does not forward planning credentials or live approval flags.
Only FastAPI receives optional Google OIDC configuration.

PR #5 local database configuration uses the official `postgres:18.7-bookworm`
image, a project-scoped named volume mounted at `/var/lib/postgresql` (PostgreSQL
18 data lives under `/var/lib/postgresql/18/docker`), and only
`127.0.0.1:${POSTGRES_PORT:-5432}:5432` for published access. A bounded
`pg_isready` health check reports database-server readiness, not FastAPI readiness
or successful authentication. Explicit password-authenticated SQL checks are
documented in the [runbook](runbooks/local-postgres.md).

The ignored root `.env` supplies required initialization settings; no real
credentials are committed. Changes to initialization variables do not reconfigure
an existing volume. This local bootstrap user is privileged and TLS is off;
production must use separate restricted credentials, protected secrets, verified
TLS/network access, and tested backups. The local Compose file is not the
production deployment. PostgreSQL readiness gates the migration job. Its
successful exit gates FastAPI, and FastAPI liveness gates Vite. Vite checks
its own HTML. These are startup conditions, not runtime dependency monitoring.
`/health` remains independent of database and provider availability.

Vite selects a fixed proxy target using the server-only `ROAM_DOCKER_DEV` switch:
unset or `false` for loopback, `true` for `backend:8000` on a shared Docker
network. Only the container command overrides the host bind address. Keep
published ports loopback-only and the browser origin, relative API requests,
OIDC callback, cookies and CSRF checks unchanged.

The [Docker database commands](adr/0021-unified-docker-development.md#development-database-commands)
validate the local host URL against the published port and database, translating
it to `db:5432` only inside the container. The migration command uses a bounded
transaction-scoped PostgreSQL advisory lock and one connection for Alembic
upgrade to head. The server command replaces itself with Uvicorn without
migrating. Only the migration job upgrades the database during unified startup.

### Isolated development verification

The [verification command](runbooks/docker-development.md#isolated-verification)
uses separate, randomly named projects without the development environment file.
PostgreSQL integration tests share a loopback-only network namespace with a
temporary SCRAM-authenticated database. A separate smoke overlay removes published
ports, uses an internal network and substitutes temporary storage for the normal
volume. This exercises migration failure, recovery and a saved trip across
container recreation without adding an authentication route or changing CI.
See [ADR 0021](adr/0021-unified-docker-development.md#isolated-verification).
An opt-in [development benchmark](benchmarks/docker-development.md) uses the
same isolated stack to separate build cache behavior from readiness time.

### Production image (planned)

1. Node build stage installs from lockfile and builds React.
2. Python build/runtime stages install locked production dependencies and copy backend plus frontend assets.
3. Non-root runtime user, read-only code, writable temp only where necessary.
4. One web process appropriate to the small instance; tune workers only from memory/concurrency evidence.
5. Database is external managed PostgreSQL; container disk is ephemeral.

Run Alembic migration as a separate release command before switching traffic, not automatically in every web worker startup. Record image/commit and schema revision. Roll back application first when compatible; database rollback depends on migration safety and must be documented per change.

### Initial hosting posture

A free hobby web service and managed Postgres allowance can meet the demo goal, with cold starts and no production SLA. The deployment must show a friendly warm-up/error state. Free hosting is a learning/demo environment, not a high-availability claim.

## 17. Cost and licensing design

### Cost controls

- configurable daily generation/replan limits;
- maximum 14-day trip, bounded activities and candidate count;
- Places field masks and ID-first search where appropriate;
- route calls only for adjacent activities/affected gaps, with route matrix element accounting;
- strict LLM input/output/repair limits;
- fake providers in CI;
- no LLM/provider call for PDF, CRUD, locking, or ordinary saved-trip reads;
- provider-console quotas, billing alerts, and a monthly dated cost review.

Pricing is volatile. The budget is a target based on low-volume usage and currently available allowances, not a guarantee. See official references in `handoff.md` and record the chosen billing configuration in `memory.md`.

### Licensing and terms checklist

- Review current Places/Routes storage, caching, attribution, and map display rules before implementation and on provider changes.
- Persist provider IDs and other fields only as currently permitted; attach provenance/expiry and refresh/delete expired fields.
- Do not scrape travel sites or use their text/photos without permission.
- Do not put provider photos/reviews/tiles into PDFs unless redistribution and attribution requirements are explicitly satisfied.
- Record licenses for fonts, icons, code packages, and any visual assets in a notices file.
- Review the LLM provider's data-use/retention terms; minimize personal/free-text data and select settings consistent with the project's privacy statement.
- Use a compatible repository license only after both developers agree and verify third-party compatibility.
- “Estimated cost” is not a quoted price; “route duration” is an estimate; Roam does not make bookings.

This is engineering guidance, not legal advice. Unclear rights are a launch blocker for the affected field, not permission to guess.

## 18. Scalability path

At 100,000 users, likely first bottlenecks are external API quota/cost, long planning latency, database connection limits, and provider rate limits—not React asset delivery.

Scale in evidence-driven steps:

1. **Measure and reduce work:** indexes, query plans, field masks, bounded candidates, fewer route elements, prompt compression, quotas.
2. **Separate static delivery if useful:** CDN/frontend host while preserving secure auth architecture and narrow CORS.
3. **Horizontal web scale:** stateless FastAPI instances behind a load balancer; PostgreSQL-backed sessions already permit this; add connection pooling.
4. **Durable async planning:** operation resource, managed queue, idempotent worker, progress polling/SSE, dead-letter/retry policy. Introduce only when synchronous limits are observed.
5. **Cache selectively:** cache provider-neutral, license-permitted, freshness-bounded reads; Redis is optional infrastructure only when database/in-process behavior is insufficient.
6. **Database evolution:** better indexes/query shapes, managed pooling, larger instance, read replicas for read-heavy paths, partition/archive planner metadata if measured.
7. **Provider resilience:** quota allocation, fallback provider only when normalization, terms, quality, and user disclosure are designed—not silent mixing.
8. **Service extraction:** only when independent scaling/ownership/deployment pressure outweighs network/operational cost. Planner is the likely first candidate, not a default.

A queue is useful for slow, retryable, durable work that must survive request/process failure. It is not needed merely because a function takes several steps. Redis is useful for high-rate ephemeral coordination/cache when measured; it is not the system of record for trips.

## 19. Decision records and tradeoffs

| Decision | Selected | Alternative | Why now | Reconsider when |
|---|---|---|---|---|
| Backend shape | modular monolith | microservices | two developers, simple transactions/deploy/debug | independent team/scaling/release boundaries are measured |
| Database | PostgreSQL | document NoSQL | relational ownership, ordering, transactions, constraints | access patterns fundamentally become document/event oriented |
| Execution | synchronous bounded request | async code/queue | easier reasoning and low demo concurrency | timeouts/concurrency/reliability measurements fail target |
| Deployment | same-origin one service | split Vercel/API origins | secure cookie simplicity and cost | CDN/global frontend needs outweigh auth complexity |
| Authz | owner predicate | RBAC | only one meaningful permission | admin/collaborator use cases exist |
| Planning | retrieve then generate | unconstrained model search | grounding and cost control | never remove; provider strategy may evolve |
| Replan | scoped patch | full regeneration | locks, stability, lower cost, explainability | major trip-wide intent explicitly requires regeneration |
| PDF | browser renderer | server/headless browser | no new service/dependency or export cost | centralized archival/email/public links become requirements |
| Provider abstraction | explicit ports | vendor SDK throughout | testing and terms/cost portability | keep regardless of vendor count |
| Route claim | route-aware validation | exact optimizer | honest scope, real travel feasibility | objective/baseline/algorithm work is prioritized |

Create numbered ADRs in `docs/adr/` when these decisions change. An ADR records context, decision, alternatives, consequences, date, and evidence/trigger.

## 20. Interview defense map

### Architecture and data flow

Explain the sequence in Sections 2, 3, and 6. The frontend never talks directly to the database or paid providers. FastAPI owns orchestration. External data is normalized; the model proposes IDs; validation and a final transaction commit the trip.

### Why this stack

- React/TypeScript: typed interactive UI and common ecosystem.
- FastAPI/Python: Pydantic contracts and strong AI/data tooling.
- PostgreSQL: relationships, owner constraints, revisions, transactions, indexing.
- Docker: consistent local/CI/deploy artifact, not “containers for scale.”

Node could provide one language across the stack; Python was chosen because the planning/validation ecosystem and team learning goal outweigh that benefit. NoSQL could store a trip document easily but complicates relational ownership, querying, constraints, and partial concurrent updates without a current advantage.

### Errors and slow queries

Errors use a stable safe envelope and atomic behavior. Diagnose a slow query using request timing, database logs, `EXPLAIN (ANALYZE, BUFFERS)` on safe representative data, access-path review, indexes, query shape, N+1 detection, and only then caching. Never add an index without considering write/storage cost.

### Authentication versus authorization

Google/OIDC establishes identity. Roam's opaque session maintains login. Authorization is enforced on every repository query by matching `owner_id`. There is no RBAC because there are no roles; saying so is a stronger design defense than a fake role field.

### Reliability and idempotency

Provider calls can fail even if the database works. Deadlines, capped retry, idempotency keys, planner-run state, optimistic versions, and a final atomic transaction prevent duplicate committed revisions and partial data. Exactly-once external execution is not claimed; the design provides effectively-once committed application results for a key while counting possible duplicate provider cost.

### Scaling

Do not say “we use microservices/Redis for scale.” Say where current bottlenecks would be, show measurements, and explain the staged path in Section 18. A queue becomes justified when planning must survive request/process lifetime or smooth bursts. Redis becomes justified for proven cache/rate coordination load. Until then they add failure modes.

### Ownership and tradeoffs

Use `memory.md` to name personal PRs and evidence. Both developers should understand the whole system, but each should identify a deep workstream, a disagreement/tradeoff, a failure they debugged, and what they would redesign after measurements.

### Salesforce/large-scale notification questions

Roam teaches idempotency, durable state, provider failure handling, and isolation by owner. It does not implement million-message delivery, delayed notification scheduling, or true multi-tenancy. Those require separate system-design preparation; do not pretend Roam proves them.
