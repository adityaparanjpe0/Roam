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
