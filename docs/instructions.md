# Roam contributor instructions

> Audience: the two human developers and reviewers  
> Status: target workflow; commands become authoritative only after the repository is scaffolded and CI proves them

## 1. Working agreement

PR #19 follows [ADR 0023](adr/0023-real-world-generation.md) and the
[roadmap](pr19-roadmap.md). Implement one of 17 milestones per approval.
Use local inputs and mock inference by default. Keep catalog/route preparation
out of application startup and CI. Use focused tests between integration
checkpoints; consolidate documentation and record evidence. Stop for review
with changes, checks, rationale, blockers, suggested commit and a short restart
prompt. The human commits. Preserve [PR #18](adr/0022-itinerary-orchestration.md)
synthetic v1 restrictions alongside new reviewed variants. Neither roadmap nor
API keys authorize live calls, billing changes or publication of data.

PR #16 Milestone 1 callers use prepare_feasibility with the existing PR #15
proposal/context plus FeasibilityEvidence and FeasibilityPolicyInput. A returned
snapshot is not_checked, never a feasibility certificate. Keep all evidence and
fixtures synthetic, costs explicitly confirmed/estimated/unknown, and provider
HTTP blocked. See [ADR 0020](adr/0020-deterministic-feasibility-engine.md) for the
contracts and ten review boundaries. After each approved milestone, run focused
tests and applicable existing backend gates, record evidence, then stop for human
review/commit. Do not advance automatically. No live calls or installs are needed.
PR #17 owns unified Docker configuration; PR #18 owns synthetic orchestration
and PR #19 owns real-world integration. Do not alter their infrastructure in PR #16.

PR #16 Milestone 2: handle prepare_feasibility's invalid-input result before calling
app.domain.feasibility_temporal.validate_temporal(snapshot). The temporal result
contains resolved UTC intervals and issues, not an overall feasibility verdict.
Do not ignore issues when consuming intervals: duration/daily-window violations
retain resolvable intervals for independent checks. Nonexistent/ambiguous local
endpoints are rejected, not shifted or assigned an implicit fold. Keep schema,
overnight and requested-date coverage rejection in the existing PR #15 boundary.
Focused regression: uv run --locked pytest tests/test_feasibility_temporal.py
tests/test_feasibility_contracts.py (one command, both file arguments).

PR #16 Milestone 3 is authorized after verified M2 commit a310e29. Call
app.domain.feasibility_schedule.validate_schedule(temporal.activities) using M2's
resolved tuple and retain its separate temporal issues. The schedule function
returns representative ACTIVITY_OVERLAP witnesses, not all overlapping pairs or an
overall trip verdict. It sorts a copy, preserving proposal and temporal order.
Run tests/test_feasibility_schedule.py alongside the M1/M2 suites and existing
backend gates. Seeded pairwise-oracle tests stay offline and test-only; do not put
quadratic comparisons in the production scan.

PR #16 Milestone 4 follows verified M3 commit caeb3c5. Call
app.domain.feasibility_travel.validate_travel(snapshot, temporal) with a matching
M1 snapshot/M2 result. Use synthetic evidence only; retain M2/M3 issues and inspect
travel legs and unresolved_days, not merely the travel issue tuple. Missing and
unavailable routes remain unverified; a skipped leg is not a pass. The domain
uses integer route seconds plus buffer and exact directed/mode keys. Do not round
down to minutes, request routes, fabricate co-located durations, or bridge missing
temporal activities. Focused tests add tests/test_feasibility_travel.py to M1–M3 and
existing routing schema/provider-conversion regressions.

PR #16 Milestone 5 follows verified M4 commit c7e0387. Call
app.domain.feasibility_availability.validate_availability(snapshot, temporal) with
matching M1/M2 values. Check hours issues, per-activity available/closed/unknown
outcomes and unresolved_candidate_ids; retain earlier issues. Anchor dates include
previous overnight carry: known-empty current and missing previous is incomplete,
not confirmed closure. Full containment in a proven window can pass even when
other hours are unknown; never infer unrestricted availability. DST-ambiguous or
nonexistent hour endpoints remain uncertainty. Reuse normalize/merge/containment
helpers in future repair, but do not implement repair yet. Focused tests add
tests/test_feasibility_availability.py to M1–M4. Keep fixtures synthetic; actual
Places discovery does not retrieve hours.

PR #16 Milestone 6 follows verified M5 commit 93b2750. Call
app.domain.feasibility_budget.validate_budget(snapshot) only after M1 preparation.
Use integer USD cents; no float arithmetic, currency conversion or implicit rounding.
Count selected effective facts and explicit shared expenses only. Per-person facts
multiply by traveler count; group facts do not. Keep confirmed/estimated/unknown
amounts separate; do not summarize a known subtotal as full trip affordability.
Expense IDs must be unique and distinct from context candidate IDs; represent each
economic expense once. Equal amounts under different IDs are not duplicates.
M1 rejects invalid money/currency, duplicate references and ID collisions. Budget
validation never adds a context estimate on top of its explicit override. Keep
uncertainty warnings alongside budget errors. Add tests/test_feasibility_budget.py
to M1–M5 checks and run existing backend gates.

PR #16 Milestone 7 follows verified M6 commit a97fa08. Use
app.services.feasibility.validate_feasibility(proposal, context, evidence, policy)
for a fresh M1-vetted run through M2–M6. Handle InvalidFeasibilityInput separately
from FeasibilityReport. Inspect coverage and warnings as well as status; skipped
checks are not passes. FEASIBLE is scoped to supported synthetic constraints and
listed costs, not guaranteed real travel, complete spending or natural-language
preferences. Nonempty free text remains explicitly unverified. Do not rewrite
PR #15 ProposalResult.feasibility or mutate original inputs from the report.
Reuse this entry point for later repaired proposals/PR #18; do not bypass it with
unchecked domain instances. repair_eligible is a hint, not permission to implement
or invoke repair in M7. Add tests/test_feasibility_service.py to earlier suites
and existing gates. No benchmarks/persistence in M7.

PR #16 Milestone 8 follows verified M7 commit 794b144. Call
app.services.feasibility_repair.repair_schedule with M7's four input models and
optional immutable fixed_candidate_ids containing only selected IDs. Do not treat
this seam as saved locks or ownership authorization. Only REPAIRED counts as repair
success; ALREADY_FEASIBLE, UNVERIFIED and FAILED stay separate. On failure, changes
is empty and attempted_changes is tentative, never applied edits; no partial proposal
is delivered. Retain original/final reports and blocker/work diagnostics. Unknown
prices/hours/preferences can leave a completed correction unverified. Do not retry,
call an LLM, reorder/drop activities or shorten durations to force success. Add
tests/test_feasibility_repair.py to prior suites and gates, then stop for review.
Minute-search comparisons and bounded work assertions are unit tests, not permission
to implement PR #18 orchestration/persistence.

PR #16 Milestone 9 follows verified M8 commit af95e6d. Run the offline evaluator
and reproduction commands in [the benchmark report](benchmarks/feasibility.md).
Keep deterministic correctness separate from timing/environment fields; compare
the corpus SHA-256 and correctness section across runs. Report numerator and
denominator, per-case median/p95/sample count, and modeled versus measured work.
Only REPAIRED is success; rejected, unchanged, failed and unverified results remain
separate. Preserve failed originals in before/after metrics; exclude discarded
prefixes from delivered activity preservation. Do not tune algorithms against this
small corpus or assert wall-clock thresholds in CI.

PR #16 Milestone 10 follows verified M9 commit 4d6e728. The maintained
[integration runbook](runbooks/feasibility.md) defines the public validation/repair
seam, classification/outcomes, constraints, bounds, algorithms and PR #18 rights
gate. Add tests/test_feasibility_pipeline_regression.py to prior coverage; run the
complete backend checks and unchanged evaluator. Preserve original M9 measurements;
write final rerun measurements separately and compare full correctness/corpus hash.
The [final review packet](pr16-final-review.md) contains the complete file inventory,
PR text and pre-merge checklist. Record unavailable Docker and skipped database
checks explicitly; never use the development database to satisfy them. M10 remains
local final review; do not commit, publish or start PR #17/#18 without instruction.

PR #15 evaluation uses the offline-default proposal CLI from backend/. See the
[runbook](runbooks/itinerary-proposals.md) for exact commands and denominators.
Never put live smoke mode in CI, expose keys, add retries or rerun without renewed
approval. A 61-second pause between three approved cases is intentional. Keep
normal LLM_MODE=mock and use only temporary explicit approval for the approved
CLI run. No Google Places/Routes content belongs in these synthetic scenarios.

PR #15 Milestone 4 callers use generate_proposal with validated PlanningContext.
Accepted means schema/date/reference compliant, NOT feasibility checked or saved.
Keep normal settings offline. Explicit live development access remains subject
to separate approval, Free-account/privacy checks and process-local admission.
Capacity failures must not shorten trip data or trigger paid fallback. Do not
log prompts/content; exceptions use safe static codes. See ADR 0019.

PR #15 Milestone 3 tests the Groq adapter with explicit synthetic access and
HTTPX MockTransport. Keep normal LLM environment settings offline. No live
activation or generation service exists yet; never treat raw LlmResponse content
as an accepted proposal. Reasoning counts inside completion usage/caps, not as
another budget. No real key/account configuration is authorized by this milestone.

PR #15 Milestone 2 consumers should use prepare_proposal for canonical context,
versioned instructions, projected schema and private candidate lookup. Never
log full prepared messages. Do not treat fits_reference_free_tpm as account
verification or permission for a live call. Shared PR #16 schemas are unchanged;
semantic acceptance remains Milestone 4. See ADR 0019 for byte/token distinctions.

PR #15 Milestone 1 is offline only. Keep LLM_MODE=mock and
LLM_LIVE_ACCESS_APPROVED=false; keys cannot activate a provider. PR #16 consumes
the shared proposal schemas/domain conversion and synthetic fixtures without an
LLM. Review/share that contract commit before provider-specific work. Existing
trip dates/constraint lengths remain supported. See
[ADR 0019](adr/0019-structured-itinerary-proposals.md) for boundaries, measured
context sizes, deferred token admission and real-world grounding prerequisites.

PR #14 Milestones 1–3 add routing contracts, safe settings, synthetic fixtures,
Google adapter and authenticated `POST /api/v1/routes/estimate` on
`feat/routing-integration`.
Keep ROUTING_MODE=mock and
ROUTING_LIVE_ACCESS_APPROVED=false. No frontend client wiring exists. The
fake is not a geographic approximation; unknown pairs return unavailable with
null measurements. Reuse coordinate models and stable IDs in future PR #15/#16;
see [ADR 0018](adr/0018-routing-foundation.md). Do not send Google routing data
to an LLM, persist it or export it without resolving the documented rights gate.
All automated tests keep live HTTP blocked; no real key or database is needed
for routing contract tests. Live settings are rejected in CI and outside explicit
development Demo opt-in. An approval flag does not verify the Google billing tier.
Routing reuses existing session/CSRF checks and the limiter class with separate
process-local state from Places. One pair is one unit; failures count, no matrix
fan-out. POST requires the CSRF cookie/header and trusted Origin/Referer even for
mock results. Do not weaken those checks for Swagger/manual testing. Future
orchestration should call the internal service without loopback HTTP.
Tests use a synthetic key and injected
transport; never substitute a real provider call to prove rounding/error behavior.
No-route responses are not transport failures; malformed/missing measurements are
not zero. Real provider access and billing remain separately unverified.

Milestone 4 adds the [routing runbook](runbooks/routing.md) and explicit command
`uv run --locked python -m scripts.evaluate_routes` from backend/. The default
ignores live environment settings and uses fictional fixtures. No real key,
database or app startup is needed by this command. Live mode is forbidden in CI
and requires separate approval, verified unbilled Demo status, acknowledgment
flags and validated development settings. Never add the live command to CI,
rerun automatically or treat flags as proof of billing status. It reports only
metadata and upper-bound request units; raw route measurements stay in memory
for approved human review. Actual usage/charges remain account-side checks.

PR #13 Milestones 1–3 add Places contracts/settings, offline fixtures, the Google
adapter and authenticated `POST /api/v1/places/search`. Keep `PLACES_MODE=mock`;
a key alone does not enable external access. Search requires the existing
session, CSRF cookie/header and trusted Origin or Referer, even in mock mode.
The form is not connected to this endpoint. Search limits are fixed-window,
process-local prototype controls: restart/multiple workers reset allowances.
Do not configure a real key, attach billing or run live calls without separate
human approval. All automated tests retain the existing HTTPX network denial;
no live provider calls belong in ordinary CI. Use HTTPX MockTransport for the
Google adapter and synthetic session persistence for database-free HTTP tests;
do not override auth/CSRF merely to claim those protections were tested.
See [ADR 0017](adr/0017-google-places-discovery.md) for Demo restrictions,
limiter scope and the unresolved Google-to-LLM/persistence/PDF gate.

Milestone 4 adds the [Places runbook](runbooks/place-discovery.md) and the explicit
developer command `uv run --locked python -m scripts.evaluate_places` from
`backend/`. This defaults to fake data regardless of ambient live settings and
prints only aggregate measurements. Live mode is forbidden in CI and requires
separate human approval, verified unbilled Demo status, acknowledgment flags and
approved development settings. Never add the live command to test/CI workflows
or rerun it automatically. The four-call experiment and billing/geography/
relevance evidence remain pending until explicitly approved and performed.

Use [Saved trips](SAVED_TRIPS.md) for the current implemented dashboard/details
architecture, local launch and end-to-end checklist. Keep real-service evidence
separate from intercepted browser HTTP fixtures and database-free tests. Never
claim unknown itinerary presence as confirmed empty or weaken ownership to smoke
test the UI. Milestone 9's current evidence/blockers are in [memory](memory.md).

PR #12 Milestone 8 coverage is mapped in [saved trips testing](saved-trips-testing.md).
Reuse synthetic fixture factories and controlled deferred promises where useful;
mock HTTP boundaries and keep backend ownership evidence separate. Existing
Vitest --run discovery and CI commands are sufficient. PostgreSQL tests require
the explicit test maintenance URL, never the development database as fallback.

PR #12 Milestone 7 uses fresh first-page reads on dashboard entry, details return
and confirmed auth after persisted browser history restoration. Reuse get/list
clients and the existing session checker; keep ordinary focus checks from
triggering trip requests for the same account. PR #11 is already merged; its
saved confirmation links to My Trips/details without changing submission.
Preserve server ordering and explicit cursor controls, synchronous pending guards
and no polling/cache/persistence. See [ADR 0016](adr/0016-trip-navigation-freshness.md).

PR #12 Milestone 6 now loads canonical metadata at `/trips/:tripId`, replacing
the previous shell described below. Reuse getTrip and key the authenticated
consumer by account plus route UUID. No dashboard-state dependency, owner ID,
query cache, automatic retry or itinerary inference. Direct URLs require the
frontend history fallback; production serving remains planned. See
[ADR 0015](adr/0015-saved-trip-details.md) and
[manual details checks](runbooks/saved-trips-dashboard.md#milestone-6-details-checks).

PR #12 Milestone 5 is dashboard state/recovery hardening, superseding older
forecasts of a details milestone. Read 401/403 use explicit existing account
recovery; 403 is frontend FORBIDDEN and must not imply logout or bypass. Create
403 remains CSRF_FAILED. Network/server/timeout failures use explicit list retry,
never empty data or raw exception/server strings. Keep account-keyed cancellation,
atomic dynamic feedback and focus after user-initiated recovery. Dashboard sign-in
must call the existing navigation helper. See [ADR 0014](adr/0014-dashboard-state-recovery.md)
and the [state matrix](runbooks/saved-trips-dashboard.md#milestone-5-state-checks).

PR #12 Milestone 4 adds a standalone `/trips` page and presentational TripCard.
Pass typed summaries through props; do not fetch additional fields inside cards
or assume collection totals. Use shared tripFormatting helpers for calendar
dates, inclusive duration, traveler labels and minor-unit currency display.
Omit fields missing from the actual summary contract. Plan a New Trip returns to
`/#create-trip`; the trip URL currently renders a navigation shell, not canonical
detail data. Keep backend auth/CSRF/proxies intact. See
[ADR 0013](adr/0013-saved-trip-cards-and-navigation.md) and the
[visual checklist](runbooks/saved-trips-dashboard.md#milestone-4-visual-checks).

PR #12 Milestone 3's single My Trips consumer uses the scoped React-hook decision
in [ADR 0012](adr/0012-saved-trips-dashboard-state.md). Mount the fetching child
only inside confirmed auth and key it by stable user ID. Keep the effect's
dependencies to cursor/explicit attempt; do not depend on whole auth/options
objects or changing callbacks. Abort and ignore obsolete completions, discard
state on account loss/sign-out, and keep presentation free of requests. Refresh
is explicit; no polling/persistence or automatic POST retry. This exception does
not replace TanStack Query's default for future shared server state. Follow the
[manual checklist](runbooks/saved-trips-dashboard.md) without claiming it passed.

PR #12 Milestone 2 adds `listTrips(options?, signal?)` and `getTrip(id, signal?)`
to the existing trip client. Use those functions for saved metadata reads;
do not construct a second client or supply an owner ID. Keep required-nullable
DTO fields distinct from optional request fields, and retain runtime validation.
GETs use the existing same-origin session and do not require a CSRF header.
Read errors use load-specific safe messages; preserve POST's uncertain-save
messages/no-retry behavior. Milestone 3 now adds local list state and minimal
dashboard UI; detailed routing and styled cards remain later work. See
[client usage](trip-api.md#typescript-read-client) and
[ADR 0011](adr/0011-saved-trip-read-client.md).

PR #11 Milestones 1–2 add a tested trip POST client and authenticated review/save
flow. Explicit destination timezone is required; never infer the browser zone.
Reuse the shared CSRF reader and existing relative `/api` proxy. Never send an
owner ID, log trip/token values, or automatically retry creation after uncertain
network/timeout/response failures: POST is not idempotent. Types do not validate
JSON at runtime; keep response parsing and safe error mapping covered by tests.
Keep save state account-scoped, block repeated clicks, preserve editable values
on failure, and distinguish local validation from server-confirmed persistence.
The narrow native-fetch decision is documented in [ADR 0010](adr/0010-trip-creation-integration.md).
Milestone 3 verified real HTTP/PostgreSQL with synthetic identity issuance and
real session/CSRF checks. Follow the [runbook](runbooks/trip-creation-integration.md)
for normal startup and the remaining human Google smoke check. Do not claim
Google/production verification from synthetic identities or mocked unit tests.

Trip CRUD Milestones 1–3 add authenticated create/list/detail, version-checked
PATCH and protected DELETE under `/api/v1/trips`; frontend creation is now wired,
with local HTTP/persistence verified independently of the pending Google smoke check.
PATCH requires CSRF plus `base_version`; omitted fields stay unchanged, null only
clears constraints, and trips with day records allow title-only updates. Keep
owner/version checks and the write within one transaction/owned-row lock.
DELETE requires one quoted positive version in `If-Match`, rejects locked
activities, and returns empty 204 only after commit. Future activity/lock writers
must acquire the parent trip lock and enforce its version before mutation.
Follow the [trip API guide](trip-api.md) for strict input rules, ownership/CSRF,
cursor pagination, and safe testing. Use the existing opt-in PostgreSQL scratch
fixtures, never the development database, for destructive/rollback tests. The
existing backend CI discovers these tests without workflow changes. Preserve
auth error responses while using the shared envelope for business errors.

For local auth, keep actual values in an ignored environment file and explicitly
pass that file to uv --env-file. /health 200 does not prove settings loaded:
AUTH_NOT_CONFIGURED requires checking required names privately and restarting
the backend. Never paste the file, dump process settings, or print rendered
Compose credentials for troubleshooting. .env and named *.env / *.env.* files
are ignored; placeholder *.env.example files remain eligible for Git. Keep the
single eager OAuth store reset explicit in tests rather than clearing a cached
factory. See [AUTH](AUTH.md) for startup and verified behavior.

PR #9 Milestone 8: automated auth tests use synthetic Google responses/keys only.
Default HTTPX transports and frontend fetch are blocked/replaced by test fixtures;
provide explicit fake responses instead of enabling live provider traffic. Use
the existing PostgreSQL opt-in fixtures and local TEST_DATABASE_ADMIN_URL for
database tests, never a development/production URL fallback. Both CI workflows
already discover the new tests; Vitest must use --run for a noninteractive run.
See [the test coverage and command guide](auth-testing.md) for isolation, mocks,
evidence and remaining browser/deployment verification.

PR #9 Milestone 7: keep APP_BASE_URL canonical (lowercase scheme/host, no explicit
default port or trailing slash). Local origin stays `http://127.0.0.1:5173`, with
FastAPI on `http://127.0.0.1:8000` behind Vite's auth/API proxy; Google callback
stays `http://127.0.0.1:5173/auth/google/callback`. Restart the backend after config
changes. No additional environment variables or migrations are needed here.
For auth failures, correlate the safe JSON request_id / X-Request-ID with
`roam.auth` code/status logs. Configure that logger at INFO for expected
rejections; server failures use WARNING. Never enable HTTP wire, SQL parameter,
callback-query, cookie/header, or raw exception logging to diagnose a login.
See [the security audit](auth-security-audit.md) for coverage and deployment limits.

Roam is a learning project with professional engineering habits. The team optimizes for:

- merged, demonstrable vertical slices;
- code both developers can explain;
- explicit tradeoffs instead of fashionable infrastructure;
- negative-path and failure testing, not only a happy demo;
- reproducible local/CI/deployment behavior;
- cost and license awareness; and
- truthful status and resume claims.

The architecture source of truth is `DESIGN.md`. Repository-wide agent behavior is in `AGENTS.md`. Current facts and ownership are in `memory.md`. The delivery sequence is in `handoff.md`.

## 2. Planned repository layout

```text
roam/
├── frontend/
│   ├── src/
│   ├── package.json
│   └── package-lock.json
├── backend/
│   ├── app/
│   ├── migrations/
│   ├── tests/
│   ├── pyproject.toml
│   └── uv.lock
├── docs/
│   ├── adr/
│   ├── runbooks/
│   └── benchmarks/
├── scripts/
├── .github/
│   ├── workflows/
│   ├── ISSUE_TEMPLATE/
│   └── pull_request_template.md
├── docker-compose.yml
├── Dockerfile
├── .env.example
├── .gitignore
└── the eight project Markdown files
```

Use a monorepo because changes often cross the frontend, API, migration, tests, and docs. Avoid Git submodules and independent versioning for the MVP.

## 3. Runtime and dependency policy

- Pin Python to a supported 3.12+ minor in `.python-version`/CI/container and review upgrades deliberately.
- Pin a current supported Node LTS in `.nvmrc`/CI/container; do not leave “latest” in automation.
- Use `uv` with `pyproject.toml` and committed `uv.lock` for Python.
- Use `npm` with committed `package-lock.json` for the frontend.
- Pin container base images by a clear version and consider a digest for releases.
- Add a dependency only when its purpose cannot be met clearly by the standard library/current stack.
- Review maintenance status, license, transitive size, security advisories, and bundle/runtime cost.
- Do not add both competing libraries for the same job without a migration plan.

Planned core libraries:

- Backend: FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, psycopg, httpx, maintained Google OIDC library, pytest, Hypothesis, Ruff, mypy.
- Frontend: React, TypeScript, Vite, React Router, TanStack Query, Testing Library/Vitest, Playwright, `@react-pdf/renderer`.
- API contract: OpenAPI-generated TypeScript types/client once the backend contract stabilizes.

The list is a proposal. Record actual packages/versions after installation in `memory.md`; do not claim they are present beforehand.

## 4. Environment configuration

Commit `.env.example` with placeholders and descriptions. Never commit `.env` or a downloaded OAuth credential file.

| Variable | Purpose | Secret? |
|---|---|---:|
| `POSTGRES_DB` | Current local Compose database name; first initialization only | No |
| `POSTGRES_USER` | Current local development bootstrap user; first initialization only | No |
| `POSTGRES_PASSWORD` | Current local Compose password; stored only in ignored `.env` | Yes |
| `POSTGRES_PORT` | Local loopback host port; default 5432, override for conflicts | No |
| `APP_ENV` | `development`, `test`, `production` | No |
| `APP_BASE_URL` | Exact public/local origin used for redirects and links | No |
| `DATABASE_URL` | PostgreSQL connection URI | Yes |
| `TEST_DATABASE_ADMIN_URL` | Opt-in tests only: local postgres maintenance URL; never a fallback for the application | Yes |
| `OAUTH_STATE_SECRET` | Signs/binds short-lived OAuth state | Yes |
| `SESSION_TOKEN_PEPPER` | Superseded proposal; not used/required for 256-bit random tokens hashed with SHA-256 (ADR 0006) | N/A |
| `GOOGLE_OIDC_CLIENT_ID` | Google sign-in client ID | Treat as config |
| `GOOGLE_OIDC_CLIENT_SECRET` | Google sign-in client secret | Yes |
| `GOOGLE_OIDC_REDIRECT_URI` | Exact registered callback; local target `http://127.0.0.1:5173/auth/google/callback` | No |
| `PLACES_MODE` | `mock` default; `google_demo` only for approved development | No |
| `PLACES_LIVE_ACCESS_APPROVED` | Exact `true`/`false`; default false; never set from a request | No |
| `GOOGLE_PLACES_API_KEY` | Backend-only unbilled Demo Key for separately approved testing; replaces the earlier planned GOOGLE_MAPS_API_KEY name for Places | Yes |
| `VITE_GOOGLE_MAPS_BROWSER_KEY` | Browser-restricted map key if JavaScript map is enabled | Exposed by design; restrict by origin/API |
| `LLM_PROVIDER` | Adapter selection such as `fake` or approved vendor | No |
| `LLM_MODEL` | Exact configured model identifier | No |
| provider-specific LLM key | Credential read only by the selected adapter | Yes |
| `MAX_GENERATIONS_PER_USER_DAY` | Cost quota | No |
| `MAX_REPLANS_PER_USER_DAY` | Cost quota | No |
| `PLANNING_TOTAL_TIMEOUT_SECONDS` | End-to-end bound | No |
| `LOG_LEVEL` | Structured log threshold | No |

Rules:

- PR #9 Milestone 3 loads `APP_ENV`, `APP_BASE_URL`, and `GOOGLE_OIDC_*`
  on the first successful auth configuration request, caches the immutable
  settings/client, and requires a backend restart after environment changes.
  Missing/invalid values fail closed at `/auth/google/start` without breaking
  health-only startup. Follow the [local OAuth runbook](runbooks/google-oauth-local.md).
  `OAUTH_STATE_SECRET` is not needed for the current opaque binding;
  `SESSION_TOKEN_PEPPER` is not used by application sessions. The opaque flow
  cookie stores no flow data and needs no signing secret.
  Do not generate unused secrets or put OAuth credentials in `VITE_` variables.
  Milestone 5 requires schema revision `0002`; apply migrations explicitly before
  using callback/session APIs. Callback user/session issuance is atomic after
  Google validation. Session APIs are the explicitly requested `/api/auth/me`
  and `/api/auth/logout`, not the earlier planned versioned paths. Never enable raw callback-query/body logging;
  Uvicorn scope redaction is implemented, but future proxies need their own
  redaction. Do not share callback URLs in screenshots/issues.
  Session origin/cookie settings are loaded separately from Google credentials;
  restart after configuration changes. Read the [session runbook](runbooks/application-sessions.md)
  for HTTP-only bearer cookies and CSRF cookie/header requirements. No session
  token is returned in JSON or stored in browser localStorage.

- Target: configuration is parsed and validated once at startup with typed settings.
  Current database and auth loaders are intentionally lazy to preserve health-only
  startup; auth validation failures return safe 503 responses, not insecure defaults.
- Production refuses insecure defaults or missing secrets.
- Fake providers are the default for tests; development may require an explicit opt-in to live calls.
- Browser-exposed keys are never treated as secrets; restrict them by exact origin and API. Server keys use API and network/application restrictions where supported.
- Rotate any credential immediately if it enters Git history or logs; deleting the file is insufficient.

## 5. Local setup

**Unified Docker development (PR #17, Milestone 4):** follow the
[development runbook](runbooks/docker-development.md) for one-time setup,
then run `docker compose up --build` from the repository root. Expect a
successful one-shot migration and three healthy long-running services. The
standalone workflows below are alternatives, not prerequisites.

**Verification (PR #17, Milestone 5):** run `./scripts/verify-compose.sh`
from the root for the [isolated database and smoke checks](runbooks/docker-development.md#isolated-verification).
Use the runner rather than merging test services into your development project.
Keep default pytest and the opt-in PostgreSQL results separate in review notes.
When reporting build or startup timings, follow the [benchmark procedure](benchmarks/docker-development.md)
and record the machine and cache conditions. This is not a required CI check.

**Standalone backend image (PR #17, Milestone 1):** follow the
[backend Docker commands](../backend/README.md#standalone-development-image)
for local reload and network-isolated checks without host Python. Build with
`backend/` as the context, not the repository root. Keep the Python and uv
image pins aligned with backend CI when updating tools.

**Database runner (PR #17, Milestone 3):** keep the loopback host URL in
the ignored root environment file. See [container commands](../backend/README.md#docker-database-commands-pr-17-milestone-3)
for endpoint validation and failure handling. Do not run host migrations
concurrently with a Docker migration. Run the new migration tests only using
the opt-in isolated database workflow. When a disposable test runner shares
PostgreSQL's network namespace, initialize that **fresh test instance** with
`POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256` so TCP loopback checks passwords.
Do not reinitialize the development volume.

**Database foundation:** follow the [backend database guide](../backend/README.md#database-foundation--pr-7-milestone-1)
for `DATABASE_URL`, explicit uv environment-file loading, and isolated opt-in
tests, and the [migration workflow](../backend/README.md#models-and-migrations--pr-7-milestone-2)
before changing schema. Outside Compose, apply migrations explicitly; never create tables on app
startup or edit already-shared revisions. Rehearse downgrades only with the
scratch-database migration test; revision 0001's downgrade deletes all app data.
Default pytest remains database-free. The existing backend workflow now adds a
disposable PostgreSQL service and an opt-in database/migration test step; hosted
execution still needs verification. Follow the [complete local workflow](../backend/README.md#complete-local-database-workflow--pr-7-milestone-3)
and [CI reproduction guide](CI.md#postgresql-and-migrations).

**Host-only health check (PR #6):** follow the
[two-terminal frontend guide](../frontend/README.md#run-the-frontend-and-backend-together).
Vite serves `127.0.0.1:5173` and proxies the existing `/health` path to FastAPI at
`127.0.0.1:8000`. The development-only diagnostic validates the response and
supports error recovery. No Docker, database, API key, CORS change, or root `.env`
is needed for this integration. Servers keep running until stopped with Control+C;
verification commands such as tests/builds exit when done.

**Current local database setup (PR #5):** follow the [PostgreSQL runbook](runbooks/local-postgres.md)
for Docker Desktop, local credentials, startup/shutdown, authenticated SQL,
persistence verification, and troubleshooting. PostgreSQL is independent of the
backend. No API keys or managed database account are needed. This is a local-only
development setup; deployment hardening remains planned. Do not run
`docker compose down -v` for routine shutdown.

**Current backend-only setup (PR #3, Milestone 3):** use Python 3.12 and uv
with the [backend README](../backend/README.md). The minimal FastAPI app needs
no database, Docker, credentials, or `.env` for liveness. `GET /health` returns
HTTP 200 with `{"status":"ok"}`. Run `uv run --locked pytest tests/test_health.py`
from `backend/` for in-process endpoint tests; no running server is needed.

**Current frontend setup:** use the [frontend image](../frontend/README.md#standalone-development-image)
for UI-only development or the host workflow with Node 24.22.3. Keep the
image digest and [.nvmrc](../.nvmrc) version aligned. Without FastAPI the
landing page renders and reports connection errors. Vite uses a strict port
and proxies `/health`, `/api` and `/auth`. PR #4 provides
backend/frontend CI workflows; see the [CI guide](CI.md) for exact checks and
limitations. Hosted execution remains unverified.

Vite now proxies exact `/health` and the `/api` and `/auth` namespaces to FastAPI,
preserving paths, cookies, and Origin. Proxy errors are sanitized and DEBUG
serving is rejected to avoid callback-query logging. Keep ports and addresses in development
configuration, not domain code. Production same-origin serving is still future work.

Use Compose directly for local startup and the verification script for isolated
checks. There is no root Makefile. Any future convenience commands must expose
errors and match CI; they should not hide failing subprocesses.

## 6. GitHub workflow

### Branches

- Protect `main`; it represents the best deployable state.
- Branch from current `main` and keep branches short-lived.
- Suggested names: `feat/grounded-planner`, `fix/locked-replan`, `docs/auth-adr`, `chore/dependency-update`.
- Rebase or merge `main` according to the team's chosen policy; do not rewrite a teammate's published branch without agreement.

### Commits

- Each commit should have one understandable purpose and leave tests/build reasonably coherent.
- Use imperative subjects such as `Validate route gaps before saving plans`.
- Avoid commits containing only broad generated scaffolding without explanation.
- Never mix unrelated formatting, dependency upgrades, and feature behavior.

### Pull requests

Every change reaches `main` through a PR reviewed by the other developer. The author owns the full result even if an AI assistant wrote part of it.

PR description sections:

1. Problem/user outcome.
2. Approach and data flow.
3. Alternatives and tradeoffs.
4. API/schema/migration impact.
5. Security/privacy/authorization impact.
6. Provider/cost/license impact.
7. Tests and exact results.
8. UI screenshots/PDF sample where relevant.
9. Deployment, rollback, or operational notes.
10. Follow-ups/non-goals.

Reviewer checks:

- Can I explain this code and its failure behavior?
- Does every resource path enforce ownership?
- Is AI/provider input untrusted and output constrained?
- Are locks, versions, and idempotency preserved?
- Are network calls bounded and transactions short?
- Are unknown data and estimates labeled honestly?
- Are tests proving behavior rather than implementation details?
- Are docs/status/ownership updated without false claims?

Use squash merge if the branch history is exploratory; preserve meaningful commits when they teach a useful evolution. Pick one team convention and record it in `memory.md`.

## 7. Issue and backlog format

Each implementation issue should include:

- user/developer outcome;
- in-scope and out-of-scope behavior;
- acceptance criteria phrased as observable results;
- architecture links and invariants;
- API/schema/UI impact;
- failure/security/cost cases;
- test plan; and
- owner/reviewer.

Break work vertically. “Build backend” is not an issue. “Authenticated owner can create and reload a draft trip with cross-owner denial tests” is.

Use labels sparingly: `feature`, `bug`, `security`, `data`, `ai`, `frontend`, `backend`, `infra`, `docs`, `blocked`. A project board is useful only if both developers keep it current.

## 8. Backend standards

### Layers

- Routers deal with HTTP and call one application service/use case.
- Services orchestrate repositories/providers and own transaction timing.
- Domain functions are pure where practical and return typed results/violations.
- Repositories own SQLAlchemy queries and always expose owner-scoped methods for user resources.
- Adapters convert vendor data/errors into provider-neutral types.

Avoid “utils” dumping grounds. Name modules after domain purpose.

### Python

- Type all public functions and use strict-enough mypy settings to catch optional/shape errors.
- Pydantic validates external boundaries; dataclasses/domain classes represent internal behavior where clearer.
- Use explicit result/error types for ordinary domain conflicts; reserve exceptions for exceptional conditions.
- Never use broad `except Exception` without re-raising/mapping after safe logging and a clear boundary.
- Use timezone-aware datetimes only.
- Use `Decimal` only at provider conversion boundaries if needed, then integer minor units in the domain.
- Parameterize queries through SQLAlchemy; never construct SQL from user/model strings.
- Do not return ORM models from API endpoints.

### Transactions

- Do not start a transaction until needed and do not keep it open across external calls.
- Generation: short claim transaction → external work → final version-check/atomic save transaction.
- Use `UPDATE ... WHERE id = ? AND owner_id = ? AND version = ?` or equivalent and check affected rows.
- Convert expected uniqueness/version conflicts into stable API errors.

### External HTTP

- Fixed allowlisted base URLs and TLS.
- Explicit connect/read/write/pool or total timeouts.
- Capped jittered retry only for documented transient, idempotent calls.
- A total planning deadline and cancellation checks between stages.
- Field masks and bounded result counts.
- Safe error mapping; never return vendor bodies to users.

## 9. Frontend standards

- Enable TypeScript strict mode; avoid `any` and unchecked casts.
- Keep route components thin and organize behavior by feature.
- Use TanStack Query for server state and invalidation; use component/context state for short-lived UI state.
- PR #9 Milestone 6 follows the human preference for built-in React state/context
  for the small auth snapshot. Native fetch validates the current session contract;
  no new state dependency is needed. Future trip server state still defaults to
  TanStack Query. See [frontend auth](frontend-auth.md).
- Narrow PR #6 exception: the single development-only health diagnostic uses
  native fetch and local component state, as explicitly requested. Introduce
  TanStack Query when actual server-state features justify it, not for this probe.
- Prevent duplicate submissions and send stable idempotency keys for planner operations.
- On `409 VERSION_CONFLICT`, preserve unsaved text where possible, reload canonical state, and explain the conflict.
- Map stable server codes to useful actions; do not parse English error strings.
- Render user/provider text normally; do not use raw HTML.
- Allowlist `https:` external links and add safe `rel` attributes.
- Provide visible labels, error associations, focus management, keyboard operation, reduced-motion respect, and sufficient contrast.
- Provide button/keyboard reorder controls in addition to drag-and-drop.
- Show source freshness and warnings next to affected content, not only in a hidden footer.

### Design language

Use a small token set for color, type, spacing, radius, shadow, and breakpoints. Aim for a calm travel-journal feel, not a dense admin dashboard. The PDF and web view should share typography/color decisions without sharing rendering implementation.

Do not use remote photos as structural UI dependencies. A strong layout, restrained color, icons with clear licenses, and real itinerary content are sufficient.

## 10. Database and migration workflow

1. Describe the domain change, constraints, access paths, and rollback.
2. Change ORM/domain/API deliberately; do not let one representation silently define all others.
3. Generate a migration, then inspect and edit it. Generated SQL is not automatically correct.
4. Test upgrade from an empty PostgreSQL database.
5. Test upgrade from the prior schema with representative rows.
6. Test downgrade when safe; document when data loss makes downgrade inappropriate.
7. Review locks/table rewrites/default backfills for production impact, even at small scale.
8. Merge migration with the code that uses it.

Never edit a migration that may have run on a shared/deployed database. Use expand/migrate/contract steps for destructive changes: add nullable/new structure, backfill in bounded form, switch code, then remove old structure later.

Use SQL constraints for local invariants such as nonnegative counts and uniqueness. Cross-row route/lock/provider rules live in the service/domain and are covered by transactions/tests.

## 11. API contract workflow

- Define request/response examples and error codes before implementing a new endpoint.
- Use `/api/v1`; prefer nouns and explicit action subresources only for generation/replan/lock behavior.
- Use consistent pagination and canonical ordering.
- Require `base_version` or `If-Match` for mutations and `Idempotency-Key` for billable operations.
- Return the canonical updated trip/version after mutations so the client does not synthesize state.
- Update OpenAPI snapshots/generated client in the same PR.
- Treat a generated-client diff as code requiring review.
- Make breaking meaning changes through a versioned migration, not silent field reuse.

## 12. AI, provider, and cost workflow

### Before enabling a live adapter

- Read current provider pricing, quotas, data-use terms, storage rules, attribution rules, and credential restrictions.
- Record the date, links, selected SKUs/model, free allowance assumptions, and hard/soft caps in `memory.md`.
- Implement fake adapter behavior and contract tests first.
- Set provider-console quota/budget alerts and the smallest practical application quota.
- Confirm logs do not capture prompts/provider payloads/secrets.

### Prompt changes

- Give each material prompt/schema a version.
- Keep prompts in reviewed source files, not inline strings scattered across services.
- Run the benchmark fixtures against the old/new version with the same stated model/provider configuration.
- Record validity, lock preservation, calls/tokens, latency, and cost estimate.
- Do not accept a change based on one attractive itinerary screenshot.

### Live testing

Live tests are opt-in, manual or scheduled under a small budget, and excluded from ordinary PR CI. Use synthetic trip data without sensitive personal details. Never send actual OAuth/session secrets or private notes to a model.

## 13. Test commands and policy

For Docker-only development use the [ordinary checks](runbooks/docker-development.md#ordinary-checks)
and [isolated PostgreSQL and smoke checks](runbooks/docker-development.md#isolated-verification).
For existing host installations, use these commands from the repository root:

```bash
# Backend
cd backend
uv sync --locked --all-groups
uv run --no-sync ruff format --check .
uv run --no-sync ruff check .
uv run --no-sync mypy app scripts
uv run --no-sync pytest

# Frontend
cd ../frontend
npm ci --no-audit --no-fund
npm run lint
npm run typecheck
npm run test -- --run
npm run build
```

The future browser E2E suite and root production image are not current gates.
The development containers do not implement production asset serving.

Test conventions:

- Arrange/act/assert with behavior-focused names.
- Freeze time and seed randomness.
- No sleep-based synchronization when a deterministic signal exists.
- Each test owns/cleans its rows; parallel tests must not share mutable identifiers.
- No live network in unit/integration/e2e CI.
- Use PostgreSQL for repository tests.
- Bugs get regression tests; authorization endpoints get second-user tests.
- Do not chase coverage percentage alone. Track critical invariants and uncovered branches.

## 14. CI design

See the [CI guide](CI.md) for the PR flow, exact local commands, lockfile
explanation, failure diagnosis, GitHub log navigation, and current limitations.

**Current branch implementation (PR #4 foundation, extended by PR #7):**
[Backend CI](../.github/workflows/backend-ci.yml) defines one independent
`Backend checks` job on Ubuntu 24.04 for pull requests targeting `main` and
pushes to `main`. It reads `backend/.python-version`, installs uv 0.13.8,
and runs the following commands from `backend/`:

```sh
uv sync --locked --all-groups
uv run --no-sync ruff format --check .
uv run --no-sync ruff check .
uv run --no-sync mypy app
uv run --no-sync pytest
uv run --no-sync pytest --run-db-tests -m database
```

`--locked` rejects stale dependency declarations without rewriting `uv.lock`.
`--no-sync` runs checks in the environment installed by the preceding sync.
Each check is a separate required step: failures fail the job. The workflow
uses read-only repository permissions, immutable action commits, no persisted
checkout credentials, no dependency cache, a ten-minute timeout, and cancellation
of superseded runs. PR #7 adds a health-checked PostgreSQL 18.7 service on a
random loopback port. Only the last test step receives a local maintenance URL
with public disposable CI credentials; it creates/drops its own scratch
databases and tests fresh migration upgrades. No development volume, production
secret, running application, or provider call is used. GitHub's Linux runner
provides Docker. Action/runtime/package downloads still require network access.
If sync reports a stale lockfile, update and review the dependency files locally;
do not remove `--locked` to make CI pass. Local results are recorded in
[memory](memory.md); a GitHub run is still needed to verify hosted execution.

**Frontend branch implementation (PR #4, Milestone 3):**
[Frontend CI](../.github/workflows/frontend-ci.yml) defines a separate
`Frontend checks` job on Ubuntu 24.04 with the same event filters, permissions,
timeout, cancellation, and credential-persistence policy. It reads Node 24.22.3
from the root `.nvmrc`, uses bundled npm, logs both runtime versions, and disables
automatic package caching. From `frontend/`, its commands are:

```sh
node --version
npm --version
npm ci --no-audit --no-fund
npm run lint
npm run typecheck
npm run test -- --run
npm run build
```

`npm ci` requires the committed lockfile, rejects dependency declarations that
disagree with it, replaces any existing `node_modules`, and does not rewrite the
package manifests/lockfile. This gives each CI run a clean locked installation.
`--no-audit --no-fund` omits install-time advisory requests and funding messages;
it does not suppress installation, lint, type, test, or build errors. Dependency
security scanning remains a separate planned gate. The explicit typecheck has a
named failure step; the build also runs `tsc -b` before Vite. Vitest runs once and
exits via `--run`. No new test framework or backend service is required.

**Reliability review (PR #4, Milestone 4):** both workflows intentionally run
for all changed paths, including frontend-only, backend-only, and documentation
changes. Keep `Backend checks` and `Frontend checks` distinct and stable for
future required-check settings. Do not use `pull_request_target`, path filters,
`continue-on-error`, or success fallbacks to hide failures. Ordinary PRs run
without application credentials or production environment variables.

Both jobs explicitly select Bash; GitHub invokes explicit Bash steps with
`-e` and `-o pipefail`, so command and pipeline errors propagate to the step.
Named validation steps retain tool error output. Backend Python/uv and frontend
Node/npm versions are logged to make runtime differences visible. Python follows
the committed 3.12 minor; Node and uv use exact version pins. Locked dependency
installation does not make the entire hosted runner image immutable.

Concurrency groups include the workflow name and PR number/ref, so superseded
runs cancel within each workflow without cancelling the other package's checks.
Keep the ten-minute job limits and disabled download caches for now: there is no
hosted timing evidence that cache maintenance would be worthwhile. Reconsider a
lockfile-keyed download cache only after measuring CI installation time; do not
cache virtual environments, `node_modules`, secrets, or application data.
Recheck upstream action releases when updating SHA pins and their version
comments together. Local validation cannot prove hosted triggers, cancellation,
fresh Linux installation, or branch protection enforcement.

The complete target pipeline below remains the roadmap; only the backend and
frontend package checks are implemented on this branch:

1. documentation/secret/basic repository checks;
2. backend format/lint/type/unit tests;
3. frontend lint/type/unit/build;
4. PostgreSQL integration tests and fresh migration upgrade;
5. deterministic e2e critical flow with fake providers;
6. production Docker image build;
7. dependency/license/security scanning configured to actionable thresholds.

Use concurrency cancellation for superseded commits to conserve minutes. Cache package downloads carefully using lockfile keys; never cache secrets or application state. Pin third-party GitHub Actions to trusted major versions or immutable commits according to the team's security policy.

Required checks cannot be bypassed casually. If a check is flaky, create/fix the issue; rerunning until green hides evidence.

## 15. Observability and debugging

For a production/demo issue:

1. Capture time, request ID, user-visible code, release commit, and exact safe reproduction.
2. Check whether failure is frontend, API, database, LLM, Places, Routes, quota, or deployment warm-up.
3. Follow the request ID through structured logs and planner-run stage timings.
4. Reproduce with fakes/fixtures when possible; do not repeatedly spend live quota.
5. Inspect database state read-only and verify trip version/revision/run status.
6. Add a regression test before/with the fix.
7. Record root cause, detection gap, and prevention action for material incidents.

Never debug by printing cookies, OAuth tokens, API keys, full prompts, emails, or provider payloads. Redaction is not optional in local screenshots or pasted issue text.

## 16. Release and deployment workflow (planned)

1. CI builds and verifies the exact production image.
2. Review migrations, backup/restore expectations, provider quota, environment, and current cost.
3. Apply migrations as a controlled release step against the target database.
4. Deploy the immutable image/commit.
5. Verify liveness/readiness, login, owner trip read, fake/demo generation strategy as appropriate, and static asset routing.
6. Watch error/latency/quota signals during a defined observation window.
7. Record release commit, schema revision, configuration version, and any known limitation.

Rollback:

- Roll back the image when schema is backward compatible.
- Do not run a destructive database downgrade without explicit review and backup.
- Disable planner endpoints or switch to a safe maintenance/degraded mode if provider cost/security is at risk; saved-trip reads/manual editing should remain available when possible.

Free service cold starts must be disclosed in the demo/readme. Do not rely on ephemeral container storage for PDFs, uploads, database, or logs.

## 17. Security review checklist

Before merging auth, data, AI/provider, or deployment changes:

- [ ] Authentication state/claims and redirect allowlist are validated.
- [ ] Every resource query includes current owner.
- [ ] CSRF and cookie behavior are covered.
- [ ] Inputs/lists/text/body/token output are bounded.
- [ ] User/provider/model strings cannot become raw HTML, SQL, arbitrary fetch URLs, or tool commands.
- [ ] Secrets and PII are absent from code, logs, errors, fixtures, screenshots, and PDFs.
- [ ] External calls use fixed hosts, TLS, timeouts, safe retry, quotas, and field masks.
- [ ] Model output uses strict schema and allowlisted IDs/operations.
- [ ] Locks, versions, and idempotency have negative tests.
- [ ] Dependencies/assets have acceptable licenses and known maintenance status.
- [ ] Provider storage/attribution rules are satisfied or the affected data is not shipped.

## 18. Definition of done for a feature

- Acceptance criteria work in the relevant UI/API path.
- Domain/security/cost failure cases are handled.
- Focused and boundary tests pass; exact commands/results are in the PR.
- API client, migration, fixtures, docs, and examples are updated.
- Accessibility and responsive behavior are checked for UI changes.
- No new secret, PII log, unbounded provider call, or license ambiguity exists.
- CI is green and the other developer approves.
- `memory.md` records the implemented fact, owner, evidence, and any decision.
- The author can explain data flow, alternatives, tradeoff, and failure behavior without reading generated prose.

## 19. Evidence and resume discipline

After each milestone, add to `memory.md`:

- merged PR/commit;
- personal role and reviewer;
- behavior implemented;
- tests/benchmark/deployment evidence;
- measured numbers with date/configuration;
- failure/debugging story; and
- remaining limitations.

Use results to draft resume bullets only after implementation. Prefer exact truthful verbs: “implemented owner-scoped authorization with negative integration tests” is stronger than “architected enterprise-grade RBAC” when the project has no roles.

