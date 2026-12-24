# Roam backend

## Standalone development image

With Docker Desktop or a Linux Docker engine running, use the repository root:

```sh
docker build -t roam-backend:dev ./backend
docker run --rm -p 127.0.0.1:8000:8000 --mount "type=bind,src=$PWD/backend/app,dst=/app/app,readonly" roam-backend:dev
```

Open <http://127.0.0.1:8000/health> for `{"status":"ok"}` or stop with Ctrl+C.
The image runs Uvicorn as `roam`; the optional read-only mount lets the reloader
see Python edits. Omit the mount to run the source snapshot built into the image.
This is liveness only: no database, migrations, sign-in or provider credentials
are configured by these commands. For the complete stack, use the
[Docker development runbook](../docs/runbooks/docker-development.md).

The build downloads images and locked packages, not host Python dependencies.
Rebuild after lockfile, manifest, image or unmounted file changes. The virtual
environment lives in `/opt/venv`, outside the source tree. If adding a new runtime
asset type, check the [build allowlist](.dockerignore) and [copy steps](Dockerfile).
Keep secrets out of the source tree; never pass an environment file to the build.

Run checks without a server, host virtual environment or external network:

```sh
docker run --rm --network none roam-backend:dev uv sync --locked --all-groups --check --offline
docker run --rm --network none roam-backend:dev sh -ec 'ruff format --check . && ruff check . && mypy app scripts && pytest -q'
```

