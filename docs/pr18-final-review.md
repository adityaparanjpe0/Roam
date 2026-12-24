# PR #18: Generate, review, and save synthetic itineraries

**Ready for human review.** Verified locally on 2026-12-23 at feature baseline
`fb36c2f` plus the Milestone 15 changes. This is not a merge or deployment.

## Summary

Owners can create a saved trip, generate a synthetic itinerary preview, review
validation notes, explicitly save or replace it, and retrieve it after refresh.
Generation cannot overwrite a saved itinerary. Warnings, cost certainty and
stable activity UUIDs survive saving and retrieval. Milestone 15 extends the
existing isolated Compose smoke and removes obsolete UI copy that said planning
was unavailable.

## Architecture and decisions

Vite proxies same-origin React requests to the synchronous FastAPI modular
monolith. PostgreSQL stores trip metadata, canonical itinerary rows and the
operation ledger. [Generate](../backend/app/services/itinerary_generation.py)
reserves work and snapshots an owned trip in a short transaction. Offline
discovery, typed mock proposal, evidence resolution and deterministic
validation/repair run outside the transaction. Finalization rechecks ownership,
base version and lease before recording a preview, not a saved itinerary.

[Accept](../backend/app/services/itinerary_acceptance.py) checks the stored
proposal, expiry, version, replacement intent, locks and required acknowledgement.
It commits canonical rows, the version increment and the acceptance replay
record atomically. Checking a matching idempotency key before checking the
version lets a client recover a committed response even after the version
increments. A changed payload under the same key conflicts; the UI never
automatically retries. The generation timeouts are 60 seconds cooperative on
the backend, 75 seconds through Vite and 85 seconds in the browser. A browser
timeout does not imply rollback.

## Verification

| Check | Local result |
|---|---|
| Backend | 1,857 pytest tests passed on Python 3.12 with disposable PostgreSQL 18.7 enabled. Ruff lint/format and strict mypy passed. Existing Starlette TestClient deprecation warning. |
| Frontend | 497 Vitest tests in 27 files passed with Node 24.22.3. After the copy-only fix, 93 affected tests, focused ESLint and a final production build passed. Full ESLint and TypeScript passed at the full checkpoint; the final build ran TypeScript again. |
| Compose and migration | Standalone test Compose and smoke configuration validated. Startup without the DB URL failed as expected. Corrected startup reached Alembic head and healthy PostgreSQL, FastAPI and Vite. The canonical response fingerprint matched after recreating all app and database containers on the same disposable volume. |
| HTTP smoke | Real Vite → FastAPI → PostgreSQL with synthetic sessions verified CSRF, creation, typed preview, required acknowledgement, explicit save, both same-key replays, stale generation rejection and unchanged canonical data. |
| Browser | Real headless Chrome through the isolated Compose frontend (not mocked HTTP): create → generate → acknowledge → save → refresh; stable saved data, replacement preview without overwrite, stale regeneration rejection and successful reload. No JavaScript console errors or external requests. |
| Repository | Git whitespace and changed-file checks passed. Test stack cleaned up; development data and configuration were untouched. |

**One local synthetic smoke generation:** 57 ms round-trip through Vite; 6
candidates, 4 selected activities and 3 directed travel legs. The initial
report was `INFEASIBLE`; one bounded repair with 3 shifts produced an
`UNVERIFIED` preview, with 4 unknown costs and 0 external provider requests.
This single fixture sample is not a benchmark or evidence of real model quality.

The full suite also exercised malformed keys, cross-owner denial, version
conflicts, concurrency, preview expiry, blocking violations, failed regeneration
and rollback during acceptance. Fault-injected planner failure and acceptance
rollback were checked in pytest, not staged in Chrome.

To reproduce the isolated HTTP and durability checks, run
`./scripts/verify-compose.sh smoke` from the root. The
[development runbook](runbooks/docker-development.md) covers startup and
database-only verification. The pinned host runtimes are Python 3.12 and
Node 24.22.3; Compose supplies these without host installations. The Chrome
check used a temporary loopback relay and test session created inside the
disposable stack; it is separate from the checked-in HTTP smoke command.

## Security, cost, and migrations

- Existing session, CSRF and owner-filtered lookups protect the API. Client
  input cannot supply authoritative activities or bypass blocking checks.
- The smoke backend requires mock provider modes and rejects configured
  provider credentials. Its Compose network is internal. No live provider or
  OAuth requests were made, and no development volume was used.
- [Alembic revision 0003](../backend/migrations/versions/0003_itinerary_generation.py)
  adds planner-run storage and itinerary metadata. M15 adds no migration.
  Upgrade on disposable PostgreSQL reached head; the migration refuses a
  downgrade that would discard synthetic itinerary data, so code rollback
  does not imply a safe schema downgrade after planning writes.

## Limitations and PR #19 handoff

No live OAuth, real-world venue, hours, route or price accuracy, hosted CI,
production deployment, or load testing was certified here. The verified
itinerary is fictional, and its unknown or estimated costs are not a complete
trip price. Editing, replanning, maps and PDF remain out of scope.

PR #19 starts at [synthetic discovery](../backend/app/services/synthetic_discovery.py),
the provider-neutral Places, Routes and proposal seams in
[ADR 0022](adr/0022-itinerary-orchestration.md#pr-19-required-real-world-integration-roadmap),
and the [evidence resolver](../backend/app/services/synthetic_evidence.py).
Before activation, verify field-level provenance, transfer rights, retention,
attribution and redistribution. Reviewed Wikidata structured facts (proposed
CC0 pilot) and properly licensed first-hand team observations are candidates,
not blanket permissions. Validate real destination/timezone, directional and
fresh travel, local opening windows, and integer cost evidence with certainty
and basis. Preserve the 64 KiB context limit and the existing live guard:
one attempt, no retries, up to 4,096 completion tokens and an 8,000-token
reservation ceiling. Require separate human approval of provider rights,
account limits and zero-cost access before any live pilot.
