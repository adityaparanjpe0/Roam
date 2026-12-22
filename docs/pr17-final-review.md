# PR #17 review: unified Docker development

Local review, 2026-12-21–22. Branch `feat/unified-docker-environment` against
local `main` at `d052ae6`. Milestones 1–5 are committed; Milestone 6 is a
working-tree change for human review. No remote PR, CI or merge status is implied.

## Suggested PR title

Start Roam with one Compose command and verify it on isolated PostgreSQL

## Suggested PR description

### Problem and approach

Starting a database-backed checkout previously required independent Python
and Node installations, launching PostgreSQL, applying migrations and managing
two server terminals. After [one-time setup](runbooks/docker-development.md),
`docker compose up --build` now starts the development stack. Host debugging
remains available.

```mermaid
flowchart LR
    Browser["Browser · 127.0.0.1:5173"] --> Vite
    Vite -->|"relative requests via backend:8000"| API["FastAPI"]
    API -->|"db:5432"| DB[("PostgreSQL 18.7")]
    DB --> Storage[("postgres_data")]
    DB -. "healthy" .-> Job["Alembic"]
    Job -. "exit 0" .-> API
    API -. "healthy" .-> Vite
```

Solid arrows show request and storage paths. Dotted arrows show startup
conditions. The migration job and API share one image, not two builds.
The containers use non-root development servers, locked dependencies and
read-only source mounts. There are no user-facing visual changes.

### Alternatives and tradeoffs

- A manual migration step is easy to miss. Migrating in the reloader couples
  DDL to code edits. The one-shot job uses one transaction and a bounded
  database advisory lock. Raw Alembic invocations do not participate in it.
- The browser cannot resolve Docker DNS names. Vite forwards relative requests
  internally instead of requiring a public API URL or broader CORS rules.
- A whole-project mount can mask Linux dependencies. Narrow mounts and
  allowlisted build contexts avoid this, but new asset types and dependency
  changes may require an allowlist update or rebuild. See [ADR 0021](adr/0021-unified-docker-development.md).

### Security, data and cost

The existing PostgreSQL image, project-scoped volume and mount path remain
unchanged. Normal startup applies pending revisions to the configured local
database. The test runner instead generates temporary credentials and uses
separate projects, storage and network namespaces. It adds no login bypass
to the app. Ports are published only on loopback during development; smoke
tests publish none. OIDC settings go only to the API, and the stack fixes
planning providers to mock mode. Builds need registry/package access but
no new paid services, billing setup or planning API calls.

### Verification

