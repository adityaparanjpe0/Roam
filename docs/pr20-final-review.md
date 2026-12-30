# PR #20 — Edit and lock saved itinerary activities

**Suggested GitHub title:** feat: edit and lock saved itinerary activities

**Status:** Ready for review on the evidence below. Not merged or deployed.

## Summary

Owners can add, edit, move, remove, lock, and unlock activities on a saved
itinerary without regenerating it. Changes appear only after the server
confirms them. Locks protect commitments; changing or removing a locked stop
requires an explicit unlock. Removing the last stop requires confirmation
and leaves a saved, empty itinerary, distinct from a trip with no itinerary.

## Architecture and API

This extends the existing FastAPI modular monolith and SQLAlchemy transaction
boundary; no new service, dependency, provider or write endpoint for generated
previews. The React editor holds a draft separately from canonical data and
submits one typed command. See [ADR 0024](adr/0024-manual-itinerary-mutations.md).

```mermaid
sequenceDiagram
    participant UI as React editor
    participant API as FastAPI
    participant S as Manual edit service
    participant DB as PostgreSQL
    UI->>API: PATCH /api/v1/trips/{trip_id}/itinerary
    API->>API: Session, trusted origin, CSRF, request shape
    API->>S: Owner + key + versioned command
    S->>DB: Lock owned trip; check receipt, then version
    alt Matching receipt
        DB-->>S: Original applied version and current itinerary
    else New edit
        S->>S: Apply immutable change, protect locks, reconcile evidence, validate
        alt Known conflict or acknowledgement required
            S-->>API: Typed rejection; no itinerary write
        else Valid
            S->>DB: Write rows, metadata, version and compact receipt
            S->>S: Project canonical response before commit
            S->>DB: Commit once, or roll back on failure
        end
    end
    API-->>UI: Confirmed canonical result or safe error
```

- **Request:** session cookie, matching CSRF header/cookie and trusted
  Origin/Referer; one UUID `Idempotency-Key`, positive `base_version`, and
  one of `add_activity`, `edit_activity`, `move_activity`,
  `remove_activity`, or `set_activity_lock`. Dates and times use the trip
  timezone. Edit omission preserves values; null clears optional fields.
- **Response:** `200` and `Cache-Control: no-store`; the envelope contains
  `applied_version`, `replayed`, and the current canonical itinerary. GET
  distinguishes synthetic, reviewed and explicitly marked manual saves.
  Generated preview and acceptance contracts remain separate.
- **Errors:** non-enumerating foreign/missing `404`, auth/CSRF `401/403`,
  version/key/lock `409`, and `422` for known infeasibility or invalid inputs.
  A separate acknowledgement `409` includes the server findings and
  confirmation token. Submit the same command with that token and a **new**
  key. On a lost response retry the **same** key and body; the receipt reports
  the original applied version even if the canonical itinerary is newer.

## Database, validation and provenance

Revision [0005](../backend/migrations/versions/0005_manual_itinerary_storage.py)
extends constraints over existing tables; it does not rewrite rows. The saved
trip retains its original generation reference and uses an explicit edited
metadata marker. Receipt hashes and uniqueness are owner/operation-scoped;
the receipt also names the trip and stores no second itinerary. The parent
lock and version fence serialize edits against generated publication and
acceptance; a stale request never replaces a newer save. Stable stop/day IDs
and server-derived chronological order are preserved. Reject destructive
downgrade when edited data or receipts cannot be represented by 0004; keep
0005 or use a verified compatible backup. Never downgrade shared data to
make tests pass.

A lock protects the full commitment, not position or derived inbound legs.
Reconcile dated hours and directed scoped routes by identity and applicability;
incompatible or missing evidence is unknown, never zero. PATCH does not fetch
provider data or treat legacy unscoped travel and hours verdicts as proof.
Known overlaps, closures, travel/buffer and budget violations block; no repair
runs. Only relevant worsened/new uncertainty asks for manual acknowledgement.
A token is a scoped confirmation fingerprint, not an auth token or bypass.
Cost amount, provenance and basis are separate: a user override preserves
place identity, a replaced identity loses incompatible place evidence, unknown
amount/basis is excluded from the known group subtotal, and explicit zero
remains a known amount. Generated acceptance still blocks when its required
walking evidence is missing.