Default pytest skips the opt-in PostgreSQL suite. From the repository root,
run `./scripts/verify-compose.sh database` for [isolated PostgreSQL tests](../docs/runbooks/docker-development.md#isolated-verification)
without configuring an administrator URL. For non-container development, the
existing [host installation](#install-dependencies) still applies.

### Docker database commands (PR #17, Milestone 3)

The [development runner](scripts/compose_dev.py) is for the backend image on
a private Docker network with a trusted PostgreSQL service named `db`. Compose
uses these commands for the migration job and API respectively. They do not
replace the standalone host workflow.

| Container command | Behavior |
|---|---|
| `python -m scripts.compose_dev migrate` | Apply pending Alembic revisions to head, then exit. Requires a ready database. |
| `python -m scripts.compose_dev serve` | Start Uvicorn with reload and container DB settings. Does not migrate or check schema readiness. |

Supply the host-style `DATABASE_URL`, `POSTGRES_DB` and published
`POSTGRES_PORT` (default 5432) at runtime. The URL must use loopback and match
the configured port and database. Do not use a maintenance database, routing
overrides or query options other than one optional `sslmode`. The runner changes
only the endpoint to `db:5432`, not the login role, password or database name.
Use the URL's percent-encoded credentials; never put a URL in command arguments.

Exit 2 indicates invalid arguments or configuration. Exit 1 indicates a failed
operation. On a lock timeout, check for another migration or open transaction
before retrying. For a revision conflict, compare the checked-out revisions and
database history privately; do not reset storage, stamp head or downgrade to
force startup. The [lock and rollback limits](../docs/adr/0021-unified-docker-development.md#development-database-commands)
apply to participating runners, not concurrent raw Alembic commands.

## Feasibility checks and repair — PR #16 Milestones 1–8

`app.services.feasibility.prepare_feasibility(proposal, context, evidence, policy)`
reuses PR #15 acceptance and returns an immutable, detached snapshot explicitly
marked `not_checked`, or a safe invalid-input result. It accepts synthetic evidence
only. Cost certainty, per-person/group basis, unknown/closed hours and directed
route measurements remain distinct. This boundary does not evaluate feasibility.

After handling invalid input, call
`app.domain.feasibility_temporal.validate_temporal(snapshot)` for local daily bounds,
inclusive elapsed-duration limits and destination timezone/DST checks. It returns
immutable resolved UTC intervals and structured issues. Nonexistent/ambiguous
endpoints are rejected; unambiguous endpoints spanning DST use actual elapsed
seconds. PR #15 still rejects overnight/malformed proposals. A temporal pass is not
an overall feasibility verdict. The temporal stage alone does not check overlaps.

Pass its activities tuple to
`app.domain.feasibility_schedule.validate_schedule(temporal.activities)` for overlap
issues. M3 sorts a separate copy and scans each local day with the maximum prior
end, preserving original ordering/IDs. Boundary-touching intervals are valid;
nested and identical intervals are detected. Diagnostics contain one representative
pair per later conflicting activity, not every overlapping pair. Retain temporal
issues alongside overlap issues; empty overlap output does not certify a trip.

Call `app.domain.feasibility_travel.validate_travel(snapshot, temporal)` for M4
directed travel checks. Exact (origin, destination, mode) lookups compare the UTC
gap with integer route seconds plus buffer. Missing mappings/routes or unavailable
estimates produce uncertainty, never zero; exact boundaries pass. Results include
immutable leg outcomes and available/required/shortfall seconds. Overlapping legs
are skipped, and days with unresolved activity times are deferred without joining
across missing activities. Retain M2/M3 issues and inspect skipped/unresolved coverage;
no overall feasibility certificate is produced.

Call `app.domain.feasibility_availability.validate_availability(snapshot, temporal)`
for M5 operating hours. It normalizes proven current/previous-date overnight windows
in UTC, merges overlap/touching intervals, and checks full activity containment.
Known conflicts emit PLACE_CLOSED; incomplete hours emit HOURS_UNKNOWN. Missing
previous hours cannot rule out overnight carry. Known-empty anchor records do not
cancel prior overnight windows. Inspect available/closed/unknown outcomes, normalized
coverage and unresolved activity IDs, retaining earlier issues. Helpers support
future repair queries but do not move activities. Actual Places discovery supplies
no hours; these checks consume synthetic evidence only.

Call `app.domain.feasibility_budget.validate_budget(snapshot)` for M6. Integer USD
cents aggregate selected effective activity costs and explicit shared expenses;
per-person amounts multiply by travelers, group amounts count once. Confirmed and
estimated subtotals remain separate and unknown charges remain null. Exact budget
equality passes; unknown/estimated costs and null budgets retain warnings. A confirmed
excess uses BUDGET_EXCEEDED; estimate-qualified excess uses ESTIMATED_BUDGET_EXCEEDED.
Shared IDs cannot collide with context candidate IDs, and overrides replace context
estimates rather than adding to them. Unlisted lodging/transport/taxes/other costs
are not inferred or assumed free.

For M7 use `app.services.feasibility.validate_feasibility(proposal, context, evidence, policy)`.
It reuses preparation and all individual checks in fixed temporal → overlap → travel
→ hours → budget order, then returns InvalidFeasibilityInput or a frozen report.
Errors yield INFEASIBLE; otherwise warnings or incomplete required coverage yield
UNVERIFIED; otherwise FEASIBLE within synthetic_supported_constraints_v1. Estimated
budget violations retain their qualified code; nonempty free text is explicitly
unverified. Reports contain ordered issues, check coverage, budget summary and a
repair-eligibility hint. Skipped work cannot silently pass, and earlier failures
do not suppress independent findings. The report is no real-world guarantee.

For M8 call `app.services.feasibility_repair.repair_schedule` with the same four
input models and optional `fixed_candidate_ids=frozenset(...)`. One bounded forward
pass uses directed travel/buffer and proven opening windows, preserving IDs, dates,
UTC/local durations, order and fixed records. Completed corrections pass preservation
guards and full M7 revalidation. Only REPAIRED is successful; ALREADY_FEASIBLE and
UNVERIFIED are distinct. Failed prefixes return no partial proposal, with tentative
attempted_changes and blocker/work diagnostics. No earlier moves, duration cuts,
guessed evidence, minute search or LLM calls. Timezone cases the direct candidate
cannot represent fail explicitly; greedy failure does not prove no feasible plan.
No endpoint, persistence or editing feature is added.

M9 adds an offline evaluator using the actual engine/repair APIs. From this folder:

```powershell
& .venv/Scripts/python.exe -m scripts.evaluate_feasibility --repetitions 40 --warmups 3 --output ../docs/benchmarks/feasibility-results.json
& .venv/Scripts/python.exe -m pytest tests/test_feasibility_evaluation.py -q
```

See [measured benchmark methodology/results](../docs/benchmarks/feasibility.md) for
28 synthetic scenarios, supported-scale growth, denominators and limitations.
No credentials, network, database, extra packages or live mode are required.
Only REPAIRED is a successful correction; unchanged/unverified/failed/rejected
items are counted separately. Repeated timings are machine-dependent evidence,
never CI speed thresholds or real-world AI quality measurements.

PR #16 M10 final architecture, public integration signatures, outcome policies,
supported constraints and PR #18 handoff are maintained in the
[feasibility runbook](../docs/runbooks/feasibility.md).
[Final review evidence](../docs/pr16-final-review.md) includes 33 pipeline
regressions, the full file inventory and remaining CI/container checks. From here:

```powershell
& .venv/Scripts/python.exe -m pytest tests/test_feasibility_pipeline_regression.py -q
& .venv/Scripts/python.exe -m scripts.evaluate_feasibility --repetitions 40 --warmups 3 --output ../docs/benchmarks/feasibility-final-results.json
```

The final rerun preserves M9 results separately and exactly reproduces their
correctness section. It does not modify or optimize the algorithms.

See [ADR 0020](../docs/adr/0020-deterministic-feasibility-engine.md) for contracts,
evidence bounds, ten review milestones, and PR #18 licensing requirements. Run
the focused offline checks from the backend directory using the installed locked
environment (no credentials or database required):

```text
uv run --locked pytest tests/test_feasibility_repair.py tests/test_feasibility_service.py tests/test_feasibility_budget.py tests/test_feasibility_availability.py tests/test_feasibility_travel.py tests/test_feasibility_schedule.py tests/test_feasibility_temporal.py tests/test_feasibility_contracts.py
```

PR #17 owns the separate unified Docker environment; this milestone changes no
dependency, environment, Docker, migration or frontend configuration.

The backend includes FastAPI liveness, PostgreSQL/SQLAlchemy migrations and
Google OIDC with database-backed Roam sessions. Health-only startup needs no
credentials or database. Actual login/session APIs require configured backend
settings and a migrated local database. See [AUTH](../docs/AUTH.md) for actual
contracts, private local environment setup, startup and troubleshooting, and the
[manual checklist](../docs/auth-manual-checklist.md) for live verification.

## Synthetic itinerary API — PR #18

Authenticated generation returns a typed preview without mutating the saved
itinerary. Explicit acceptance checks the version, warning acknowledgement
and server-side eligibility before atomically saving it. Retrieval reads
canonical rows in chronological order. See the [API contracts](../docs/DESIGN.md#ai-operations)
for endpoints and idempotency. Run `./scripts/verify-compose.sh smoke` from the
repository root for a credential-free check with disposable PostgreSQL. Use
the [review packet](../docs/pr18-final-review.md) for evidence and limitations.

## Historical proposal evaluation — PR #15

Final smoke evidence: all three small prompt-v2 synthetic scenarios passed local
acceptance across approved runs, including a two-day proposal. Earlier v1 failures
remain documented. This verifies API/proposal compatibility, not feasibility,
general model quality, real-world grounding or production capacity.

Latest result: one separately approved prompt-v2 retest accepted the synthetic
one-day proposal with valid proposed times. This resolves the observed format
failure in that case; feasibility, broader quality and real-data grounding are
not verified. The earlier rejected v1 result below is historical.

Latest live smoke: one approved Groq request authenticated and returned usage,
but local INVALID_SCHEMA rejection stopped the experiment. No accepted proposal;
two cases unrun. See the runbook before requesting any renewed live verification.

This evaluation targets internal proposal parsing only, not the PR #18
endpoint, saved itinerary or feasibility validation. Run
`uv run --locked python -m scripts.evaluate_itinerary_proposals`
from backend/ for eight synthetic scenarios with zero provider requests. See
the [proposal runbook](../docs/runbooks/itinerary-proposals.md) for metrics,
configuration and the separately approved three-request Groq smoke procedure.
Keep the real key in ignored .env. No Google content is sent to the LLM, and
live integration/usage/billing remain unverified until that experiment runs.

## Routing estimates — PR #14

Authenticated `POST /api/v1/routes/estimate` returns one directed walking or
traffic-unaware driving estimate. It reuses session/CSRF protection and the
existing limiter implementation with separate routing state. Default mock mode
uses explicit fictional fixtures; unavailable means null measurements, never an
invented zero. No routes UI, scheduling, matrix or provider persistence is added.

See the [routing runbook](../docs/runbooks/routing.md) for exact payloads,
same-origin manual checks, errors, limits and the offline-default command:

```sh
uv run --locked python -m scripts.evaluate_routes
```

Run from `backend/`. No database, session, credential or live API is needed by
that CLI. The optional live five-request experiment requires separate approval
and verified unbilled Demo settings; flags cannot establish billing status.
Real Google routing, account charges and future persistence/LLM/PDF rights remain
unverified. Ordinary tests/CI must make zero live provider calls.

## Places discovery — PR #13

Authenticated `POST /api/v1/places/search` discovers normalized place candidates.
It requires the existing Roam session and CSRF cookie/header plus trusted origin.
Default `PLACES_MODE=mock` returns explicitly fictional results with zero provider
calls; the React form is not connected to this endpoint. No provider data is
stored. Google Text Search uses the existing HTTPX dependency and is available
only through separately approved development Demo configuration.

See the [Places runbook](../docs/runbooks/place-discovery.md) for the exact API,
offline CLI, authenticated manual check, tests, error recovery, prototype limits
and four-call live-evaluation approval gates. No key, billing setup or live call
is required for ordinary development/tests. AI/persistence/PDF licensing and real
Google/account billing verification remain unresolved gates, not completed work.

## Prerequisites

- Use Python **3.12** for development, as selected by `.python-version`.
  The project declares a Python 3.12 minimum; newer minor versions have not
  been verified for this foundation.
- Install [uv](https://docs.astral.sh/uv/getting-started/installation/), the
  repository's Python environment and dependency manager. Verification uses
  uv 0.13.8.

Install uv once using the appropriate command, then restart your terminal so
`uv` is on PATH:

Windows PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

macOS/Linux:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## Install dependencies

From the repository root, run these commands on either platform:

```text
cd backend
uv python install 3.12
uv sync --frozen --all-groups
```

uv creates a local `.venv` and installs the exact versions in `uv.lock`.
Each developer creates their own environment. Commit `pyproject.toml`,
`.python-version`, and `uv.lock`; do not commit `.venv` or tool caches, which
are already ignored by the repository. No manual activation is needed with
`uv run`. In VS Code, select `backend/.venv/Scripts/python.exe` on Windows or
`backend/.venv/bin/python` on macOS/Linux as the Python interpreter.

Runtime dependencies include FastAPI (HTTP framework), Pydantic (typed response
schemas/settings), Uvicorn (application server), SQLAlchemy 2.x (synchronous
database sessions), psycopg with its binary extra (PostgreSQL driver), and
Alembic (schema migrations). The development
group provides Ruff (format/lint), mypy (type checking), and pytest. Authlib,
joserfc, and synchronous HTTPX are runtime auth dependencies; HTTPX also supports
the FastAPI test client. Milestone 5 needs no additional dependencies.

## Start the development server

Run from the backend directory:

```text
uv run --locked uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/docs> for FastAPI's interactive documentation or
<http://127.0.0.1:8000/openapi.json> for the generated API schema. The root
path `/` has no route and returns 404. Stop the
server with Ctrl+C. Reload mode is for local development.

## Google authentication

If auth returns 503 AUTH_NOT_CONFIGURED while /health works, privately check the
actual environment file and restart with the documented --env-file command.
Creating .env from the example does not supply database or Google credentials;
do not overwrite an existing real file or paste values into chat. Named files
such as backend.env must be passed explicitly instead of assuming ../.env loads
them. The [AUTH guide](../docs/AUTH.md) documents the exact configuration contract.

Google OAuth development preparation is documented in the
[local OAuth runbook](../docs/runbooks/google-oauth-local.md).
PR #9 Milestone 2 added configuration placeholders and setup instructions.
Milestone 3 implements synchronous `GET /auth/google/start` using Authlib 1.9.9
and bounded Google discovery through runtime HTTPX. It returns an authorization
redirect with state, nonce, and PKCE S256 after storing a pending attempt in
server memory. Missing/invalid auth settings return a safe 503; health remains
independent. Milestone 4 implements `GET /auth/google/callback`: single-use
browser/state validation, bounded code exchange, trusted-key ID-token verification,
verified-email policy, and atomic PostgreSQL user upsert. Milestone 5 extends the
transaction with session issuance and prior-browser-session revocation, then
sets cookies after commit and redirects to the configured frontend origin root.
Use the [session runbook](../docs/runbooks/application-sessions.md) for revision
`0002`, current-user lookup, expiration, CSRF, logout, and security limits.
The callback is `/auth/google/callback`, browser-facing at
`http://127.0.0.1:5173/auth/google/callback` through Vite's Milestone 6 auth proxy to
FastAPI at `http://127.0.0.1:8000`. Keep that exact registered callback.
Existing health-only
startup still needs no Google credentials. With auth settings loaded, direct
requests to `http://127.0.0.1:8000/auth/google/start` can initiate authorization,
and return through the configured Vite origin. React confirms the session using
`/api/auth/me`. The human subsequently reported successful local Google sign-in
and logout on 2026-11-19; remaining detailed checks are in the manual record.
Pending OAuth attempts expire after ten minutes, are limited to 256 per process,
and are lost on restart. Application sessions are persisted independently in
PostgreSQL, with seven-day absolute and 24-hour idle expiry. Login throttling
and shared OAuth flow storage remain later work. Revision `0001` already has
the user identity constraint; new revision `0002` adds application sessions.
Apply migrations before callback persistence. Never look up
or merge users by email. No Google access/refresh token is retained.
Tests use synthetic credentials and mocked HTTP, never your `.env`:

```text
uv run --locked pytest tests/test_oauth_config.py tests/test_oauth_login.py tests/test_oauth_flow.py
uv run --locked pytest tests/test_google_identity.py tests/test_oauth_callback.py
uv run --locked pytest tests/test_session_security.py tests/test_session_api.py
```

The existing opt-in PostgreSQL suite also includes
`tests/integration/test_google_users.py`, covering independent committed reads,
profile updates, equal-email/different-subject separation, concurrent first
logins, and rollback. Follow the isolated test configuration below; ordinary
CI uses fakes for all Google calls. Callback queries are stripped from the ASGI
scope used by Uvicorn access logging; any future proxy must redact them too.

## Trip metadata API — CRUD Milestones 1–3

The `feat/trip-crud-api` branch implements authenticated `POST /api/v1/trips`,
`GET /api/v1/trips`, `GET /api/v1/trips/{trip_id}`, version-checked PATCH and DELETE.
Creation uses the verified
session user as owner and enforces existing CSRF/origin checks; reads are
owner-filtered. Missing and other-owner records return the same 404. List uses
bounded cursor pagination. PATCH reuses CSRF, requires `base_version`, merges
explicit fields and validates the result under an owned-row lock; stale writes
return 409. Trips with day records allow title-only updates. DELETE requires a
quoted version in `If-Match`, blocks locked activities, and commits cascaded
child deletion before an empty 204. PR #11 Milestone 2 wires frontend creation;
Milestone 3 verifies the real HTTP/PostgreSQL path with synthetic session
identities. The [integration runbook](../docs/runbooks/trip-creation-integration.md)
separates that evidence from the remaining human Google smoke check.
No schema migration or new environment
variable is introduced.

See the [trip contract and safe manual/test workflow](../docs/trip-api.md) and
[ADR 0009](../docs/adr/0009-trip-crud-api.md). The API requires destination
timezone, now explicitly collected by the frontend. It stores
metadata only and makes no Google/provider calls. Existing schema revision 0002
and a valid Roam session are required. Successful writes return only after commit.

## Health endpoint

Open <http://127.0.0.1:8000/health> or request it from another terminal:

```text
curl.exe -i http://127.0.0.1:8000/health
```

On macOS/Linux, use `curl -i` instead of `curl.exe -i`.
Expect HTTP **200**, content type `application/json`, and this response body:

```json
{"status":"ok"}
```

This unauthenticated liveness check only confirms that the application can
handle a request. It performs no database or provider calls and makes no
readiness claim. Separate `/health/live` and `/health/ready` routes remain
future design options; neither is implemented in this PR.

## Checks

### Database foundation — PR #7, Milestone 1

The connection/session foundation and Milestone 2's four ORM models and initial
Alembic migration exist. Authentication/session APIs now use PostgreSQL;
trip CRUD endpoints now use that foundation. Revision `0002` adds login sessions.
`/health` stays independent of database configuration and availability.

Start the existing database using the [PostgreSQL runbook](../docs/runbooks/local-postgres.md).
In your ignored root `.env`, add `DATABASE_URL` using the format documented in
[`.env.example`](../.env.example). Use `127.0.0.1` and the published host port
(5432 by default, 55432 on the verified workstation). The name `db` is for
clients sharing the Compose network, not a backend running on the host.
URL-encode reserved characters in credentials. Do not print or commit the URL.
Restart the backend after changing the URL: its engine is cached per process.

Load the file explicitly when a database command needs it:

```sh
uv run --env-file ../.env --locked <command>
```

The settings model reads environment variables, not `.env` automatically.
It rejects invalid/unsupported URLs, missing credentials, and query parameters
that override the URL's connection identity. Non-local hosts require
`sslmode=verify-full`; certificate options such as `sslrootcert` remain available.
This validation supports a future verified-TLS deployment but is not evidence
of a tested cloud connection. Production still needs restricted application
roles, appropriate certificates, secret storage, backups, and deployment verification.

[`get_db_session`](app/db/session.py) is a synchronous FastAPI dependency. It
yields one session and always closes it, rolling back uncommitted work. A future
service must commit deliberately or use `with session.begin():`; dependency
cleanup never commits. The engine is created lazily once per process, with
thread-safe initialization and a maximum of five pooled connections/no overflow.
Initial limits are five seconds for connection/pool waits, ten seconds for SQL
statements, and three seconds for lock waits. Tune these from measurements before
production workloads or long migrations; do not add more pools speculatively.
Shutdown disposes an existing pool in a threadpool without forcing a connection
on startup or blocking the application event loop. SQL echo is off, parameters
are hidden in SQLAlchemy errors, and configuration errors omit input values.

Ordinary `uv run --locked pytest` runs the database-free tests and explicitly
skips PostgreSQL tests. To opt in **on the host**, set a separate `TEST_DATABASE_ADMIN_URL` in
your local `.env`. It must target the local **postgres maintenance database**,
not `roam_dev`, and the role must be able to create databases. Do not use
production credentials. Then run:

```sh
uv run --env-file ../.env --locked pytest --run-db-tests
```

The fixture creates a UUID-named `roam_test_...` database, runs tests there, and
drops only that registered database afterward. It never falls back to
`DATABASE_URL`, truncates development tables, or removes a Docker volume.
Missing/unsafe admin configuration fails explicitly when the flag is supplied.
Unit tests verify these guards. Transaction tests use a disposable SQL probe
table; application schema tests run the real Alembic migrations. No application
schema is created with `Base.metadata.create_all()`.

Observed on macOS, 2026-11-17: **35 passed / 47 intentionally skipped** without
the flag; **82 passed** with PostgreSQL enabled. One existing Starlette/HTTPX
deprecation warning remains. Windows database testing and hosted database CI
are not yet verified. Milestone 3 configures the existing backend CI job to run
these tests using its own disposable PostgreSQL service; a hosted run still
needs to pass before merge. See the [CI guide](../docs/CI.md).

### Models and migrations — PR #7, Milestone 2

`app/db/models/` maps users → owned trips → trip days → activities. Database
constraints enforce foreign keys, unique identities/days, bounded dates/party
sizes, nonnegative money, and valid intervals. Read [ADR 0001](../docs/adr/0001-database-foundation.md)
for exact fields, JSON limits, and deferred application validation. Trip CRUD
Milestones 1–3 now add metadata create/read/PATCH/DELETE and version enforcement as
described above. Provider records and activity mutation/lock endpoints remain
planned. Google verification and application sessions are implemented.

From `backend/`, with PostgreSQL running and your ignored `.env` configured:

```sh
uv run --env-file ../.env --locked alembic upgrade head
uv run --env-file ../.env --locked alembic current
uv run --env-file ../.env --locked alembic check
```

These commands target `DATABASE_URL`. Confirm its database name locally before
applying them; do not print its password. `upgrade head` applies pending schema
revisions; `current` reports the applied revision (`0001` initially); `check`
reports model/schema drift supported by Alembic. It does not detect every CHECK
constraint change, so review migrations and retain behavior tests. Migrations
are never run on application startup. The milestone verification migrates only
scratch databases; it does not apply revision 0001 to your development database.

For future schema changes: update the model, generate a new revision against an
up-to-date local development schema, inspect the SQL/constraints and downgrade,
then test it on a fresh disposable database before review:

```sh
uv run --env-file ../.env --locked alembic revision --autogenerate -m "Describe schema change"
```

Format/lint the generated file. Never edit a revision already applied outside
your branch. Add `upgrade` and `downgrade` together, documenting data-loss limits.
The initial downgrade **deletes all application tables and data**. Do not run it
on your regular database to test migrations. The safe rehearsal is:

```sh
uv run --env-file ../.env --locked pytest --run-db-tests tests/integration/test_migrations.py
```

That test creates a separate empty UUID-named database, checks upgrade → downgrade
→ upgrade plus metadata agreement, closes connections, and drops only its own
database. Model tests use migrations and an outer rollback-only transaction;
even a test's session commit stays isolated inside a savepoint.

Changing JSON preferences/interests requires assigning a new dict/list rather
than mutating one in place. Audit `updated_at` updates automatically through
SQLAlchemy; direct SQL must set it explicitly. Money uses integer minor units
per person in the trip currency (`NULL` unknown; zero known free).

Troubleshooting: missing `DATABASE_URL` fails before a connection; use explicit
`--env-file`. Connection refused usually means a stopped database or incorrect
host port. Missing tables usually means migrations have not been applied.
An unknown revision means code and schema history disagree: sync the branch and
inspect `alembic current`/`history`; do not delete revisions or use `stamp` to
hide the mismatch. A migration lock/statement timeout requires investigating
the lock/workload, not repeated retries or deleting the database.

### Existing quality gates

Run from the backend directory:

```text
uv lock --check
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy app
```

Run database-free tests (no Uvicorn server is needed; PostgreSQL tests are skipped
unless explicitly enabled as described above):

```text
uv run --locked pytest
```

For a focused, verbose run:

```text
uv run --locked pytest tests/test_health.py -v
```

The three tests use FastAPI's in-process `TestClient` to request the registered
`/health` route and assert HTTP 200, the exact `{"status":"ok"}` body, and the
JSON content type. They require no database, credentials, or external network.
pytest configuration finds tests under `tests/` and adds this directory to its
import path so both `pytest` and `python -m pytest` can import `app`.

Local verification: **3 passed** on Windows with Python 3.12.16. The current
Starlette test client emits one deprecation warning about HTTPX usage. It is
not suppressed; review a compatible test-client dependency update separately.

Format changes with `uv run --locked ruff format .`.

## Complete local database workflow — PR #7, Milestone 3

Each developer keeps their own ignored root `.env`. `DATABASE_URL` targets the
regular development database; `TEST_DATABASE_ADMIN_URL` targets the local
`postgres` maintenance database using a role with CREATEDB. Both use the host's
published port. Tests never fall back from the latter to the former.
See [the example](../.env.example) for placeholder URL formats; URL-encode
reserved characters in credentials. No API key or cloud account is required.

From the repository root, start PostgreSQL and install the locked backend:

```sh
docker compose config --quiet
docker compose up -d --wait --wait-timeout 90 db
cd backend
uv sync --frozen --all-groups
```

After confirming locally that `DATABASE_URL` names your intended development
database, apply the schema and verify its revision:

```sh
uv run --env-file ../.env --locked alembic upgrade head
uv run --env-file ../.env --locked alembic current
uv run --env-file ../.env --locked alembic check
```

The current expected revision is `0003 (head)` and no new upgrade operations.
Revision 0003 adds [synthetic planner storage](../docs/adr/0022-itinerary-orchestration.md#m3-storage-decision-2026-12-23).
It preserves existing activity rows and locks. Use the isolated migration
tests for rollback rehearsals: downgrade refuses if any planner run or
synthetic activity exists. Do not remove data to bypass that guard. These
commands finish and return to the prompt. The first upgrade creates application
tables; it does not insert users, trips, or activities. For a safe test of actual
database operations, run:

```sh
uv run --locked pytest
uv run --env-file ../.env --locked pytest --run-db-tests -m database
```

The first command intentionally skips database tests; the second selects them
and uses disposable databases. To run all tests together, omit `-m database`
from the second command. Missing/invalid test admin configuration is an error,
not a reason to use the development URL or remove safety checks.

To start FastAPI (a long-running command), use a separate terminal:

```sh
uv run --env-file ../.env --locked uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

`GET /health` remains liveness only; use the database tests to verify connectivity
and storage. Stop Uvicorn with Ctrl+C. From the repository root, stop PostgreSQL
with `docker compose stop db`; the named volume retains data. See the
[PostgreSQL runbook](../docs/runbooks/local-postgres.md) for port conflicts,
authentication, persistence verification, and volume precautions.

CI runs the same database tests against an independent disposable service;
see [CI details and local reproduction](../docs/CI.md#postgresql-and-migrations).
Before merging, require the hosted `Backend checks` run to pass and walk through
the schema with your teammate. Deployment still requires verified TLS, separate
runtime/migration privileges, backups/restores, and a controlled release process.

## Source layout

- `app/main.py` creates the single FastAPI application object that Uvicorn imports.
- `app/__init__.py` marks the application as a Python package.
- `app/api/health.py` defines the health router, registered in `app/main.py`.
- `app/schemas/health.py` defines the Pydantic response with status restricted to `ok`.
- `pyproject.toml` declares dependencies and development-tool settings.
- `uv.lock` records exact dependency versions for reproducible installs.
- `tests/test_health.py` checks the health endpoint's HTTP response contract.

HTTP routers and response schemas live in `app/api/` and `app/schemas/`.
Add other architecture layers only when
a feature needs them. Run commands from this directory so `app.main` imports
consistently; a build system or `PYTHONPATH` shell changes are unnecessary.

## Troubleshooting

- **`uv` not found:** restart the terminal after installation and check the
  PATH instructions printed by the installer. If uv is already installed on
  Windows, close all VS Code windows and reopen VS Code to refresh its PATH.
  You can also use the executable directly, for example:

  ```powershell
  & "$env:USERPROFILE\.local\bin\uv.exe" run --locked pytest
  ```

  Run that command from `backend`. If the executable is missing, install uv first.
- **Missing Python 3.12:** run `uv python install 3.12` before syncing.
- **Port 8000 already in use:** stop the other process or use `--port 8001`.
- **Cannot import `app`:** check that the current directory is `backend`.
- **Lockfile mismatch:** review the dependency change, run `uv lock`, then
  `uv sync --frozen --all-groups`, and commit both dependency files together.
  Routine startup/check commands use `--locked` to prevent silent lock changes.