Run the [ordinary checks](runbooks/docker-development.md#ordinary-checks) and
`./scripts/verify-compose.sh` from the repository root. The optional
[benchmark](benchmarks/docker-development.md) is separate. The hosted
workflows have not been changed to run the Compose smoke test.

### Migration, rollback and follow-up

No revision, schema, API contract, package manifest or lockfile changed.
If startup fails, inspect `docker compose ps -a` and the failing service's
sanitized logs. Correct configuration before retrying. For a tooling rollback,
stop the application stack with `docker compose down` **without volume flags**,
return to the previous checkout with the same project identity and follow the
[host workflow](SAVED_TRIPS.md#launch-locally). Do not downgrade the database
or reset credentials to undo container changes. Review any independently
applied schema changes separately. Production packaging and PR #18 itinerary
orchestration are not included.

## Local evidence and review notes

| Milestone | Review focus | Evidence |
|---|---|---|
| 1 · `5b2473c` | [Backend image](../backend/Dockerfile) | Non-root Python 3.12, uv 0.13.8, timezone data, graceful shutdown |
| 2 · `5fc67b7` | [Frontend image](../frontend/Dockerfile), [proxy](../frontend/vite.config.ts) | Node 24.22.3, strict browser port, host and Docker proxy tests, hot updates without polling |
| 3 · `f299940` | [Database runner](../backend/scripts/compose_dev.py) | Encoded credentials, lock timeout, repeat upgrades, unknown revision rejection, rollback on DDL conflicts |
| 4 · `59ae6c1` | [Compose](../docker-compose.yml) | Attached and detached startup, browser connection, both reload paths, blocked startup on bad configuration and recovery |
| 5 · `a4803ca` | [Verification](../scripts/verify-compose.sh) | SCRAM-authenticated disposable database and synthetic session through Vite across stack recreation |
| 6 · local | [Runbook](runbooks/docker-development.md), [timings](benchmarks/docker-development.md) | Reproducible checks, image audit, benchmark and branch review |

Milestones 1–4 observations are recorded in [project memory](memory.md).
Final local checks on Linux amd64 containers:

- Backend: offline uv check, Ruff format/lint and strict mypy on app and scripts
  passed. Default pytest: **1,518 passed**, **141 opt-in skips**. The existing
  Starlette/HTTPX test-client deprecation warning remains.
- Frontend: lint, type checking, **482 tests across 24 files** and production
  asset build passed. This is not a production container build.
- Isolated verifier: **141 PostgreSQL tests passed** separately. The smoke
  stack recovered from a missing URL, reached Alembic head and exercised
  synthetic login sessions, CSRF rejection, trip creation, logout and retrieval
  after database container replacement. The frontend setting and log-marker
  checks passed. This does not demonstrate live OAuth.
- Build audit: added synthetic markers to excluded files in temporary copies
  of the tracked build contexts. Neither exported image archive contained the
  marker across 26 distinct layer tarballs. The browser bundle did not contain
  the marker, Docker proxy target or checked private setting names. These
  checks do not establish the absence of every possible secret.
- Workflow: four launch commands including migrations became one. The median
  of three cached builds was 4.306 s; the median of three prebuilt recreations
  on initialized storage was 28.976 s. These are different measurements.

**Port-conflict finding:** a native loopback listener produced the expected
address-in-use error and remained running. In a separate Docker Desktop probe,
an idle container with a dynamically assigned port and a second container
requesting that port explicitly both reported the same binding. The database
health check passed inside the second container. Host routing in this ambiguous
case was not established. Check published ports and host reachability as
[documented](runbooks/docker-development.md#troubleshooting); do not treat
container health as proof of exclusive port ownership.

## Interview notes

1. **Why not put the API hostname in React?** React runs in the host browser,
   not on the Docker network. Vite resolves `backend` and forwards cookies and
   the original Origin header for the existing CSRF checks.
2. **What prevents two migration jobs from racing?** The runner locks before
   reading the revision and passes the same transaction to Alembic. Another
   runner waits up to three seconds for the lock, then fails rather than racing.
3. **What did a real database test catch?** PostgreSQL initially trusted the
   shared loopback address. A wrong password succeeded. Forcing TCP SCRAM in
   the disposable cluster fixed the setup without weakening the negative test.
4. **Why two storage strategies?** The database suite needs an empty throwaway
   cluster. The smoke test must keep its trip when the DB container disappears,
   then discard the data when the entire check ends.
5. **What does the benchmark show?** The dependency layers were reused on all
   three cached builds. Startup still waits for service health. One uncached
   sample with local base images cannot establish a general speedup or a
   first-install time for another developer.

Evidence-backed résumé example: “Reduced Roam’s database-backed local startup
from four commands to one with Docker Compose and added an isolated workflow
for 141 PostgreSQL tests.” See the [counting method](benchmarks/docker-development.md#workflow-comparison)
and [test setup](runbooks/docker-development.md#isolated-verification).

## Before merge

- [ ] Teammate walks through project/volume identity, migration failures,
  credential boundaries and cleanup. Verify from a second clean checkout.
- [ ] Confirm required hosted frontend/backend checks and branch freshness.
- [ ] If claiming Apple Silicon or Windows support, verify the relevant platform.
  This run tested Intel macOS with Linux amd64 containers only.
- [ ] Keep live Google verification separate from automated smoke checks.
  If explicitly authorized, use the [manual auth checklist](auth-manual-checklist.md).