## Local verification

| Gate | Evidence |
|---|---|
| Offline backend | 2,069 passed, 0 failed, 333 database cases skipped by design; one existing Starlette TestClient deprecation warning |
| PostgreSQL 18.7, isolated Compose | 333 passed, 0 failed, 2,069 non-database cases deselected; one existing Starlette warning |
| Pinned Node 24.22.3 / npm 11.19.1 | 568 Vitest tests passed in 28 files, 0 failed or skipped; TypeScript, ESLint and production build passed |
| Ruff, strict mypy, Alembic and Git | Format/lint and strict app mypy passed; smoke script checked separately; head 0005; whitespace check passed |
| Isolated Compose smoke | Synthetic generation and acceptance followed by manual zero-cost PATCH/replay; identical canonical fingerprint after recreating containers over disposable storage |
| Browser | See the scenario matrix below; current production-built bundle over real loopback HTTP, no browser API stubs |

The DB suite rehearsed fresh installation, representative 0004 rows through
upgrade and compatible downgrade/re-upgrade, guarded downgrade with preservation,
SQLAlchemy schema/check parity, owned foreign keys, and uniqueness. Fault
injection verifies rollback after flush and the absence of partial data or a
success receipt. Both Compose modes use their own disposable resources.

### Scenario matrix

| Scenario | Verification |
|---|---|
| A. Initial save | Chromium + actual React/FastAPI/PostgreSQL: authenticated HTTP trip creation followed by browser generate, warning acknowledgement, acceptance, and refresh. One-day synthetic and two-day fictional reviewed fixtures both passed. |
| B. Editing | Browser add, edit, same-day move and cross-day move; canonical HTTP verified chronology, stable UUID, version and reload. Browser final removal and HTTP removal of other stops; PATCH suite covered all five commands. |
| C. Locks | Browser disabled protected controls. Direct edit, move and remove failed with `LOCKED_ACTIVITY`; unrelated edits preserved the stop and generated replacement acceptance failed. Browser explicitly unlocked and then edited it. |
| D. Empty saves | Never-saved HTTP GET returned 404; browser explicitly removed the final stop, refreshed the empty save and added a new stop. |
| E. Evidence | Browser rejected an attempted insertion below the travel buffer; it accepted scoped uncertainty with a valid acknowledgement at a different time. Offline feasibility and persistence tests checked overlap, date/time, known travel and budget conflicts, cost basis and null/zero, changed-token rejection, cost-only/identity provenance and strict generated acceptance. |
| F. Races and replay | Chrome DevTools dropped one successful response **after** the real PATCH committed; the UI’s same-key retry resolved it and canonical version advanced once. Real stale PATCH failed. PostgreSQL integration covered concurrent tabs, mismatched payload/key, later-version replay and generation/acceptance races. |
| G. Ownership and session | Browser-harness HTTP confirmed guest 401, missing CSRF 403 and foreign GET/PATCH 404. The isolated API suite additionally checked invalid CSRF/origin, expired sessions, unknown/foreign activity UUIDs, malformed requests and protected metadata. |
| H. Rollback | PostgreSQL fault injection verified row, metadata, receipt and version rollback. Rejected API cases leave the prior saved snapshot unchanged. The Compose smoke persisted an edited snapshot across container recreation. |

This checkpoint extended the smoke to cover manual receipts and filled two
PATCH-specific test gaps (expired sessions and foreign activity UUIDs). It did
not change production behavior. One earlier fixture-only reviewed acceptance
returned a generic 503; a complete subsequent browser run and 12 additional
reviewed HTTP accepts passed. The cause was not reproduced. A two-day synthetic
input was rejected in an exploratory run; only the successful one-day synthetic
fixture and the two-day fictional reviewed fixture are claimed here.

### Acceptance 503 follow-up

2026-12-30, base `65e4ff7`. **E — inconclusive.** The earlier report retained
no correlated request ID, sanitized error body, timing or database trace.
There was no spontaneous 503 in this investigation. Two controlled failures
explain why status alone cannot identify the original event. The only runtime
change is a fixed, server-only diagnostic on the existing request-ID log.
See [triage](runbooks/docker-development.md#acceptance-503).

**Trace (line numbers at follow-up).** Under `frontend/src/`,
`features/trip/ItinerarySection.tsx:32` gates acknowledgement;
`features/trip/useItinerary.ts:152,170,210,236` reserves one active operation,
ignores cancelled/stale responses, reconciles the accepted version and retains
the original operation for explicit retry. `api/itineraries.ts:211` posts
base version, generation UUID and acknowledgement with one key and checks
identity/version. No mount effect accepts. Vite's generic API proxy has a
15 s timeout (`frontend/vite.config.ts:49`); the same-origin browser run
bypassed it. A transport failure is not evidence of an application 503.

Under `backend/app/`:

1. `main.py:27` starts without DB access; `api/health.py:10` is liveness.
   The callback-redaction middleware and registered handlers do not convert
   arbitrary failures to 503. `api/sessions.py:103` and `services/sessions.py:17`
   check configuration, session, origin and CSRF in a separate short session
   transaction. Configuration and session storage can independently return 503.
2. `api/itineraries.py:63,234` and `schemas/itineraries.py:59` validate key and
   body. `services/itinerary_acceptance.py:268` locks the owned parent
   (`db/trip_repository.py:14`), checks owner-scoped receipt/hash before
   version, then generation ownership, version, readiness, expiry, persistence,
   schedule, acknowledgement and replacement locks. Foreign resources are
   404; stale or incompatible operations are 409. There is no collaborator
   role or provider dependency on this path.
3. Lines 344–399 build the saved model, flush the receipt, replace days and
   activities (line 227), update metadata/version and mark generation committed
   in one transaction. Exceptions unwind before translation. Context exit
   commits before FastAPI serializes the response; losing it can hide success.
   Lines 400–421 distinguish key collisions from DB/configuration, snapshot
   and validation failures. `db/session.py:15` uses pre-ping, five connections,
   no overflow, 5 s checkout/connect and 3 s lock/10 s statement limits.
   Pre-ping cannot prevent a mid-transaction disconnect.
4. `api/itineraries.py:85,139` maps storage failures to 503 and unexpected
   service errors to 500. Provider 503s at line 169 belong to generation only.
   `api/errors.py:40` logs the request ID and optional label, not exception
   text. Response validation failures are not mapped to storage errors.

**Offline reproduction.** Use the commands below or, from the backend with
an explicit disposable loopback `TEST_DATABASE_ADMIN_URL` targeting `postgres`
and UTC sessions, run `python -m pytest --run-db-tests -m database -q
tests/integration/test_reviewed_acceptance.py`. The tests create and drop
their own scratch databases. For the one-off stress run, use that module's
real-session fixtures, mock profile with two days/six candidates and March
1–2, 2027 fictional trips. Start each case with a fresh migrated DB. Generate,
check missing GET, accept with acknowledgement, replay, try a new key and
foreign session, then compare GET, version, activity IDs and receipt count.
Repeat the existing event-coordinated race ten times per mode. No live access.

| Probe | Before | After |
|---|---|---|
| Independent accepts / identical replays | 50 / 50 HTTP 200 | 50 / 50 HTTP 200 |
| New key stale / foreign | 50 × 409 / 50 × 404 | same |
| Same key / competing previews | 10 × 200+200 / 10 × 200+409 | same |
| Fresh ASGI lifespan and disposed pool immediately after health, profile removed | 5 × 200 | 5 × 200 |
| Hold owned row FOR UPDATE through accept | 503 at 3.082 s | 503 at 3.124 s, ACCEPT_LOCK |
| Hold all five checkouts through authentication | 503 at 5.004 s | 503 at 5.021 s, session storage |
| Chrome double-click, discard first committed response, explicit retry, reload | 200 then 200, one receipt | same |
| Fresh Uvicorn process after health, restart then replay without profile | not run | 5 × 200+200 |

Sequential initial POST ranges: 21.92–225.36 ms before, 21.30–74.79 ms after;
not a performance comparison. Both induced failures left version 1, preview
ready, no receipt or saved itinerary. Releasing the resource and submitting
the same request succeeded once. No duplicate or missing stops observed.
The browser used the built bundle, loopback Uvicorn and real PostgreSQL;
Playwright fetched the actual first response before aborting delivery.
Temporary probes are not part of CI. The checked-in tests separately cover
rollback after delete, recovery, and snapshot error redaction.

Local PostgreSQL 17.0, not the earlier Compose 18.7. Initial non-UTC run
stopped at a model UTC assertion (144 passed, 1 failed); with `PGTZ=UTC`,
334 DB tests passed. Offline backend 2,069 passed, 334 skipped; frontend
568 passed. One new DB case brings the distinct total to 2,971. No Docker
CLI, hosted CI, real OAuth, live providers or historical process logs.

### Screenshots

[M14 desktop editor](screenshots/pr20-m14/desktop-edit.png) ·
[mobile editor](screenshots/pr20-m14/mobile-edit.png) ·
[warning acknowledgement](screenshots/pr20-m14/warning-acknowledgement.png) ·
[conflict recovery](screenshots/pr20-m14/conflict-recovery.png)

M15 uses real HTTP with fictional input, not mocked browser HTTP:
[edited and reloaded](screenshots/pr20-m15/authenticated-edit.png) ·
[locked](screenshots/pr20-m15/authenticated-locked.png) ·
[empty after reload](screenshots/pr20-m15/authenticated-empty.png)

### Reproduction

Use the existing [isolated Docker runbook](runbooks/docker-development.md).
From the repo root:

```sh
bash scripts/verify-compose.sh database
bash scripts/verify-compose.sh smoke
```

From the backend with the locked environment installed:

```sh
uv sync --offline --locked --all-groups --check
uv run --offline --no-sync ruff format --check .
uv run --offline --no-sync ruff check .
uv run --offline --no-sync mypy app scripts/smoke_compose.py
uv run --offline --no-sync alembic heads
uv run --offline --no-sync pytest -q
```

From the frontend on Node 24.22.3 with lockfile-matched dependencies:

```sh
npm run typecheck
npm run lint
npm run test -- --run
npm run build
```

The one-off browser harness followed the [PR #19 procedure](pr19-final-review.md):
serve the current built frontend and FastAPI on one loopback origin, upgrade a
fresh PostgreSQL 18.7 scratch database, and issue synthetic identities via the
existing session service. Populate cookies in an isolated Chrome profile without
printing them. Use synthetic one-day data or the two-day fictional reviewed
fixture from the existing tests. Block application outbound HTTP. Create the
trip through authenticated HTTP, drive the saved-itinerary UI, and inspect
canonical GET before/after refresh. This browser harness is **not** a CI job or
an authentication bypass; the repeatable Compose smoke is HTTP-only.

### Review, limitations and next PRs

- No hosted CI or teammate review was performed in this milestone. The local
  merge base is `cef9013` (PR #19); no fetch, deploy or push. Confirm the
  actual remote base and hosted checks, then walk through the migration,
  owner/CSRF checks, replay, and lock/transaction paths with the teammate.
- Ordinary PATCH has no provider evidence loader. It does not qualify dates,
  travel or opening hours for real venues. No live OAuth, Google, Groq or
  Geoapify, and no additional provider spend. Screen-reader listening was
  not performed. [M14 screenshots](screenshots/pr20-m14/) show offline
  mocked-HTTP visual coverage, including responsive layouts and zoom.
- PR #21 must supply durable, authorized, dated place/route facts with
  provider-neutral IDs and applicability scope. Saved durations alone are
  insufficient; do not widen Google or Geoapify storage/display rights.
- PR #22 should reuse the locked-commitment comparison, version fence and
  atomic writer, but not the manual unknown-evidence exception or the ability
  to unlock on a user's behalf.

### Interview and resume evidence

**Defend these decisions:** (1) lock the owned parent rather than each stop so
generation and editing serialize at one boundary; (2) record compact receipts
rather than duplicate itinerary snapshots; (3) distinguish stable activity
identity from place and cost provenance; (4) separate unknown evidence from
known infeasibility; (5) keep React server-confirmed so ambiguous failures
cannot create an invented saved state.

**Evidence-backed resume claim:** Built and qualified owner-scoped itinerary
editing with activity locks, version fences and idempotent retries across
React, FastAPI and PostgreSQL. The team ran the regression matrix above and
proved persistence across disposable container recreation. Do not describe
fixture visits as real travel data, or local test results as production scale.
