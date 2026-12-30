# Roam durable project memory

> Purpose: preserve verified context across developers and AI sessions  
> Last updated: 2026-12-30
> Rule: this file records decisions and evidence; it must not turn plans into facts

## PR #20 acceptance investigation — 2026-12-30 · Codex

[Follow-up evidence](pr20-final-review.md#acceptance-503-follow-up) on
`65e4ff7`: original 503 remains unexplained. Controlled lock and pool failures
recovered without partial saves. Added server-only acceptance diagnostics and
redaction coverage; no contract, timeout, schema or retry decision superseded.
2,069 offline + 334 PostgreSQL 17.0 + 568 frontend tests passed. Repeated
78-case matrix and five additional process restart pairs passed. No paid calls.

## PR #20 M15 — 2026-12-29 · Returning developer with Codex

Based on M14 `bdaa537`. [Final review packet](pr20-final-review.md) records
local qualification. Extended disposable Compose smoke with edited canonical
fingerprint and replay, and PATCH tests with expired-session and foreign-stop
coverage. No production behavior change. Alembic head `0005`.

2,069 offline backend tests passed (333 DB opt-in skips); PostgreSQL 18.7
333 passed (2,069 non-DB deselected); Node 24.22.3 568 frontend tests passed.
Ruff, strict mypy, TypeScript, ESLint, build and Git diff checks passed.
Compose fingerprint matched after container recreation. Real authenticated
Chrome over FastAPI/PostgreSQL passed synthetic/reviewed save and refresh,
add/edit/move, lock protection and unlock, empty refresh/re-add, and a
dropped committed PATCH response recovered by same-key replay.
[Browser screenshots](screenshots/pr20-m15/) use fictional fixture data.
An earlier reviewed accept 503 did not reproduce on the final browser run
or 12 additional offline HTTP accepts. No live OAuth/providers or manual
screen-reader pass. Disposable DB/container resources cleaned up.

Ready for human review; verify hosted CI and current remote base and walk
through schema/authorization/locking with the teammate before merging.
No commit, deployment or follow-on PR work.

## PR #20 M14 — 2026-12-29 · Returning developer with Codex

Based on M13 commit `46d0aac`. Review shows before/proposed detail, local
time and cost basis. Draft fields survive warning review and rejected writes;
changing them discards the old acknowledgement. A stale edit reloads then
requires explicit reapplication; unavailable or newly locked targets cannot be
reapplied, and a removal that becomes final needs fresh confirmation. Ambiguous
writes still retry only the original payload/key. Focus returns to the enabled
trigger or saved-itinerary heading; expired sessions hide data and focus the
sign-in error. Manual budget labels distinguish user-provided from provider-only
costs without changing accounting.

Pinned Node 24.22.3 in the cached, network-isolated image: **568 Vitest tests
passed across 28 files**; typecheck, ESLint, production build and diff check
passed. Offline Chromium mocked-HTTP fixture completed add/edit/move,
lock/unlock, final removal, warning acknowledgement, stale reapplication and
ambiguous same-key retry. Checked focus, Tab/Enter and layout at
320/375/768/1280/1440 CSS px, including 200% browser zoom; date/time input
values were set by the harness. Inspected
[five fixture screenshots](screenshots/pr20-m14/). No manual screen-reader
pass, live OAuth, backend/DB suite, providers or image rebuild.

After approval, **M15 only**: verify the authenticated full-stack edit and
reload on isolated PostgreSQL with offline providers, run final regression
gates, and record the limits of the evidence and outstanding assistive
technology review.

## PR #20 M13 — 2026-12-29 · Returning developer with Codex

Based on M12 commit `a757dac`. The saved itinerary now exposes add, edit,
move, remove and explicit lock/unlock controls. An inline form reviews one
operation at a time; final removal requires confirmation and retains the
empty saved itinerary. Drafts capture the version at form opening. The existing
hook still owns network state, same-key retry, acknowledgement and canonical
reload/reapply; edits do not unmount the trip editor or optimistically rewrite
the timeline. Generated previews are read-only. Known amounts with unknown
basis remain visible and historical reviewed attribution is labeled separately.

Node 24.22.3: 71 focused Vitest tests passed across four files. Typecheck,
ESLint and diff whitespace checks passed. Used a network-isolated cached image
with no rebuild. No live browser visual check, backend/DB suite or provider call.

After approval, **M14 only**: refine error recovery, keyboard/focus and screen
reader behavior, and verify responsive layouts and zoom with offline fixtures.
Leave full-stack qualification to M15.

## PR #20 M12 — 2026-12-29 · Developer 2 with Codex

Started clean on `feat/itinerary-editing-and-locking` at M11 commit `ea37fa0`.
The [itinerary hook](../frontend/src/features/trip/useItinerary.ts) keeps the
operation draft, warning review and retry state separate from the canonical
saved itinerary. Manual writes share the existing request slot with reads,
generation and acceptance. Only a confirmed canonical response updates saved
data and the owning trip version; a late response cannot roll the version back.
Trip/account teardown aborts pending requests under the existing keyed boundary.

An ambiguous write retains the same payload and UUID for explicit retry. A
version conflict preserves the draft and requires canonical reload and explicit
reapplication. Warning review requires an explicit action and a new key, and
changing the draft or its version invalidates the review. A successful receipt
whose snapshot is old confirms the edit without inviting reapplication.
No editor controls, backend changes, or provider/database/Docker calls.

Node 24.22.3: **74 focused Vitest tests passed across four files** (5.52s).
Strict TypeScript checking, ESLint, and Git whitespace checks passed. After
review, **M13 only**: connect the editor and lock actions to these hook methods,
including explicit acknowledgement and final-removal confirmation. Use the
hook's reload/reapply path so recovery does not unmount and discard the draft.

## PR #20 M11 — 2026-12-29 · Developer 2 with Codex

Started clean on `feat/itinerary-editing-and-locking` at M10 commit `dc79a9f`.
The [itinerary client](../frontend/src/api/itineraries.ts) now sends a typed
PATCH for all five operations through the existing same-origin, CSRF, timeout
and cancellation helpers. It projects documented request fields, preserves
omission versus explicit null, and never retries automatically. The caller
owns the key and payload. It reads typed acknowledgement, version and
feasibility details without displaying arbitrary upstream messages.

The [canonical parser](../frontend/src/api/itineraryModels.ts) handles mixed
origins, historical generation provenance, locked UUIDs, user cost overrides
and empty saves. POST generation/acceptance retain their generated-only parsers.
The existing read-only view tolerates manual and empty saves without adding
editing controls. No backend, provider, database, Docker, or environment changes.

Node 24.22.3: **66 focused Vitest tests passed in four files** (4.79s), including
request serialization, replay, typed errors, cancellation and legacy read
regressions. Strict TypeScript checking, ESLint and Git diff whitespace passed.
After review, **M12 only**: add React mutation orchestration for pending state,
server-confirmed state, version synchronization and explicit same-key retries.
Leave editor controls and acknowledgement UI for M13.

## PR #20 M10 — 2026-12-29 · Developer 2 with Codex

Started clean on `feat/itinerary-editing-and-locking` at M9 commit `ba08f70`.
The [manual PATCH route](../backend/app/api/itineraries.py) reuses session,
trusted-origin/CSRF and UUID idempotency-key handling. It delegates to M9 and
returns the original applied version, replay flag and current canonical
itinerary with no-store. Its typed acknowledgement 409 retains the existing
error envelope; known conflicts cannot be acknowledged. No client evidence
input, provider calls, migrations, development DB use, or frontend changes.

Python 3.12.16: **2,069 offline tests passed, 333 database tests skipped**
(34.98s). The fictional reviewed evaluator exited 0. Full Ruff format/lint
passed (230 files), strict mypy passed (107 app files), and Git whitespace
checks passed. Updated the obsolete OpenAPI assertion to require the M3 manual
variant on GET only, while keeping generation and acceptance discriminators strict.
The full disposable PostgreSQL 17.0 suite, with SCRAM password authentication,
passed **333 tests** (278.03s), including the new PATCH lifecycle, authorization
and failure-preservation cases. Both full runs emitted the existing Starlette
TestClient deprecation warning. Both disposable clusters were stopped; the
early trust-mode run's wrong-password check passed on the SCRAM rerun.

After review, **M11 only**: consume the PATCH OpenAPI contract in the typed
frontend client. Validate headers, the canonical itinerary/replay envelope and
typed failures; leave editor state and UI to later checkpoints.

## PR #20 M9 — 2026-12-29 · Developer 2 with Codex

Started on clean `feat/itinerary-editing-and-locking` at M8 commit `e5c249e`.
The [manual writer](../backend/app/services/manual_itinerary_persistence.py)
checks owner-scoped receipts under the parent lock before checking the base
version. It hashes the whole normalized request, including acknowledgement
and final-removal confirmation. A successful attempt commits its receipt and
canonical changes together. A retry returns the originally applied version and
the current canonical itinerary (including a later generated replacement),
without running validation again or storing a schedule snapshot in the receipt.
The existing owner/operation/key unique constraint resolves cross-trip races.
Existing generation completion and acceptance locks and version checks prevent
older operations from overwriting manual changes.

Python 3.12.16: **180 focused offline tests passed** (2.65s). Disposable
PostgreSQL 17.0: **17 integration tests passed** (8.69s) across manual receipts,
rollback and races, and generation/acceptance regressions, with one existing
Starlette TestClient deprecation warning. Ruff formatting/lint passed on
three Python files, strict mypy passed on 107 app files, and Git whitespace
checks passed. The isolated cluster was stopped. No live calls, provider
spend, development DB, schema migration, or frontend/HTTP changes.

After review, **M10 only**: expose authenticated, CSRF-protected PATCH with the
UUID key header, map internal failures to the existing error envelope and
typed acknowledgement details, and verify the response/OpenAPI and offline
owner-scoped HTTP flow.

## PR #20 M8 — 2026-12-29 · Developer 2 with Codex

Started on clean `feat/itinerary-editing-and-locking` at M7 commit `af39733`.
The [manual writer](../backend/app/services/manual_itinerary_persistence.py)
locks the owner-scoped parent, checks the base version, and runs M7 before
writing. It updates activities in place, retains old day IDs (including empty
days), and commits rows, current findings, and the next version once. It uses
the [shared canonical projector](../backend/app/services/itinerary_acceptance.py)
after flush and before commit, so projection failure rolls back the entire edit.
The accepted generation reference and ledger snapshots are unchanged. Current
cost totals come from rows; active evidence comes only from applicable
server-owned, retention-cleared facts, never legacy verdicts or unscoped times.

Python 3.12.16: **156 focused offline tests passed** (2.03s). On a fresh
loopback-only PostgreSQL 17.0 cluster using the repository's disposable
Alembic-migrated fixtures, **41 integration tests passed** (40.27s): six M8 cases
plus mixed-read, synthetic-acceptance and reviewed-acceptance regressions.
The rollback case confirmed a newly inserted day, moved activity, metadata,
and version were visible after flush and all reverted on failure. One existing
Starlette TestClient deprecation warning. The test cluster was stopped; no
development or production database was used. Ruff format/lint (three Python
files), strict mypy (107 app files), and Git whitespace checks passed.

No external calls, provider spend, migrations, frontend, or HTTP changes.
After review, **M9 only**: add the receipt-first ordering under the parent lock,
atomically save successful receipts, and prove retry, stale-tab and competing
generation/acceptance behavior. Leave transport and UI to later checkpoints.

## PR #20 M7 — 2026-12-29 · Developer 2 with Codex

Started from a clean `feat/itinerary-editing-and-locking` at approved M6
commit `e8c6478`. The [manual evaluator](../backend/app/domain/manual_feasibility.py)
uses the existing time, overlap, hours, travel-gap and budget rules on M6's
reconciled evidence. It reports blocking conflicts without repair, preserves
prior locks, and counts one effective cost per stop. User costs contribute to
the fixed subtotal with a separate user subtotal; unknown amounts or missing
bases never imply free activities.

The [offline validation service](../backend/app/services/manual_itinerary_validation.py)
compares the saved and proposed schedules at the same evidence clock. Only
new or worsened travel/hours uncertainty requires acknowledgement. The token
binds owner, trip, base version, command and recomputed findings without using
provisional UUIDs. Known conflicts always block; generated acceptance retains
its strict reviewed-walking-evidence policy.

Existing Python 3.12.16 environment: **320 focused pytest cases passed** (4.43s)
across manual feasibility, evidence, commands, mutation contracts, generated
budget/travel/pipeline regressions and reviewed constraints. Ruff format and
lint passed on all seven touched Python files; strict mypy passed on all 106
app files; Git diff whitespace passed, including untracked additions.
No external calls, provider spend, database, Docker, frontend, or HTTP changes.

After review, **M8 only**: wire this validated proposal into the owner-scoped
transaction and canonical writer; prove atomicity, rollback and correct
canonical reads. Load only applicable authorized historical evidence, otherwise
leave it unknown. Receipts and version/race handling remain M9; no later
milestone has started.

## PR #20 M6 — 2026-12-28 · Developer with Codex

Based on approved M5 commit `4698c03`.
[Manual evidence reconciliation](../backend/app/domain/manual_evidence.py)
projects a proposal against trusted historical facts and an explicit clock.
It retains directed legs only for matching place bindings, mode, date and
departure scope within authorized freshness; missing non-first legs have
null duration. It retains dated hours and overnight anchors for M7 instead
of copying a prior verdict. Identity changes convert generated rows to
user-entered, dropping the candidate binding and incompatible provider
costs; a cost-only override retains place evidence. Original records and
generation history are untouched, and M5 locks are rechecked afterward.

89 focused evidence, M4/M5 command and M3 schema tests passed. Targeted Ruff
format/lint, strict mypy and diff whitespace checks passed. No providers,
database, Docker, HTTP wiring, persistence or full feasibility evaluation.
Legacy saved hours verdicts and unscoped durations alone cannot establish
current applicability: the future storage adapter must supply authorized
dated hours and route scope, or leave evidence unknown.

After approval, **M7 only**: evaluate the reconciled proposal with the
existing deterministic rules. Keep known conflicts blocking, distinguish
unknown facts, and implement mutation-scoped acknowledgement without repair.

## PR #20 M5 — 2026-12-28 · Developer with Codex

Based on approved M4 commit `eeb8be0`. The internal command adapter rejects
direct edits, moves and removal of locked stops with `LOCKED_ACTIVITY`, even
with final-removal confirmation. The independent
[lock invariant](../backend/app/domain/manual_schedule.py) compares each prior
locked UUID, day ID/date and complete activity record after the proposal.
Only an explicit unlock may change that stop's flag; other fields and other
locks stay protected. Position and neighboring activities are not compared.
Repeated lock/unlock retains `NO_CHANGES`. Generated acceptance and HTTP are
unchanged; owner authorization remains the future service/route's duty.

109 focused lock, command and M1 contract tests passed. Targeted Ruff
format/lint, strict mypy and diff whitespace checks passed. No DB, Docker,
provider or full-suite run.

After approval, **M6 only**: reconcile prior evidence against the proposed
schedule, preserving applicable facts and invalidating changed directed
adjacencies or unsupported hours. Keep cost-only user overrides separate from
place identity and recheck locks after evidence transformations. Do not wire
HTTP or persist until the later checkpoints.

## PR #20 M4 — 2026-12-28 · Developer with Codex

Based on approved M3 commit `5eecfe4`. The internal
[manual command adapter](../backend/app/services/manual_itinerary_commands.py)
applies one validated M1 command to an immutable
[working schedule](../backend/app/domain/manual_schedule.py). New activity
and missing-day UUIDs come from the caller. The proposal preserves unaffected
records, keeps empty days, derives ordering from start time and UUID, and
requires confirmation for the final removal. Time checks reuse the
feasibility clock, daily window and duration rules. User cost overrides
preserve the prior activity/candidate binding without claiming evidence is
still applicable. The working schedule has no evidence or feasibility verdict;
keep the pre-edit snapshot separately for later evidence projection.

155 focused command, request and temporal tests passed; Ruff format/lint,
strict mypy (103 app files), and diff whitespace checks passed. No DB, Docker,
provider or full backend suite run.

After approval, **M5 only**: enforce lock preservation around command
application. Require explicit unlock before protected edits, moves or
removals; distinguish protected fields from derived ordering. Keep the
proposal internal pending M6 evidence projection and M7 feasibility.

## PR #20 M3 — 2026-12-28 · Developer with Codex

Based on approved M2 commit `80b04f5`. Canonical GET uses the stored
`manually_edited: true` marker to select `data_mode: manual`; generated
preview, acceptance and replay schemas retain their original variants.
Edited saves expose historical generator details separately from current
findings, preserve locks/IDs and allow empty days or zero day rows. Unknown
incoming travel remains null with an unavailable status; first stops have
no leg. Budget uses current relational rows, separates user-provided cost
from activity origin, and excludes amounts with unknown basis from the known
group subtotal. Candidate/underlying source IDs remain private and untouched.
No application writer, migration, frontend or provider change.

58 focused schema tests passed. Disposable PostgreSQL 18.7: 8 edited GET
cases passed and 22 existing API/acceptance integration cases passed, covering
synthetic/reviewed compatibility and replay. The initial new-case run caught
a fixture updating the generation reference before its paired metadata;
the corrected fixture respects the existing DB constraint. Existing
Starlette TestClient deprecation warning only. Targeted Ruff format/lint,
mypy and diff check passed.

After approval, **M4 only**: implement pure in-memory manual command
application, stable IDs, chronological ordering and final-removal
confirmation. Keep database writes, routes, lock enforcement and evidence
invalidation in their scheduled milestones.

## PR #20 M2 — 2026-12-26 · Developer with Codex

Based on approved M1 commit `2136fd4`.
[0005](../backend/migrations/versions/0005_manual_itinerary_storage.py) adds
manual storage checks without adding tables/columns or rewriting rows.
The canonical marker is `manually_edited: true` within the existing trip
metadata, retaining accepted generation provenance even for an empty save.
Manual ledger rows store only committed receipts with one command
discriminator, no expiry or itinerary snapshot. Existing owner/key,
version and active-generation constraints remain intact.

Provider cost-only override storage is supported using the existing `user`
confidence independently of stop origin. Preserve stable ID, candidate,
source and applicable route/hours evidence; null still means unknown and
zero remains known. Legacy user-entered costs without a basis remain legal;
new known-cost requests have a basis. Do not enable writes before the mixed
reader and mutation service exist. Downgrade to 0004 is safe for compatible
rows and refuses incompatible activity data, edited metadata or receipts.

92 migration/storage tests passed on disposable PostgreSQL 18.7, covering
fresh and legacy upgrade, compatible downgrade/re-upgrade, refusal with
preservation, SQLAlchemy parity and constraints. Temporary DB container
removed; targeted Ruff format/lint, mypy and diff check passed. No full suite,
development DB, endpoint, service or frontend changes.

After approval, **M3 only**: extend canonical reads and saved schemas to
discriminate edited metadata, mixed stop origins, user-provided cost,
unknown incoming travel, and empty versus never-saved itineraries.
Keep synthetic/reviewed legacy payloads and strict generated acceptance.

## PR #20 M1 — 2026-12-26 · Developer with Codex

On `feat/itinerary-editing-and-locking`, based on the PR #19 merge
`cef9013`. M1 implemented five discriminated manual request operations and
typed acknowledgement details only. [ADR 0024](adr/0024-manual-itinerary-mutations.md)
records the approved manual-only acknowledgement, empty itinerary, lock
and cost-override policies. No runtime route, migration, persistence,
frontend or provider change. Focused contract and legacy itinerary tests:
103 passed; targeted Ruff and mypy passed.

Resume at **M2 only after approval**. Follow the [15 checkpoints](pr20-roadmap.md).
Check existing 0004 constraints, extend the edited metadata and receipt
envelopes, and rehearse fresh/prior upgrade and guarded downgrade on
disposable PostgreSQL. Prefer allowing the existing user cost marker on
edited provider-origin stops without dropping place/hours/route evidence.
If that cannot be represented cleanly, record provider cost overrides as
deferred. Keep generated save rules and all provider defaults unchanged.

## PR #19 M17 — 2026-12-26 · Second developer with Codex

[Review packet](pr19-final-review.md) supersedes earlier “start next” notes.
Based on M16 `27b4198`. Fixed strict typing of stored discriminated unions;
added replacement/failure regressions and a fictional reviewed evaluator.
1,903 offline backend, 287 isolated PostgreSQL 18.7 and 525 frontend tests
passed. Pinned Node 24.22.3 resolved local verification; stale image config
explained the initial proxy failures. Compose restart and authenticated
Chrome → FastAPI → PostgreSQL synthetic and fictional reviewed save/reload
passed, including blocked-save UI and 200% zoom checks. No live calls.
Offline engineering review only: M4B/M6B, approved server profile, live
qualification, manual assistive technology review and hosted CI remain open.
No approval to acquire data, spend money, merge or proceed to PR #20.

## PR #19 teammate continuation — 2026-12-25

**Branch:** `feat/real-world-itinerary-generation`. At M15 takeover, the
clean checkout was at handoff commit `173cdea`, matching the locally recorded
origin ref. M14 backend baseline: `88956d5`. No fetch performed.
Goal: owner-only reviewed itinerary generation, validation, explicit atomic
acceptance and historical reload, then frontend integration and qualification
for the Chicago pilot. Local VS Code settings are unrelated.

| Checkpoint | Status and evidence |
|---|---|
| 1–3 | Complete: architecture and rights decisions, reviewed-source contracts, offline destination resolver. Chicago identity resolves; its planning bounds are not approved. |
| 4A / 4B | 4A complete: deterministic catalog import and revalidation. 4B blocked: Wikidata attempts returned zero rows; no approved bounds, manifest or catalog. |
| 5 | Complete on fictional fixtures: bounded deterministic ranking and reviewed discovery. Chicago evaluation pending. |
| 6A / 6B | 6A complete: offline directed walking lookup with freshness and grants. 6B partial: OSRM preprocessing and coverage tests pass on fictional matrices; real acquisition and coverage blocked. |
| 7–8 | Complete on fictional fixtures: shared reviewed feasibility and bounded repair; temporal, hours, budget and acknowledgement regressions. |
| 9–10 | Complete offline: rights-aware compact v3 and guarded Groq dispatch via mocked HTTP. Live qualification unverified. |
| 11–12 | Complete: review provenance storage, reviewed preview/saved OpenAPI variants and shared save policy; legacy synthetic responses unchanged. |
| 13A / 13B | Both complete on fixtures: reviewed pipeline, then authenticated preview storage/replay, lease and version fencing, and metrics verified against disposable PostgreSQL. |
| 14 | Complete on fixtures: atomic reviewed acceptance, canonical retrieval, same-key replay and rollback after deletes. No migration added. |

**Architecture.** Follow [ADR 0023](adr/0023-real-world-generation.md),
[rights policy](provider-rights.md) and [DESIGN](DESIGN.md). Keep one
synchronous modular monolith. Short admission and finalization transactions
surround planning outside SQL. Lock the owned trip before accepting; check
version, expiry, replacement intent, locks and acknowledgement. Same-key
replay precedes version checks and returns the original result. Missing travel
and hard violations cannot be waived. Canonical reads use owned relational
rows and historical metadata, never current catalogs or provider calls.
New reviewed previews carry a private persistence attestation; older reviewed
previews can replay but must be regenerated before saving.

**Data and inference.** Zero approved Chicago candidates; neither production
catalog nor route table exists. Real route coverage is not measurable.
See [catalog acquisition](data/chicago-provenance.md) and [routing](data/chicago-routing.md).
Approve bounds and reviewed, permitted source records first; then clear
OSM attribution/ODbL obligations, pin the extract and local OSRM foot build,
review entrances/snaps and directed paths, and measure actual three-day
coverage. The fictional routing fixture proved 5/30 possible and 3/3 required
legs, not Chicago coverage. Any substantial tooling/download needs separate
approval. Synthetic/mock is default; reviewed/mock uses trusted server-side
profile configuration. Reviewed/Groq requires explicit development opt-in,
approved credentials, pinned gpt-oss-20b, cleared fields and available quota;
CI denies live use. See [proposal runbook](runbooks/itinerary-proposals.md).
M9 fictional v2 → v3 sizes for 1/3/5/14 days: 3,790→2,521 / 6,422→3,251 /
9,087→3,352 / 14,898→3,392 UTF-8 bytes, retaining 6/18/19/17 candidates.
Three days retained all 18, a 49.4% reduction, reserving 7,859/8,000 units.
These are not measured model tokens. Drop only a ranked suffix; reject
omitted IDs and fail closed if mandatory constraints cannot fit.

**M15 contract.** Under `/api/v1/trips/{trip_id}`: POST `/generate` takes
`base_version` and optional `replace_existing`; POST `/itinerary/accept`
takes `base_version`, `generation_id` and optional `acknowledge_warnings`;
GET `/itinerary` returns the canonical save. All require an authenticated
session and owner scope; both POSTs require matching CSRF cookie/header
(`X-CSRF-Token`), trusted origin and one UUID `Idempotency-Key`. Retry an
unchanged operation with the same key; use a new key when intent changes.
OpenAPI discriminates by `data_mode`: synthetic/mock (legacy shape), or
reviewed/mock and reviewed/live Groq. Preview has `expires_at`; saved has
`saved_at`. Preserve nullable costs (zero is known), travel classification,
hours uncertainty, attribution, evidence timestamps and server eligibility.
Historical evidence dates are not a current availability guarantee.
Map typed conflicts and capacity/upstream failures without treating a blocked
preview as acceptable.

**Verification and commands.** Alembic head `0004` (parent `0003`).
M14: 100 focused offline and 111 isolated PostgreSQL 17 UTC tests passed,
including concurrent acceptance and rollback after deleting old days;
targeted Ruff, mypy and diff checks passed. M13B: 148 offline and 130 isolated
PostgreSQL tests passed. Temporary clusters were removed. Full suites,
PostgreSQL 18.7 Compose qualification, browser review and live provider tests
were not run at the latest checkpoints. Start from the root with
`docker compose up --build` after documented setup, or `docker compose up -d`
with existing images. See [Docker runbook](runbooks/docker-development.md).
From frontend run `npm run test -- --run src/api/itineraries.test.ts` and
`npm run typecheck`; for isolated DB checks use the root
`./scripts/verify-compose.sh database` in the documented shell. Never point
migration or destructive tests at the development database.

**M15 takeover — 2026-12-25 · Owner: second developer with Codex assistance.**
Implemented in the working tree, pending review:
[frontend API models](../frontend/src/api/itineraryModels.ts),
[client](../frontend/src/api/itineraries.ts) and
[tests](../frontend/src/api/itineraries.test.ts) now cover the synthetic and
reviewed wire variants. Reviewed mock and Groq metadata are validated as
distinct combinations; Groq is fixture-only here. Parsing preserves attribution,
evidence dates, walking classifications, nullable costs and server save policy.
The client maps documented planning errors without changing auth, CSRF,
idempotency, cancellation, timeouts or retry behavior.

TypeScript build-mode typecheck, targeted ESLint and direct offline
parser/transport smoke passed. Follow-up validation rejects reviewed responses
whose warning coverage, hours evidence or acknowledgement flags disagree.
The initial Electron-based Vitest attempt could not load Rolldown; standalone
Homebrew Node 24.6.0 ran the API, hook and itinerary section suites successfully
(38 tests across 3 files). That runtime is below the declared Node minimum;
the Vitest run does not qualify the declared runtime. No backend suites,
Docker rebuild, database operations or live provider calls in M15.

**Start next after review:** rerun the focused M15 Vitest suite on the declared
Node version as part of normal verification. Begin M16 in
[ItinerarySection](../frontend/src/features/trip/ItinerarySection.tsx) and
[ItineraryPlan](../frontend/src/features/trip/ItineraryPlan.tsx): expose
reviewed provenance, freshness, warnings and accessible acceptance/recovery
without changing eligibility. M17 runs isolated Compose/browser
qualification and documents evidence; qualify a bounded live smoke only
after data, rights, free-only account and separate authorization are confirmed.
Follow the [roadmap](pr19-roadmap.md). One milestone at a time; $0 additional
spend, offline defaults, no unapproved live calls or new infrastructure.

### M16 UI continuation — 2026-12-25

Owner: second developer with Codex assistance. M16 is implemented in the
working tree on `feat/real-world-itinerary-generation`, based on M15 commit
`07d4fe8`. The existing preview and saved timeline now distinguishes reviewed
places from synthetic data and demo inference from live Groq metadata.
Attribution, source observations, walking classifications, historical
freshness, availability uncertainty and group/per-person costs are displayed
without new requests. Reviewed totals preserve unknown versus confirmed zero
and do not imply budget headroom. Actual backend budget rejections have
separate confirmed and estimated messages.

The existing hook still owns async state, cancellation and same-key recovery;
day selection and acknowledgement stay local to the plan and review form.
Only a confirmed response announces a save. Ineligible, expired and locally
stale previews remain readable without a save action. Server authorization
and acceptance contracts are unchanged. Attribution is plain React text, not
HTML or links; no browser provider configuration was added.

Evidence: 63 focused API, hook, itinerary-section and trip-detail tests passed;
typecheck, frontend ESLint, production build and diff check passed. Local
standalone Node 24.6.0/npm 11.5.1 is below the declared Node minimum
(`>=24.22.3 <25`); qualification on supported standalone Node is outstanding.
An offline Chromium fixture passed preview/save focus, day switching,
acknowledgement and overflow checks at 320, 375, 768 and 1280 CSS pixels;
320 and 1280 screenshots were inspected. Actual 200% browser zoom and
screen-reader behavior were not manually verified.

**M17 after M16 review:** use the [roadmap](pr19-roadmap.md) and isolated
[Docker runbook](runbooks/docker-development.md) to qualify the complete offline
authenticated flow, including reload and recovery, on supported runtimes.
No backend, DB, Docker or live provider work was done in M16. Chicago catalog
and walking coverage remain blocked; live Groq remains unverified. Keep
offline defaults and `$0` additional spend. Only run a bounded live smoke
after the data, rights and free-only account gates and separate authorization.

## 1. Current snapshot

### Verified facts

- 2026-12-25 · PR #19 M14 · Owner: user with Codex assistance. Reviewed
  [acceptance and canonical reads](../backend/app/services/itinerary_acceptance.py)
  now use the M11 schema and existing owner lock, replay and rollback path.
  Only newly attested reviewed previews can be saved; historical evidence
  dates live in bounded metadata. Same-key replay returns the original save.
  100 offline and 111 disposable PostgreSQL 17 UTC tests passed, including
  competing accepts and a failure after the old days were deleted. Cluster
  removed; Ruff/mypy passed; no provider calls. M4B/M6B and live qualification
  remain pending. M15 can consume the [saved union](DESIGN.md); not started.

- 2026-12-25 · PR #19 M13B · Owner: user with Codex assistance. The
  [authenticated generation lifecycle](../backend/app/services/itinerary_generation.py)
  supports server-selected reviewed previews, with synthetic/mock default.
  Original hashes retained; replay precedes profile selection. Evidence expiry
  caps the preview and the lease/version fence guards finalization. See
  [M13B lifecycle](DESIGN.md) for metrics and recovery. 148 focused offline
  tests and 130 disposable PostgreSQL 17 UTC tests passed, including concurrent
  requests, rollback, owner isolation and replay after configuration changes.
  Temporary cluster removed; Ruff and targeted mypy passed. No live calls.
  M4B/M6B data and live qualification remain pending. M14 must implement
  reviewed acceptance and canonical reads; reviewed saves currently return 409.

- 2026-12-25 · PR #19 M13A · Owner: user with Codex assistance. The existing
  [planning stage](../backend/app/services/itinerary_generation.py) accepts a
  server-owned reviewed profile, defaulting to mock; Groq still requires M10
  approval. V3 IDs bound evidence; M12 handles one review/repair and projection.
  [Fictional demo](../backend/tests/test_itinerary_generation.py): 18/18 rows,
  3,232 bytes, 9 stops, 6/6 directed legs, no shift, UNVERIFIED with required
  acknowledgement. 110 focused offline tests and targeted Ruff/mypy passed.
  No live calls or Chicago qualification (M4B/M6B blocked). M13B: select the
  profile after admission, pin versions, verify fences/transactions, preserve
  evidence-capped expiry on finalization and replay, and test metrics/API on
  disposable PostgreSQL. Public generation still uses synthetic planning.

- 2026-12-25 · PR #19 M12 · Owner: user with Codex assistance. Added reviewed
  preview/saved wire variants and display-cleared preview projection. Local
  OpenAPI discriminates on data_mode; legacy synthetic JSON and stored previews
  retain their prior shape. Shared the existing save policy: travel gaps stay
  non-waivable and only permitted uncertainty asks for acknowledgement.
  Capture evidence freshness and cap preview expiry; keep source refs private.
  112 focused offline tests plus targeted Ruff/mypy passed. M11 storage is
  present; Chicago data and coordinator/reviewed persistence are not active.
  Next after approval: M13 coordinator, preserving replay and freshness gates.

- 2026-12-25 · PR #19 M11 · Owner: user with Codex assistance. [0004](../backend/migrations/versions/0004_reviewed_itinerary_sources.py)
  extends activity, run and accepted-trip checks for reviewed/mock and
  reviewed/live Groq; see [storage and rollback](DESIGN.md). No wire or
  acceptance changes. Downgrade refuses reviewed rows before DDL.
  114 targeted tests passed on a disposable loopback-only PostgreSQL 17.0
  UTC cluster (removed; Docker unavailable), including 0003 preservation,
  rollback refusal and model CHECK parity. Ruff and targeted mypy passed;
  0004 is the sole head. Next after approval: M12 preview contracts.
  Chicago data, routing and live qualification remain pending.

- 2026-12-24 · PR #19 M10 · Owner: user with Codex assistance. Added
  [controlled reviewed Groq dispatch](../backend/app/services/itinerary_proposals.py)
  behind development-only server opt-in and CI denial. Rebuilds rights-checked
  v3, reserves once using the shared guard, and validates returned IDs against
  the actual transmitted subset. No retry or fallback. M9 fixture remeasured:
  all 18 three-day candidates at 3,251 bytes / 7,859 reserved units; largest
  tested useful shortlist 19. 76 focused mocked/offline tests passed; zero
  live requests. See [activation and limits](runbooks/itinerary-proposals.md)
  for process-local caveats. No approved Chicago data or live qualification;
  no coordinator integration or M11 changes.

- 2026-12-24 · PR #19 M9 · Owner: user with Codex assistance. Added
  [offline reviewed projection](../backend/app/services/proposal_context.py)
  and [v3 prompt](../backend/app/prompts/itinerary_proposal_v3.txt); synthetic
  v2 and provider dispatch are unchanged. Recheck pinned provenance and
  inference grants; omit labels/coordinates and uncleared optional facts.
  Fail on unstructured constraints rather than silently dropping them. Only
  the longest fitting ranked prefix is referenceable by the response.
  Fictional 1/3/5/14-day input bytes: 3,790/6,422/9,087/14,898 v2 versus
  2,521/3,251/3,352/3,392 v3, retaining 6/18/19/17 candidates. Three days
  reserve 7,859 of 8,000 units with all 18 candidates. 50 focused offline
  tests passed; no actual model tokens measured. Chicago data and live
  qualification remain pending. M10 not started.

- 2026-12-24 · PR #19 M8 · Owner: user with Codex assistance. Added
  [reviewed-constraint regressions](../backend/tests/test_reviewed_constraints.py)
  for dated and overnight hours, DST, exact minor-unit budgets and the
  existing save-policy gate. No validator gap found; no production code
  changed. 251 focused offline tests and targeted Ruff/mypy passed.
  The mixed-cost fixture proves a $345 known subtotal, not full affordability.
  Hard closure and budget violations and missing travel remain non-waivable;
  permitted uncertainty still requires acknowledgement. Chicago data and
  routing remain unapproved. M9 not started.

- 2026-12-24 · PR #19 M7 · Owner: user with Codex assistance. Added the
  [reviewed evidence boundary](../backend/app/services/reviewed_evidence.py)
  over M5 discovery and M6A directed lookup. Recheck trip, catalog, grants,
  freshness and references before shared validation/repair. Synthetic v1
  wire inputs remain unchanged. Missing travel stays non-waivable; a fixture
  with a 300 s leg and 900 s buffer passed at a 1,200 s gap. 332 focused tests
  and targeted Ruff/mypy passed. No coordinator activation or live calls.
  M4B/M6B still lack approved Chicago data; real verification is pending.
  Next after approval: M8 hours and budget edge cases.

- 2026-12-24 · PR #19 M6B · Owner: user with Codex assistance. **Blocked**:
  zero approved Chicago candidates; no geographic download or real routes.
  Added [offline OSRM table preprocessing](../backend/scripts/import_reviewed_routes.py)
  and [reproduction/approval steps](data/chicago-routing.md). Fictional
  fixture: 5/30 directed legs, 3/3 required daily legs; not a real-world
  measurement. 50 focused tests and targeted Ruff/mypy passed. Resume M6B
  after M4B, rights/QA review and separate approval of substantial tooling
  and extract acquisition. No production artifact or M7 integration.

- 2026-12-24 · PR #19 M6A · Owner: user with Codex assistance. Added
  [offline directed walking lookup](../backend/app/providers/reviewed_routes.py)
  and [fictional fixtures](../backend/tests/test_reviewed_routes.py). Pin the
  artifact digest separately from catalog identity/version/fingerprint and
  walking-leg grants. Coverage reports available, missing, stale and invalid
  keys; no inference, reverse synthesis, segment composition or buffer added.
  36 focused tests passed; targeted Ruff and mypy passed. Chicago still has
  zero approved candidates. M6B needs M4B coverage and catalog, cleared OSM
  rights, pinned extract/OSRM foot build, independent path checks, freshness
  decisions and directed coverage measurements. No real routes acquired.

- 2026-12-24 · PR #19 M5 · Owner: user with Codex assistance. Added
  [weighted greedy ranking](../backend/app/domain/candidate_ranking.py) and
  [offline reviewed discovery](../backend/app/services/reviewed_discovery.py).
  The loader gates provenance, coverage, permissions and freshness; ranking
  rejects single-visit budget overruns and fully evidenced non-fitting hours.
  Weights (interest/proximity/diversity/budget/availability/completeness) are
  35/20/15/15/10/5. Stable source identities break ties. Nearest selected
  straight-line proximity is a soft preference, not route evidence. Keep
  min(6 × days, 56), with at least one eligible candidate per trip day by count.
  38 focused tests and targeted Ruff/mypy passed. Fictional preference profiles
  led with the Free Museum (62.50) vs Cafe (45.00). Chicago M4B remains blocked;
  real-data evaluation is pending. No coordinator changes or live calls.
  M6 is not started; see its coverage and licensing gates in the ADR.

- 2026-12-24 · PR #19 M4B · Owner: user with Codex assistance. **Blocked**:
  the [bounded Wikidata query and fallback](data/chicago-provenance.md) are
  recorded. Sandbox connection failed; one out-of-sandbox attempt timed out
  without a response. No rows acquired, accepted or rejected; no catalog.
  Chicago coverage and fresh field clearances are still unapproved. The
  importer rejects both Chicago dry run and publication with fixture-only
  coverage; 96 focused tests and targeted Ruff/mypy passed. Resume M4B with
  a usable export, reviewed rectangle and trusted grants. M5 not started.

- 2026-12-24 · PR #19 M4A · Owner: user with Codex assistance. Implemented
  [offline catalog import and reload](runbooks/reviewed-place-import.md).
  Separate trusted manifests pin normalized input values and field grants.
  The CLI reports errors and duplicate counts, produces deterministic bytes,
  and publishes new files without overwriting existing snapshots.
  95 focused tests passed; targeted Ruff and mypy passed. No live calls,
  Chicago rows, coverage clearance or runtime generation changes. Next after
  approval: M4B from the runbook; obtain the reviewed Chicago boundary and
  permitted source export before publishing a pilot catalog.

- 2026-12-24 · PR #19 M3 · Owner: user with Codex assistance. Added an offline
  [reviewed registry](../backend/app/providers/reviewed_destinations.py) and
  [resolver](../backend/app/services/destination_resolution.py). Chicago
  (`chicago-us-il`) resolves by explicit alias and exact `America/Chicago`
  timezone. Cross-record alias conflicts stay ambiguous; duplicate IDs are
  invalid. Snapshot opt-in does not change trip creation or synthetic discovery.
  Chicago has no approved coverage bounds or coverage provenance; a geography
  operation requires both coverage and a fresh, server-owned planning grant.
  Focused resolver/snapshot tests: 45 passed; targeted Ruff checks passed.
  Next after approval: [M4 offline import](pr19-roadmap.md); obtain and review
  Chicago boundary evidence rather than inferring it from the identity record.

- 2026-12-24 · PR #19 M2 · Owner: user with Codex assistance. Added
  [reviewed-source domain](../backend/app/domain/reviewed_sources.py) and
  [strict inputs](../backend/app/schemas/reviewed_sources.py) without changing
  synthetic v1 or wiring runtime generation. Server-owned grants are scoped
  to an exact provenance record, field and use; parsing does not grant access.
  Explicit UTC freshness is checked for new use; permitted historical reads
  retain stale evidence without qualifying it for planning. Zero, estimated
  and unknown costs remain distinct. Focused reviewed, proposal and feasibility
  contract checks: 122 passed; targeted Ruff and mypy passed.
  No evidence TTL or actual field clearance has been assigned. Apply the
  [rights gates](provider-rights.md) when reviewing real sources. Next after
  approval: [M3 destination resolution](pr19-roadmap.md).

- 2026-12-24 · PR #19 M1 · Owner: user with Codex assistance. Approved
  [ADR 0023 direction](adr/0023-real-world-generation.md) refines ADR 0022's
  pilot: Chicago first, offline imports, proposed local pedestrian precompute
  subject to [rights and quality review](provider-rights.md). Docs only.
  Offline v2 synthetic 3-day/18-candidate probe: 6,412 prepared bytes vs
  3,392 available; compact projection 3,086 before new instructions.
  No live calls or runtime changes. Next after approval: [M2](pr19-roadmap.md),
  reviewed-source contracts only. Route clearance, real coverage, final prompt
  fit and free-account qualification remain open.

- 2026-12-23 PR #18 Milestone 15, owner: user with Codex assistance. M14 is
  committed as `fb36c2f`. The [extended Compose smoke](../backend/scripts/smoke_compose.py)
  verified generation, warning acknowledgement, acceptance, replay, and an
  identical canonical fingerprint across full container recreation on a
  disposable PostgreSQL volume. Real Chrome completed the flow with synthetic
  auth and verified refresh, replacement preview and stale-version recovery.
  Removed obsolete trip-flow copy; no migration or production auth changes.
- Final local gates: 1,857 backend tests with PostgreSQL 18.7; 497 frontend
  tests on Node 24.22.3, plus 93 affected tests and a fresh build after the copy
  fix. Ruff, strict mypy, TypeScript, ESLint and Compose config passed.
  [Review packet](pr18-final-review.md) records the 57 ms single synthetic run,
  verification boundaries and PR #19 rights gates. M15 committed as `bad395d`;
  PR #18 merged at `5bb2663`. No live providers or real OAuth used in M15.

- 2026-12-23 PR #18 Milestone 14, owner: user with Codex assistance. M13 is
  committed as `48e8721`. The authenticated trip details page now mounts the
  [itinerary review UI](../frontend/src/features/trip/ItinerarySection.tsx) and
  [timeline](../frontend/src/features/trip/ItineraryPlan.tsx). Preview and saved
  views stay separate; replacement is explicit, acknowledgement cannot unblock
  an ineligible preview, and ambiguous retries reuse the original operation.
  Timelines use the trip timezone; group budget totals retain estimated and
  unknown costs. Synthetic labeling and warnings remain visible after saving.
- M14 verification on Node 24.22.3: 30 focused itinerary/route tests and 25
  focused route regressions passed; the full frontend suite passed all 497
  tests in 27 files. TypeScript, ESLint, production build and Git whitespace
  checks passed. Mock-only Chrome verification covered empty, multi-day
  preview, warnings, accepted-after-refresh and recovery views at 375, 768
  and 1440 CSS px, plus overflow checks at 320 and 720 CSS px (2× density).
  Keyboard generation, day navigation, acknowledgement and save worked with
  no JavaScript console errors or non-local requests. No backend changes or
  backend regression rerun.

- 2026-12-23 PR #18 Milestone 13, owner: user with Codex assistance. M12 is
  committed as `4386cf3`. The [typed itinerary client](../frontend/src/api/itineraries.ts)
  validates preview/saved payloads at runtime and uses an 85-second generation
  timeout; ordinary requests retain 10 seconds. The [local lifecycle hook](../frontend/src/features/trip/useItinerary.ts)
  separates saved and preview data, preserves the original key/body for
  explicit retries after ambiguous failures, and synchronizes the saved trip
  version through the existing metadata hook. It is ready for M14 UI wiring.
- M13 verification: 135 focused Vitest cases passed (including the shared trip
  transport regressions); all 10 itinerary cases passed again after final
  client adjustments. TypeScript, ESLint and Git whitespace checks passed
  using cached Node 24.22.3. No live requests, dependencies or backend changes;
  full frontend regression and browser verification remain M14 work.

- 2026-12-23 PR #18 Milestone 12, owner: user with Codex assistance. M11 is
  committed as `bd7bf4f`. M12 wires the
  [authenticated itinerary routes](../backend/app/api/itineraries.py) to the
  existing generation, acceptance and canonical read services. Both POSTs
  use CSRF and one UUID idempotency header. The Vite generation timeout is
  75 seconds for the existing 60-second budget; other API traffic keeps 15
  seconds. No provider, persistence, or frontend client changes.
- M12 verification: 12 [focused API tests](../backend/tests/integration/test_itinerary_api.py)
  passed; the full backend checkpoint passed all 1,857 tests with the
  database suite enabled on disposable PostgreSQL 18.7. Ruff lint/format,
  strict mypy, six Vite proxy tests, frontend typecheck/lint and Git
  whitespace checks passed. Frontend checks used installed Node 24.6.0,
  below the declared minimum. No live provider calls.

- 2026-12-23 PR #18 Milestone 11, owner: user with Codex assistance. M10 is
  committed as `b6f9448`; M11 is uncommitted on `feat/itinerary-orchestration`.
  [Acceptance](../backend/app/services/itinerary_acceptance.py) locks the owned
  trip, replays the acceptance key before version checks, and commits days,
  activities, metadata, version, generation pointer and the acceptance replay
  together. Current saved reads use canonical rows in one ordered projection,
  not the historical replay. No REST, frontend, provider or migration changes.
- 116 focused tests passed on disposable PostgreSQL 17.0, including 17 new
  [M11 cases](../backend/tests/integration/test_itinerary_acceptance.py) for
  replay, independent-session races, authorization, and rollback. Ruff and
  targeted mypy passed. Temporary cluster removed; no live calls.

- 2026-12-23 PR #18 Milestone 10, owner: user with Codex assistance. M9 is
  committed as `d9b30cc`; M10 is uncommitted on `feat/itinerary-orchestration`.
  [Generation](../backend/app/services/itinerary_generation.py) runs offline
  between admission and an owner/version/lease-checked ledger write. Stored
  previews include a private candidate mapping, 30-minute acceptance expiry
  and separate sanitized metrics. One-minute cooperative budget; no retries.
  The food fixture exercises an eligible preview requiring acknowledgement.
  No acceptance, canonical writes, migration, endpoint, or frontend changes.
- 133 focused tests passed on disposable PostgreSQL 17.0, including 13 new
  [generation cases](../backend/tests/integration/test_itinerary_generation.py).
  Mock proposal and route calls held no checked-out connection. Ruff format,
  lint and mypy passed on seven files. Temporary cluster removed; no live calls.

- 2026-12-23 PR #18 Milestone 9, owner: user with Codex assistance. M8 is
  committed as `57026d5`; M9 is uncommitted on `feat/itinerary-orchestration`.
  [Synthetic review](../backend/app/services/synthetic_review.py) calls the
  PR #16 repair entry point once and applies ADR 0022 to the delivered schedule
  and final report. Original and attempted changes remain available for review.
  Missing required travel blocks saving; only permitted warning gaps require
  acknowledgement. The default four-stop culture fixture can fail repair when
  a required shift lacks opening hours; the checkpoint also verifies successful
  bounded repairs with actual synthetic evidence. No production coordinator,
  provider refetch, acknowledgement recording, or persistence.
- 746 focused M5–M9, PR #15/16, itinerary contract and mock routing tests passed
  (15 new M9 cases). Ruff and targeted mypy passed. The M9 checkpoint blocks
  HTTP and database transactions.

- 2026-12-23 PR #18 Milestone 8, owner: user with Codex assistance. M7 is
  committed as `9b2f0ce`; M8 is uncommitted on `feat/itinerary-orchestration`.
  [Evidence resolution](../backend/app/services/synthetic_evidence.py) checks
  proposal/shortlist references against the fictional catalog, attaches
  authored local hours and USD cost facts, and resolves only unique directed
  same-day adjacent legs through the mock router. Missing facts stay unknown.
  Output fits PR #16 input; validation, repair and orchestration are not wired.
- 109 focused tests passed (11 M8 cases and routing, discovery, proposal and
  feasibility-contract regressions). M8 tests block HTTP and database
  transactions. Ruff and targeted mypy passed.

- 2026-12-23 PR #18 Milestone 7, owner: user with Codex assistance. M6 is
  committed as `555e349`; M7 is uncommitted on `feat/itinerary-orchestration`.
  [Synthetic proposals](../backend/app/services/synthetic_proposals.py) reuse
  PR #15 validation with the detached snapshot and discovery context. The
  opt-in offline fixture proposes up to four distinct stops per day; PR #15's
  default mock remains one stop. Policy and private lookup stay outside
  model input. The result is `not_checked`; no routes, evidence resolution,
  feasibility evaluation, persistence, or live access.
- 101 focused tests passed (12 M7 cases plus discovery, snapshot, and PR #15
  regressions). The M7 suite blocks HTTP and DB transactions. Ruff and
  targeted mypy passed.

- 2026-12-23 PR #18 Milestone 6, owner: user with Codex assistance. M5 is
  committed as `5aa3947`; M6 is uncommitted on `feat/itinerary-orchestration`.
  [Offline discovery](../backend/app/services/synthetic_discovery.py) ranks
  56 fictional activities across all eight interests, deduplicates by fixture
  key, and applies the per-trip cap and existing proposal context byte limit.
  The private lookup carries synthetic location IDs; costs and hours remain
  unknown. 62 focused tests passed (19 discovery cases plus snapshot and
  proposal contract/preparation tests). Ruff format/lint and targeted mypy
  passed. No DB, live providers, or Milestone 7 orchestration.

- 2026-12-23 PR #18 Milestone 5, owner: user with Codex assistance. M4 is
  committed as `6593a2d`; M5 is uncommitted on `feat/itinerary-orchestration`.
  [Generation snapshots](../backend/app/services/generation_snapshot.py) capture
  validated planning inputs under the existing trip lock, then expose detached
  preferences and a separate v1 scheduling policy. Unknown budgets stay null;
  uncontracted preference JSON and provider IDs are not projected. No candidate
  discovery, API, schema, or provider changes.
- 128 focused tests passed on disposable loopback PostgreSQL 17.0, including
  snapshot/contract checks and admission rollback and version regressions.
  Ruff and targeted mypy checks passed. The temporary cluster was removed.

- 2026-12-23 PR #18 Milestone 4, owner: user with Codex assistance. M3 is
  committed as `3d2c209`; M4 is uncommitted on `feat/itinerary-orchestration`.
  [Generation admission](../backend/app/services/generation_admission.py) locks
  the owned trip, replays normalized keys before checking versions, and uses
  the existing unique constraints to arbitrate races. A one-minute active
  lease and completion fence protect against interrupted or stale work;
  replay neither renews preview eligibility nor modifies accepted records.
  No migration, API wiring, provider calls or M5 work.
- On disposable loopback PostgreSQL 17.0: 113 focused tests passed (13 new
  [admission cases](../backend/tests/integration/test_generation_admission.py),
  plus planner storage, trip PATCH/DELETE and wire schemas). Concurrent cases
  use independent sessions. Existing Starlette/HTTPX warning only; Ruff
  format/lint and mypy passed for touched Python files. Temporary cluster
  stopped and removed; no development database changes.

- 2026-12-23 PR #18 Milestone 3, owner: user with Codex assistance. M2
  committed as `b9cab79`; M3 local review on `feat/itinerary-orchestration`.
  [Revision 0003](../backend/migrations/versions/0003_itinerary_generation.py)
  adds the owner-bound operation ledger, same-trip generation reference,
  bounded synthetic metadata, cost basis and incoming travel fields. See
  [ADR 0022](adr/0022-itinerary-orchestration.md#m3-storage-decision-2026-12-23)
  for retention and downgrade limits. No application write path or M4 admission
  logic added. The development database was not migrated.
- On isolated PostgreSQL 18.7 tmpfs: 99 focused planner, migration, model,
  Compose migration, trip PATCH and DELETE tests passed (existing Starlette
  warning). The 23 planner storage cases passed again after a fixture type
  annotation correction; not additional cases. Ruff format/check and mypy
  passed on seven touched Python files. Original stopped development container
  ID and volume name inventory matched. No live provider calls.

- 2026-12-22 PR #18 Milestone 2, owner: user with Codex assistance. M1
  committed as `2f2db5d`; M2 local review on `feat/itinerary-orchestration`.
  Added [intent-only requests and synthetic itinerary responses](../backend/app/schemas/itineraries.py)
  with separate preview/saved states, local days, incoming legs, budget and
  warning/coverage consistency. [Focused tests](../backend/tests/test_itineraries.py):
  48 passed offline; Ruff format/check and mypy passed on both new files.
  No route registration, OpenAPI change, database work or provider calls.
  M3 persistence schema awaits approval.

- 2026-12-22 PR #18 Milestone 1, owner: user with Codex assistance. Documentation
  only on `feat/itinerary-orchestration`, starting from clean PR #17 merge
  `4dc07e3` (supersedes M6's local-only status below). The user approved the
  15-milestone plan with synthetic-only PR #18 and required real-world grounding
  and live AI integration in PR #19, superseding the prior editing assignment.
  [ADR 0022](adr/0022-itinerary-orchestration.md) records source rights,
  warning acceptance, bounded deterministic repair and the separate review/save
  boundary. No endpoint, migration, provider permission or live activation
  added. Next, only upon approval: M2 request and response schemas.

- 2026-12-22 PR #17 Milestone 6, owner: user with Codex assistance. Local
  review on `feat/unified-docker-environment` from M5 commit `a4803ca`
  (supersedes M5's uncommitted status below), compared with local main
  `d052ae6`. Added opt-in benchmark mode, updated the [development guide](runbooks/docker-development.md)
  and prepared the [PR review packet](pr17-final-review.md). No commit,
  remote PR or deployment performed for M6.
- Dec 21 [local measurements](benchmarks/docker-development.md), Intel macOS
  with Docker Desktop Linux amd64: both builds 63.561 s with layer reuse
  disabled but base images local; three cached builds median 4.306 s.
  With images prebuilt, fresh-storage startup 32.137 s; three initialized
  storage recreations median 28.976 s. Isolated checks, not production SLAs.
- Final offline checks: uv lock verification, Ruff format/lint, mypy app
  scripts, frontend lint/typecheck and asset build passed. Default pytest
  1,518 passed, 141 opt-in skips; separate PostgreSQL selection 141 passed.
  Existing Starlette/HTTPX warning remains. Vitest 482 passed in 24 files.
  Combined verification passed failure recovery, synthetic sessions/CSRF,
  trip persistence across recreation and log-marker checks. Synthetic build
  exclusions were absent from both image archives (26 distinct layer tarballs).
- The development database remained stopped; container ID, original volume
  timestamp, mount and volume inventory matched. Verification resources were
  cleaned up. A native port collision failed explicitly; a separate Docker
  dynamic-port collision reported duplicate bindings despite internal health.
  See the [troubleshooting note](runbooks/docker-development.md#troubleshooting).
  Real Google login, Apple Silicon, Windows and hosted CI were not verified.
  Teammate walkthrough, human commit and remote review remain outstanding.

- 2026-12-21 PR #17 Milestone 5, owner: user with Codex assistance. Local
  review on `feat/unified-docker-environment` from M4 commit `59ae6c1`
  (supersedes M4's uncommitted status below). Added the
  [verification runner](../scripts/verify-compose.sh), [database test stack](../compose.test.yml),
  [smoke overlay](../compose.smoke.yml), [HTTP probe](../backend/scripts/smoke_compose.py)
  and six guard tests. No changes to default Compose services, CI, dependency
  locks, auth endpoints, migrations or database fixture safety checks.
- Verified both phases separately and the combined command under Docker Compose
  2.35.1, including conflicting synthetic shell settings. The combined run passed
  all 141 opt-in PostgreSQL tests against a network-disabled tmpfs instance with
  TCP SCRAM and no developer admin URL. Default backend pytest separately passed
  1,518 with 141 intentional database skips. Existing Starlette/HTTPX warning
  remains. Bash syntax, Ruff format/lint and mypy app scripts passed.
- Smoke checks covered missing URL failure and recovery, Alembic head, Vite HTML
  and proxy, offline provider settings, frontend environment names, synthetic
  password and callback-code log checks, real session/CSRF handling with a fake
  identity, trip creation, retrieval after DB container replacement and logout.
  Confirmed internal smoke networking with no published ports. No live providers,
  browser automation, frontend suite or hosted CI run in this milestone.
- The original stopped DB container ID, volume creation timestamp, mount and
  volume name inventory matched before and after. No verification containers,
  networks or project image tags remained. See the
  [runbook](runbooks/docker-development.md#isolated-verification) for commands
  and scope. Measurements and final review remain M6.

- 2026-12-21 PR #17 Milestone 4, owner: user with Codex assistance. Local
  review on `feat/unified-docker-environment` from M3 commit `f299940` (supersedes
  M3's uncommitted status below). [Compose](../docker-compose.yml) now runs
  PostgreSQL → guarded migration → FastAPI → Vite. Only the backend builds
  the shared Python image; declaring both builds exported the same tag twice.
  See [ADR 0021](adr/0021-unified-docker-development.md) and the
  [development runbook](runbooks/docker-development.md).
- Dec 20–21 verification: root Compose config and service environment allowlists
  checked without exposing values. Tested `docker compose up --build` in a
  temporary source snapshot with synthetic settings, isolated project names
  and a storage-only override. Three services healthy; migration exited 0 at
  0002. Final configuration exported the backend image once and both Python
  containers used the same image ID. Detached startup, bounded wait, repeated
  startup, DB-only, backend-only, manual migration and shutdown worked. Missing
  DATABASE_URL left the DB usable but blocked both application services;
  restoring the test URL recovered startup.
- Browser at 127.0.0.1:5173 reported the backend connected. Two React edits
  preserved document start time; Uvicorn reloaded after a Python edit. A
  synthetic session through Vite exercised signed-out 401, missing OAuth
  configuration 503, CSRF rejection 403, successful trip creation, retrieval
  after database container recreation, and logout. Planning modes were mock.
  No live OAuth, planning requests or development database access.
- In-stack gates: Ruff format/lint, mypy app scripts, frontend lint, typecheck
  and production build passed. Frontend 482 passed; backend 1,512 passed,
  141 opt-in PostgreSQL skips and the existing Starlette/HTTPX warning. The
  separate full PostgreSQL suite was not rerun in M4. Temporary containers,
  networks, test image tags and source snapshot cleaned up. Original stopped
  database container ID, volume creation time, mount and volume name inventory
  matched the pre-test checks. Repeatable isolated verification remains M5.

- 2026-12-20 PR #17 Milestone 3, owner: user with Codex assistance. Local review
  on `feat/unified-docker-environment` from M2 commit `5fc67b7` (supersedes M2's
  uncommitted status below). The [Docker runner](../backend/scripts/compose_dev.py)
  validates host database settings and provides separate serve and guarded
  upgrade commands. [ADR 0021](adr/0021-unified-docker-development.md) records
  transaction and locking limits. No schema, migration revision, application
  API, Compose service, real environment file or dependency changes.
- Backend image rebuilt. Ruff format/lint and mypy app scripts passed. Default
  offline pytest: 1,512 passed, 141 opt-in database skips. First isolated database
  pass: 140 passed, one invalid-password test failed because the disposable
  instance trusted loopback. On fresh PostgreSQL 18.7 tmpfs with TCP loopback
  SCRAM verified, eight focused connectivity/runner tests and all 141 database
  tests passed without changing existing tests. Existing Starlette/HTTPX warning
  remains. Use explicit host authentication for the planned M5 test setup.
- In a separate internal Docker network with disposable PostgreSQL, serve
  returned healthy without creating Alembic state. Two concurrent migrate
  commands and a repeated invocation succeeded at revision 0002 with encoded
  credentials; a wrong password returned a fixed error and exit 1. Integration
  tests also covered advisory lock timeout/retry, rollback of partial DDL,
  unknown revision rejection and preservation of existing users.
- Compose config validated. Before and after testing, the same development
  container was stopped, with the original `roam_postgres_data` volume mounted
  at `/var/lib/postgresql`; creation timestamp and volume name inventory matched.
  Temporary containers/network removed. No development DB access, real provider
  calls or unified Compose startup; service wiring remains M4.

- 2026-12-20 PR #17 Milestone 2, owner: user with Codex assistance. Local review
  on `feat/unified-docker-environment` from M1 commit `5b2473c` (supersedes
  the uncommitted M1 status below). [Frontend image](../frontend/README.md#standalone-development-image)
  and [ADR 0021](adr/0021-unified-docker-development.md) add a standalone
  development option and fixed host/Docker proxy targets. No Compose, database,
  backend, lockfile or authentication contract changes.
- Linux amd64 build and rebuild passed; npm ci layer cached on rebuild. Node
  24.22.3, npm 11.19.1, UID 1000. All 75 non-dependency files in /app matched
  the tracked input paths. Network-disabled lint, typecheck, 482 tests in 24
  files and production build passed. Six proxy tests also passed with the
  Docker switch unset. No Docker target or checked server-only variable names
  found in the generated bundle.
- Temporary frontend and M1 backend containers on a dedicated network: host
  loopback /health returned expected JSON, /api/auth/me returned signed-out 401,
  and the browser rendered React with “Backend connected.” A read-only bind
  mount of temporary route copies propagated two heading edits without changing
  browser document start time or enabling polling. The UI-only full source mount
  served the entrypoint; an unavailable upstream returned 502 without logging
  the synthetic OAuth callback path or code. Test containers and network removed.
  ARM64 manifest available but not executed; no real OAuth, planning
  provider, database or unified Compose verification in this milestone.

- 2026-12-20 PR #17 Milestone 1, owner: user with Codex assistance. Local review
  on `feat/unified-docker-environment` from PR #16 merge `d052ae6`, not committed.
  [Standalone backend image](../backend/README.md#standalone-development-image)
  and [ADR 0021](adr/0021-unified-docker-development.md) add a development
  alternative to host Python, not a production image or unified Compose stack.
  The previous Docker CLI availability limitation did not apply to this run.
- Docker Engine 28.1.1, Linux amd64: build and cached rebuild passed (including
  reuse of the uv sync layer). Python 3.12.16, uv 0.13.8, UID 1000. Offline locked
  sync check needed no changes. All 157 files under /app matched the expected
  tracked input paths. CA roots, America/New_York and Alembic head 0002 resolved.
  With networking disabled and no mounts, /health returned HTTP 200 and the
  expected JSON before and after an in-container Python file timestamp change;
  Uvicorn reloaded and stopped gracefully (exit 0). A separate host loopback
  HTTP probe passed with the read-only application bind mount on a temporary
  published port; host edit propagation was not tested.
- In disposable network-isolated containers: 117 focused tests passed, Ruff
  format/lint and mypy app scripts passed, default pytest 1,482 passed, 136
  opt-in PostgreSQL skips, one existing Starlette/HTTPX deprecation warning.
  No database or live provider checks. ARM64 manifest entries were present;
  ARM64 execution and unified Compose startup remain unverified.

- 2026-12-14 PR #16 Milestone 10, owner: user with Codex assistance; implemented
  locally for final human review, not committed. Verified M9 commit 4d6e728 at HEAD
  before proceeding, superseding its local-review status below. Initial tracked
  worktree was clean; unrelated untracked .vscode remains untouched and unstaged.
- Completed local-main full-PR scope/production-interface review. Actual PR #15
  proposal/context/result schemas and acceptance code are unchanged. No blocking
  production correctness/security defect identified; no algorithm/signature changes,
  speculative refactors, dependencies, external requests, LLM calls or database work.
  Static diff shows no frontend, schema/API drift, migration, database, dependency,
  lockfile, workflow or Compose changes. Existing redundant scans/revalidation have
  bounded constant-factor cost and were retained for safe standalone interfaces.
- Added 33 pipeline regression cases: actual fake PR #15 result roundtrip remains
  not_checked, complete corpus outcome handling/revalidation, successful fixed-first
  repair, ID/date/order/UTC and wall-duration/constraint preservation, deterministic
  results, bounded counters, repaired-input idempotence, invalid bypassed policy and
  AST domain import boundary checks. These tests perform in-process integration,
  not PR #18 end-to-end orchestration, HTTP, authorization or persistence.
- Final full backend: **1,482 passed, 136 skipped, zero failed**, one existing
  Starlette/httpx deprecation warning; all 33 M10 pipeline cases pass. Ruff lint
  and format pass (151 files); strict mypy app/scripts passes 80 sources; offline
  uv lock check confirms 41 packages unchanged. Editor diagnostics pass for new
  pipeline file; diff whitespace passes. No opt-in database test enabled, and
  no development database accessed for destructive tests. Existing CI has a
  disposable PostgreSQL/migration job; its final result is not observed here.
- Ran unchanged benchmark again, preserving M9 JSON and writing
  [final measurements](benchmarks/feasibility-final-results.json). Recorded
  2026-12-14T22:54:24.893089+00:00, baseline 4d6e728, Python 3.12.16/Pydantic 2.14.3,
  Windows 11 build 26300, AMD64 Intel Family 6 Model 186 Stepping 2. Forty samples
  and three warmups/callable. Complete correctness and corpus SHA-256 exactly match
  M9: 28 submissions; 15 initially infeasible attempts yield 8 REPAIRED, 6 FAILED,
  1 UNVERIFIED. No already-feasible, rejected or unverified result credited as success.
  Final maximum-size overlapping validation median/p95 5.5083/8.0774 ms; repair API
  20.9920/25.7338 ms. These are local synthetic timings, not SLAs or AI quality.
- Added [integration runbook](runbooks/feasibility.md) and
  [final review packet](pr16-final-review.md): all ten milestone outcomes, complete
  35-file inventory, architecture/data flow, public signatures, certainty/coverage
  policies, invariants/complexity, rights/evidence gate, PR #18 handoff, interview
  Q&A, measured resume drafts, PR title/body and pre-merge checklist. Updated DESIGN,
  ADR 0020, README, contributor instructions, handoff and benchmark report.
- Verification limits: Docker CLI is not installed; attempted Compose config could
  not run. Available refs have no PR #17 unified application configuration; current
  compose is database-only. No known static configuration conflict was found,
  but unseen PR #17 branch/image and container execution remain unverified. No
  new infrastructure installed to bypass this limit. Tracked credential/environment
  review found only intended .env.example/migration env.py names and no matching
  common private-key/provider/GitHub credential patterns; not exhaustive security
  certification. Human final review/commit, required CI, fresh-base and eventual
  unified-container checks remain. PR #17/#18 have not begun here.

- 2026-12-14 PR #16 Milestone 9, owner: user with Codex assistance; implemented
  locally for review, not committed. Verified M8 commit af95e6d at HEAD before
  proceeding, superseding its local-review status below. Initial tracked tree
  was clean; unrelated untracked .vscode remains untouched and unstaged.
- Added reusable offline evaluator and seeded synthetic scenario generator using
  actual PR #15 contracts, unified validation and repair. No production algorithm
  edits, external requests, LLM calls, dependencies, database or Docker changes.
  [Benchmark report](benchmarks/feasibility.md) preserves reproduction commands,
  [measured JSON](benchmarks/feasibility-results.json), fixture SHA-256, baseline
  revision, environment and precise metric populations. M10/PR #18 remain pending.
- Measured 28 submissions (27 accepted, one rejected); initial FEASIBLE 9/28,
  post-policy FEASIBLE 17/28. Fifteen initially infeasible correction attempts:
  eight REPAIRED, six FAILED, one UNVERIFIED; 12 actually enter the greedy pass.
  Nine ALREADY_FEASIBLE and three initially unverified inputs are separate.
  No rejected, unchanged or unverified outcome counts as successful repair.
- Representative overlap errors 99 -> 6 and travel shortfalls 3 -> 0; failed
  attempts retain original proposals in before/after metrics. Budget remains one
  confirmed and one estimated violation, explicitly qualified; no real expense
  claim. Twenty-one returned complete candidates preserve ID multisets 21/21 and
  independently resolved UTC durations 270/270. Nine changed candidates shift
  100 activities by 543,600 total seconds, including one unverified correction.
  Existing repair counters total 137 activity visits and 105 candidate-window
  visits, including failed prefixes, not all engine/normalization work.
- Recorded run 2026-12-14T21:19:48.020145+00:00: Windows 11 build 26300, AMD64,
  Intel Family 6 Model 186 Stepping 2, Python 3.12.16, Pydantic 2.14.3. Forty
  sequential samples and three warmups per callable; all per-case median/p95 data
  in report. At 56 overlapping activities, validation median/p95 4.5940/4.8453 ms,
  repair API 18.0760/32.0572 ms. Four-to-56 activity growth is 14x input count,
  about 9.49x validation and 10.33x repair median; no asymptotic proof or SLA.
- Equivalent-task overlap comparison agrees with quadratic pairwise oracle.
  At supported maximum, derived scan overlap predicates 42 vs measured oracle
  predicates 84; route-index entries 42. Production structured-issue detector
  is slower than the low-allocation oracle on overlap-heavy small inputs;
  no algorithm tuning or speedup claim. Four activities/day bounds pair counts.
- Final full backend checks: 1,449 passed, 136 PostgreSQL opt-in skips, one existing
  Starlette/httpx deprecation warning. Ruff lint passes; formatting checks 150 files;
  strict mypy app/scripts passes 80 sources; offline uv lock check resolves 41
  packages unchanged; editor diagnostics show no errors for all three new Python
  files. M9 adds nine tests for reproducibility, exact accounting, uncertainty,
  certainty, preservation failures, oracle equivalence, offline execution and
  percentile/sample logic. Focused M9 run: nine passed; independent rerun exactly
  reproduced all 28 saved correctness rows and the aggregate summary. No wall-clock
  CI assertions. PostgreSQL checks remain
  unrun; synthetic measurements do not imply real-world AI or provider quality.

- 2026-12-14 PR #16 Milestone 8, owner: user with Codex assistance; local review,
  not committed. Verified approved M7 commit 794b144 at HEAD before work, superseding
  its local-review status below. Tracked worktree was clean except untracked .vscode.
  Only bounded deterministic repair was authorized; comprehensive benchmarks are M9.
- Added pure forward_shift/preservation guard and repair_schedule service, reusing
  M1 schemas, M2 time resolution, M3 ordering, M5 normalization/containment and M7
  full validation. Extracted the small existing M4 directed/mode index helper for
  reuse without changing route validation. No provider/LLM call or database access.
- One greedy pass computes max(original start,daily start,corrected previous end+
  directed duration+buffer), rounds upward to a local minute, and jumps proven
  opening windows. It preserves identity, count, date, intended chronological and
  original storage order, UTC elapsed duration AND original wall-clock span. Optional
  immutable fixed IDs are validated against selected records; fixed fields never
  change. Invalid fixed input returns INVALID_REPAIR_CONSTRAINTS. No saved locking,
  auth change or manual editing/persistence feature is implied.
- Missing/wrong-mode/unavailable routes are never zero; shifted activities need
  proven hours. An unchanged unknown-hours record can remain uncertain, never an
  invented opening. Ambiguous/unrepresentable direct timezone candidates or changed
  local spans fail explicitly, without minute fallback/fold guessing. Overflow is
  typed failure. PR #15's last representable end 23:59 bounds policy end=1440.
- Existing four outcomes preserved: original FEASIBLE -> ALREADY_FEASIBLE unchanged;
  warning-only original -> UNVERIFIED unchanged; eligible completed candidate with
  final M7 FEASIBLE -> REPAIRED; completed uncertainty -> UNVERIFIED; unfinished or
  remaining-invalid attempts -> FAILED. Unsupported budget/duration/time errors
  trigger no greedy work. Completed candidates pass shared schema, independent
  preservation guard and full M7 revalidation. At most one pass and two M7 runs.
- Failed prefixes return no partial proposal and empty changes; attempted_changes
  explicitly holds tentative work with blocked_candidate_id. Final report is absent
  before a complete candidate, or retains rejected full-candidate validation after
  a final failure. ScheduleChange appends shift_seconds and typed reasons; repair
  results append bounded work counters. Inputs and original reports remain intact.
- Prefix/window invariants and finite loops establish sound output and termination:
  each activity/window considered at most once, no recursion/retry/time-slot loop.
  After preprocessing, best traversal is O(N) with one merged window/activity;
  general containment queries plus candidate visits are bounded O(N+H). Full pass
  O(C+R+D+N log N+H log H) expected time, O(C+R+D+N+H) space. Original validation is
  still required when no pass runs. Including gates/preservation/M7, conservative
  public bounds remain O(L+V log V), O(L+V) space. No global optimality/completeness
  claim: tests verify feasible earlier-move and later timezone-safe alternatives
  that this restricted forward/direct policy intentionally misses.
- Actual Python 3.12.16 verification in existing .venv, no install:
  focused M1–M8: 508 passed (1.36s), including 54 repair cases and 454 earlier cases.
  Covers already feasible, overlap/travel/cascades, ceil-second/minute boundaries,
  opening jumps/split hours, fixed preservation/conflicts, discarded prefix work,
  daily limits, missing evidence, budget/duration blocks, unknown-cost/hour outcomes,
  invalid constraints, DST limits, overflow, unsorted identity/order, determinism,
  guard/final-validation rejection and seeded invariants against a test-only minute
  oracle (16 seeds). Max 14-day/56-activity fixture repairs with 42 moves and exactly
  56 activity/42 window visits. Those counters are unit evidence, not benchmarks.
- Full pytest: 1440 passed, 136 PostgreSQL tests intentionally skipped, one existing
  Starlette/httpx deprecation warning (9.65s). Database opt-in not enabled; hosted CI
  and PostgreSQL regression remain unverified. Final diff review removed one unused
  private helper after semantic usages confirmed no caller; focused repair rerun
  then reports 54 passed (0.61s). Final Ruff lint/format passes (147 files), strict
  mypy app scripts passes 78 sources. Offline uv lock --check --offline --no-cache
  --python .venv/Scripts/python.exe passes (41 packages). Editor diagnostics found
  no errors in the new/modified Python files. No performance benchmark claims.
- Updated ADR 0020, DESIGN, backend README, instructions and handoff for M7 commit,
  direct-versus-minute choice, invariants, outcomes, tentative work, complexity and
  verified limitations. No new dependencies, real provider data, external requests,
  environment/Docker/frontend/database changes, orchestration, editing or later
  milestones. No staging/commit/push/merge; .vscode untouched. Stop for review before M9.

- 2026-12-14 PR #16 Milestone 7, owner: user with Codex assistance; local review,
  not committed. Verified approved M6 commit a97fa08 at HEAD before work, superseding
  its local-review status below. Tracked working tree was clean except unrelated
  untracked .vscode. User authorized unified validation/classification only.
- Added validate_feasibility(proposal, context, evidence, policy) in the existing
  service, reusing actual PR #15 contracts, M1 preparation and all M2–M6 functions.
  Fixed order: preparation, temporal, overlap, travel, availability, budget, then
  free-text warning/coverage/ordering/classification. Invalid inputs return their
  existing typed result before domain checks. Domain failures do not stop useful
  independent checks, and M4's reused overlap issues are not appended twice.
- Reports reuse frozen FeasibilityReport/CheckCoverage/BudgetSummary and append
  scope=synthetic_supported_constraints_v1. Coverage is fixed temporal/overlap/
  travel/hours/budget/preferences order, with passed/failed/unverified/not_applicable.
  Unresolved activity counts, source required leg counts, skipped/unknown legs,
  unresolved hours and expected charge counts prevent empty issues from certifying
  missing work. Singleton days require no overlap/travel check. Positive proven
  activity hours retain M5 semantics despite irrelevant unknown calendar periods.
- Classification: InvalidFeasibilityInput is separate; any error -> INFEASIBLE;
  otherwise any warning/incomplete required coverage -> UNVERIFIED; otherwise
  FEASIBLE within the explicit synthetic supported scope. Estimated budget errors
  remain estimate-qualified codes/details and retain COST_ESTIMATED. All warnings
  survive alongside hard errors. Scope excludes real-world guarantees, unlisted
  expenses, nonbinding interest satisfaction and later persistence/lock/replan rules.
- Nonempty free text emits PREFERENCES_NOT_VERIFIED without copying private text;
  absent/normalized-blank free text has no mechanically checkable preference and
  is not_applicable. Issues sort by category priority, errors first within category,
  local day with None last, candidate/shared IDs, code and safe message. Input
  proposal/context/evidence/policy remain unchanged; PR #15 ProposalResult and M1
  snapshot retain not_checked. The separate report is the validation-run result.
- repair_eligible is a conservative hint only: at least one error, every error code
  in overlap/travel-gap/daily-window/known-hours classes, and all activities temporally
  resolved. Budget/duration/unresolvable-time errors exclude it. Uncertainty may
  remain and eligibility does not promise a fitting window or eventual FEASIBLE
  result. No repair, slot search, benchmark, persistence or later milestone added.
- Complexity: existing validators plus linear coverage/classification and O(I log I)
  sorting for I issues. Including M1 serialization/canonical sorting, conservative
  expected total O(L+V log V) time, O(L+V) space for serialized input size L and total
  candidate/activity/hour/route/shared-expense/issue records V. Reused sorts change
  constants; no new quadratic pair enumeration or orchestration framework.
- Actual Windows Python 3.12.16 verification in existing .venv, no install:
  focused M1–M7 suite: 454 passed (1.13s), including 30 new service cases and 424 prior
  cases. Covers scoped feasible plans, each/mixed failures, unknown-only evidence,
  confirmed errors with uncertainty, estimated excess, invalid-input fail-fast,
  execution order, dependent omissions, missing-result coverage, stable ordering,
  immutability/repeated/permuted inputs and repair hints. Maximum actual PR #15
  14-day/56-activity case passes with 42 within-day routes; no inter-day requirement
  or live model/provider call. These are software tests, not benchmark/quality claims.
- Full pytest: 1386 passed, 136 PostgreSQL tests intentionally skipped, one existing
  Starlette/httpx deprecation warning (5.91s). PostgreSQL opt-in not enabled; no
  database/hosted CI pass claimed. Ruff check passes; format --check . passes 144
  files; strict mypy app scripts passes 76 sources. Offline uv lock --check --offline
  --no-cache --python .venv/Scripts/python.exe passes (41 packages). Editor problems
  inspection found no errors in the two modified and one new Python file.
- Updated ADR 0020, DESIGN, instructions, backend README and handoff for M6 commit,
  composition/coverage/precedence, report scope, stable interface for M8/PR #18,
  eligibility hint and limits. No external requests, dependencies, database/schema,
  environment, Docker, frontend or infrastructure changes. No staging/commit/push/
  merge; .vscode untouched. Stop for human review before M8 scheduling repair.

- 2026-12-14 PR #16 Milestone 6, owner: user with Codex assistance; local review,
  not committed. Verified approved M5 commit 93b2750 at HEAD before work, superseding
  its earlier local-review status below. Tracked working tree was clean except
  unrelated untracked .vscode. User authorized only budget/monetary validation.
- Added pure validate_budget(snapshot), immutable BudgetValidation/BudgetCharge,
  and reuse of existing CostFact, BudgetSummary and structured issues. Integer USD
  per-person costs multiply by travelers once; group/shared facts count once.
  Group budget is whole-trip per-person budget times travelers, not per-day/night
  allowance or an individual payment allocation. Only selected effective activity
  facts and explicit shared expenses are covered; unused candidates are excluded,
  and unlisted lodging/transport/taxes/other categories are not inferred as free.
- Confirmed/estimated subtotals are separate; unknown charge amounts remain None
  and unknown_cost_count counts records. Confirmed excess uses BUDGET_EXCEEDED;
  otherwise a known-total excess uses ESTIMATED_BUDGET_EXCEEDED. Codes are mutually
  exclusive with confirmed precedence. Exact equality is not an excess. Unknown,
  estimated (including zero estimates) and null-budget warnings persist alongside
  applicable errors. Confirmed is synthetic evidence certainty, not actual spend.
- Diagnostics retain group confirmed/estimated/budget values and append optional
  expense_ids/excess_minor fields to IssueDetails. Over-budget references include
  positive contributors, not known-free activities. Charge breakdown preserves
  basis/certainty/source. No floating arithmetic, division, rounding, saturation or
  currency conversion in the production algorithm. Python integers handle totals
  beyond 32-bit. Original proposal and not_checked marker remain unchanged.
- M1 still rejects invalid money/currency, duplicate candidate/shared references
  and chooses one effective override over context estimates. Extended its service
  check to reject a shared expense ID colliding with ANY context candidate ID,
  including unused candidates, as safe INVALID_EVIDENCE. Distinct equal-value items
  both count; different IDs for the same economic expense remain a caller limitation,
  explicitly documented rather than guessed from text/amounts. No schema/migration
  or external API change. This completes money checks only, not M7 aggregation.
- For N selected activities, C candidate facts, S shared records, K=N+S charges,
  arithmetic/selection takes O(N+C+S) expected time. Canonical charge ordering adds
  O(K log K); total O(N+C+S+K log K), O(N+K) auxiliary/output space. Partition/sum
  invariants keep each known charge in exactly one subtotal and each unknown as
  an unresolved record. No all-pairs calculation or allocation optimizer.
- Actual Python 3.12.16 checks using existing .venv, no install:
  focused M1–M6 suite: 424 passed (1.14s), including 65 new budget cases and 359
  earlier regressions. Covers below/equal/above, parties 1/2/3/20, per-person/group,
  shared/unknown expenses, certainty precedence, null budget, exact cents, large
  totals, unused candidates, override replacement, duplicate/cross-namespace IDs,
  malformed values/currencies, immutable deterministic output and 16 fixed-seed
  Decimal-oracle comparisons. Decimal is used only as a test oracle/malformed-input
  case; production monetary arithmetic uses integers exclusively.
- Full pytest: 1356 passed, 136 PostgreSQL tests intentionally skipped, one existing
  Starlette/httpx deprecation warning (5.57s). PostgreSQL opt-in not enabled; no
  database/hosted CI pass claimed. Ruff check clean; format --check . passes 143
  files; strict mypy app scripts passes 76 sources. Offline uv lock --check --offline
  --no-cache --python .venv/Scripts/python.exe passes (41 packages). Editor problems
  inspection reports no errors in both new and both modified Python files.
- Updated ADR 0020, DESIGN, instructions, backend README and handoff with M5 commit,
  M6 cost scope, certainty codes, duplicate identity policy, complexity and limits.
  No real provider/price data, external requests, new dependencies, database,
  environment, Docker, frontend, unified aggregation, repair or later milestones.
  No staging/commit/push/merge; unrelated .vscode untouched. Stop before M7 for
  human review. Real-data source/licensing/completeness remains PR #18's gate.

- 2026-12-14 PR #16 Milestone 5, owner: user with Codex assistance; local review,
  not committed. Verified approved M4 commit c7e0387 at HEAD before work, superseding
  M4's local-review status below. Tracked working tree was clean; unrelated .vscode
  remained untracked. Only M5 operating hours was authorized; stop before M6.
- Added pure validate_availability(snapshot, temporal), immutable operating windows,
  coverage/check/result values, normalization and binary-search containment helpers.
  M1 schema and PR #15 proposal contracts are unchanged. Semantic usages found only
  the M2 private resolver definition and its two calls; made that unchanged algorithm
  public as resolve_local_time for M2/M5 reuse. No duplicate DST interpretation.
- Normalize current anchor and preceding overnight carry into positive uniquely
  resolved UTC half-open intervals, merge overlaps/touching endpoints without
  bridging actual gaps, and require full scheduled containment. Exact opening and
  closing equality passes. Helpers expose immutable proven windows for future M8
  queries; no shifting/search/repair is implemented. Inputs/order/IDs stay unchanged.
- Clarified ADR 0020's earlier "closed day" shorthand: known-empty means no openings
  anchored on that date, not cancellation of a declared previous overnight window.
  A known positive window can prove complete activity coverage even if other hours
  are unknown. A negative conclusion requires both relevant anchors known and all
  relevant windows resolved; otherwise HOURS_UNKNOWN/warning, never fabricated
  closure. Complete evidence excluding any part emits PLACE_CLOSED/error. Missing
  previous hours may conceal overnight carry, including into a known-empty current
  anchor. Previous non-carry windows are irrelevant and not needlessly resolved.
- Ambiguous/nonexistent hour endpoints, nonpositive UTC windows or date/UTC overflow
  make that evidence unresolved; never guess a fold/shift or claim closure from it.
  Other proven windows can still establish containment. Date.min cannot supply a
  preceding anchor, so negative closure remains unknown. M2-omitted activities are
  tracked in unresolved_candidate_ids without redundant hours errors. Keep previous
  validator issues and inspect coverage; no overall feasibility certificate.
- Complexity: h-window normalization O(h log h) time/O(h) space; normalized interval
  containment O(log h) time/O(1) auxiliary space. For N activities, C candidate
  evidence records, D hours records and H relevant windows, a conservative total
  bound is O(C+D+(N+H) log(N+H)) time, O(C+D+N+H) space with fixed timezone data.
  Globally unique PR #15 candidates keep each candidate's record processing once
  per validation; no recurring-calendar expansion, time-slot scan or all-pairs work.
- Actual Python 3.12.16 checks in existing .venv, no installation:
  focused M1–M5 pytest suite: 359 passed (1.05s), including 59 new availability cases
  and 300 unchanged earlier cases. Covers within/before/after hours, exact bounds,
  split/midday closures, overlapping/touching/nested unions, known-empty versus
  unknown/missing anchors, overnight/current/previous dates, destination offsets,
  DST gaps/folds/half-hour transitions, skipped dates, calendar limits, immutable
  deterministic output and 12 seeded union-oracle/idempotence cases. M1–M4 regressions
  and shared M2 resolver behavior remain passing.
- Full pytest: 1291 passed, 136 PostgreSQL tests intentionally skipped, one existing
  Starlette/httpx deprecation warning (5.56s). Database opt-in was not enabled;
  hosted CI and database regression remain unverified. Ruff check clean; format
  --check . passes 141 files; strict mypy app scripts passes 75 sources. Offline uv
  lock --check --offline --no-cache --python .venv/Scripts/python.exe passes
  (41 packages). Editor problems inspection reports no errors in both new and the
  modified Python file. No benchmark/performance or real-world availability claim.
- Updated ADR 0020, DESIGN, backend README, instructions and handoff for M4 commit,
  M5 anchor/uncertainty semantics, normalization proof, helpers, complexity and
  limitations. Actual Places discovery still supplies no hours. PR #18 must resolve
  real-data provenance/coverage/licenses before orchestration. No external calls,
  dependencies, database/migrations, environment, Docker/frontend, budget checks,
  aggregation, repair or later milestones. No staging/commit/push/merge; .vscode
  untouched. Stop for human review before M6.

- 2026-12-14 PR #16 Milestone 4, owner: user with Codex assistance; local review,
  not committed. Verified M3 commit caeb3c5 at HEAD before beginning M4, superseding
  its local-review status below. Tracked working tree was clean except unrelated
  untracked .vscode. User authorized only route-aware feasibility, then review.
- Added pure validate_travel(snapshot, temporal) plus immutable TravelValidation
  and TravelLeg contracts. Uses M1-prepared synthetic evidence and matching M2
  intervals, builds candidate/location and directed (origin,destination,mode) hash
  indexes, and checks only consecutive same-day legs. Shared chronological_activities
  helper is extracted from M3 with identical ordering/scan behavior. No matrices,
  provider requests, distance-to-duration approximations or alternate-mode/reverse
  fallbacks. Appended optional travel diagnostics to existing IssueDetails:
  shortfall, route duration, buffer and selected mode; actual_seconds is available
  UTC gap, required_seconds is route duration plus buffer. Equality passes.
- Leg statuses distinguish satisfied, insufficient, missing_location, missing_route,
  unavailable and skipped_overlap. Known shortfalls emit INSUFFICIENT_TRAVEL_TIME;
  missing/unavailable evidence emits ROUTE_UNVERIFIED warnings without invented
  required time/shortfall. Explicit zero remains valid; buffer is still required.
  Co-located IDs without an authoritative route stay unknown. Existing PR #14
  conversion owns upward rounding; tests pass fictional conversion results into
  mock evidence without a provider invocation.
- To avoid duplicate/misleading travel issues, reuse M3 witness ID union and mark
  legs involving overlap participants skipped, including positive nested gaps.
  Other unaffected legs still validate. Multi-activity days with omitted M2 records
  appear in unresolved_days and are deferred wholesale, preventing invented A/C
  adjacency around invalid B. Keep M2/M3 issues and inspect skipped/unresolved
  coverage; no overall feasibility report/certification or repair is implemented.
  Inputs and original order remain unchanged; traversal/results are deterministic.
- Complexity: for N source/m resolved activities, C candidate evidence records and
  R supplied routes, expected time O(C+R+N+m log m), space O(C+R+N). Hash indexes cost
  O(C+R); route leg checks after ordering are O(m). M3 overlap reuse and travel order
  currently use two canonical sorts, still O(m log m), preserving one tested overlap
  implementation rather than adding another detector. No quadratic comparisons.
- Actual Windows Python 3.12.16 verification in the existing .venv, no install:
  focused M1–M4 plus routing schemas/Google duration-conversion regressions: 429 passed
  (2.00s), including 42 new travel cases. Covers exact/insufficient gaps, directed
  asymmetry, modes, unknown/unavailable/zero, buffers, mappings, integer/ceil units,
  DST gap arithmetic, unsorted inputs, overlap suppression, missing-middle temporal
  records, singleton/empty subsets, multiple days, nonconsecutive evidence,
  immutability, permutation determinism and live-evidence boundary rejection.
- Full pytest: 1232 passed, 136 PostgreSQL tests intentionally skipped, one existing
  Starlette/httpx deprecation warning (5.30s). PostgreSQL opt-in was not enabled;
  hosted CI and database regression remain unverified. Ruff check passes; final
  format --check . passes 139 files after correcting one formatting issue. Strict
  mypy app scripts passes 74 sources; offline uv lock --check --offline --no-cache
  --python .venv/Scripts/python.exe passes (41 packages). Editor problems inspection
  reports no errors in both new and both modified Python files. Diff whitespace
  check clean. No benchmark claims; M9 is still planned.
- Updated ADR 0020, DESIGN, instructions, backend README and handoff with M3 commit,
  M4 caller/coverage rules, directed lookup semantics, exact example, complexity and
  limitations. No operating-hours/budget validation, overall aggregation, repair,
  API, migration, database, environment, dependency, frontend or Docker changes.
  No external provider calls or paid services; .vscode untouched and unstaged.
  No staging, commit, push or merge. Stop for human review before M5.

- 2026-12-14 PR #16 Milestone 3, owner: user with Codex assistance; local review,
  not committed. Verified current HEAD a310e29 commits M2 before beginning M3;
  this supersedes M2's local-review status below. Tracked working tree was clean,
  with only unrelated untracked .vscode. User authorized M3 only, then review.
- Added pure domain validate_schedule(temporal.activities), using existing M2
  ResolvedActivity and M1 FeasibilityIssue/IssueDetails. Sort a separate list by
  local day, UTC start, UTC end and stable candidate ID, then scan with the maximum
  previous end owner per local day. Strict start < maximum_end detects conflict;
  equality is non-overlap. Equal-end ties retain the first canonical owner.
  Original proposal/temporal order and identities are unchanged. Inputs are the
  already-resolved positive UTC intervals; M1/M2 schema/time rules are not repeated.
- ACTIVITY_OVERLAP diagnostics contain one representative pair per later activity
  overlapping any prior activity, not every overlapping pair. They include day,
  IDs, severity/category, safe message and intersection duration in actual_seconds.
  Empty/singleton resolved subsets return no overlap issues, without certifying a
  trip or suppressing separate M2 issues. Maximum-end invariant catches nested
  intervals that adjacent-only comparisons miss. Complexity: O(n log n) sorting,
  O(n) scan and O(n) sorted-copy/result space; O(1) scan state. No travel validation,
  overall classification, scheduling repair or subsequent milestone implemented.
- Actual Windows Python 3.12.16 checks in existing backend .venv, no install:
  focused schedule/temporal/contracts suite: 258 passed (1.29s), including 119 new
  schedule cases and 139 existing M1/M2 cases. New tests cover empty/single/disjoint,
  partial/nested/identical/simultaneous/touching/unsorted intervals, deterministic
  tie owners and permutations, immutable inputs/results, local days crossing UTC
  midnight, separate days, retained M2 policy conflicts and unresolved empty subsets.
  A quadratic test-only oracle evaluates all same-day pairs; 100 generated cases
  (20 fixed seeds x 5 sizes: 0,1,4,16,64) verify true witnesses, affected identity
  sets, exactly one witness per canonical later conflicting activity and reorder
  invariance. Larger kernel subsets do not change PR #15 limits. No performance
  benchmark or real-world quality claim; M9 remains planned.
- Full pytest: 1190 passed, 136 PostgreSQL tests intentionally skipped, one existing
  Starlette/httpx deprecation warning (5.32s). PostgreSQL opt-in not enabled; hosted
  CI and database regression remain unverified. Ruff check clean; format --check .
  passes 137 files; strict mypy app scripts passes 73 sources. Offline uv lock
  --check --offline --no-cache --python .venv/Scripts/python.exe passes (41 packages).
  Editor problems inspection reports no errors in both new Python files.
- Updated ADR 0020, DESIGN, backend README, instructions and handoff for M2 commit,
  M3 call/diagnostic semantics, correctness proof, complexity and representative
  versus all-pairs limitations. No external provider calls, added dependencies,
  database, environment, Docker, frontend or infrastructure changes. No staging,
  commit, push or merge; unrelated untracked .vscode remains untouched. Stop here
  for human review before travel-time validation (M4).

- 2026-12-14 PR #16 Milestone 2, owner: user with Codex assistance; local review,
  not committed. User reviewed/approved/committed M1 as d0bb031 (current HEAD),
  superseding M1's local-review status below. User authorized M2 only; all ten
  milestones retain separate review boundaries and M3 is not started.
- Added pure domain validate_temporal plus immutable TemporalValidation and
  ResolvedActivity values, reusing M1 snapshots and FeasibilityIssue/IssueDetails.
  Added OUTSIDE_TRIP_DATES to the existing issue-code contract. M1 boundary behavior
  and all PR #15 schemas/acceptance remain unchanged; service docstring now notes
  independent validators. No overlap detection, overall classification or repair.
- M2 checks inclusive destination-local trip/day bounds and elapsed-duration policy
  limits in integer UTC seconds. Both fold choices round-trip through UTC; missing
  or ambiguous local endpoints are errors, never shifted/guessed. Representational
  UTC overflow produces a safe issue. Daily windows remain wall-clock predicates;
  candidate duration estimates are not hard policy limits. Overnight/equal/reversed
  or malformed local clocks remain PR #15 boundary rejections. Frozen UTC intervals
  survive daily/duration violations for later independent checks; invalid instants,
  nonpositive duration and out-of-trip records are omitted. Original snapshots stay
  unchanged/not_checked. Complexity O(days+activities) time, O(activities) result
  space for a fixed installed timezone database; no sorting/pair comparisons.
- Actual Python 3.12.16 checks in existing backend .venv, no install:
  focused pytest tests/test_feasibility_temporal.py tests/test_feasibility_contracts.py
  reports 139 passed (1.04s): 80 new temporal cases and 59 unchanged M1 cases.
  Covers exact bounds, invalid input regression, DST gaps/folds/spanning intervals,
  half-hour transitions, skipped destination dates, fractional offsets, UTC dates
  differing from local dates, year limits, leap day, determinism/immutability, and
  14-day/56-activity compatibility. Overlapping/unsorted/touching activities pass
  temporal-only checks intentionally; no M3 algorithm was added.
- Full pytest: 1071 passed, 136 PostgreSQL tests intentionally skipped, one existing
  Starlette/httpx deprecation warning (8.69s). Database opt-in was not enabled;
  no PostgreSQL or hosted CI pass claimed. Ruff check clean; format --check . passes
  135 files; strict mypy app scripts passes 72 sources. Offline uv lock --check
  --offline --no-cache --python .venv/Scripts/python.exe passes (41 packages).
- Updated ADR 0020, DESIGN, backend README, instructions and handoff for actual
  temporal behavior, caller preconditions, output inclusion policy, time complexity
  and limitations. Ambiguous endpoints remain unsupported without offset/fold in
  the shared proposal; overnight activities remain unsupported. Results depend on
  installed timezone rules, not server-local time. No external provider requests,
  paid services, dependencies, database/environment/Docker/frontend changes,
  staging, commit, push or merge. Unrelated untracked .vscode remains untouched.
  Stop for human review before M3.

- 2026-12-14 PR #16 Milestone 1, owner: user with Codex assistance; local review,
  not committed. Base HEAD 0597174 includes PR #1 through #15 merge ancestry.
  Current branch remains feat/determinisitic-feasibility-engine (existing spelling).
  User approved all ten milestones, one at a time, and explicit synthetic-only/$0
  scope. PR #17 now owns unified Docker; PR #18 owns orchestration/rights resolution,
  superseding the earlier PR #17 assignment recorded below and in ADR 0019.
- Added domain/schema contracts and prepare_feasibility, reusing unchanged PR #15
  acceptance and proposal conversion. Returns detached immutable not_checked
  snapshots or fixed-code invalid-input results. No temporal/overlap/travel/hours/
  budget algorithm, classification, repair, benchmark, endpoint or persistence yet.
  Confirmed/estimated/unknown costs and per-person/group basis remain distinct;
  explicit cost evidence replaces context estimates, including an unknown override.
  Synthetic confirmed prices are fixture facts, not proof of actual spending.
- Boundary tests caught Pydantic JSON serialization normalizing a bypassed boolean
  integer to 1. M1 extracts original model storage values before JSON revalidation;
  regression proves bool rejection and safe model_copy/model_construct handling.
  Snapshot tuples detach mutable interests and route warnings. Evidence rejects
  non-synthetic/live routes, invalid measurements, duplicate keys, unsupported
  references/dates, count/byte excess, inconsistent hours/costs and invalid policies.
- Actual Windows Python 3.12.16 checks using the existing backend .venv, no install:
  focused pytest tests/test_feasibility_contracts.py: 59 passed (1.24s).
  Full pytest: 991 passed, 136 PostgreSQL tests intentionally skipped, one existing
  Starlette/httpx deprecation warning (9.15s). PostgreSQL opt-in was not enabled;
  no database test pass is claimed. Ruff check clean; Ruff format --check . reports
  133 files already formatted; strict mypy app scripts passes 71 sources. Offline
  uv lock --check --offline --no-cache --python .venv/Scripts/python.exe passes
  (41 packages resolved, no install). Final editor problems inspection found no
  errors in the five new Python files. git diff --check is clean.
- New ADR 0020 records contracts, units/bounds, ten test/acceptance/commit boundaries,
  future repair alternatives and benchmark requirements, and PR #18 licensing/
  evidence gates. Updated design, instructions, handoff, backend README and ADR 0019.
  No live provider calls, keys, billing changes, dependencies, environment/Docker/
  frontend/migration changes, commits, pushes or merges. Unrelated untracked .vscode
  is untouched and unstaged. Hosted CI, teammate review and PostgreSQL regression
  remain unverified. Stop here for human review; M2 is not authorized in this turn.

- 2026-12-07 final authorized remaining-v2 smoke, owner: user with Codex assistance.
  Added/tested a bounded remaining-two selector and explicit two-request gate;
  offline regression verifies exact cases and one injected 61-second pause.
  Executed the real remaining-two CLI once: exactly two additional requests,
  one actual 61-second pause, zero retries/corrections, both accepted.
- Food/culture proposal: 2027-03-01 c_00000000 10:00–12:00 and 2027-03-02
  c_00000001 14:00–16:00. Usage 724 input + 142 completion = 866 total, reasoning
  47 included, latency 751.63 ms. Unknown-information: 2027-03-01 c_00000000
  10:00–12:00; 683+85=768 total, reasoning subset 27, latency 553.83 ms.
  Both JSON/schema/date/reference/acceptance stages passed, no unsupported IDs
  or validation errors. Synthetic source facts remain unknown, not fabricated.
- All three v2 smoke scenarios now pass across separately approved experiments:
  2090 input + 320 completion = 2410 total reported tokens, reasoning subset 109.
  Earlier v1 two failures remain in history. Five total PR #15 live requests
  across explicit approvals, no additional calls or automatic retries. No Google
  content or credentials exposed. Mock/false defaults verified after completion;
  no billing/payment/upgrade action. Account-side charges still require human
  verification, not read by this runner. No broad quality/feasibility/grounding claim.
- Full final PR source/diff reviewed: internal service only, schema/reference
  boundary intact, no model database/tools access, fixed host/key server-side,
  bounded response/request, conservative process-local admission, explicit fake/
  live provenance and opt-in synthetic diagnostics. No blocking issue identified
  in scoped review. No new dependency, auth/schema/migration/frontend change;
  high-confidence changed-file secret scan had no matches, .env untracked. Not
  exhaustive vulnerability/secret auditing. Shared PR #16 shapes unchanged by
  prompt v2 descriptions; PR #16 feasibility/PR #17 rights/orchestration deferred.
- Final offline gates: 932 passed, 136 PostgreSQL skipped, existing Starlette/
  httpx warning (6.74s initial final run); lint clean, format 128 files, mypy
  app/scripts 68 sources clean. Same complete suite rerun after documentation,
  (932 passed, 136 skipped, one warning, 6.58s), live HTTP denial still active.
  TEST_DATABASE_ADMIN_URL absent, no isolated
  PostgreSQL run or development fallback. Hosted CI/teammate review, actual
  Free-account billing dashboard evidence, large-context live capacity and source
  licensing remain limitations. No installs, .env edits, commit/push/merge.

- 2026-12-07 explicitly approved v2 diagnostic: exactly one real Groq request,
  no retries, openai/gpt-oss-20b, itinerary-proposal-v2, low effort/cap 4096.
  Accepted output: days[2027-03-01], candidate c_00000000, 10:00–11:30. JSON,
  schema, references, dates and acceptance all passed; no validation issues or
  unsupported references. Actual usage 683 prompt + 93 completion = 776 total,
  reasoning 35 included in completion, latency 677.26 ms. Default mock mode and
  disabled approval verified after execution, no key exposed or billing change.
- Resolves the observed unknown-time failure in this single synthetic case;
  no model-quality, feasibility, 14-day, budget or real-world-grounding claim.
  Other originally planned live scenarios remain unverified. Three cumulative
  requests across three explicit approvals, never an automatic retry. No further
  calls, commit/push/merge or account upgrade. Free status human-confirmed; actual
  billing dashboard not independently verified. Updated runbook/ADR/README.

- 2026-12-07 approved time-choice fix: prompt itinerary-proposal-v2 now explicitly
  distinguishes chosen HH:MM schedule times from unknown candidate facts; includes
  a valid shape example and preserves factual uncertainty. Time-field descriptions
  reach the provider schema. v1 retained; contract shapes/local validators,
  candidate checks, model/cap and no-retry policy unchanged. Official Groq docs
  demonstrate descriptions, not explicit regex/time-format subset support; none
  assumed. Unknown-time regression still rejects the original failure pattern.
- Offline verification: 18 focused tests passed (0.71s); full suite 931 passed,
  136 PostgreSQL tests skipped, one existing Starlette/httpx warning (6.70s).
  Lint passed, format 128 files, mypy app/scripts 68 sources clean, editor checks
  clean. Three smoke envelope bytes/reservation proxies: 2695/7303, 2916/7524,
  2695/7303, all under reference 8000, not actual token/account proof. Wrapped
  long description literals without changing values. Initial approval-review
  usage block resolved after human continuation; no bypass or live retry.
- Updated runbook/ADR. Single-request diagnostic command selects v2 automatically
  but remains pending separate approval. No live v2 request or successful model
  generation claimed. No billing, key, dependency, commit/push/merge action.

- 2026-12-07 approved single-request diagnostic: one real Groq call, no retry,
  model openai/gpt-oss-20b/low/4096. JSON contained day 2027-03-01, candidate
  c_00000000, start_time=unknown and end_time=unknown. Correct INVALID_SCHEMA:
  both time paths value_error, enclosing activities/days too_short. Raw arrays
  were nonempty. Tokens 536 input + 128 completion = 664 total; reasoning 74
  included in completion. Latency 477.65 ms. No accepted proposal. Default
  mock/false preserved, no credentials exposed, billing change or Google data.
- Immediate root cause confirmed as invalid time strings. Ambiguity between
  unknown source facts and proposed schedule times is a likely prompt contributor;
  projected time fields permit any string. Proposed prompt clarification and
  schema descriptions, not validation weakening. No code fix implemented in
  this diagnostic turn. Total live requests now two across separate approvals;
  no further call, commit/push/merge. New approval required for any live retest.

- 2026-12-07 focused PR #15 debugging, owner: user with Codex assistance. No
  live request, provider/model switch or billing action. Inspected actual strict
  request/schema projection and reproduced valid ISO-date/HH:MM acceptance under
  both json.loads+model_validate and model_validate_json; results equal, local
  global strict=False. No date-mode or native-strict-toggle defect confirmed.
- The provider projection correctly retains object types/required/additional-
  properties/refs but deliberately excludes local formats/bounds/interval rules.
  Complete mocked Groq envelopes prove valid acceptance and reproduce local
  rejection of shape-valid seconds-bearing times, malformed IDs, empty activities
  and reversed intervals. These are hypotheses for the lost live failure, not
  its confirmed cause. No schema, reference or date/time check weakened.
- Confirmed diagnostic-loss defect fixed: ProposalRejected includes bounded
  safe Pydantic loc/type details without input/msg/ctx; unknown keys are sanitized.
  Opt-in --diagnostic-one-request restricts the fixed synthetic evaluator to one
  case and requires --confirm-one-request plus existing live approval/Free gates.
  It displays bounded normalized returned JSON with actual key redacted; normal
  reports retain metrics-only behavior. No headers/reasoning/prompts exposed.
  Three-call acknowledgment is rejected in single-request diagnostic mode.
- Added seven pipeline/privacy/diagnostic regressions. Focused related tests
  28 passed (0.58s); full final suite 928 passed, 136 skipped, one existing
  Starlette/httpx warning (6.56s). Ruff lint passed, format 127 files, mypy
  app/scripts 68 sources clean, editor checks clean for three changed Python
  files. PostgreSQL not opted in; existing HTTPX live denial active. Corrected
  a typing annotation and unused import during checks. No dependency installs,
  real .env changes, commits, pushes or merges.
- Runbook/ADR document the distinction and exact prepared diagnostic command.
  Another single live request is necessary to identify the actual rejected field,
  but is NOT approved/executed in this debugging pass. Successful real proposal
  generation and account-side billing remain unverified. Previous stopped-run
  one-request count unchanged; no retry occurred.

- 2026-12-07 approved PR #15 live smoke, owner: user with Codex assistance.
  Human confirmed Free organization/expected limits and explicitly authorized
  up to three calls, stop first failure, no retries, 61-second spacing. Added
  opt-in --show-proposals for accepted synthetic output and an offline test.
  Executed the live CLI ONCE with temporary child-process approval/development
  flags and ignored .env via uv --no-sync. No key values printed; no Google data.
- Actual result: one provider request to openai/gpt-oss-20b, low effort, 4096
  completion cap. Sightseeing JSON parsed, then local INVALID_SCHEMA rejection;
  stopped immediately. Two cases not run, zero retries/corrective calls, no
  between-case pause reached. Usage 536 prompt + 151 completion = 687 total;
  reasoning 97 is a subset of completion. Case latency 604.35 ms. These are real
  provider measurements for one failure, not successful generation/model quality.
- No accepted itinerary exists to display. The rejected content was not retained
  after metric collection/process exit, so exact failed field/root cause cannot
  be inferred. Native projected-shape compliance and deeper local schema checks
  are distinct; do not claim the cause. Candidate/date accuracy is not assessable
  after schema rejection; false stage flags are not proven incorrect references.
  No subsequent live attempt was made; diagnostic work and renewed approval
  are required after this stopped experiment.
- Verified loaded defaults still LLM_MODE=mock and approval=false, without
  displaying secrets or modifying .env. TEST_DATABASE_ADMIN_URL is absent, so
  remaining isolated PostgreSQL tests could not run; no development DB fallback.
  Account Free status is human-confirmed; actual account-side charge verification
  remains manual, no measured billing claim. No billing upgrade/payment action.
- Documented actual result in runbook/ADR/design/handoff/README. Final offline
  regression 921 passed, 136 skipped, one existing Starlette/httpx warning (6.71s).
  Ruff lint passed, format 126 files, mypy app/scripts 68 sources clean; Git
  whitespace and .env ignored/untracked checks passed. Ten evaluator tests now
  include opt-in synthetic display. No installs, DB operations, commits, pushes
  or merges. Earlier no-live-call snapshots are superseded by this explicit run.

- 2026-12-07 PR #15 Milestone 5 offline evaluation/documentation, owner: user
  with Codex assistance. Started on clean feature branch at human-committed M4
  c98c833. Verified git check-ignore .env returns .env and git ls-files .env
  returns no tracked path. No secret values were read/printed; user reports a
  Free Groq key configured without billing, not independently account-verified.
- Added reusable scripts.evaluate_itinerary_proposals and proposal runbook plus
  backend README/ADR/design/workflow/handoff updates. Eight synthetic offline
  cases; optional live path only first three small cases, one request each,
  paced 61 seconds between independent cases. No retry/repair, stop first live
  provider/admission/proposal failure. All live acknowledgments, explicit
  approval environment and development access required; CI refuses live mode.
  Normal runtime remains mock. Offline CLI ignores/restores ambient live flags.
- Reports started/planned/not-run cases, adapter attempts, parse/schema/date/
  reference/acceptance metrics, measurable unsupported-reference fraction,
  latency and optional actual token/reasoning counts, even when a returned
  response is rejected. Provider failures remain in case-rate denominators.
  Missing usage stays null. No raw prompts, itinerary outputs, reasoning text,
  candidate labels or keys printed. Billing remains manual for live mode.
- Nine focused safeguards tests passed (0.52s), including injected pacing clock
  and fake providers only. Initial fake-wait test did not advance the guard clock;
  corrected the test injection, not the production rate policy. Fixed final
  comment length. Full backend 920 passed, 136 skipped, one existing Starlette/
  httpx warning (5.88s); PostgreSQL not opted in. Ruff lint passed, format 126
  files, mypy app/scripts 68 sources clean, editor diagnostics clean, new runbook
  local links valid. Existing autouse HTTPX transport denial remained active.
- Actual offline CLI smoke: eight cases accepted, zero provider requests, no
  corrective calls. That is fake software evidence, not model quality. Proposed
  live contexts byte/reservation proxies: sightseeing 2156/6764, two-day food/
  culture 2377/6985, unknown-information 2156/6764, all below the reference 8000
  diagnostic; not actual tokenization or account capacity verification.
- Exact temporary live command and configuration are documented, but no live
  experiment was executed/approved. Maximum three calls still needs separate
  human approval, Free-account/privacy/model checks and account-side usage/$0
  evidence. No Google Places/Routes content is transmitted by these scenarios.
  No installs, real .env changes, DB operations, frontend, endpoint, migrations,
  dependency/CI changes or commit/push/merge. M5 offline work awaits review;
  PR #16/#17 and real-world source-rights gates remain unchanged.

- 2026-12-07 PR #15 Milestone 4, owner: user with Codex assistance, on
  feat/llm-itinerary-generation at human-committed M3 2883cfb. Added internal
  generate_proposal, strict JSON/schema/date/reference acceptance and a small
  GenerationGuard. Shared PR #16 contracts are unchanged. No endpoint, database
  operations, persistence, scheduling feasibility or frontend work.
- Fake and explicitly configured live content share acceptance: bounded JSON,
  duplicate JSON keys/nonstandard numbers rejected, shared schema, exact ordered
  requested dates, allowed candidate IDs and no duplicate candidate use. Fixed
  safe codes do not echo rejected content. Overlap/travel/hours/budget/DST remain
  PR #16; result feasibility stays not_checked. Candidate mapping checks are
  expected O(C+A). No retries, repair or silent live-to-fake fallback.
- Normal environment remains offline-only. Explicit development GroqAccess is
  revalidated and CI/GITHUB_ACTIONS refuses live service use. The provider seam
  requires explicit access even for injected tests. One generation in flight,
  fail-fast; conservative proxy reserved before dispatch, at most two attempts/
  8,000 reserved units per fixed minute and ten attempts/UTC day/process. No
  refund on smaller usage or failed provider/proposal, and gate always released.
  Mock does not use live capacity and can process the maximum shared context.
  Large live proxy reservations fail before provider I/O, without truncation.
  This is process-local admission, not actual tokenization or a dollar cap.
- GenerationOutcome reports proposal provenance, prompt version, adapter attempt
  count, optional reported usage/reasoning; zero attempts for fake. Failed outcomes
  may leave actual usage unknown, never presumed zero. No reasoning text/prompt
  logging or DB transaction introduced. Free-account/privacy/source-rights and
  actual provider/token compatibility remain separately unverified.
- Focused tests 19 passed (0.49s), all synthetic. The first final command could
  not run because automatic approval review hit a usage limit; after the human
  requested continuation, approved execution resumed. Corrected two unfinished
  formatting/import findings. Full suite 911 passed, 136 skipped, one existing
  Starlette/httpx warning (6.59s); PostgreSQL not opted in. Ruff lint passed,
  format 124 files already formatted, mypy app/scripts 67 sources clean. No live
  provider calls; existing HTTPX denial remained active. No installs, real .env
  changes, billing changes, commits, pushes or merges. Updated ADR/design/
  instructions/handoff. Milestone 4 local for review; M5 has not started.

- 2026-12-07 PR #15 Milestone 3, owner: user with Codex assistance. Started on
  clean feat/llm-itinerary-generation at human-committed M2 4f6caf0. Added bounded
  Groq transport and mocked tests only; no environment activation/factory/service.
  The normal loader still permits mock only. Explicit validated development
  GroqAccess requires approval and a redacted secret; it cannot verify account
  Free status or grant permission. No live call, key setup or billing change.
- Fixed HTTPS chat-completions POST: allowlisted model, strict json_schema with
  projected shared schema, low reasoning, include_reasoning=false, n=1, no stream,
  max_completion_tokens=4096 including reasoning. No tools, paid fallback, retries,
  redirects or proxy inheritance. Actual request cap 80 KiB, retained decoded
  response 256 KiB. Connect 10s and other phases 30s; elapsed 60s checks between
  chunks/after completion, not a preemptive hard wall-clock guarantee.
- Adapter accepts only expected model and one completed assistant choice.
  Refusal/filtering and truncation are distinct safe failures; tool outputs,
  malformed envelopes and inconsistent usage fail. LlmResponse hides repr and
  retains no reasoning text. Optional usage remains unknown when absent; strict
  input/completion/total counts must agree, optional reasoning <= completion and
  never double-counted. Returned content is NOT accepted itinerary JSON: full
  syntax/schema/reference acceptance and admission controls remain Milestone 4.
- Initial focused 24 mocked tests passed (0.63s), then added explicit-access and
  pre-I/O request-bound cases, for 26 new cases in final full suite. Final
  `./.venv/bin/python -m pytest -q` from backend/
  reported 892 passed, 136 skipped, one existing Starlette/httpx warning (8.65s).
  PostgreSQL not opted in. Ruff check passed, format 119 files already formatted,
  mypy app/scripts 64 source files clean, editor diagnostics clean for both new
  Python files, Git whitespace passed. Existing HTTPX live denial stayed active.
- Updated ADR/design/instructions/handoff. Shared PR #16 contracts unchanged.
  No .env, dependency, frontend, database/migration or CI change. No installs,
  commits, pushes or merges. Milestone 3 awaits review; M4 has not started.
  Real Free-account limits, strict schema compatibility, reasoning usage and model
  quality remain unverified. Restricted Google data is still excluded; future
  smoke calls require separate approval and are not comprehensive AI evaluation.

- 2026-12-07 PR #15 Milestone 2, owner: user with Codex assistance. Started on
  clean feat/llm-itinerary-generation at human-committed Milestone 1 2d8156a.
  Added prepare_proposal, versioned itinerary-proposal-v1 text template and eight
  offline tests. Shared PR #16 schemas/domain are unchanged; no teammate approval
  or live schema compatibility is inferred from the commit.
- Canonical compact JSON orders candidates by existing opaque ID without
  regenerating IDs or changing input; read-only private lookup maps IDs to
  trusted CandidateContext. Excludes unnecessary title/source-policy metadata
  from model text, preserves unknown values and isolates untrusted text in JSON
  beneath separate system instructions. No guarantee of perfect injection
  resistance; no tools, provider calls, DB access or semantic acceptance added.
- Explicit output-schema projection preserves required object/array/ref shape
  and forbids extra properties; omits format/pattern/size constraints handled
  by local Pydantic validation. Unknown schema keywords fail closed. Groq wire
  acceptance remains Milestone 3/live verification, not proven by projection.
- Full envelope includes system/user/schema overhead. Measured bytes/reservation
  proxies: 2,140/6,748 for one day/one candidate; 13,800/18,408 for fourteen days/
  56 ordinary candidates; 65,199/69,807 for maximum Unicode context. Separate
  application envelope cap is 73,728 bytes. Reservation is bytes + 4,096 total
  completion tokens (including reasoning) + 512 margin, not actual tokenization
  or account allowance. Last two exceed reference 8,000 TPM diagnostic. Nothing
  is truncated; live admission/usage accounting is later work. No free-tier
  maximum-trip generation or model-quality claim.
- Focused tests eight passed (0.71s). Final backend suite 866 passed, 136 skipped,
  one existing Starlette/httpx warning (6.39s). PostgreSQL not opted in. Ruff lint
  passed, format 117 files already formatted, mypy app/scripts 63 sources clean,
  editor diagnostics clean for both new Python files and Git whitespace passed.
- Updated ADR/design/instructions/handoff. No real .env, dependencies, HTTP
  adapter, quota system, schema/migration, frontend or CI changes. No live calls,
  installs, charges, commits or pushes. Milestone 2 awaits review; Milestone 3
  has not started. Source rights/account checks and semantic acceptance remain
  explicitly gated in later milestones.

- 2026-12-07 PR #15 Milestone 1, owner: user with Codex assistance, on clean
  feat/llm-itinerary-generation at 806d821 (PR #14 merge). Added shared v1
  Pydantic context/proposal contracts, immutable PR #16 values/conversion,
  deterministic synthetic fake and offline-only configuration. No provider
  adapter, prompt builder, service, endpoint, persistence or migrations.
- Preserved 1–14 days and 4,000 constraint characters; reconciled candidate and
  activity limits to 56 candidates / four activities per day / 56 total. Unknown
  costs stay null; synthetic source only. Feasibility remains not_checked.
  Semantic date/reference/duplicate-output validation is still Milestone 4;
  schema checks do not certify scheduling or budget feasibility. Teammate review
  of the shared contract is required before provider implementation, not assumed.
- Measured context bytes: one-day/one candidate 525; fourteen-day/56 ordinary
  candidates 12,295; maximum labels/categories/destination/title and constraints
  with four-byte Unicode 64,170, within 65,536 bytes. Tests construct 56-activity
  output too. These are serialization measurements, not token counts or proof
  of free-tier/model throughput. Reasoning counts against completion allowance;
  proposed low effort and 4,096 cap need later mocked/live compatibility evidence.
- Added ADR 0019 with concrete PR #17 source-rights/grounding gates, preserved
  trip limits, PR #16 ownership and later token reconciliation. No ordinary Google
  content may enter the LLM. Three future live calls are smoke checks only, not
  model-quality evidence; reusable evaluation belongs to later milestones.
- Offline checks: 23 focused tests passed, final maximum-fixture rerun 23 passed
  (1.08s). Full suite 858 passed, 136 PostgreSQL tests skipped, one existing
  Starlette/httpx warning (14.16s), before strengthening the Unicode fixture.
  Fixed a mypy date-name collision and unused test import. Final lint passed,
  format 115 files already formatted, mypy app/scripts 62 source files clean.
  No tests contacted providers; existing HTTPX denial remained active.
- No dependency install, real .env read/change, live request, billing change,
  database operation, commit/push/merge. Milestone 1 local for review; Milestone 2
  has not started. No live token usage, model accuracy or real-world grounding
  claim. Share/review this contract commit with the teammate before proceeding.

- 2026-12-06 PR #14 Milestone 4 offline/documentation work, owner: user with
  Codex assistance. Resumed the existing uncommitted evaluator/runbook work from
  2026-12-04 on `feat/routing-integration`; no intervening commits or unrelated
  changes were found. Milestone 3 is human-committed as `0cfecd0`, superseding
  its older awaiting-review/Milestone-4-not-started snapshot below. No commit,
  push, merge, install, credential setup, live provider call or billing change.
- Added [routing runbook](runbooks/routing.md) and backend README instructions:
  actual payloads, synthetic fixture values, same-origin session/CSRF manual
  check, schema/units, error recovery, independent quota limitations, offline
  commands and gated five-call evaluation. Updated DESIGN/ADR/instructions/
  handoff and corrected stale/duplicate status prose. No runtime API, frontend,
  database/migration, shared limiter, dependency, real .env or CI changes.
- Added explicit backend/scripts/evaluate_routes.py outside automated collection.
  Default ignores ambient live configuration and uses the fake; live mode is
  refused under CI/GITHUB_ACTIONS and requires separate approval, five-call and
  unbilled-Demo acknowledgment switches plus validated development settings.
  Acknowledgments cannot verify Google billing or grant permission. At most five
  pair calls, no matrix/retries/fallback, stops on provider error. Direct provider
  evaluation uses a fresh guard, not the running API's counters or authentication.
- Offline cases cover four directed/mode fixtures and one unavailable pair.
  Proposed live cases use developer-selected approximate public coordinates for
  nearby walking/driving, reverse driving, longer driving and disconnected driving.
  They are not verified POI lookups. Reports contain aggregate availability/rate,
  mode, adapter time, fallback flags and request-unit upper bounds, not raw route
  measurements/coordinates/IDs/secrets. Human in-memory review and actual usage/
  charge verification remain pending. Unavailable is a valid completed query;
  all_queries_completed does not prove every route is available or useful.
- Evaluator safeguard tests: **13 passed** (0.32s) on 2026-12-04, entirely with
  fakes. Fresh final 2026-12-06 checks from backend/:
  `./.venv/bin/python -m pytest -q` **835 passed, 136 skipped, 1 warning**
  (7.83s). PostgreSQL not opted in; existing Starlette/httpx deprecation warning.
  Ruff check passed, Ruff format **110 files already formatted**, strict mypy
  `app scripts` **58 source files, no issues**, editor diagnostics clean for
  the two added Python files, runbook local links and Git whitespace passed.
  Existing autouse HTTPX live-network denial remained active. No DB operations.
- Actual fresh offline CLI smoke check
  `./.venv/bin/python -m scripts.evaluate_routes` exited 0: mock mode,
  **5 attempts / 0 outbound attempts / 0 external request-unit upper bound**,
  **4 available / 1 unavailable**. Its 0.8 retrieval rate and local timings are
  synthetic fixture behavior, not Google quality or performance measurements.
- Milestone 4 offline deliverables await human review/commit. No live experiment
  was executed: account/Demo access, real mode/distance/duration/latency behavior,
  provider-side quota units and actual $0 billing evidence remain unverified.
  The human's separate approval requirement is still active. PostgreSQL/hosted CI/
  teammate review require their own evidence. Google persistence/optimization/
  LLM/PDF and production deployment rights remain gated; do not infer those rights
  or complete live verification from these passing offline checks.

- 2026-12-04 PR #14 Milestone 3, owner: user with Codex assistance. Started on
  clean `feat/routing-integration` at human-committed Milestone 2 `eb3db2d`.
  Supersedes the prior awaiting-review/Milestone-3-not-started snapshot below.
  No commit, push, merge, install, key setup, billing change or live provider call.
- Registered synchronous authenticated POST /api/v1/routes/estimate and internal
  estimate_route service. Reuses existing session and unsafe-method CSRF cookie/
  header plus trusted Origin/Referer checks, without auth changes. Validated
  requests choose mock/Google from server settings; default stays mock. No client
  owner, trip lookup, provider URL/options, routing batch or credentials accepted.
  No provider data is stored and no database transaction is opened by the service.
- Reused PlacesRequestLimiter unchanged with a separate routing singleton: five
  estimates/user/fixed 60 seconds, fifty live attempts/UTC day/process, existing
  expiry/bounded-state/atomic behavior. One pair equals one provider request/unit.
  Failed attempts count, rejected reservations make no provider call, input/config
  failures do not reserve, and mock uses user limits but not live allowance.
  Routing does not consume Places counters. No lock spans provider I/O. Process
  restart/multiple-worker limits remain local abuse protection, not a dollar cap.
- Success includes no-store normalized JSON; unavailable has null measurements
  and remains 200. Existing auth/CSRF/session-storage errors preserved. Safe route
  errors map to 429 quota, 502 malformed response, 503 configuration/unavailable
  and 504 timeout. Validation uses shared 422 envelope; field allowlist gains
  origin/destination/travel_mode without echoing values. Local 429 has conservative
  retry_after_seconds. Public errors use ROUTES_* codes, fixed messages and UUID
  request correlation. No raw provider payload, locations, credentials or private
  user data is logged by the added code. No version/idempotency key is required
  for this transient lookup; generation/replan rules remain unchanged.
- Added **39 service/API tests**, focused **39 passed, 1 existing warning**
  (1.90s): real HTTP/session/CSRF wiring with synthetic persistence, quota by
  verified user rather than locations, per-user/global limits, failed-attempt
  accounting, invalid/config/auth rejection before provider work, safe correlated
  errors, unavailable/null behavior, independent limiter state and actual OpenAPI.
  A boundary test exercises actual authentication service with fake SQLAlchemy
  contexts and actual Google adapter/MockTransport, proving transaction/session
  closure before HTTP and 840.1s → 841s normalization. This is fake-persistence
  evidence, not a real PostgreSQL or Google execution.
- Final backend commands: `./.venv/bin/python -m pytest -q`
  **822 passed, 136 skipped, 1 warning** (6.54s). PostgreSQL not opted in;
  existing Starlette/httpx deprecation warning remains. Ruff check passed, Ruff
  format **108 files already formatted**, strict mypy `app scripts` **57 source
  files, no issues**, editor diagnostics clean for all six changed Python files,
  Git whitespace check passed. Existing live-HTTP denial remained active.
- Updated DESIGN/ADR/instructions/handoff and environment-example comments for
  the implemented endpoint and internal service. No real .env read/changed,
  frontend, schema/migration, auth implementation, shared limiter, dependencies
  or CI changes. No checked-in client generator/snapshot exists; OpenAPI is tested
  without frontend scaffolding. Milestone 3 awaits human review/commit. Milestone
  4 runbook/evaluation has not started; live account/route quality/$0 evidence and
  Google persistence/optimization/LLM/PDF/production rights remain unverified.

- 2026-12-04 PR #14 Milestone 2, owner: user with Codex assistance. Started on
  clean `feat/routing-integration` at human-committed Milestone 1 `806f42a`.
  This supersedes the prior awaiting-review/Milestone-2-not-started snapshot
  below. No commits, pushes, merges, installs, credential setup or live calls.
- Added GoogleRoutesProvider using existing sync HTTPX and the approved routing
  interface. One fixed-host POST, coordinate waypoints only, explicit WALK/DRIVE,
  alternatives disabled, TRAFFIC_UNAWARE only for driving, and fixed mask
  routes.distanceMeters,routes.duration,fallbackInfo. No source labels/IDs or
  user/trip content is sent. No matrix, retries, redirects, reverse caching,
  proxy/certificate environment inheritance or provider persistence.
- Internal input is revalidated before I/O. Canonical nonnegative protobuf
  seconds with up to nine fractional digits are bounded before ROUND_CEILING
  Decimal conversion; explicit zero is valid, absent/invalid measurements fail.
  Empty route/protobuf objects become unavailable with null metrics, never zero.
  At most one returned route is accepted. All normalized live results carry UTC
  observation, attribution requirement and estimate/mode limitations. Known
  traffic-unaware fallback is warned; traffic-aware/unknown/malformed fallback
  fails instead of mislabeling the estimate.
- Five-second HTTP phase limits, elapsed checks between decoded chunks/after
  completion and 64 KiB retained decoded-body cap follow existing Places patterns.
  Not a preemptive five-second wall-clock guarantee. Safe fixed domain errors
  distinguish configuration, timeout, quota, unavailable and invalid response.
  Upstream body/redirect/retry headers and raw exceptions are not exposed/logged;
  streams/clients close through context managers. HTTP/auth/service/quota wiring
  remains Milestone 3, not silently added here.
- Added **78 synthetic adapter tests**, focused run **78 passed** (0.45s), using
  HTTPX MockTransport and a frozen observation clock. Covers exact request/mask,
  walking/driving, precise rounding/bounds, explicit zero versus missing,
  unavailable/malformed results, reverse independence, fallback, status/network/
  timeout failures, no retry/redirect, invalid/oversized/compressed/deep JSON,
  elapsed stream deadline/cleanup, key redaction and invalid internal inputs
  before transport. Existing autouse live-network denial remained active.
- Final checks from backend/: `./.venv/bin/python -m pytest -q`
  **783 passed, 136 skipped, 1 warning** (5.38s). PostgreSQL was not opted in;
  existing Starlette/httpx deprecation warning remains. Ruff lint passed, format
  check **104 files already formatted**, strict mypy `app scripts` **55 source
  files, no issues**, editor diagnostics clean for all three changed Python
  files and Git whitespace check passed. No database operations were run.
- Updated DESIGN/ADR/instructions/handoff and environment-example comments for
  the adapter's actual status and I/O/fallback limits. No real .env read/modified,
  frontend, schema/migration, existing Places/auth, dependency or CI changes.
  Milestone 2 awaits human review/commit; Milestone 3 has not started. Real key
  capabilities, live route quality/latency and account-side $0 evidence remain
  separately unverified. Production and Google persistence/LLM/PDF rights gate
  unchanged; mocked tests do not establish live functionality or permission.

- 2026-12-04 PR #14 Milestone 1, owner: user with Codex assistance. Verified
  clean main/origin-main checkout at `3d67dae` (PR #13 merge), then created
  `feat/routing-integration`. PR #13's four commits are present; live Google
  evaluation remains unverified. No fetch, commit, push, merge, dependency install,
  key setup, billing change or live provider call was performed for this work.
- Added provider-neutral RouteLocation/RouteQuery/RouteEstimate dataclasses and
  RoutesProvider protocol; reused existing Places Coordinates/CoordinatesInput
  without changing shared source files. Pydantic contracts validate strict finite
  coordinates, opaque stable IDs and declared source, walking/driving, distinct
  points/IDs and no unknown fields. No departure time, addresses, arbitrary URLs,
  credentials, client provider options or matrix request is accepted.
- Available responses require both integer measurements (explicit zero allowed);
  unavailable requires both null. Missing values never become zero. Safety bounds
  are 20,000,000 meters/seven days. Responses enforce mock/live provider,
  attribution, aware UTC observation and required limitation warnings; traffic-aware
  output is rejected. Decimal vendor conversion/round-up remains Milestone 2.
  Updated only the planned DESIGN route-leg duration target to permit explicit
  zero/unknown semantics; no real route-leg table or migration exists.
- FakeRoutesProvider uses four explicit fictional directed/mode entries at two
  synthetic locations. Reverse and walking/driving values differ deliberately;
  dictionary lookup is O(1). Query is revalidated even for internal callers.
  Changed/unknown ID, coordinates or source returns unavailable/null, never a
  distance-to-duration approximation. Fake output has null observation and clear
  SIMULATED_ROUTE provenance. These fixtures are separate from Places samples.
- Offline-default routing settings ignore ambient keys in mock mode, reject
  unknown modes/flags, require explicit development+approval+secret for future
  google_demo mode and reject live environment loading under CI/GITHUB_ACTIONS.
  Keys are excluded from repr/serialization and safe config errors. Loading
  creates no client and reads no .env. Operator flags cannot verify Google's
  billing tier or grant permission; standard-key fallback is not implemented.
- Added [ADR 0018](adr/0018-routing-foundation.md) for shared PR #15/#16 contracts,
  explicit fixtures, planned Google adapter/point-to-point service, $0 rule,
  matrix deferral and unresolved Google persistence/optimization/LLM/PDF/production
  rights. Updated DESIGN/instructions/handoff and placeholder-only .env.example.
  Optional docs/ROAM_FINAL_PRODUCT_HANDOFF.md is absent; no roadmap was invented.
- Existing Python 3.12 venv, focused routing tests **80 passed** (0.44s).
  Final commands from backend/: `./.venv/bin/python -m pytest -q`
  **705 passed, 136 skipped, 1 warning** (10.77s). PostgreSQL was not opted in;
  existing Starlette/httpx deprecation warning remains. Ruff check passed,
  format check **102 files already formatted**, strict mypy `app scripts`
  **54 source files, no issues**, editor diagnostics clean for all seven new
  Python files, Git whitespace check passed. Existing HTTPX live-network denial
  remained active. No database operations or new live verification performed.
- No API, HTTP adapter, factory/service, limiter, frontend, schema/migration,
  dependency or CI implementation change in this milestone; no real .env read
  or modified. Milestone 1 is local and awaits human review/commit. Milestone 2
  has not started; no runtime routing feature or visual change is claimed.

- 2026-12-03 PR #13 Milestone 4 offline/documentation work, owner: user with
  Codex assistance. Started on clean `feat/google-places-integration` at
  human-committed Milestone 3 `6492c7e`; this supersedes the prior awaiting-review/
  Milestone-4-not-started snapshot below. No commit, push, merge, dependency
  install, key setup, real provider call or billing change was performed.
- Added [Places development runbook](runbooks/place-discovery.md): actual API,
  data flow and schema, offline and authenticated-browser checks, existing CSRF
  requirements, bounded errors/timeouts/limits, troubleshooting and acceptance.
  Updated backend README and architecture/workflow/handoff/ADR. Corrected the
  README's stale claim that Trip CRUD remains planned; actual routes already exist.
- Added explicit `backend/scripts/evaluate_places.py` developer command outside
  automatic pytest collection. Default always uses the fake, even with ambient
  live settings. Live requires separate approval, three CLI switches, validated
  development Demo settings, and no CI/GITHUB_ACTIONS environment. Switches do
  not prove approval or verify Google billing status. Four fixed searches with
  five requested results each; stops on first failure, no retries/fallback.
- Reports aggregate measurements only: adapter attempt counts, per-call latency,
  result/retained optional-field missing counts and incomplete/duplicate flags.
  Prints no raw provider IDs/names/addresses/coordinates/credentials. Geographic
  correctness, category relevance and actual live billing stay explicitly pending;
  discarded/raw counts are not invented. Runbook documents same-response debugger
  review after latency capture without extra calls or vendor dumps. Direct adapter
  evaluation is not authentication/HTTP/PostgreSQL evidence; it uses a fresh guard,
  not the running API process's counters. Do not rerun live without renewed approval.
- Focused evaluator safeguards: **11 passed** (0.30s), entirely with fakes.
  Initial lint found three formatting issues; corrected new files only.
  Final Python 3.12 checks from backend/:
  `./.venv/bin/python -m pytest -q` **625 passed, 136 skipped, 1 warning**
  (6.98s). PostgreSQL tests were not opted in; existing Starlette/httpx warning.
  Ruff lint passed, Ruff format **95 files already formatted**, strict mypy
  `app scripts` **50 source files, no issues**, editor diagnostics clean for
  the three added Python files, new runbook local-link check passed, and Git
  whitespace check passed. Existing autouse HTTPX live transport denial remained.
- Actual CLI smoke check `./.venv/bin/python -m scripts.evaluate_places` exited 0:
  mock mode, **4 searches / 0 outbound attempts**, result counts **1/0/1/1**;
  empty Toronto Italian case is intentional fixture behavior. These are synthetic
  results, not real-world relevance or latency measurements. No database or
  authenticated-browser/manual Google verification was executed for Milestone 4.
- No runtime application, frontend, schema/migration, dependency, real `.env` or
  CI changes in this milestone. Offline deliverables await human review/commit.
  The separately approved four-call Demo experiment remains unexecuted; actual
  Demo quota/account/$0 evidence and useful real-data geography/relevance are
  not verified. Hosted CI/teammate review remain merge gates. The future
  Google-to-LLM/persistence/PDF license gate is unchanged. Do not describe PR #13
  as completely live-verified or production-ready from these offline checks.

- 2026-12-03 PR #13 Milestone 3, owner: user with Codex assistance. Started
  on clean `feat/google-places-integration` at human-committed Milestone 2
  `e9dd3fd`. This supersedes the prior awaiting-review/Milestone-3-not-started
  snapshot below. No commit, push, merge, dependency install or real provider call.
- Registered synchronous authenticated `POST /api/v1/places/search`. Reuses
  existing session and unsafe-method CSRF cookie/header + trusted Origin/Referer
  dependency without auth changes. A small service loads settings and chooses
  fake/Google; default remains mock. Invalid input/configuration does not consume
  allowance; provider attempts reserve before I/O and failures are not refunded.
  No owner ID is accepted. No provider payload is stored or trip mutated.
- Added one process-initialized, thread-safe limiter: five searches per user per
  fixed 60-second window, fifty live attempts per UTC day/process, at most 1024
  active-user counters with expiry/fail-closed capacity behavior. No network I/O
  under its lock, no background cleanup, Redis, extra database table or custom
  concurrency gate. Mock uses user limits but not live allowance. Restart/multiple
  workers reset counters; boundary bursts are possible with fixed windows. This
  is local prototype abuse control, not production quota or financial protection.
- Success returns typed no-store JSON. Public errors map safely to 422 input,
  429 quota, 502 invalid upstream, 503 unavailable/configuration and 504 timeout;
  existing 401/403/auth-database 503 behavior remains. Local quota errors include
  a conservative retry_after_seconds detail. Shared UUID request-ID/error handling
  is reused; allowlisted validation fields now include category/keyword/bounds.
  No upstream error body, credential, user email or destination is logged by the
  added code. OpenAPI contract tests cover the new endpoint; no checked-in client
  generator/snapshot exists, and no Places frontend consumer is introduced.
- New tests cover actual route/session-cookie parsing and CSRF security code
  with fake session persistence; service/default adapter selection; safe errors
  and validation without input echo; invalid/config/auth failures before provider
  work; user/global quotas, UTC rollover, expired-state reclamation, bounded
  capacity, concurrent admission and failed-attempt accounting. A fake SQLAlchemy
  session context exercises the actual authentication service and proves its
  transaction/session exit before the actual Google adapter's MockTransport call.
  This is boundary evidence with synthetic persistence, not a PostgreSQL claim.
- Initial focused run: **43 passed, 1 failed** because pytest captured WARNING
  while existing 429 handling correctly logs INFO. Fixed the test capture level,
  not production logging. Corrected new-file import/format findings and injected
  clocks/dates for quota tests. Final backend commands:
  `./.venv/bin/python -m pytest -q` **614 passed, 136 skipped, 1 warning**
  (5.73s), including **44 new tests**. Database tests were not opted in; existing
  Starlette/httpx deprecation warning remains. Ruff lint passed, Ruff format
  **92 files already formatted**, mypy **48 source files, no issues**, editor
  diagnostics clean for all eight changed Python files, Git whitespace passed.
  Existing live HTTP denial stayed active; no live provider calls or DB operations.
- Updated DESIGN/ADR/instructions/handoff and environment-example comments for
  the implemented endpoint and guard. No real `.env`, frontend, migration,
  authentication implementation, dependency or CI changes. Milestone 3 awaits
  human review/commit. Milestone 4 runbook/final verification and separately
  approved real-data evaluation have not started; real Demo/account/$0 evidence
  and the AI/persistence/PDF licensing gate remain outstanding.

- 2026-12-03 PR #13 Milestone 2, owner: user with Codex assistance. Started
  on clean `feat/google-places-integration` at human-committed Milestone 1
  `5e13003`. This supersedes the prior awaiting-review/Milestone-2-not-started
  snapshot below. No commits, pushes, merges, dependency installs or live calls.
- Added `GooglePlacesProvider` using the existing synchronous HTTPX dependency:
  one fixed Google Text Search POST, approved Pro mask, strict category filtering,
  optional rectangle restriction, explicit page size and no pagination/retries/
  redirects/proxy inheritance. Input is revalidated before I/O. Five-second
  phase timeouts plus deadline checks between decoded chunks/at completion;
  retained decoded body capped at 64 KiB, provider list capped at twenty and
  normalized results capped at the request limit (maximum ten). A read can last
  until its phase timeout; not a preemptive five-second wall-clock guarantee.
- Normalization maps Google's providerUri to the safe internal attribution URI,
  preserves unknown optional data, rejects unusable coordinates/names/IDs/
  attribution and known category mismatches, deduplicates stable provider IDs,
  and emits incomplete/duplicate/geography warnings. Nonempty all-unusable
  responses fail; genuine empty protobuf responses remain empty. No coordinates
  are inferred, destination resolved, opening hours/cost invented or content
  persisted. Bounds are caller-supplied provider restrictions, not a claim that
  Roam verified destination geography.
- Added fixed provider-neutral error codes/messages for configuration, quota,
  timeout, unavailable and malformed-response failures. No upstream body,
  secret, private destination or raw network exception is exposed/logged by the
  adapter. Constructor requires approved development demo settings; settings
  still cannot independently verify Google's billing tier. No route, factory,
  automatic application wiring or limiter is implemented yet.
- New synthetic transport tests cover exact request/mask, attribution, missing
  data, invalid/mixed candidates, duplicates/result bounds, empty/invalid JSON,
  invalid envelopes, credential/HTTP errors, no redirect/retry, network failures,
  retained decompressed-body limits, elapsed stream deadline/cleanup and invalid
  internal inputs before I/O. Initial focused adapter run **55 passed** (0.56s);
  then added a known-category-mismatch case. Corrected new-test Ruff import/
  formatting findings. Final full backend run includes **56 new adapter cases**:
  `./.venv/bin/python -m pytest -q` **570 passed, 136 skipped, 1 warning**
  (5.16s). PostgreSQL tests were not opted in; existing Starlette/httpx warning.
  Ruff check passed, Ruff format **86 files already formatted**, mypy **45 source
  files with no issues**, editor diagnostics clean for all three changed Python
  files, and Git whitespace check passed. Existing live HTTP denial stayed active.
- Updated DESIGN/ADR/instructions/handoff and placeholder comments to distinguish
  implemented adapter from pending endpoint/live verification. Corrected the
  older planned GOOGLE_MAPS_API_KEY documentation to the actual
  GOOGLE_PLACES_API_KEY/PLACES settings; no real `.env` was read or changed.
  No database/frontend/auth/CI changes. Milestone 2 awaits human review/commit;
  Milestone 3 has not started. Demo real-data/account/$0 evidence remains pending
  the separately approved evaluation; AI/persistence/PDF licensing gate unchanged.

- 2026-12-03 PR #13 Milestone 1, owner: user with Codex assistance. Verified
  clean `main` at `941433d` (PR #12 merge), then created
  `feat/google-places-integration`. This supersedes older current-branch/stale-main
  snapshots below; historical test results remain historical. No commit, push,
  merge, pull request or package installation was performed.
- Added provider-neutral immutable Places values and a small synchronous provider
  protocol, Pydantic request/response contracts, explicit environment settings,
  and one fictional offline sample/category. Fake IDs use `mock:`; responses
  explicitly mark simulation, preserve unknown addresses, and do not claim real
  destination matching. Runtime validation bounds text/results/coordinates,
  rejects extra fields and controls, checks rectangle extent and provenance,
  and allows only credential-free HTTPS attribution links.
- Offline is default; ambient keys cannot activate live mode. Future demo mode
  requires development, explicit opt-in and a secret key; production/test demo
  use and unknown modes fail closed. Settings serialization omits the key.
  Configuration cannot detect a Google project upgraded outside Roam. Added
  placeholders only to `.env.example`; did not read or modify the real `.env`.
- [ADR 0017](adr/0017-google-places-discovery.md) records the approved Google
  choice, mandatory $0 charge target, Demo-only approved future testing,
  planned Pro mask and simplified future in-process limiter. Agent Tools is a
  separate future grounded-response contract. Ordinary Places-to-LLM, persistent
  Google-derived activity data and PDF export remain gated on clarified rights
  or independently licensed data; no implied license from normalizing content.
- Python 3.12 existing venv: focused
  `./.venv/bin/python -m pytest tests/test_places_config.py tests/test_places_schemas.py tests/test_fake_places.py -q`
  **80 passed** (0.60s). Initial Ruff found three new-file formatting/import
  issues; corrected those files only. Final full checks from `backend/`:
  `./.venv/bin/python -m pytest -q` **514 passed, 136 skipped, 1 warning**
  (6.03s); skips are explicitly opted-in PostgreSQL tests, not executed here.
  Existing Starlette/httpx deprecation warning remains. Ruff check passed,
  Ruff format check **84 files already formatted**, mypy **44 source files,
  no issues**, and editor diagnostics reported no errors in the seven new
  Python files. Git whitespace check passed.
- Initial sandbox execution hid Git's developer tools and blocked the venv
  executable; approved elevated execution of the existing tools succeeded.
  Existing autouse HTTPX transport denial remained active. No real provider
  request, billing change, database test, schema change, frontend change or live
  functionality claim. No Google client or search route is implemented yet.
  Milestone 1 awaits human review/commit; Milestone 2 has not started.

- 2026-11-24 PR #12 Milestone 10 final review/preparation, owner: user with Codex
  assistance. Product head `58ca1b9` includes the human-committed Milestone 9;
  this supersedes the prior uncommitted/Milestone-10-not-started status below.
  Correct branch `feat/saved-trips-dashboard`; initially clean tracked tree and
  preexisting untracked `.vscode/`. No product code changed during final review.
- Fetched origin main successfully after sandbox FETCH_HEAD permission denial
  and approved escalation. Remote main/FETCH_HEAD remain `15fda2e` (PR #11 merge),
  **0 behind / 8 ahead**. Local main is stale at `1b7187b`; its broad diff includes
  previously merged prerequisite PRs. Scoped origin/main...HEAD diff: **53 files,
  4271 insertions, 99 deletions** before final handoff documents. No backend,
  migrations, workflows, environment-example or ignore changes in PR #12.
- Reviewed list/detail DTOs against actual Pydantic response fields, relative
  native client/cookie/runtime validation/error behavior, account/route request
  lifecycle, creation/navigation integration and backend owner/resource filters.
  Production readers use the real endpoints, not test fixtures. Live execution
  still pending; static/source review is not a new ownership test pass.
- Tracked-path checks found only placeholder .env.example among environment/key/
  credential/export/temp/screenshot/editor paths checked. High-confidence secret
  pattern scans of current tracked content and eight branch commits had no
  matches. No claim of exhaustive secret detection. Lockfile changes are the
  intentional pinned router dependency plus two transitive packages/peer metadata.
- Final Windows Node 24.22.3 frontend **479 passed / 24 files** (25.49s);
  lint/typecheck/build exit 0, 128 modules in 321ms. Existing Python 3.12 backend
  **434 passed, 136 skipped** (20.89s), existing Starlette/httpx deprecation
  warning. Ruff format reports **77 files already formatted**, lint passed,
  mypy **no issues in 40 source files**. Remote-base diff whitespace passed.
- Explicit final opted-in PR #10 PostgreSQL regression run: **14 setup errors**
  (0.94s), missing TEST_DATABASE_ADMIN_URL, zero ownership assertions executed.
  Existing pytest-cache permission/deprecation warnings remain. No fallback to
  development DB, backend security changes or real Google/provider calls. Local
  configuration was loaded by the established runner without values printed.
- Milestone 9's actual Chrome fixture screenshots/23 measurements are reused as
  historical browser evidence, not described as a new Milestone 10 browser run
  or live FastAPI/PostgreSQL verification. Hosted CI, real Google/form/persistence/
  cross-owner browser checks, screenshot upload, screen-reader/zoom/history-cache
  checks and teammate review remain incomplete. No new product-code blocker was
  identified within the reviewed diff; recommend draft PR until these gates clear.
- Prepared [complete PR text](pr12-pull-request.md) and
  [final review/publishing handoff](pr12-final-review.md) with acceptance status,
  architecture/tradeoffs, follow-ups, five junior SWE questions and human-only Git/
  website instructions. These two new documents and this memory evidence are the
  only final-preparation edits; review/commit them explicitly if desired and keep
  editor settings excluded. No commits, pushes, merges or PR creation by Codex.

- 2026-11-24 PR #12 Milestone 9, owner: user with Codex assistance, started on
  `feat/saved-trips-dashboard` at human-reviewed/committed Milestone 8 `9bc3892`.
  Initial tracked tree clean; preexisting untracked `.vscode/` retained. This
  supersedes the prior milestone's uncommitted status below.
- Focused UX changes: existing-surface grouping of detail facts, min-width and
  long-text wrapping, detail title spacing/line height, 44px back-link target at
  default root font size, visible card keyboard outline inset inside its clipped
  border, and atomic detail error alerts. Shared date/currency/duration helpers
  and API/auth/state architecture unchanged. No provider imagery, new library,
  backend/schema/security change or unrelated page redesign.
- Added [Saved trips guide](SAVED_TRIPS.md): actual component responsibilities,
  compact list/full metadata contracts, cookie auth versus backend ownership,
  request lifecycle/cancellation, pagination/order/refetch, recovery and honest
  itinerary limits, local launch and manual live-verification steps. Updated
  root/frontend README, DESIGN and CHANGELOG to reflect implemented metadata
  functionality instead of older planned-CRUD/shell-only descriptions.
- Local Chrome **151.0.7922.174** with existing Playwright installation ran an
  isolated HTTP-fixture smoke check against Vite on 127.0.0.1:5177. **23 layout
  measurements** passed with zero horizontal overflow: empty/one/20 trips at
  320, 390, 768, 1024 and 1440px; long details at all five widths; loading/error/
  guest states. Details used 120-character title, 200-character destination and
  approximately 4000-character multiline preferences. Screenshots of tablet
  cards, mobile details and keyboard focus were visually inspected.
- Browser fixture checks passed actual keyboard Tab/Enter to the UUID card URL,
  independent details reload and back navigation/dashboard reload, date/currency
  display, error → retry → empty/loading/success, and existing form review/save →
  dashboard with one intercepted POST. Focus outline computed as 3px solid with
  -3px offset. No browser page errors. These checks mock /me/trip/health HTTP in
  a separate browser context and do not prove real Google/PostgreSQL/ownership.
  Scratch runner, screenshots and metrics remain ignored local tmp evidence.
- Frontend actual pinned Node 24.22.3 checks: **479 passed in 24 files** (23.71s),
  lint/typecheck/build passed. Vite built 128 modules in 356ms. Editor diagnostics
  and whitespace diff checks passed. Backend existing Python 3.12 database-free
  pytest: **434 passed, 136 skipped**, one existing Starlette/httpx deprecation
  warning (7.94s). Ruff format: **77 files already formatted**; lint passed;
  mypy: **no issues in 40 source files**. No tests/assertions weakened.
- Live-service verification remains blocked: Docker was not found on this
  shell's PATH or the usual Docker Desktop CLI path, and no frontend/backend/DB
  listeners were observed initially. Explicit current uv/env-file PR #10
  PostgreSQL run again produced **14 setup errors** (0.75s), missing
  TEST_DATABASE_ADMIN_URL; no ownership assertions executed. Existing pytest
  cache-permission/deprecation warnings remain. No substitute development DB,
  real sessions or provider requests were created. No environment values printed
  or environment-file edits; the documented runner loads local configuration.
- The VS Code task launcher returned no invocation context, so the temporary
  verification Vite process was started directly. An initial root-directory
  launch returned 404 and was corrected to the frontend directory; its generated
  root cache was removed after verifying the exact workspace target. Initial
  fixture routing also intercepted source-module URLs; restricting it to the
  actual /api namespace fixed the fixture runner before the successful run above.
  These were verification-harness issues, not product defects.
- Remaining human checks are detailed in the guide: start Docker/PostgreSQL and
  backend using local configuration, sign in through configured Google origin,
  save/reload/direct details, test two isolated accounts and missing/private 404,
  actual history cache, mobile menu/keyboard/screen reader and 200% zoom. Hosted
  history/static fallback remains planned. No live authenticated end-to-end pass
  or WCAG certification is claimed. No commits, pushes or merges by Codex;
  Milestone 10 has not begun.

- 2026-11-24 PR #12 Milestone 8, owner: user with Codex assistance, started on
  `feat/saved-trips-dashboard` at human-reviewed/committed Milestone 7 `ca9f072`.
  Initial tracked tree clean; preexisting `.vscode/` retained. This supersedes
  the previous milestone's uncommitted status below.
- Audited Vitest/JSDOM/Testing Library setup, existing component/auth/HTTP mocks,
  frontend scripts and both GitHub Actions workflows. Existing suites already
  cover most requested client/dashboard/detail/creation cases; the
  [coverage matrix](saved-trips-testing.md) maps all 24 requirements without
  treating frontend mocks as proof of backend ownership.
- Added [App HTTP-boundary integration tests](../frontend/src/App.savedTrips.integration.test.tsx)
  for canonical card-to-details and creation navigation, auth-before-detail
  loading, expired-session recovery through actual /me, repeated 403 after valid
  account check, logout of rendered details, honest itinerary-unavailable behavior
  for draft/ready/archived, and literal rendering of server preferences. These
  use actual App/router/provider/client with only fetch responses mocked.
  Native document links are reproduced with href/remount, not claimed browser E2E.
- Added a late rejected old-route request regression to the existing
  [details tests](../frontend/src/routes/TripDetailsPage.test.tsx). Extracted
  reused typed synthetic [trip fixtures](../frontend/src/test/tripFixtures.ts)
  and [deferred promises](../frontend/src/test/deferred.ts). No production source,
  dependency, backend authorization or workflow changes; no real provider calls.
- Actual existing Node 24.22.3 results: focused new App/details run **29 passed
  in 2 files** (3.66s); full `npm run test -- --run` **479 passed in 24 files**
  (21.76s), **10 new cases** over Milestone 7. Lint and typecheck exited 0;
  production build exited 0, 128 modules in 330ms. Existing creation/CSRF,
  cancellation, dashboard retries, formatting and history regressions remain green.
- Existing Python 3.12 venv database-free `python -m pytest -q`: **434 passed,
  136 skipped**, one Starlette/httpx deprecation warning (15.94s). Confirmed PR
  #10 integration tests still cover owner filtering, indistinguishable other-owner/
  missing 404, cursor ownership/order, spoofing/CSRF and revoked/expired sessions.
- Explicit documented uv/env-file ownership run initially hit a sandbox uv-cache
  lock denial; approved escalation ran collection. It then produced **14 setup
  errors**, zero ownership assertions executed, because TEST_DATABASE_ADMIN_URL
  is missing from the local test environment. Never substituted the development
  database or weakened fixture guards. The run also warned about pytest cache
  permissions and existing Starlette deprecation; no credentials were printed.
  Root environment values were loaded only through the existing documented
  runner, with no environment-file edits or values exposed.
- Frontend CI already uses npm ci then lint/typecheck/Vitest --run/build on the
  pinned Node version. New tests require no database or credentials and match
  discovery; local passes establish command compatibility, not a hosted Actions
  result. Backend CI separately provisions PostgreSQL and explicit test admin URL.
  Local real ownership pass remains unverified pending that test configuration.
- Remaining manual checks: real login/save/PostgreSQL/reload/cross-owner denial,
  real browser history cache, responsive/mobile, keyboard/screen-reader focus,
  and deployed history fallback. No commits, pushes or merges by Codex. Work
  remains local for review; Milestone 9 has not begun.

- 2026-11-24 PR #12 Milestone 7, owner: user with Codex assistance, started on
  `feat/saved-trips-dashboard` at human-reviewed/committed Milestone 6 `27f224d`.
  Initial tracked tree clean; preexisting untracked `.vscode/` preserved.
  PR #11 merge `15fda2e` is already in this branch and is the local origin/main
  tip; local main is older `1b7187b`. This supersedes older unmerged-PR #11 and
  uncommitted-Milestone 6 statements below. No fetch/merge performed by Codex.
- [Saved confirmation](../frontend/src/features/trip/TripSaved.tsx) now links to
  My Trips and canonical UUID details. Existing POST/form behavior is unchanged.
  The dashboard mounts on entry and reads current first-page data; no mounted
  dashboard/cache exists on the creation route to invalidate. Native links do
  not prefetch or submit again. Existing details Back link remounts the list.
- [AuthProvider](../frontend/src/features/auth/AuthProvider.tsx) now handles
  persisted pageshow by hiding private children behind loading and reusing the
  guarded session checker. Valid auth remounts a fresh account-keyed reader;
  expired/unknown auth issues no new protected read. Normal pageshow is ignored,
  pending session checks are shared and listeners cleaned up. Existing focus/
  online/visibility checks remain; same-account ordinary checks do not refetch
  trips. No new auth client or backend session/security behavior.
- [List hook](../frontend/src/features/trip/useSavedTrips.ts) now synchronously
  guards pending refresh/page actions, preventing duplicate cursor history before
  React disables controls. Preserve server updated_at descending, UUID ascending
  order, existing next/previous cursors and current-page counts; refresh/entry
  reset to page one. Dashboard explains ordering. Shared date/duration/budget
  helpers remain; nullable confirmation budget wording now matches details.
- [Freshness tests](../frontend/src/features/trip/SavedTripsFreshness.test.tsx)
  add **9 cases** using native clients/provider with isolated HTTP fixtures:
  existing form save to fresh dashboard, details return/order, persisted history
  recovery/expiry, pending auth deduplication, pagination/reset, rapid request
  actions/cursor regression and nullable confirmation budget. Native document
  navigation is reproduced by URL/remount, not claimed as browser execution.
- Actual existing Node 24.22.3 checks: focused creation/dashboard/freshness run
  **51 passed in 3 files** (5.36s); initial full run **467 passed in 23 files**
  (23.79s); final run after two regression cases **469 passed in 23 files**
  (17.23s). Lint, typecheck and production build passed; Vite built 128 modules
  in 443ms. Editor diagnostics and diff whitespace checks passed. No new
  dependencies, API client changes, backend changes, polling or private storage.
- Live Google/PostgreSQL, browser cache selection/visuals/mobile/keyboard,
  backend tests and deployed refresh were not rerun. No future PR #11 merge is
  needed; remaining integration verification is an authenticated form save
  through local persistence to dashboard/details and real browser Back/Forward.
  Production history/static serving remains planned. See
  [ADR 0016](adr/0016-trip-navigation-freshness.md) and the
  [manual checklist](runbooks/saved-trips-dashboard.md#milestone-7-freshness-checks).
  No environment values read or changed. Work remains local for human review;
  no commits, pushes or merges by Codex. Milestone 8 has not begun.

- 2026-11-24 PR #12 Milestone 6, owner: user with Codex assistance, started on
  `feat/saved-trips-dashboard` at `a8d20da`. The human reported Milestone 5
  complete/reviewed; its older uncommitted status below is superseded. Initial
  tracked tree clean, preexisting untracked `.vscode/` preserved.
- Replaced the route shell with [TripDetailsPage](../frontend/src/routes/TripDetailsPage.tsx),
  [useSavedTrip](../frontend/src/features/trip/useSavedTrip.ts) and presentation-only
  [SavedTripDetails](../frontend/src/features/trip/SavedTripDetails.tsx). Existing
  card UUID links and React Router remain; details load through existing getTrip
  independently of dashboard state. Shared calendar/currency/traveler helpers,
  nullable fields, interests and free-text preferences are rendered safely.
- Confirmed auth gates reads. Account/trip keys discard old state; cleanup abort
  and active checks reject late results. Invalid IDs, identical missing/private
  404, explicit 401/403 account recovery, server/offline/timeout errors and retry
  are handled. Auth provider, API client, backend ownership and dependencies are
  unchanged. The response cannot establish itinerary presence: the page explains
  unavailable itinerary information instead of claiming absence or inventing
  activities. [ADR 0015](adr/0015-saved-trip-details.md) records the local-hook
  extension and contract limit. No future generation/edit/export controls.
- Actual frontend gates with existing Node 24.22.3: focused route/app tests
  **23 passed in 2 files** (3.25s), then full suite **460 passed in 22 files**
  (17.55s), including **19 new details cases**. Lint, typecheck and production
  build exited 0; Vite built 128 modules in 340ms. Editor diagnostics had no
  errors for the new hook/page/view/tests. Native client mocked-HTTP coverage
  includes auth resolution, direct entry, fields/nulls, errors, explicit retry,
  timeout, malformed responses, logout/account/route races and Strict Mode.
- Live Google/PostgreSQL, backend integration suite, browser visuals,
  screen-reader and hosted refresh were not reverified. Production history/static
  serving remains planned. Manual steps are in the
  [details checklist](runbooks/saved-trips-dashboard.md#milestone-6-details-checks).
  PR #17–#20's individual assignments were not established by inspected local
  documentation; stable ID/version/canonical read and itinerary section support
  later feature work without asserting those contracts already exist.
- No environment values read/changed, dependency installation, backend changes,
  commits, pushes or merges by Codex. Work is local for review; Milestone 7 has
  not begun.

- 2026-11-24 PR #12 Milestone 5, owner: user with Codex assistance, started on
  `feat/saved-trips-dashboard` at human-committed `3bfc6c6`. The human reported
  Milestone 4 complete/reviewed, superseding its older uncommitted status below.
  The human defined Milestone 5 as dashboard state/recovery hardening, superseding
  earlier forecasts assigning canonical details to this milestone. Full details
  remain future work. Initial tracked tree was clean; `.vscode/` preserved.
- [Dashboard recovery](../frontend/src/features/trip/SavedTripsDashboard.tsx) now
  presents distinct account/loading, successful empty/populated and failure
  states. Confirmed guests have a visible sign-in action using the existing
  navigation helper, navigation-loss warning, duplicate guard and safe failure
  text. The empty first page has an inline creation link. Atomic status/alert
  feedback, labelled errors and user-initiated recovery focus are covered.
- Read HTTP 403 now normalizes to frontend FORBIDDEN, not CSRF_FAILED. Create
  403 retains its existing CSRF behavior. [Typed recovery metadata](../frontend/src/features/trip/savedTripsFeedback.ts)
  selects explicit existing account checks for 401/403/auth configuration errors
  and explicit request retry for network/server/timeout/response failures. A
  valid account check neither overrides a repeated denial nor fabricates logout.
  Existing /me expiration notices establish the next account state; there is no
  automatic retry/redirect loop or forced account mutation from a trip error.
- The account-keyed request hook is unchanged: unknown/guest/signing-out states
  mount no list fetcher, refresh removes old cards, and logout/account changes
  abort/discard prior state. Late responses cannot restore hidden data. Retry
  requests the first page once per accepted action and focuses the resulting
  status/error. Signing out cancels local recovery-focus intent, preserving
  existing account-control focus. No raw response/error/token text is exposed.
- Verification on Windows with the existing pinned runtime and dependencies:
  initial focused API/dashboard/route run **170 passed in 5 files** (3.30s);
  final `npm run test -- --run` **441 passed in 21 files** (6.71s), including
  **17 new HTTP-boundary dashboard state cases** and **2 new read-denial cases**.
  `npm run lint`, `npm run typecheck`, and `npm run build` exited 0. Editor
  diagnostics and diff checks passed. The new tests use native client/auth
  composition with mocked HTTP and deterministic timeout timers; prior account
  switch, Strict Mode, creation/CSRF, routing and formatting regressions passed.
- Covered auth loading/guest/unknown, list loading/populated/empty, 401 expiry
  recheck, 403 repeated denial, 500/503, auth configuration outage, offline/
  ten-second timeout, explicit retry success/failure/focus, blocked sign-in
  navigation and real client sign-out during pending list reads. Fixtures
  ignoring abort cannot repopulate the dashboard. No live Google, PostgreSQL,
  backend suite, browser/screen-reader, hosted CI or deployment check was run
  for this milestone; the [state matrix](runbooks/saved-trips-dashboard.md#milestone-5-state-checks)
  is manual guidance, not claimed live execution.
- Backend contracts/security, auth infrastructure, request hook, proxy,
  dependencies/lockfile and environment values were not changed. The referenced
  environment file's secret values were not read. [ADR 0014](adr/0014-dashboard-state-recovery.md)
  records the policy and revised scope. Work remains uncommitted for review;
  no commit, push or merge by Codex. Milestone 6 has not begun.

- 2026-11-24 PR #12 Milestone 4, owner: user with Codex assistance, started on
  `feat/saved-trips-dashboard` at `f04b9a0`. The human reported Milestone 3
  complete/reviewed and committed it; this supersedes its older uncommitted
  status below. Initial tracked tree was clean; untracked `.vscode/` preserved.
- Added [SavedTripsPage](../frontend/src/routes/SavedTripsPage.tsx), a responsive
  [TripCard](../frontend/src/features/trip/TripCard.tsx) grid and current-page
  count. Existing typed summaries flow through the unchanged account-keyed hook
  and dashboard/list props. Cards make no requests and retain stable UUID keys.
  They omit travelers/budget/interests absent from the collection DTO. Loading,
  empty and error surfaces reuse existing recovery/state behavior and Roam CSS
  tokens; no images, Maps integration or paid service is introduced.
- [Shared formatting](../frontend/src/features/trip/tripFormatting.ts) renders
  calendar dates in UTC with original time attributes, calculates inclusive days,
  and centralizes traveler/currency display for existing review/saved views.
  Budgets remain per person for the entire trip, with explicit currency codes
  and null distinct from zero. Unit cases cover local timezone differences,
  one-day/leap/DST/year boundaries, USD/EUR and currency fraction digits.
- Added pinned React Router **8.5.3** for `/`, `/trips`, `/trips/:tripId` and
  frontend not-found composition; old `/#my-trips` redirects. Registry engine/
  peer metadata matched pinned Node **24.22.3** and React/DOM **19.3.1**. The
  lockfile adds the router plus two dependencies and npm optional-peer metadata;
  existing package versions are unchanged. Native anchors preserve browser
  navigation. The detail URL is only an honest shell: no canonical detail fetch,
  existence/ownership claim or Milestone 5 implementation. Existing auth, API,
  proxies, backend contracts and migrations are unchanged. [ADR 0013](adr/0013-saved-trip-cards-and-navigation.md)
  records decisions and production history-fallback limits.
- Frontend gates on Windows, existing Node **24.22.3** / npm **11.19.1**:
  `npm run test -- --run` **422 passed in 20 files** (13.91s), including **30 new
  formatting/card/route cases**. `npm run lint`, `npm run typecheck`, production
  build and `npm ls --depth=0` exited 0. Existing review assertions were updated
  for the intended currency-code/date/traveler presentation. API payloads and
  save/auth production logic were not changed. No commit, push or merge by Codex.
- Isolated headless Chrome verified the built UI with synthetic intercepted
  HTTP in an America/Los_Angeles context. **15 layout/state cases** had no
  horizontal overflow: populated at **320/390/768/1024/1440px**, long names at
  **320/768/1440px**, empty/error/loading at **320/1440px**, and doubled text at
  **768px**. Observed grid columns were **1/1/2/3/3** at the populated widths.
  Desktop/mobile and empty/error screenshots were visually inspected; card
  metadata/footer alignment and wrapping were reviewed. No page errors occurred.
- Keyboard Tab/Enter reached the creation CTA and first card link, View Trip
  reached the shell and returned to My Trips, and mobile Menu/Escape restored
  trigger focus. Browser checking found a real cross-page fragment bug: the
  creation form stayed offscreen at top **1316.91px**, scrollY 0, after mounting.
  A home-fragment layout effect now focuses Destination and scrolls the mounted
  target. Final observed form top **103.91px**, destination focus true; a route
  regression test covers this. Full detail behavior remains Milestone 5.
- The integrated browser could not reliably emulate requested viewport widths;
  final evidence uses isolated headless Chrome. A temporary Playwright **1.65.1**
  runtime (two packages) was installed only under ignored scratch tooling, not
  project dependencies. Browser fixtures/scripts/screenshots are outside shipped
  source. Live Google, real owner data/PostgreSQL browser integration, backend
  suite, screen-reader/cross-browser, hosted CI and deployment were not verified.
  The [manual checklist](runbooks/saved-trips-dashboard.md#milestone-4-visual-checks)
  distinguishes fixture observations from remaining human/live checks.
  This milestone is locally implemented and uncommitted for review; Milestone 5
  has not begun.
- Final editor diagnostics, diff whitespace and changed-document local-link
  checks passed. Card titles use second-level headings below the page's primary
  heading. The temporary preview was stopped and a connection check returned
  ECONNREFUSED; isolated headless browser sessions were closed. Scratch visual
  tooling/evidence remains ignored and is not a product dependency or dataset.

- 2026-11-24 PR #12 Milestone 3, owner: user with Codex assistance, started on
  `feat/saved-trips-dashboard` at human-committed `f535be9`. The human reported
  Milestone 2 complete/reviewed; that supersedes its older uncommitted/review
  status below. Initial tracked tree was clean; untracked `.vscode/` preserved.
- Added a minimal [My Trips section](../frontend/src/features/trip/SavedTripsDashboard.tsx)
  on the landing page with desktop/mobile `#my-trips` navigation. It reuses
  useAuth and the typed list client. Confirmed auth mounts a user-ID-keyed
  child; sign-out initiation, logout, unknown auth and account changes unmount
  its data/request state while preserving the creation form. The user ID is
  never sent to determine ownership. [The hook](../frontend/src/features/trip/useSavedTrips.ts)
  separates requests from a presentation-only list, with loading, successful
  empty/populated, safe error, explicit retry/refresh and bounded cursor pages.
- Effect dependencies are primitive cursor/attempt values, not auth/profile
  objects or callbacks. Cleanup aborts and marks each request inactive; late
  successes/failures are ignored, including substituted requests ignoring abort.
  Same-account auth refresh does not refetch trips. No polling, persistence,
  shared cache, new dependency, API/backend/auth behavior change or detail route.
  [ADR 0012](adr/0012-saved-trips-dashboard-state.md) records the scoped local-hook
  decision superseding the earlier TanStack recommendation for this consumer.
  Explicit Refresh trips is required after save or external data changes.
- Windows, existing pinned Node **24.22.3** and installed dependencies: focused
  dashboard/form/auth/header/app tests **67 passed in 5 files** (4.90s); full
  `npm run test -- --run` **392 passed in 17 files** (9.62s), including **24 new
  dashboard cases**. `npm run lint`, `npm run typecheck`, and `npm run build`
  exited 0. Editor diagnostics and `git diff --check` passed; changed docs had
  no broken local file links. No installation or persistent PATH change.
- Checks exposed test synchronization assumptions: a new empty-page assertion
  initially observed loading instead of completed status; logout assertions
  assumed no concurrent trip GET; an existing save regression observed new
  account text before passive cancellation cleanup. Tests now wait for the
  relevant result/abort and assert exactly one correctly protected logout
  independently of unrelated GET ordering. The late-save privacy assertion
  remains; production save/auth code was unchanged. Final results are above.
- Tests substitute HTTP or client promises; no live Google, browser/PostgreSQL
  integration, responsive browser, screen-reader, backend suite, hosted CI or
  deployment run was performed for this milestone. The [manual checklist](runbooks/saved-trips-dashboard.md)
  is instructions, not claimed execution. Milestone 4 visual design and detailed
  routing remain unimplemented. Changes remain uncommitted for human review;
  no commit, push or merge by Codex.

- 2026-11-24 PR #12 Milestone 2, owner: user with Codex assistance, on
  `feat/saved-trips-dashboard` at `15fda2e`. The human updated the branch after
  the earlier PR #7 baseline blocker; local Git now includes the PR #11 merge.
  Before implementation there were no tracked edits, only untracked `.vscode/`,
  which was preserved. This supersedes the earlier branch-baseline blocker only.
- Extended the [existing trip client](../frontend/src/api/trips.ts), retaining
  PR #11's create request/response and auth conventions. Added TripSummary,
  TripListResponse and TripListOptions; TripResponse extends the summary.
  `listTrips(options?, signal?)` and `getTrip(id, signal?)` require 200/JSON and
  runtime-validate/copy documented metadata. UUIDs, calendar dates, audit strings,
  safe integer money/version, required-nullable fields and cursor syntax are
  checked. Unknown budgets stay null. No itinerary/owner fields are synthesized.
- Reads use the existing relative `/api/v1/trips` path and same-origin cookies,
  without reading CSRF/bearer cookies, supplying owner IDs or storing tokens.
  A private helper shares the prior create fetch/body deadline, cancellation
  and cleanup. TripApiError now has safe load-specific messages and read 404
  RESOURCE_NOT_FOUND; create CSRF, validation and uncertain-save messages remain
  covered by the unchanged creation tests. No automatic retry is introduced.
- Windows, pinned Node **24.22.3**, existing installed dependencies: focused
  Vitest **123 passed in 2 files** (2.48s); full `npm run test -- --run`
  **368 passed in 16 files** (14.80s), including **67 new read-client cases**.
  ESLint (`node node_modules/eslint/bin/eslint.js .`) and strict TypeScript
  (`node node_modules/typescript/bin/tsc -b --noEmit`) exited 0; `npm run build`
  passed TypeScript build and Vite production build. The node commands used the
  existing portable pinned runtime by absolute path, with no installation or
  persistent PATH change. Editor diagnostics and `git diff --check` passed;
  changed documentation had no broken local file links.
- The initial focused run passed 122 tests and failed one pagination fixture
  because it returned the same consumed Response twice. Returning a fresh mock
  response fixed the fixture; the focused and full runs above then passed.
  Tests use mocked fetch and do not establish live PostgreSQL/Google behavior.
  Backend tests, browser UI, hosted CI and deployment were not run for this
  client-only milestone. Backend contracts, authentication, UI, proxy, migrations,
  dependencies/lockfile and credentials are unchanged. [ADR 0011](adr/0011-saved-trip-read-client.md)
  and the [API guide](trip-api.md#typescript-read-client) record the boundary.
  Work remains uncommitted for review; no commit, push or merge by Codex.
  Dashboard, routing, query-state and Milestone 3 work have not begun.

- 2026-11-22 PR #11 Milestone 3 verification/documentation, owner: user with
  Codex assistance, on clean `feat/trip-creation-integration` at human-committed
  Milestone 2 `6810e0c` (Milestone 1 `7f2ed4c`). Added the
  [integration runbook](runbooks/trip-creation-integration.md) with normal local
  startup, pinned-runtime options, explicit environment/migration commands,
  save/refresh/ownership/logout checks, troubleshooting and remaining live-Google
  human steps. Uvicorn/Vite are documented as intentionally long-running servers;
  PostgreSQL health/readiness is distinguished from dependency-free `/health`.
- Verification: pinned Node **24.22.3**, **301 frontend tests in 15 files passed**
  in **7.54 seconds**, ESLint, TypeScript and production build passed. Python
  **3.12.16**, frozen all-group sync, lock check, Ruff format (**77 files**)/lint
  and strict mypy app (**40 files**) passed. Default backend: **434 passed /
  136 opt-in skipped**; full disposable PostgreSQL 18.7 backend suite:
  **570 passed in 35.91 seconds**. Existing Starlette/HTTPX deprecation warning
  remains. Existing migrations upgraded fresh scratch databases with no schema
  drift; no dependency, migration, app or test source change was needed.
- A separate browser check exercised actual React → existing Vite proxy → FastAPI
  → PostgreSQL on independent loopback ports. Isolated headless Chrome contexts
  used real Roam session cookies, CSRF/origin validation and owner-scoped routes;
  no fetch mocks or authentication dependency overrides were used. Only initial
  identity was substituted: a temporary external wrapper called existing
  create_login_session/set_session_cookies for synthetic Alice/Bob identities.
  The wrapper's fixture route/config were never added to project source. Vite's
  normal proxy definitions/timeouts were reused with temporary target ports.
- Browser outcomes: valid form POST **201**, canonical saved confirmation,
  matching whole trip JSON after refresh via owned GET **200**, and exactly one
  owned list item. Missing CSRF **403**, client owner-ID input **422** (no extra
  records), other-owner detail **404**/empty list, guest detail **401**, logout
  **204** followed by revoked access **401**, and original trip readable **200**
  after a newly issued session. Refresh reset the local form while the database
  record persisted. These are real HTTP/database results with synthetic identity
  issuance, not proof of current Google account selection or deployed HTTPS.
- Docker Desktop was initially stopped and was started for verification. One
  independent generated-credential PostgreSQL container, registered test scratch
  databases, temporary wrapper/config/log directory, test servers and isolated
  browser contexts were removed. Existing development container state/mounts and
  Docker volume inventory matched before/after. No development DB write, real
  Google/provider call, credential/environment edit, application auth bypass,
  project dependency/lockfile or CI change. The integrated browser tool returned
  missing-page errors, so the real-HTTP check used an already cached Playwright
  runtime with isolated Chrome profiles; no project package was added.
- Updated current docs to distinguish observed PostgreSQL/session persistence
  from the still-unreported live-Google human smoke check requested in this
  session. No claim is made for that external check, production TLS, hosted CI
  or teammate approval. Milestone 3 changes are documentation only and remain
  uncommitted for review; no commit, push, merge or PR creation by Codex. Older
  Milestone 2 planned/uncommitted statements are historical and superseded here.

- 2026-11-22 PR #11 Milestone 2 completion, owner: user with Codex assistance,
  on `feat/trip-creation-integration`. Human committed Milestone 1 as `7f2ed4c`;
  implementation began clean at that commit on 2026-11-21. Added explicit blank
  destination IANA timezone, frontend validation, draft/API mapping, and local
  review → authenticated Save → canonical server-confirmed success. The backend
  still supplies the default title. Dates remain calendar strings, money remains
  exact integer cents, and no owner/status/version is sent. NUL/lone-surrogate
  text and unsupported/offset timezone inputs are rejected before POST; backend
  validation remains authoritative when timezone databases differ.
- A small reviewed-trip controller holds idle/saving/error/saved state and is
  keyed by account availability/user ID. Logout/account changes/unmount abort
  pending work and discard canonical confirmation; editable parent form state
  remains. Ref/abort checks prevent late responses from displaying old-account
  data. Save uses an immediate in-flight guard and disables Save/Edit while
  pending; it never runs from an effect or automatically retries. Cancellation
  does not undo a server commit, and uncertain errors do not claim otherwise.
- Recognized server fields return to the original form with safe inline errors,
  server-validation summary and first-invalid focus. Editing clears only the
  edited field's server error. General/network/timeout failures keep review
  editable. Missing/unknown auth blocks Save; a 401 refreshes the existing auth
  snapshot, while CSRF failure offers existing Google navigation with an explicit
  draft-loss warning. Validated 201 alone renders canonical saved data; explicit
  Create another trip resets local values. No new dashboard, route or saved-trip
  editing is implemented. [ADR 0010](adr/0010-trip-creation-integration.md) and
  [the form guide](trip-creation-form.md) document the implemented behavior.
- Initial async error coverage reproduced an alert appearing before passive
  focus moved. Review/error/success/first-invalid focus now uses layout effects,
  following existing account-control conventions. Background account updates do
  not request review focus. Original form/auth/navbar behavior remains covered.
- Verification on pinned Node **24.22.3**: **301 tests in 15 files passed** in
  **11.17 seconds**, plus full ESLint, TypeScript check and production build.
  Includes 20 save-flow HTTP/component cases, 12 new timezone/text validation
  cases, and two mapping cases (34 more tests than Milestone 1). Coverage includes
  exact payload/CSRF, deferred success, repeated clicks, 401/403/422/500/502/503,
  network/invalid responses/timeouts, raw-input preservation, focus, signed-out/
  loading/unknown auth, logout/account-change races, unmount and new-trip reset.
  Changed-code editor diagnostics and diff checks passed. No backend tests were
  rerun because backend application/test/migration code is unchanged; full
  backend regression and real persistence checks remain Milestone 3.
- Browser checks used the built frontend on a temporary loopback preview with
  page-only synthetic fetch/CSRF fixtures. Form, review, saved and server-error
  states had no horizontal page overflow at **320/390/768/1440px** (16 cases).
  Save/Edit tap heights were about **52.4px**. Keyboard Enter review/save/reset,
  heading/error/reset focus, canonical returned title, one successful POST, and
  422 preservation of raw spaced inputs were observed. Initial tool-level route
  mocking did not establish auth; successful checks used page-local fixtures.
  This is not real Google sign-in, database persistence, screen-reader or full
  accessibility certification. Temporary preview was stopped after checks.
- Updated design, API/form/auth guides, contributor/handoff guidance and relevant
  README statements for the actual save flow; older dated client-only notes are
  superseded. No backend behavior, auth implementation, navbar, proxy, project
  dependency/lockfile, environment/credential, migration, CI or development data
  changed. Milestone 2 remains uncommitted for human review. No commit, push,
  merge, PR creation or Milestone 3 live verification by Codex.

- 2026-11-21 PR #11 Milestone 1, owner: user with Codex assistance, on clean
  `feat/trip-creation-integration` at `de15c3b`. Git confirms CRUD merged as PR #9
  at `82e53f6` and navbar as PR #10 at `de15c3b`; this supersedes older pending
  navbar merge notes below. Added the typed [trip client](../frontend/src/api/trips.ts)
  for POST `/api/v1/trips`, exposing auth's existing CSRF reader for reuse without
  changing logout/session/OAuth behavior. [ADR 0010](adr/0010-trip-creation-integration.md)
  records the human-approved native-fetch scope and pending UI milestones.
- The client sends same-origin cookies, a session-bound CSRF header and an
  allowlisted JSON payload; it rejects redirects, requires 201/JSON, validates
  runtime response fields, and copies only documented data. Known error status/
  codes and allowlisted validation fields become safe frontend messages; raw
  server messages, SQL, arbitrary detail keys and invalid request IDs are not
  exposed. Response money remains nullable per the backend DTO. No owner ID,
  bearer reading/storage, automatic retry, or generic request framework added.
- A ten-second timer bounds fetch/body reading; cancellation remains AbortError,
  timers/listeners are cleaned up, and uncertain outcomes do not claim a server
  commit was undone. One invocation sends at most one POST, not an exactly-once
  guarantee across user retries. The UI still performs only local review: no
  timezone field, Save action, success screen or live trip persistence through
  the form yet. Those remain Milestones 2–3; no database/Google calls were made.
- Verification: **267 tests in 13 files passed** on pinned Node **24.22.3** in
  **5.32 seconds**, including 56 new trip-client cases and one new HTTPS CSRF
  case. Full ESLint, TypeScript check and production build passed. Initial gates
  also passed on installed Node 24.6.0/npm 11.5.1, but that Node is below the
  declared project minimum; final gates used the README's npm-exec pinned-runtime
  workflow without changing project dependencies. Changed-file editor diagnostics
  were clear. Tests use mocked fetch only; existing auth/form/navbar regressions
  passed. They do not prove live persistence, browser Google login or hosted CI.
- Corrected the stale frontend README proxy claim and current handoff merge
  status; design/instructions document the client-only milestone and native-fetch
  exception. Backend, form, styling, navbar, proxy, credentials/environment,
  package manifests/lockfile, migrations, database and CI were not changed.
  Milestone 1 is uncommitted; human review/commit and hosted CI remain pending.
  No commit, push, merge, PR creation or Milestone 2 implementation by Codex.

- 2026-11-20 merge reconciliation, owner: user with Codex assistance. Git shows
  Trip CRUD merged into main as `82e53f6` (PR #9), including commits `ac3d905`,
  `24ea8af` and `86ce503`. Navbar work is committed as `8491e11` on
  `feat/navbar-overhaul`. The user started a no-commit merge of origin/main
  into that branch; only this file conflicted. Both complete evidence blocks
  below are retained. Earlier uncommitted/unmerged statements describe their
  recording time and are superseded by these Git facts; hosted verification
  and teammate approval are not inferred from merge history. This merge is
  pending and uncommitted; frontend trip saving and deployment remain planned.
  The current date header and CRUD status row supersede stale planned/unmerged
  status; historical evidence blocks are preserved verbatim.
- Combined-state verification (2026-11-20): all 48 tracked frontend files match
  navbar commit `8491e11` byte-for-byte; all 82 tracked backend files match main
  merge `82e53f6`. Both original evidence blocks remain verbatim, and both
  branches' substantive documentation additions survive. All 347 local Markdown
  links resolve; no conflict markers remain. Frozen all-group sync, lock check,
  Ruff format (77 files)/lint, strict mypy app (40 files), frontend lint/types,
  production build and 210 frontend tests passed. Backend default tests passed
  434 with 136 opt-in skips; full PostgreSQL-enabled suite passed 570 in 28.38s.
  The existing Starlette/HTTPX warning remains. Docker Desktop was started after
  the initial unavailable-daemon check; subsequent tests used only a disposable
  PostgreSQL 18.7 container and fixture-owned scratch databases. Those resources
  were removed; existing development state/mounts and volume inventory were
  unchanged before/after. No application code, credentials, runtime dependencies
  or development data changed during reconciliation. This records local checks,
  not hosted CI, live Google sign-in, or production verification.

- 2026-11-19 navbar overhaul, owner: user with Codex assistance, on
  `feat/navbar-overhaul`. Replaced the stacked account block with a compact
  sticky header: three section links, active weight/rust underline, a single
  sign-in action, and named Avenir Next/Trebuchet MS navigation typography.
  The serif home wordmark remains. Mobile Menu opens a native modal side drawer
  below 56rem; Close/Escape restore trigger focus, section navigation focuses the
  destination, and a non-sticky top anchor preserves home/back-to-top behavior.
- The earlier planned manual "Check session" removal is now implemented.
  Bootstrap/focus/visibility/reconnect checks and error-state retry remain;
  provider/session APIs and local trip state are unchanged. Signed-out notices
  remain screen-reader live announcements. Draft-loss help stays attached to
  sign-in, appears on desktop hover/focus, and is inline in the mobile drawer.
  Browser testing caught Escape failing for a mouse-opened hint while focus was
  elsewhere; the window-level dismissal handler fixed that reproduced case.
- Verification: lint, TypeScript, production build, and **210 tests in 12 files**
  passed. Four new header tests cover current anchors, native-dialog controls,
  section focus, and resize dismissal. The refresh regression now exercises
  automatic focus-based checking. Editor diagnostics and diff whitespace pass.
  Independent headless Chrome used synthetic signed-out/long-name/error fixtures:
  all 18 combinations at 320/390/768/896/1024/1440px had no horizontal overflow
  and an 81px header. Mobile links/actions measured 48–56px. Keyboard skip-link,
  modal background inertness, Escape focus restoration, section focus/clearance,
  home navigation, CTA darkening and the hint-Escape regression passed. The trip
  anchor landed at about 104px below an 81px header. Desktop/mobile captures
  were visually inspected. New normal-state label/background contrast pairs
  measured 5.53:1–10.71:1; this is not a full WCAG certification.
- Verification tools ran in disposable directories/browser contexts and were
  removed. No project dependency, downloaded font, backend, environment file,
  credential, database, API, or session-policy change. No live Google/login/logout
  action was used for UI verification. Changes are uncommitted; hosted CI and
  teammate review remain pending. The dated older navbar/planned-cleanup notes
  below are superseded by this implementation.

- 2026-11-20 Trip CRUD Milestone 3, owner: user with Codex assistance, on
  `feat/trip-crud-api`. Started clean at developer-committed Milestone 2
  `24ea8af`. Added DELETE `/api/v1/trips/{trip_id}` using existing verified
  session/CSRF/origin checks. Requires one quoted positive integer `If-Match`
  version, bounded to PostgreSQL integer; missing/malformed/duplicate headers
  return safe 422. Owner-filtered SELECT FOR UPDATE precedes version disclosure:
  missing/other-owner IDs return the same 404, stale owned versions return 409
  VERSION_CONFLICT with safe integer current_version.
- Within the same transaction, any locked activity blocks deletion with 409
  LOCKED_ACTIVITY. Otherwise existing database cascades remove the trip's days
  and activities. Return empty 204/no-store only after successful commit.
  Injected commit failure proves parent/child rollback and subsequent recovery.
  Future itinerary/lock writers must acquire the same parent trip lock and enforce
  its version; no unlock/force-delete endpoint or general ETag negotiation added.
  [API contract](trip-api.md), [ADR 0009](adr/0009-trip-crud-api.md), design,
  backend setup and contributor/handoff guidance document this boundary.
- Verification: **570 backend tests passed** including real PostgreSQL 18.7
  (**29.17 seconds**); default suite **434 passed / 136 opt-in skipped**.
  Added 15 DELETE HTTP-header/response cases, one unauthenticated DELETE case,
  and 12 PostgreSQL cases covering owned deletion, cascades, preserved unrelated
  users/trips, locked protection, stale/cross-owner requests, missing/invalid
  CSRF/origin/session, revoked/expired sessions, rollback and DELETE/DELETE plus
  DELETE/PATCH races. Existing OAuth, health and migration suites passed.
- Frozen dependency sync, lock consistency, Ruff format (**77 files**)/lint,
  strict mypy app (**40 files**) and changed-code editor diagnostics passed.
  Existing Starlette/HTTPX deprecation warning remains. Full database verification
  used a separate generated-credential loopback container and fixture-owned
  scratch databases; disposable resources removed, development container
  state/mounts and Docker volume inventory unchanged before/after. No development
  database writes, real Google calls, credential/environment edits, frontend,
  dependencies/lockfile, schema/migrations, auth service or CI changes.
- All three CRUD milestones are implemented on this branch; Milestone 3 is
  uncommitted and awaits human review/commit. Hosted CI, teammate review and
  deployment verification remain outstanding. No commit, push, merge or PR
  creation by Codex. Frontend trip saving and itinerary operations remain planned.
  This supersedes older DELETE-planned notes below for this branch only.

- 2026-11-20 Trip CRUD Milestone 2, owner: user with Codex assistance, on
  `feat/trip-crud-api`. Developer committed Milestone 1 as `ac3d905`; the working
  tree was clean before this milestone. Added authenticated/CSRF-protected PATCH
  `/api/v1/trips/{trip_id}` with a strict required base_version, nonempty partial
  updates, explicit-field merging, and full effective metadata validation.
  Omission preserves values; explicit null clears only constraints. An untouched
  legacy null budget stays unknown. Create's positive-budget policy is unchanged.
- Owner-filtered SELECT FOR UPDATE, version comparison, day-record guard,
  validation, updates, version increment, flush and commit share one transaction.
  Stale owned writes return 409 VERSION_CONFLICT with integer current_version;
  missing/other-owner IDs return identical 404 before version disclosure. Any
  day record restricts this endpoint to title-only input, avoiding implicit
  itinerary/lock/budget revalidation or child mutation. Nonempty identical-value
  patches also increment once. DELETE remains unimplemented.
- PATCH's OpenAPI schema distinguishes optional fields from nullable fields;
  internal None omission markers are not exposed as client defaults. Installed
  Pydantic's schema hook requires JsonDict, verified at runtime and used without
  type ignores. Validators are shared between create and merged metadata; prior
  create/cursor/auth contracts remain covered. API guide, ADR 0009, contributor
  instructions and stale backend-foundation status text are reconciled.
- Verification: **542 backend tests passed** with disposable PostgreSQL 18.7 in
  24.71 seconds; default suite **418 passed / 124 opt-in skipped**. Includes 43
  new PATCH-schema cases, an additional unauthenticated PATCH case, and 17 new
  PostgreSQL HTTP cases. The concurrent test uses independent valid sessions
  for one user and simultaneous lock attempts: exactly one 200/version 2 and
  one 409; the stored record equals the winner. Other cases cover merged-date
  rejection, cross-owner privacy, CSRF/origin failure, clearing/omission,
  unchanged legacy unknown money, day/locked-activity preservation, and injected
  commit failure rolling back values/version/timestamp before successful recovery.
- Frozen dependency sync, lock check, Ruff format (75 files)/lint, strict mypy
  app (40 files), and editor diagnostics passed. Existing Starlette/HTTPX
  deprecation warning remains. Tests used a separate generated-credential
  loopback PostgreSQL container and fixture-owned scratch databases; only those
  resources were removed. Development container state/mounts and Docker volume
  inventory matched before/after. No real Google calls, development DB writes,
  environment/credential edits, frontend, dependencies/lockfile, migration,
  OAuth service, or workflow changes. Milestone 2 remains uncommitted; hosted
  CI and teammate review are pending. No commit/push/merge/PR creation by Codex.
  The older PATCH-planned notes below are superseded for this branch only.

- 2026-11-20 Trip CRUD Milestone 1, owner: user with Codex assistance, on
  `feat/trip-crud-api`, initially clean at `ff53069`. Implemented authenticated
  POST `/api/v1/trips`, collection GET and detail GET, with strict metadata
  schemas, owner-scoped SQL, cursor pagination, safe errors and explicit service
  transactions. [ADR 0009](adr/0009-trip-crud-api.md) and the [API guide](trip-api.md)
  record the contract. PATCH/version enforcement and protected DELETE remain
  later milestones; the frontend still does not save trips.
- New trip creation takes owner ID only from the existing verified session
  dependency and enforces its session-bound CSRF/origin checks. Unknown fields
  (including owner/status/version/provider fields) are rejected. Missing and
  other-owner detail requests share the same 404. Pagination defaults to 20,
  caps at 100, and preserves the owner filter regardless of cursor contents.
  Responses are explicit DTOs with UTC audit timestamps and no-store headers.
  Creation returns 201/Location only after commit; independent reads prove
  persistence and an injected commit failure proves rollback/no false success.
- The request policy matches positive integer-cent USD budgets and the eight
  frontend interest IDs. Title omitted/null defaults to a bounded destination
  label; explicit IANA timezone remains required for later frontend integration.
  NUL-input acceptance was reproduced and corrected before DB use; invalid
  Unicode/type/date/limit/unknown-field cases have regressions. The shared error
  envelope permits safe integer details while auth's model names and existing
  wire behavior remain; business validation does not reflect private input.
- Verification: Python 3.12.16, existing PostgreSQL 18.7 image. **481 tests
  passed** with PostgreSQL enabled in 20.58 seconds, including all prior
  OAuth/session/health tests, 99 new schema/error cases and 14 new PostgreSQL
  HTTP cases. Final default suite: **374 passed / 107 opt-in skips**. Frozen
  all-group sync, lock check, Ruff format (73 files)/lint and strict mypy app
  (40 source files) passed. Editor diagnostics reported no new-source/test errors.
  The existing Starlette/HTTPX deprecation warning remains unsuppressed.
- Database tests used an independent generated-credential loopback container
  and fixture-owned scratch databases. Docker was initially unavailable, so
  Docker Desktop was started before the successful run. Only disposable test
  resources were removed; development container ID/state/mounts and Docker
  volume-name inventory matched before/after. No development DB tables, schema,
  environment settings, user sessions or credentials were modified or printed.
  No real Google/provider call was used for automated verification.
- No frontend, dependency/lockfile, ORM model, migration, OAuth-service or CI
  workflow change. Existing CI discovers the new tests; hosted execution and
  teammate review remain pending. Milestone 1 changes are uncommitted. No commit,
  push, merge, PR creation, PATCH or DELETE implementation by Codex. This
  supersedes older blanket "trip CRUD/authorization not implemented" status
  below only for create/list/detail on this branch.

- 2026-11-19 pre-commit focus audit, owner: user with Codex assistance.
  History review traced the passive focus effect to f8f94cb; navbar commit
  a3602b6 did not change it, and 7b1e929 changed only assertions. Against the
  exact 7b1e929 component, four deterministic logout-focus cases failed (success
  and outage, each with/without Strict Mode). The layout-effect fix passed all
  206 tests in 11 files, including bootstrap/background focus preservation.
  Clean npm ci (223 packages), lint, typecheck and production build passed in
  an isolated source copy with the exact pinned Node 24.22.3 and committed lock.
  This supersedes the earlier local-runtime verification gap; hosted Ubuntu CI
  is still unverified for the uncommitted change. The first in-place clean
  install hit Vite's Windows native-module file lock; verification used an
  isolated copy to preserve the running server. No commit/push performed.

- 2026-11-19 frontend focus lifecycle fix, owner: user with Codex assistance.
  Hosted Frontend CI run 44623970894 tested commit 7b1e929 and still failed the
  logout-outage focus assertion even with waitFor. This supersedes the earlier
  assumption that waiting in tests alone was sufficient. A deterministic test
  clicking sign-out during the authenticated commit reproduced lost focus on
  the old passive effect. AuthControls now uses a layout effect for focus so an
  older effect cannot consume a newly requested action. Success/outage regression
  cases are included. All 203 tests in 11 files, lint, typecheck, build and diff
  whitespace checks passed locally with Node 24.11.1; pinned 24.22.3/hosted rerun
  remains unverified for this change. DESIGN/frontend-auth document the ordering
  correction; API, cookies, session validation and schema are unchanged.
  No new architecture decision; no commit/push performed by the agent.

- 2026-11-19 frontend CI focus-assertion fix, owner: user with Codex assistance.
  Auth integration tests now wait for effect-driven focus after bootstrap retry
  and logout recovery, rather than assuming DOM appearance means focus is ready.
  A local full-suite run reproduced the sibling logout assertion failing with
  focus on body; after the assertion updates, all 201 tests in 11 files passed.
  Lint, typecheck and production build also passed. Verification used installed
  Node 24.11.1, not CI's pinned 24.22.3; hosted CI remains to be rerun. This is a
  test-only timing correction; auth behavior and accessibility expectations are
  unchanged. No architecture decision is superseded; no commit/push performed.

- 2026-11-19 explicit human UX decision: plan to remove the manual "Check session"
  navbar button because normal users do not need it. Documented in frontend-auth,
  DESIGN and the handoff backlog. This is future work only; the current button
  and all application behavior remain unchanged. Automatic mount/focus/visible-
  tab/reconnect checks, backend session validation, /me and error-state retry
  must remain when removing the control. No new polling or expiration-policy
  change is planned. Documentation-only edit; no new application-test result
  claimed and no staging/commit/push performed.

- 2026-11-19 signed-in navbar polish, owner: user with Codex assistance.
  Human requested visual consistency for the signed-in account controls.
  Changed only auth JSX/CSS presentation: inline initials badge/name, matching
  navigation typography, subtle divider and sign-out styling, icon session
  refresh with preserved accessible name, ellipsis for long names and mobile
  wrapping. Screen-reader signed-in status and existing action/focus handling
  remain. Added an accessible refresh/identity regression. Frontend lint,
  typecheck and production build passed; Vitest 201 passed in 11 files.
  Agent reviewed desktop appearance in a separate test tab with synthetic
  profile data; responsive geometry at widths 320/390/768/1440 had no horizontal
  overflow with a long synthetic name, and keyboard Tab reached Sign out from
  Check session. Test tab returned to blank and routes removed. No real auth
  cookies, credentials or backend state were changed; no backend code changed.
  This is presentation verification, not another live Google login test.
  Editor settings were preserved; no staging/commit/push/merge performed.

- 2026-11-19 human-reported local verification, owner: human developer with
  Codex guidance. Human reported creating roam_dev role/database in pgAdmin
  under their PostgreSQL 19 server on port 5432, then successful migration
  commands after filling DATABASE_URL privately. After backend restart with
  the environment file they reported Google sign-in working; in response to
  the guided logout check they confirmed it works properly. This supersedes
  earlier missing-configuration/local-connection blocker notes below as the
  current human-reported state. The agent did not observe the browser flow,
  query the live database version, capture HTTP/cookie/UUID details, or rerun
  the automated suite on PostgreSQL 19. Other manual negative paths, exact
  response inspection, hosted CI and production HTTPS remain unverified.
  Documentation now attributes local success to the human and preserves those
  remaining gaps. No fresh test-run claim is made for this documentation-only
  edit; earlier 368 backend/200 frontend passes remain dated automated evidence.
  No actual credential file contents were printed or changed in this edit;
  no staging, commit, push, merge or PR creation performed by the agent.

- 2026-11-19 local configuration follow-up: recursive project metadata search
  found the real root .env and docker-compose.yml; no separate environment or
  Docker file was found outside dependency/cache directories. Printed variable
  names only: the existing file defined POSTGRES_DB/USER/PASSWORD/PORT, without
  any required FastAPI database/origin/Google keys. Preserved those existing
  values and appended missing app origin/callback defaults plus blank
  DATABASE_URL/Google client fields for private completion. No real credential
  was printed or committed; .env remains ignored/untracked. A read-only local
  PostgreSQL probe with those existing settings failed both inside and outside
  the sandbox (connection unavailable or authentication rejected); no database
  data or roles were changed. Docker CLI/standard Windows binary was not found
  by the agent. Docker initialization variables do not configure a separately
  installed native PostgreSQL service or a Google OAuth client. Actual chosen
  database connection and Google credentials remain pending user configuration.

- 2026-11-19 PR #9 OAuth troubleshooting, owner: user with Codex assistance.
  User requested configuration reconciliation and investigation of failed OAuth.
  Real file paths/additional Docker files were requested without asking for secret
  values; no credential file was overwritten. Existing root Compose uses variable
  references. Root environment health check printed flags only: no usable
  DATABASE_URL, Google client ID/secret or app settings were loaded. Both local
  health endpoints returned 200; /api/auth/me and /auth/google/start returned
  503 AUTH_NOT_CONFIGURED. This is a confirmed current configuration blocker,
  separate from two code defects reproduced in final review. Backend restart
  with the actual populated environment file remains necessary; live Google
  success is not verified and no real token/credential was printed.
  Fixed double decoding by removing stale wire encoding/length headers after
  HTTPX decoding; size/time bounds unchanged. Replaced lazy flow-store factory
  with one eager process-local instance; test fixtures reset it explicitly.
  Added 9 unit regressions and 2 compressed full-flow PostgreSQL cases. Before
  fixes focused regressions had 7 failures / 2 passes. After fixes: 71 focused
  tests passed; full backend 368 passed (93 PostgreSQL cases) in 70.64 seconds
  using an owned generated-credential PostgreSQL 17.0 UTC cluster, stopped and
  removed afterward; default 275 passed / 93 opt-in skips. Ruff format/check
  passed (63 files), mypy app passed (34 files), editor diagnostics clean.
  Frontend lint/typecheck/build and 200 tests in 11 files passed. Existing
  TestClient warning remains. No workflow/dependency/migration changes.
  Gitignore now protects named *.env / *.env.* files while allowing placeholder
  examples; no real environment file is tracked. Existing untracked .vscode
  settings were preserved. Docker CLI remains unavailable to the agent; new
  supplied-file reconciliation awaits the user's local paths. No commit/push/
  merge/PR creation, no developer database migration or paid/provider test calls.

- PR #9 Milestone 9 (2026-11-18), owner: user with Codex assistance, on
  `feat/google-auth-sessions`: human reported Milestone 8 complete/reviewed,
  superseding its pending-review note below. Added docs/AUTH.md for the actual
  architecture, scopes/config placeholders, route contracts, persistence,
  cookies/CSRF, React state, startup, troubleshooting, limits and planned PR #10
  ownership enforcement; added a manual first/returning-login, refresh, /me,
  logout/invalidation, callback/denial and recovery checklist. Updated relevant
  READMEs, DESIGN links, setup history and Unreleased changelog; no application,
  dependency, migration or workflow changes. No released version is claimed.
  Agent did not read the actual .env or OAuth client secret, start the developer
  database/server, or attempt live Google authentication. Agent preflight found
  no Docker CLI on PATH, native postgresql-x64-17 service Stopped, and both
  127.0.0.1:8000/health and :5173/health unreachable from the agent. These are
  local observations, not a claim about another developer's environment.
  Verification rerun: Ruff format/check passed (61 files), mypy app passed
  (34 files); default pytest 266 passed / 91 intentional database skips; full
  pytest 357 passed with no skips in 33.75 seconds against an owned disposable
  PostgreSQL 17.0 UTC cluster with generated test-only credentials. Cluster
  stopped/removed; actual developer cluster remained untouched. Frontend lint,
  typecheck/build passed, Vitest 200 passed in 11 files. Existing TestClient
  deprecation warning remains. Relative documentation links and git diff --check
  passed; ignore patterns protect actual env/client-secret paths. Docker Compose
  validation/build and hosted CI were unavailable/unrun; no live Google or HTTPS
  result is claimed. Human setup checkpoint and all live manual checklist results
  are PENDING; wait for safe user-reported observations before continuing that
  verification. Milestone 10 is unstarted. No commit/push/merge/PR created.

- PR #9 Milestone 8 (2026-11-18), owner: user with Codex assistance, on
  `feat/google-auth-sessions`: human reported Milestone 7 complete/reviewed,
  superseding its pending-review status below. Added 16 PostgreSQL auth-flow
  cases with real Authlib/joserfc verification and HTTPX fake discovery/token/
  JWKS responses, covering localhost/HTTPS cookies, stable user upsert/repeat
  login, rotation, CSRF, logout/replay, invalid claims/state, provider failure,
  expiry and commit rollback. Added two HTTPX guard regression tests plus
  global sync/async transport denial. Added 12 React/service integration cases
  and one real navigation-helper test; frontend fetch is fake by default.
  No application code, dependency, migration or workflow configuration changed.
  Evidence: Ruff format/check passed (61 files), mypy app passed (34 source
  files); default pytest 266 passed / 91 opt-in skips. Full pytest 357 passed
  without skips in 51.50 seconds against a disposable generated-credential
  PostgreSQL 17.0 UTC cluster, stopped and removed afterward. Frontend lint,
  typecheck and build passed; Vitest 200 passed in 11 files under Node 24.22.3/
  npm 11.19.1. Existing Starlette TestClient/httpx warning remains visible.
  Existing workflow discovery, database marker/fixtures and noninteractive
  Vitest commands cover these tests without Google secrets; hosted Actions
  execution and pinned remote artifact availability were not verified here.
  docs/auth-testing.md maps all 18 requested areas and remaining real-browser,
  Google, HTTPS and deployment gaps. No live provider or paid calls; no commit,
  push or merge. Milestone 8 review pending; Milestone 9 remains unstarted.

- PR #9 Milestone 7 (2026-11-17), owner: user with Codex assistance, on
  `feat/google-auth-sessions`: human reported Milestone 6 complete/reviewed.
  Hardened framework-normalized duplicate auth-cookie handling in OAuth and
  session routes, preserved pending browser bindings on unbound callbacks,
  rejected malformed supplied optional azp/at_hash claims before library checks,
  and checked provider response elapsed/size budgets per available chunk.
  Fixed case-sensitive HTTPS cookie detection and required canonical origins.
  Added safe code/status/request-ID diagnostics and distinct provider-outage
  versus denied-consent responses. ADR 0008 and the authentication audit record
  all fourteen requested security areas, regressions and remaining limits.
  No new dependency, migration, environment variable or frontend behavior.
  Evidence: Ruff format/check passed (59 files), strict mypy passed (34 source
  files), database-free pytest 264 passed / 75 opt-in skipped; final full pytest
  339 passed against a generated-credential disposable PostgreSQL 17.0 UTC
  cluster, stopped and removed after testing. This includes migrations/schema
  drift, session rotation/revocation/expiry, concurrency and atomic rollback.
  Frontend lint/typecheck/build passed and Vitest 187 tests in 9 files passed
  under Node 24.22.3/npm 11.19.1. Editor diagnostics and git diff --check passed.
  Backend retains the existing Starlette TestClient/httpx deprecation warning;
  unrelated transport migration was not attempted. CI targets PostgreSQL 18.7;
  hosted CI, live Google, production HTTPS/proxy/CSP verification remain unrun.
  Flow state remains single-process and ephemeral; rate limiting, cleanup and
  production serving are not added. Milestone 7 human review is pending;
  Milestone 8 is unstarted. No commit/push/merge performed.

- PR #9 Milestone 6 (2026-11-17), owner: user with Codex assistance, on
  `feat/google-auth-sessions`: human reported Milestone 5 complete/reviewed.
  Added a native-fetch auth service, small React state/context snapshot,
  accessible header controls, current-user bootstrap/recovery, backend-managed
  full-page login navigation, and CSRF logout. Only validated /me 200 establishes
  UI identity; 401 ends it, other failures stay unknown/recoverable. Logout waits
  for 204/401; missing CSRF/403 confirms /me once before inferring session absence.
  Focus/visibility/reconnect checks avoid polling/idle keepalive. Abort/revision
  guards cover Strict Mode and late responses after logout. Auth transitions
  preserve local trip fields; full-page sign-in discloses draft loss. No token
  storage or frontend resource authorization is added. Human preference for
  built-in React is a narrow exception to planned TanStack Query, documented in
  [ADR 0007](adr/0007-react-authentication.md) and [frontend auth](frontend-auth.md).
  Vite now forwards /auth, /api, and exact /health with query/Origin/cookies
  preserved. Installed Vite source inspection found default proxy errors expose
  callback URLs; sanitized logging and a DEBUG-serving guard prevent that path.
  No backend app/migration, trip-feature source, manifest, or lockfile changes.
  Verification: official portable Node **24.22.3** ZIP matched its published
  SHA-256; npm **11.19.1** performed a clean locked install (**223 packages**).
  Sandbox network attempts were blocked/stalled; approved network-enabled setup
  succeeded without global installation or persistent PATH edits. Lint, strict
  typecheck, production build, editor diagnostics, and `git diff --check` passed.
  Vitest **187 tests in 9 files** passed (45 new cases; prior form coverage kept).
  Tests include HTTP/HTTPS CSRF, runtime Unicode/shape guards, timeout/cancellation,
  expiry, failed logout, duplicate prevention, focus, and trip-state preservation.
  A separate browser tab on test port 5187 used synthetic responses only:
  account scroll width matched client width at 320/375/768/1440 with anonymous
  and 120-character-name states; mock logout sent the expected CSRF header,
  retained Destination, and focused Sign in. Enter on Sign in performed a full
  navigation intercepted before Google. Local proxy verification preserved query,
  Origin, Cookie, and response Set-Cookie; backend failure returned 502 with
  redacted logs. Test routes were removed, the test tab cleared, and temporary
  servers stopped; the shared tab was not navigated or edited. This supersedes
  earlier frontend/proxy-absent status only. No real credentials/Google accounts,
  paid calls, commits, pushes, merges, trip save/CRUD, or Milestone 7 work.
  Backend tests were not rerun because app/migration code is unchanged. Real Google
  consent/session/logout, production HTTPS, full screen-reader/cross-browser
  checks, shared OAuth flow storage, throttling, and retention remain unverified
  or unfinished. No full authentication/deployment certification is claimed.

- PR #9 Milestone 5 (2026-11-17), owner: user with Codex assistance, on
  `feat/google-auth-sessions`: human reported Milestone 4 complete/reviewed.
  Added `sessions`/Alembic revision `0002`, opaque 256-bit CSPRNG bearer and CSRF
  values with only SHA-256 digests in PostgreSQL, seven-day absolute and 24-hour
  idle lifetimes, login rotation, generic invalid-session rejection, current-user
  dependency, and server-side logout. The human explicitly requested
  `/api/auth/me` and `/api/auth/logout`; those replace the earlier unimplemented
  versioned session paths only. AGENTS/design/API docs record the exception.
  The verified Google callback now atomically upserts profile/revokes presented
  prior session/inserts a fresh session, sets cookies after commit, clears
  transient flow cookies, and 303 redirects to the configured app origin root.
  Primary cookie is HttpOnly; a separate readable cookie delivers a session-bound
  CSRF value for the custom header. Both are host-only/Lax, Secure with `__Host-`
  names for HTTPS. Unsafe methods through the auth dependency require matching
  cookie/header/database hashes and exact Origin (Referer fallback only if
  Origin absent). No secrets in JSON/localStorage; no Google-token persistence.
  Row locks serialize validation/activity refresh with revocation; failed/CSRF
  requests cannot refresh idle time. App origin policy loads independently of
  Google credentials. No new dependencies or signing/pepper secret is needed.
  See [ADR 0006](adr/0006-application-sessions.md) and the
  [session runbook](runbooks/application-sessions.md). This supersedes Milestone
  4's no-app-session/text-only callback behavior; OAuth validation is preserved.
  Verification on Windows/Python 3.12.16: default pytest **214 passed / 75
  intentionally skipped**; all tests with a disposable UTC PostgreSQL **17.0**
  cluster **289 passed**, including 21 new session integration tests and the new
  existing-user migration preservation test. Covers rollback, concurrent
  validation/logout, copied-token replay, cross-session CSRF, idle/absolute
  boundaries, DST-safe duration constraints, and callback → me → logout.
  The cluster used generated withheld credentials, an independent loopback port,
  and fixture-owned databases; it was stopped and removed afterward. No normal
  development database was migrated. Ruff format (**57 files**), lint, strict
  mypy (**33 app files**), frozen sync/lock check, editor diagnostics, OpenAPI
  profile/route inspection, and `git diff --check` passed. One existing
  Starlette/HTTPX deprecation warning remains unsuppressed. No frontend/proxy,
  trip CRUD, roles, Google requests, real credentials read, commits, pushes, or
  merges. Shared durable OAuth flow state, throttling, expired-session retention
  tooling, frontend integration, hosted PostgreSQL 18.7 CI, and live HTTPS/Google
  verification remain outstanding. Milestone 6 has not begun.

- PR #9 Milestone 4 (2026-11-17), owner: user with Codex assistance, on
  `feat/google-auth-sessions`: human reported Milestone 3 complete/reviewed.
  Added `/auth/google/callback`, atomic single-use browser/state consumption,
  Authlib code exchange through bounded synchronous HTTPX, joserfc RS256
  signature verification against fixed trusted Google JWKS, and Authlib OIDC
  claims validation with 30-second skew. Literal-boolean verified email and
  bounded profile fields are required. joserfc 1.8.0 was already installed via
  Authlib and is now directly declared; no dependency versions changed.
  Inspected `User`/revision `0001`: unique issuer/subject already exists, so
  **no migration** was added. A short service-owned PostgreSQL transaction
  atomically upserts on that identity constraint, updates only permitted profile
  fields, preserves UUID/ownership, and never identifies/merges by email.
  No transaction spans Google I/O. Google tokens are not persisted. Callback
  clears flow cookies and returns explicit NOT-signed-in plain text, with no
  application session or identity returned. Uvicorn callback-query scope
  redaction is tested; future proxies must redact independently. See
  [ADR 0005](adr/0005-google-callback-user-persistence.md). This supersedes only
  Milestone 3's absent callback/validation/persistence status. Process-local
  flow storage remains limited to one process; restarts lose attempts.
  Verification: Windows/Python 3.12.16, final ordinary pytest **168 passed / 53
  intentionally skipped**. PostgreSQL-enabled verification passed **220 tests**
  before adding a final HTTP-error-status regression, which passed in the final
  ordinary suite. That full run included **53 PostgreSQL integration tests** against
  a separately initialized disposable local **PostgreSQL 17.0** cluster using
  UTC, generated withheld credentials, isolated UUID databases, and a separate
  loopback port. Includes six new user-persistence tests (concurrent first-login
  race and rollback included). Real RSA/JOSE/claim fixtures and mocked HTTP prove
  token/error behavior without Google requests. One pre-existing Starlette/HTTPX
  deprecation warning remains unsuppressed. Ruff format (**47 files**), lint,
  strict mypy (**27 app files**), frozen dependency sync, lock consistency,
  editor diagnostics, and `git diff --check` passed. The initial Windows launcher
  needed output-handle correction; an initial full cluster run passed 211 tests
  but exposed one existing UTC-offset assertion because initdb inherited local
  New York timezone. Setting the disposable server to UTC matched the intended
  test environment; no application logic or test assertion was weakened. Test
  clusters were stopped and removed. PostgreSQL 18.7/hosted CI and live Google
  login are not verified by this run. No real credentials read, frontend/proxy
  implementation, app sessions, commits, pushes, or merges. Milestone 5 has not
  begun.

- PR #9 Milestone 3 (2026-11-17), owner: user with Codex assistance, on
  `feat/google-auth-sessions`: human reported Milestone 2 complete/reviewed and
  authorized initiation only. Added typed lazy Google settings and synchronous
  `GET /auth/google/start`, real Authlib 1.9.9 authorization-code URL generation
  with state/nonce/PKCE S256, and bounded fixed-host discovery using runtime
  HTTPX 0.28.1. Authlib's installed BSD-3-Clause license and relevant source APIs
  were inspected. The lockfile adds Authlib and its transitive crypto dependencies;
  HTTPX moved from development-only to runtime. Authlib is untyped, so only its
  imports receive a mypy missing-stubs override; Roam app checks remain strict.
  A ten-minute opaque HttpOnly/Lax browser cookie binds a bounded process-local
  flow record (maximum 256); HTTPS uses Secure and a `__Host-` name. No Google
  secret or PKCE verifier enters that cookie or redirect. No callback, token
  exchange/validation, application sessions, DB writes/migrations, or frontend
  changes were added. State/nonce validation and atomic replay prevention are
  NOT implemented yet. [ADR 0004](adr/0004-oidc-initiation-foundation.md) documents
  the initiation-only storage decision; the final PostgreSQL session plan is
  unchanged. Process restart/multiple workers lose pending flow state.
  This supersedes Milestone 2's no-loader/no-initiation/Authlib-not-installed
  status only. Live Google/client PKCE enforcement, completed authentication,
  hosted CI, and deployment are unverified; Milestone 4 has not begun.
  Verification on Windows/Python 3.12.16: default `pytest` **88 passed / 47
  intentionally skipped**, including 53 new isolated auth tests with synthetic
  credentials/deterministic token generation and denied live HTTP. One existing
  Starlette/HTTPX deprecation warning remains unsuppressed. Ruff format check
  (**38 files**), Ruff lint, strict mypy (**21 app files**), frozen all-groups
  sync, offline lock check, and `git diff --check` passed. No live credentials
  read, Google requests made, paid services used, commits, pushes, or merges.

- PR #9 Milestone 2 (2026-11-17), owner: user with Codex assistance, on
  `feat/google-auth-sessions`: human approved Milestone 1 and authorized only
  Google OAuth development configuration. Added blank credential placeholders,
  agreed local browser/callback values, a [manual setup runbook](runbooks/google-oauth-local.md),
  [ADR 0003](adr/0003-local-oauth-configuration.md), and ignore patterns for Google
  client-secret downloads. The callback target is
  `http://127.0.0.1:5173/auth/google/callback`; FastAPI's route and Vite's `/auth`
  proxy remain unimplemented. Authlib remains proposed, not installed. No auth
  loader consumes the new variables yet. Google console setup, real credentials,
  live login, and runtime security remain unverified. No secrets read/generated,
  dependencies installed, servers started, paid APIs enabled, or Git publication
  performed. Verification: `git diff --check` passed; editor diagnostics reported
  no errors in the nine changed files; `git check-ignore -v --no-index` confirmed
  representative root/nested environment and Google-download paths are ignored;
  tracked credential-pattern queries returned no matches. Application tests were
  not run for this documentation/ignore-only change. This supersedes no runtime
  implementation evidence. Milestone 3 has not begun.

- PR #8 Milestone 8 (2026-11-17), owner: user with Codex assistance, on
  `feat/trip-creation-form`: polishes feature-scoped text wrapping, mobile action
  width, input/interest hover feedback, keyboard checkbox-row outlines with native
  fallback, button active/disabled CSS, and the emphasized not-saved review notice.
  Review heading now describes that notice. An initially empty persistent atomic
  alert reports the current error count; regression tests cover silence before
  submission/count correction and the review heading's accessible description.
  [The trip form guide](trip-creation-form.md) documents fields, the local draft
  contract, validation/normalization, PR #11 connection responsibilities, and manual
  responsive/accessibility checks. [Unreleased changelog](../CHANGELOG.md) records
  completed frontend work without claiming a release. No loading behavior was
  added because validation/review are synchronous. Landing styles/navigation,
  validation policies, dependencies, infrastructure, and backend remain unchanged.
  Verification: **142 tests in 5 files** passed, along with lint, strict typecheck,
  production build, and `git diff --check`, using Node **24.11.1** / npm **11.6.2**.
  Required Node **24.22.3** verification remains outstanding. Browser checks found
  no page overflow at 320/375/768/1024/1440px, including a 4,000-character unbroken
  review note. Keyboard traversal covered all controls and native date segments;
  Space toggled interests and Enter completed review/edit with correct focus.
  Measured helper/error/button text contrast: **5.09:1 / 5.17:1 / 5.62:1**.
  Hover and temporary disabled-style probes behaved as intended; the actual local
  action remains enabled. At doubled root font size/320px, card scroll width now
  equals card width (form/review 207px), fixing prior form content overflow (285px
  in a 207px card). Preserved landing header/hero still causes page-level overflow
  in that text-enlargement probe. Actual browser zoom, screen-reader speech,
  forced-colors/native-picker/cross-browser behavior remain unverified; no full
  accessibility-conformance claim is made. Milestone 7 completion is human-reported;
  Milestone 9 has not begun. No dependency install, commit, push, merge, PR creation,
  backend integration, or release was performed.

- PR #8 Milestone 7 (2026-11-17), owner: user with Codex assistance, on
  `feat/trip-creation-form`: inspected and reused existing Vitest/Testing Library/
  jest-dom/jsdom configuration, cleanup, scripts, and frontend CI's non-interactive
  `npm run test -- --run` step. Added **26 cases** to
  [validator tests](../frontend/src/features/trip/tripValidation.test.ts) and
  [component tests](../frontend/src/features/trip/TripCreation.test.tsx), without
  changing application code, dependencies, test configuration, or workflows.
  Coverage now explicitly isolates missing destination/dates/interests, validates
  end-date syntax before range comparisons, and rejects additional nonfinite/
  overflow budget representations. Parametrized component cases prove individual
  invalid fields block review/callback, describe the error, and receive focus.
  Complete-data cases cover all eight interests, exact normalized payloads,
  multiline preferences, review labels/currency, and lossless return to editing.
  Existing cases also cover whitespace, numeric/date bounds, selection toggles,
  safe literal rendering, Strict Mode callback counts, and production no-network/
  no-storage behavior. No snapshots, live backend requests, or paid APIs are used.
  Verification: **141 tests in 5 files** passed (76 validator, 31 form/component,
  34 app/health); lint, strict typecheck, production build, editor diagnostics,
  and `git diff --check` passed. Checks used existing Node **24.11.1** / npm
  **11.6.2**; required Node **24.22.3** verification remains outstanding.
  [Frontend test instructions](../frontend/README.md#trip-form-automated-tests--pr-8-milestone-7)
  document coverage and limitations. Actual keyboard/native date-picker behavior,
  responsive rendering/zoom, screen-reader announcements, cross-browser checks,
  hosted CI, and future backend integration are not proven by this jsdom run.
  Milestone 6 completion is human-reported; Milestone 8 has not begun. No commit,
  push, merge, or dependency installation was performed.

- PR #8 Milestone 6 (2026-11-17), owner: user with Codex assistance, on
  `feat/trip-creation-form`: [the container](../frontend/src/features/trip/TripCreation.tsx)
  validates on submit and only successful results enter
  [local review](../frontend/src/features/trip/TripReview.tsx). An optional typed
  `onDraftSubmit(draft)` callback receives normalized `TripDraft` values only from
  valid explicit submissions. The landing page supplies no callback. The review
  shows all fields, USD budget per person for the entire trip, readable interest
  labels, and optional-text fallback. It explicitly says the trip is not saved
  and refresh clears details. Editable strings remain in the container separately
  from the reviewed snapshot; Edit details preserves raw values and selections.
  Focus moves to the review heading, then back to Destination on edit. Text is
  rendered literally and multiline preferences retain line breaks. This
  supersedes Milestone 5's check-only confirmation and review-planned status.
  Milestone 5 completion is human-reported; Milestone 7 has not begun. Backend
  integration, save lifecycle, storage, auth, database changes, and generation
  remain out of scope. [ADR 0002](adr/0002-trip-form-validation.md) records the
  callback boundary and future PR #11 responsibilities.
  Verification: lint, strict typecheck, **115 tests in 5 files**, production build,
  and `git diff --check` passed using Node **24.11.1** / npm **11.6.2**. Required
  Node **24.22.3** verification remains outstanding. Tests prove no callback on
  invalid submission, one call per valid explicit review under Strict Mode, exact
  normalized payloads, edit/review updates, literal rendering, and no network or
  browser-storage writes from the production form/review flow. Browser checks
  confirmed invalid → review → edit → invalid transitions and focus destinations;
  all raw fields and interests survived edit. No page overflow at 320/375/768/1440px.
  Full screen-reader/cross-browser review remains outstanding. No dependency was
  added, and no commit, push, or merge was performed.

- PR #8 Milestone 5 (2026-11-17), owner: user with Codex assistance, on
  `feat/trip-creation-form`: adds [pure typed validation](../frontend/src/features/trip/tripValidation.ts)
  returning either field errors or a complete local draft. Checks include real
  calendar dates, 1–14 inclusive days, 1–20 whole travelers, positive USD decimals
  up to $1,000,000 with at most two decimal places, nonblank destination up to
  200 UTF-16 code units, unique allowlisted interests, and optional constraints
  up to 4,000 UTF-16 code units. Decimal digits become safe integer cents without
  rounding. Invalid results never contain a draft. Normalization preserves editable
  state, trims draft text/numeric whitespace, copies interests, and represents
  blank optional constraints as null. The human's positive-budget requirement
  supersedes earlier PR #8 zero-budget decisions; database storage is unchanged.
  [ADR 0002](adr/0002-trip-form-validation.md) records rules and alternatives.
  The local check action shows associated errors, announces failure, and focuses
  the first invalid control after submit. Corrections revalidate without moving
  focus or discarding data. Valid checks show an honest local success; any edit
  clears success. Milestone 4 completion is human-reported; Milestone 6 review UI
  and all backend integration remain unimplemented. No dependency was added.
  Verification: lint, strict typecheck, **112 tests in 5 files**, production build,
  and `git diff --check` passed on existing Node **24.11.1** / npm **11.6.2**.
  Required Node **24.22.3** verification remains outstanding. In the browser,
  empty submission showed six field errors and focused destination; all invalid
  inputs described their error. Valid Lisbon details (March 27–30 2027, two
  travelers, $750.50, Food) showed success. Changing budget to zero removed
  success, showed only a budget error, and focused budget on recheck while
  preserving the destination text. Error layout had no overflow at 320px.
  Screen-reader and cross-browser review remain outstanding. No API request,
  persistence, commit, push, or merge was performed by this milestone.

- PR #8 Milestone 4 (2026-11-17), owner: user with Codex assistance, on
  `feat/trip-creation-form`: adds eight native controlled interest checkboxes
  and an optional multiline constraints field to the
  [existing form](../frontend/src/features/trip/TripCreationForm.tsx). The
  [options and derived Interest type](../frontend/src/features/trip/tripCreationModels.ts)
  share one definition; selected IDs stay in `Interest[]`. Labels are Food,
  Sightseeing, Nature, Nightlife, Shopping, Art and culture, Adventure, Relaxation.
  Nature retains `outdoors` and Art and culture retains `culture`; the initial
  unused `other` option is replaced by the requested expanded vocabulary. This
  supersedes the initial frontend tags only; backend semantics remain deferred.
  Changes replace the interest array without mutating previous state and preserve
  other fields. Native checkmarks and selected borders indicate selection; a
  fieldset/legend names the group. The textarea starts empty and retains newlines,
  with the existing 4,000-character storage-aligned limit. No validation messages,
  API/persistence, recommendations, search, or dependencies were added. Milestone
  5 has not begun; Milestone 3 completion is human-reported.
  Verification: lint, strict typecheck, **44 tests in 4 files**, production build,
  and `git diff --check` passed using existing Node **24.11.1** / npm **11.6.2**.
  Required Node **24.22.3** verification remains outstanding. Browser checks proved
  Space selects/deselects and Tab reaches the next checkbox; multiline input was
  retained. No page overflow at 320/375/768/1440px; interests were one column on
  mobile and two on wider screens. Full screen-reader/cross-browser review remains
  outstanding. No commit, push, or merge was performed.

- PR #8 Milestone 3 (2026-11-17), owner: user with Codex assistance, on
  `feat/trip-creation-form`: [the core form](../frontend/src/features/trip/TripCreationForm.tsx)
  now contains five labeled controlled inputs, with native date/number controls
  and [responsive token-based CSS](../frontend/src/features/trip/TripCreation.css).
  [The landing page](../frontend/src/routes/LandingPage.tsx) mounts it at
  `#create-trip` and adds an entry link while preserving existing navigation/content.
  Defaults remain blank and numeric editing values remain strings. Required/min/
  max/step attributes provide input hints; `noValidate` prevents native submit
  validation, and submission still only prevents navigation. No submit button,
  interests/constraints UI, custom validation, normalized draft creation, review,
  API request, or persistence was added. Milestone 2 was reviewed per the user;
  Milestone 4 has not begun. This supersedes Milestone 2's isolated/unmounted status.
  Windows verification: lint, strict typecheck, **40 tests in 4 files**, production
  build, and `git diff --check` passed. Existing Node **24.11.1** / npm **11.6.2**
  were used; verification on required Node **24.22.3** remains outstanding.
  Browser measurements at 320/375/768/1024/1440px found no page overflow or clipped
  form inputs; mobile had one column and wider screens two. All five fields accepted
  values in the browser. Sampled keyboard focus outlines were visible; native dates
  have internal tab stops. Full keyboard/screen-reader and cross-browser review
  remain outstanding. The existing development health check showed expected HTTP
  502 with FastAPI stopped; it did not block the form. No dependencies were added,
  and no commit, push, or merge was performed.

- PR #8 Milestone 2 (2026-11-17), owner: user with Codex assistance, on
  `feat/trip-creation-form`: adds [editable/draft types and fresh defaults](../frontend/src/features/trip/tripCreationModels.ts),
  [local state](../frontend/src/features/trip/TripCreation.tsx), and an isolated
  [controlled form foundation](../frontend/src/features/trip/TripCreationForm.tsx).
  Numeric editing values remain strings; the target normalized draft uses integer
  USD cents and nullable optional constraints. No normalization or validation
  function is implemented yet. Only the destination field is rendered in isolation;
  the landing page is unchanged. Remaining fields, validation, review, and PR #11
  request integration remain planned. This supersedes the no-trip-form-foundation
  status only; no completed form, persistence, or API contract is claimed.
  Verification on Windows: focused tests **5 passed**; full Vitest suite **37
  passed in 4 files**; `npm run lint`, `npm run typecheck`, and `npm run build`
  passed. Editor diagnostics reported no errors in the new feature, and
  `git diff --check` passed. Checks used existing Node **24.11.1** / npm
  **11.6.2**, not the required Node **24.22.3**, which was not installed.
  Verification with the pinned runtime remains outstanding. No dependency
  installation, browser visual review, commit, push, or merge was performed.

- Local Git reconciliation (2026-11-17): this branch includes database-foundation
  merge `3fbf770` and verification commit `2a159bc`. This supersedes older
  uncommitted/unmerged PR #7 statements below for local Git history only; hosted
  CI execution and teammate review are not inferred.

- PR #7 Milestone 3 (2026-11-17), on `feat/database-foundation`: extends the
  existing [backend CI job](../.github/workflows/backend-ci.yml) with an independent
  PostgreSQL 18.7 service and a separate opt-in database/migration test step.
  The check name, permissions, timeout, action pins, and other gates are preserved.
  [Local workflow](../backend/README.md#complete-local-database-workflow--pr-7-milestone-3)
  and [CI instructions](CI.md#postgresql-and-migrations) are updated. Locally,
  **35 database-free tests passed** (47 skipped), and **47 database tests passed**
  (35 deselected) using a separate disposable container. Static workflow validation
  and env-file migration commands passed. Hosted execution, teammate schema review,
  merge, and deployment remain unverified. Milestone 3 changes are uncommitted.
- PR #7 Milestone 2 (2026-11-17), on `feat/database-foundation`: adds four typed
  ORM models and Alembic **1.20.1**, locked with Mako **1.4.3** and MarkupSafe
  **3.0.4**. Revision `0001` creates users, trips, trip days, and user-entered
  activities. [ADR 0001](adr/0001-database-foundation.md) records exact initial
  constraints and deferred fields/validation. PostgreSQL verification:
  **82 passed**; default suite **35 passed / 47 skipped**. Milestone 1 was
  committed by the developer as `9930403`; Milestone 2 was subsequently committed
  by the developer as `4b6bdd7` before Milestone 3.
  This supersedes the earlier models/Alembic-planned status below. No business
  API, frontend, Compose, or CI workflow change is included in this milestone.
- PR #7 Milestone 1 (2026-11-16), on `feat/database-foundation`: adds validated
  environment configuration, synchronous SQLAlchemy/psycopg engine/session
  infrastructure, shutdown disposal, and safe opt-in PostgreSQL tests. Installed
  versions: SQLAlchemy **2.1.9**, psycopg / psycopg-binary **3.3.9**, locked by uv.
  Existing `/health` remains independent. No ORM models, Alembic, business
  endpoints, frontend changes, or CI workflow changes are included yet.
- Local `main` / GitHub `main` were verified at `0fe36a5` before starting PR #7.
  This includes the integration merge (actual GitHub PR #5) and CI merge
  `80e3d3a` (actual GitHub PR #4). These records supersede the prior pending
  merge statements below. Hosted workflow execution and teammate approval are
  not inferred from source history.

- Merge reconciliation (2026-11-16): `origin/main` at `80e3d3a` includes PR #4's
  CI workflows and guide. The in-progress merge preserves those changes and
  PR #6's integration work. Historical CI branch-only/unmerged statements below
  are superseded for merge status; hosted execution and teammate approval remain
  unverified. No workflow or application source was changed during resolution.
- Post-resolution local checks (2026-11-16): the workflow-equivalent locked
  installs, backend Ruff format/lint, mypy, and pytest passed (3 tests, existing
  Starlette/HTTPX warning). Frontend clean install, ESLint, typecheck, Vitest
  (32 tests), and production build passed with pinned Node 24.22.3. Both complete
  CI and integration evidence sections were retained verbatim. These macOS
  results do not verify hosted Ubuntu execution. The merge commit is pending
  developer review; Codex did not commit or push.

- PR #4 Milestone 5: user with Codex assistance added the [CI guide](CI.md)
  and necessary documentation links/status corrections on 2026-11-16.
  All 14 workflow command lines are present in the guide. Both packages' local
  installs and checks passed again; detailed evidence is below. This supersedes
  the earlier Milestone-5-not-started status. No hosted run, merge, deployment,
  or Milestone 6 work is claimed.

- PR #4 Milestone 4: user with Codex assistance reviewed both package CI
  workflows on 2026-11-16. Added explicit Bash shell defaults, backend runtime
  logging, and comments preserving all-path triggering. Existing read-only
  permissions, locked installs, supported action SHA pins, unique names,
  ten-minute limits, separate cancellation groups, and disabled caches were
  retained. Local package checks and Bash failure propagation passed; evidence
  is below. This supersedes the earlier Milestone-4-not-started status.
  Milestone 5 has not begun; hosted CI evidence remains unverified.

- PR #4 Milestone 3: user with Codex assistance added the separate
  [frontend CI workflow](../.github/workflows/frontend-ci.yml) on
  `chore/github-actions-ci`. On 2026-11-16, clean `npm ci`, ESLint, TypeScript,
  all three existing Vitest tests, and the production build passed on Windows
  with Node 24.22.3/npm 11.19.1. Exact evidence is below. No hosted CI run or
  merge is claimed. This supersedes the Milestone 2 frontend-CI-planned status;
  Milestone 4 has not begun.

- PR #4 Milestone 2: user with Codex assistance added the
  [backend CI workflow](../.github/workflows/backend-ci.yml) on
  `chore/github-actions-ci`. Local locked sync, Ruff, mypy, and all three health
  tests passed on 2026-11-16; exact evidence is below. No commit, hosted CI run,
  teammate review, or merge is claimed. Frontend CI remains planned for
  Milestone 3. This supersedes only the earlier claim that no CI workflow exists.

- Backend foundation: `b829d9b` (Python/uv/app setup), `9cc6424` (typed health
  endpoint), and `8f2115c` (tests/documentation) are included in local `main` via
  merge `e08a3f0`. Frontend foundation is included via merge `2281737`.
  These local Git records supersede the earlier uncommitted/unmerged status
  statements. Teammate approvals and CI remain unverified. Historical workstream
  labels PR #2 (frontend) and PR #3 (backend) are retained here; actual merge
  messages number them #1 and #2 respectively.
- PR #5 local PostgreSQL work includes configuration `f715de3`, verification
  record `6bb7bea`, and documentation `7cf6e1f`, merged into local `main` via
  `2e4fa6f` (actual GitHub merge message #3). This supersedes its earlier
  documentation-in-progress and unverified-merge status.
  PostgreSQL 18.7 was healthy on localhost; authenticated host access and
  restart/recreation persistence were verified on 2026-11-15. No backend database
  integration, application schema, or migration was added. Owner: user with Codex
  assistance; teammate review is not verified.
- PR #6 health integration is on `feat/front-back-int`: `d66391a` adds the
  validated fetch client/proxy, `ab6e482` adds the development-only status panel,
  and documentation/live verification are recorded below. Real HTTP success,
  backend-down failure, and restart/retry recovery were verified locally.
  PR #6 is not claimed merged, reviewed, deployed, or verified in CI.

- The product concept and scoped MVP have been agreed in planning conversation.
- This documentation package contains `handoff.md`, `AGENTS.md`, `CLAUDE.md`, `SKILL.md`, `DESIGN.md`, `instructions.md`, `prompt.md`, and `memory.md`, plus an index README.
- The intended builders are two college developers seeking AI-native/full-stack experience, stronger technical depth, and evidence for resume discussions.
- The documentation explicitly targets a low-volume USD $0–$5/month demo and does not guarantee that price.
- Frontend work includes strict React/TypeScript/Vite tooling, a responsive static landing page, and three behavior tests. Source commits: `613b8af`, `af4a50e`, `2f49eb8`, and documentation `53250ec`. Merge evidence is recorded above; CI and teammate approval are not claimed.
- Node is pinned to **24.22.3** in [`.nvmrc`](../.nvmrc); npm **11.5.1** was used for local verification. Setup, including the path without nvm, is in the [frontend README](../frontend/README.md).
- Resolved frontend versions: React/React DOM **19.3.1**, TypeScript **6.0.3**, Vite **8.3.8**, React plugin **6.3.0**, ESLint **10.14.0**, Vitest **5.1.0**, Testing Library React **16.3.3** / DOM **10.4.2**, jest-dom **7.0.1**, and jsdom **31.0.0**. Exact transitive versions are in the [npm lockfile](../frontend/package-lock.json).

### Not yet verified or implemented

- The original documentation-only and backend-placeholder snapshots are superseded by the foundation merge records above and the PR #5 database verification. Production deployment remains planned.
- Backend Google verification and application sessions now have isolated evidence
  below; live Google/frontend-integrated authentication remains unverified.
  Beyond those foundations, no LLM/Places/Routes integration, validation/replanning
  engine, PDF generator, production application image, deployment, benchmark, or
  production run is claimed. Backend/frontend CI workflow files are present;
  hosted CI execution remains unverified.
- No provider credentials, billing account, quotas, hosting account, domain, or OAuth consent configuration is claimed.
- Local frontend checks are recorded below. No performance, reliability, security certification, user-satisfaction, cost, or ATS outcome has been measured.
- No resume bullet should use past-tense implementation claims based only on these documents.

### Status legend

- `PLANNED` — documented but no merged evidence.
- `IN_PROGRESS` — branch/PR exists; not yet merged and verified.
- `IMPLEMENTED` — merged with tests/evidence.
- `DEPLOYED` — running in the named environment with a recorded release.
- `MEASURED` — result recorded with date, configuration, method, and raw evidence.
- `SUPERSEDED` — replaced by a later decision with a link.

## 2. Agreed product boundary

### MVP capabilities — `PLANNED`

- Authenticated owner accounts and server sessions.
- Create, edit, save, list, reopen, archive/delete trips.
- LLM itinerary planning grounded in real Places/Routes candidates.
- Deterministic schedule, route, known-hours, budget, and structural validation.
- Manual editing and locks.
- Natural-language partial replanning that preserves locks and unaffected activities.
- Day timeline, map/route view, cost/warning presentation.
- Attractive client-generated PDF download for group-chat sharing.
- PostgreSQL migrations, tests, CI, Docker, low-cost deployment, logs, quotas, and runbook.

### Explicit non-goals

- Live collaboration, invitations, voting, comments, shared ownership, and concurrent collaborative editing.
- Public share links or anonymous trip access.
- Booking/payments/reservations or price/availability guarantees.
- Email/SMS notifications and scheduling.
- Redis, queues, workers, microservices, Kubernetes, or multi-region infrastructure.
- Exact/global route optimization.
- RBAC without an actual role-dependent use case.
- Native mobile/offline apps, live disruption/weather/location tracking.

## 3. Decision log

Material changes should receive an ADR under `docs/adr/` and a row here. Dates are decision dates, not implementation dates.

| ID | Date | Status | Decision | Rationale / consequence |
|---|---|---|---|---|
| D-001 | 2026-11-07 | PLANNED | Use a modular FastAPI monolith with one PostgreSQL database. | Fits two developers and atomic workflows; distribute only after measured pressure. |
| D-002 | 2026-11-07 | IN_PROGRESS | React/TypeScript/Vite frontend, built into the production FastAPI image and served same-origin. | Frontend is merged locally; PR #6 uses a health-only development proxy. Production image/static serving remain planned. |
| D-003 | 2026-11-07 | PLANNED | Use synchronous SQLAlchemy/httpx/FastAPI paths initially. | Easier to reason about; strict timeouts; queue/async reconsidered from measurements. |
| D-004 | 2026-11-07 | IN_PROGRESS | PostgreSQL with SQLAlchemy 2 and Alembic. | Local PostgreSQL/Compose, connections/sessions, four ORM models, and Alembic revision 0001 are verified. See ADR 0001. Database CI is configured; hosted proof/review and business APIs remain outstanding. |
| D-005 | 2026-11-07 | PLANNED | Retrieve real place candidates before LLM planning; model references allowlisted IDs only. | Prevents fabricated venue identity and bounds provider/model work. |
| D-006 | 2026-11-07 | PLANNED | Deterministic Python code is authoritative for authorization, locks, time, routes, known hours, and budget arithmetic. | Probabilistic output cannot enforce hard application invariants. |
| D-007 | 2026-11-07 | PLANNED | Replanning uses a typed scoped patch against stable IDs and a base trip version. | Preserves unaffected work, supports locks, costs less, and is explainable. |
| D-008 | 2026-11-17 | IN_PROGRESS | Google OIDC verification plus opaque PostgreSQL-backed session cookie and React account UI. | Backend/session and frontend synthetic checks verified through Milestone 6; live Google/production proof pending. See ADRs 0006–0007. |
| D-009 | 2026-11-07 | PLANNED | Authorization is owner-based; no RBAC/admin role in MVP. | There is only one meaningful permission model; avoid decorative complexity. |
| D-010 | 2026-11-07 | PLANNED | Browser generates PDF from canonical saved trip data. | No server renderer or per-export external cost; simple file sharing. |
| D-011 | 2026-11-07 | PLANNED | Planning is a bounded synchronous operation with idempotency and no queue/worker. | Appropriate to demo load; durable async is the measured scaling step. |
| D-012 | 2026-11-07 | PLANNED | Places, Routes, and LLM vendors are behind provider-neutral interfaces. | Fakes, cost/terms portability, and domain independence. |
| D-013 | 2026-11-07 | PLANNED | Describe routing as route-aware scheduling, not exact optimization. | The MVP validates adjacent route feasibility and uses heuristics; no optimizer proof. |
| D-014 | 2026-11-07 | PLANNED | Unknown hours/cost remain warnings/unknown; never infer a fabricated pass/zero. | Honest user communication and safer validation. |
| D-015 | 2026-11-07 | PLANNED | Store provider data only under current retention/attribution rights, with provenance/expiry. | Saved trips/PDF do not override provider terms; unclear fields block launch. |
| D-016 | 2026-11-07 | PLANNED | Use GitHub feature branches, peer PR review, required CI, and explicit ownership evidence. | Teaches team workflow and supports truthful contribution claims. |

## 4. Open decisions and launch blockers

Resolve through a dated decision/ADR before the dependent implementation ships.

| ID | Question | Default if needed for scaffolding | Owner | Due before |
|---|---|---|---|---|
| O-001 | Developer names and primary workstream split? | Use Developer A/B only in planning. | Both | First issue/PR |
| O-002 | Repository owner, name, visibility, and code license? | Private repository; no public license until agreed. | Both | Repository creation/public release |
| O-003 | Exact Python/Node versions and dependency versions? | Node 24.22.3/npm lockfile and Python 3.12/uv lockfile recorded; local PostgreSQL image pinned to `18.7-bookworm` on PR #5. Application CI/container runtime pins remain open. | Phase 0 owner | Scaffold merge |
| O-004 | Initial LLM provider/model and data-retention setting? | Fake adapter; live model chosen from current structured-output support, cost, latency, and terms. | Planner owner | Live generation |
| O-005 | Exact Places/Routes SKUs and provider data fields allowed in saved trips/PDF? | Persist stable IDs only; do not launch unclear fields. | Provider owner | Live provider persistence |
| O-006 | Initial hosting and managed PostgreSQL vendors/current free limits? | Evaluate current Render-like hobby service and Neon-like Postgres; avoid vendor assumptions in domain. | Deployment owner | First deployment |
| O-007 | Is numeric budget a strict cap or preference? | Strict cap over known costs; unknown cost blocks a “within budget” claim and creates warning. | Product pair | Planner schema |
| O-008 | Trip permanent-deletion and account-deletion retention policy? | Archive for normal UX; design permanent deletion before public users. | Security owner | Public demo |
| O-009 | PDF visual identity, font, and icon licenses? | Text-first design with open-licensed assets only. | PDF owner | PDF merge |
| O-010 | Exact maximum trip days/activities/candidates and daily quotas? | Targets: 14 days and small demo quotas; set from cost/latency tests. | Planner/deploy owners | Live generation |

## 5. Implementation status

Update the evidence column with PR/commit/test/deployment links before changing status.

| Capability | Status | Owner | Evidence | Next acceptance gate |
|---|---|---|---|---|
| Repository scaffold and CI | IN_PROGRESS | User with Codex assistance; user reports Milestone 2 reviewed | [Backend workflow](../.github/workflows/backend-ci.yml), [frontend workflow](../.github/workflows/frontend-ci.yml); local Milestone 2/3 checks below | Hosted CI failure/success proof; broader gates remain planned |
| Backend foundation / historical PR #3 | IMPLEMENTED | User with Codex assistance; reviewer not recorded | Local `main` merge `e08a3f0`; `8f2115c`; [backend setup](../backend/README.md); historical verification below | Test-client warning follow-up; CI and reviewer evidence not recorded |
| Frontend foundation / historical PR #2 | IMPLEMENTED | Frontend contributor; reviewer not recorded | Local `main` merge `2281737`; [tests](../frontend/src/App.test.tsx); historical verification below | CI and reviewer evidence not recorded |
| Local PostgreSQL / historical PR #5 | IMPLEMENTED | User with Codex assistance; reviewer not recorded | Local `main` merge `2e4fa6f`; `f715de3`, `6bb7bea`, `7cf6e1f`; [runbook](runbooks/local-postgres.md) | Production hardening remains planned; reviewer evidence not recorded |
| Frontend/backend health integration / PR #6 | IN_PROGRESS | User with Codex assistance; reviewer not recorded | `d66391a`, `ab6e482`; [client](../frontend/src/api/health.ts), [UI](../frontend/src/features/connection/ConnectionStatus.tsx), live verification below | Documentation review, teammate review, and merge evidence |
| Trip schema/migrations/CRUD | IN_PROGRESS | User with Codex assistance; reviewer pending | [Trip API](trip-api.md), [integration runbook](runbooks/trip-creation-integration.md), [ADR 0010](adr/0010-trip-creation-integration.md), models/migrations and PostgreSQL tests | CRUD merged at 82e53f6; PR #11 frontend save/refresh/ownership verified over real HTTP/PostgreSQL on its feature branch with synthetic identities; Google human smoke check, hosted CI and review remain |
| PostgreSQL foundation / PR #7 | IN_PROGRESS | User with Codex assistance; reviewer not recorded | [Settings](../backend/app/core/config.py), [sessions](../backend/app/db/session.py), [ADR 0001](adr/0001-database-foundation.md), [CI](../.github/workflows/backend-ci.yml), evidence below | Milestone 3 review, hosted Backend checks success, and teammate schema walkthrough before merge |
| Google OIDC/session/CSRF | IN_PROGRESS | User with Codex assistance; Milestone 6 review pending | ADRs 0006–0007, backend/PostgreSQL and frontend synthetic tests | Shared flow state, throttling, retention, live Google/HTTPS and deployment verification |
| Provider-neutral Places/Routes | PLANNED | Unassigned | None | Fake + live opt-in normalization/failure proof |
| Grounded LLM generation | PLANNED | Unassigned | None | Unknown-ID rejection and atomic valid save |
| Deterministic validator | PLANNED | Unassigned | None | Unit/property/integration invariant suite |
| Editing/map/locks | PLANNED | Unassigned | None | Server lock rejection + accessible edit flow |
| Partial replanning | PLANNED | Unassigned | None | Golden scope/lock/version/idempotency tests |
| PDF export | PLANNED | Unassigned | None | Text/layout/link/no-provider-call verification |
| Observability/quotas/runbook | PLANNED | Unassigned | None | Failure drill and safe logs/cost report |
| Docker deployment | PLANNED | Unassigned | None | Repeatable release/rollback and recorded URL |
| Benchmarks/interview evidence | PLANNED | Unassigned | None | Dated measured report and walkthrough |

## 6. Ownership ledger

Both developers must understand the full architecture. This ledger identifies depth, not exclusive knowledge.

| Date | Workstream/PR | Primary implementer | Reviewer/pair | Personal contribution | What both can explain |
|---|---|---|---|---|---|
| — | Not assigned | Developer A | Developer B | — | — |
| — | Not assigned | Developer B | Developer A | — | — |
| 2026-11-12 | PR #2 frontend foundation | User with Codex assistance; name not recorded | Teammate review not verified | Tooling, landing page, tests, design refinements; documentation in progress | Strict TypeScript, component structure, CSS tokens, accessibility checks, and the static-concept boundary |
| 2026-11-15 | PR #5 local PostgreSQL | User with Codex assistance; name not recorded | Teammate walkthrough/review pending | Compose/environment setup, authenticated SQL, lifecycle persistence checks, and runbook | Image vs container, volume vs backup, loopback publishing, database health vs application liveness, and local vs production security |
| 2026-11-15 | PR #6 frontend/backend health integration | User with Codex assistance; name not recorded | Teammate review pending | Fetch boundary, runtime validation, status/retry UI, deterministic tests, live HTTP verification, and developer docs | HTTP vs network errors, same-origin proxy vs CORS, cancellation/races, and liveness vs readiness |

For each meaningful PR, capture design, code, tests, debugging, and review work separately. Do not equate lines changed with ownership.

## 7. Evidence ledger

### PR #7 Milestone 3 verification — 2026-11-17

- Owner: user with Codex assistance; teammate review pending. Branch verified as
  `feat/database-foundation`, clean at developer commit `4b6bdd7` before changes.
  This milestone changes the existing backend workflow and relevant documentation/
  environment-example comments only. No application, test, migration, Compose,
  dependency, frontend, or production infrastructure change was needed.
- Ran workflow-equivalent `uv sync --locked --all-groups`, Ruff format/lint,
  strict `mypy app`, and default pytest. All passed; pytest **35 passed, 47
  skipped**, with the existing Starlette/HTTPX deprecation warning. The regular
  Compose database remained stopped throughout this verification.
- An independent `postgres:18.7-bookworm` container reproduced CI's health
  options, test administrator, and random loopback-only published port, without
  mounting the development volume. `uv run --no-sync pytest --run-db-tests
  -m database`: **47 passed, 35 deselected**, including the fresh Alembic
  upgrade/check/downgrade/upgrade test, ORM constraints, and transaction tests.
  The existing test-client warning was also emitted during collection.
- On another independent container, an owner-only temporary env file exercised
  `uv run --env-file <temporary-file> --locked alembic upgrade head`, `current`,
  and `check`; all returned zero, `current` reported `0001 (head)`, and no scratch
  database remained. A temporary verification query initially mishandled a literal
  percent sign; it was corrected to a bound SQL parameter and the CLI/cleanup
  rehearsal passed. No repository code change was needed for that script issue.
- Both temporary containers, their anonymous volumes, temporary env files, and
  scratch databases were removed. The development container ID, stopped state,
  mount information, and original Docker volume-name inventory matched before/
  after. No development credentials were read or copied for these rehearsals.
- A checksum-verified temporary actionlint **1.7.12** validated the backend
  workflow successfully after the port context key was changed to a quoted
  string. Optional ShellCheck/Pyflakes integration was disabled; this proves
  static workflow/expression validity, not hosted GitHub execution. No validator
  dependency or binary was added to the repository.
- CI deliberately uses publicly derived disposable test credentials, never
  repository/application secrets. Only the database-test step receives its
  maintenance URL; database-free checks receive no application database URL.
  Existing default local pytest behavior and fixture safety guards are preserved.
- Still required before merge: hosted `Backend checks` success and teammate
  schema/migration walkthrough. Hosted Ubuntu behavior, Windows database testing,
  production TLS/roles/backups, and deployment remain unverified. No commit,
  push, merge, PR creation, or destructive development-database action by Codex.

### PR #7 Milestone 2 verification — 2026-11-17

- Owner: user with Codex assistance; teammate schema walkthrough/review pending.
  Branch `feat/database-foundation`, based on developer commit `9930403`.
  Models and migration live on this branch; no commit/push/merge by Codex.
- Python **3.12.16**, uv **0.13.8**, existing PostgreSQL **18.7**. Alembic
  **1.20.1** added without upgrading existing packages. No new endpoint or
  FastAPI startup database requirement. No application schema change was applied
  to the regular development database.
- PostgreSQL opt-in suite: **82 passed**, including 39 model cases and a fresh
  migration round trip, alongside prior connection/session/config/health tests.
  Default pytest: **35 passed, 47 deliberately skipped**. One existing
  Starlette/HTTPX deprecation warning remains. Tests prove ORM graph round trips,
  defaults/UTC audits, integer costs and unknown-vs-zero semantics, JSON shape
  bounds, identity/day uniqueness, orphan rejection, and database delete rules.
- Frozen all-group dependency sync, lock check, Ruff format/lint, and strict
  `mypy app` passed (16 source files). Editor diagnostics reported no errors in
  the database source, migrations, or integration tests.
- Migration tests apply revision 0001 to an empty independent database, compare
  metadata including server defaults, downgrade to base, then upgrade/check
  again. Actual CLI `upgrade head`, `current`, `check`, `downgrade base`, and
  second `upgrade head` also returned zero on a separate owned scratch database.
  A missing `DATABASE_URL` failed explicitly before connection.
- Test credentials were derived in memory from existing local Compose settings;
  no secrets were printed, tracked, or copied to `.env`. Scratch databases were
  removed. Database catalog and development public-table lists matched before
  and after the test run. Tests do not use SQLite or application `create_all()`.
- Remaining: Milestone 3's PostgreSQL-backed CI/full developer workflow,
  hosted/Windows verification, production roles/TLS/backups/deployment, and all
  business API validation/authorization. `locked` and `version` are storage fields;
  no mutation protection or optimistic concurrency is claimed yet. Revision
  0001's downgrade destroys app data and is rehearsed only on disposable databases.

### PR #7 Milestone 1 verification — 2026-11-16

- macOS, Python **3.12.16**, uv **0.13.8**, PostgreSQL **18.7** from the existing
  Compose service. Source/dependency changes are on `feat/database-foundation`;
  no commit, push, merge, application migration, or cloud deployment is claimed.
- Ruff formatting/lint and strict `mypy app` passed (10 source files). Default
  pytest: **35 passed, 7 skipped**; PostgreSQL opt-in: **42 passed**. One existing
  Starlette/HTTPX test-client deprecation warning remains unsuppressed.
- Real tests exercised connection, rejected credentials, a test-only FastAPI
  dependency, explicit commit visibility in another session, rollback on close
  and exception, constraint failure rollback, and returned pool connections.
- Independent CLI probes confirmed that `--run-db-tests` fails with no admin
  URL even when `DATABASE_URL` exists, and rejects the development database as
  its admin target. Unit tests cover cleanup registration/name guards and
  connection-identity query overrides. Test URLs must be local and point to the
  postgres maintenance database; local routing cannot be redirected by PGHOSTADDR.
- Credentials for live verification were constructed in process memory from the
  existing Compose configuration, never displayed, written to tracked files,
  or copied into the local `.env`. The test-created database was removed; the
  original database catalog and development public-table list were unchanged.
- Engine creation and shutdown are database-independent until first DB use;
  tests verify liveness without configuration, redaction, TLS query preservation,
  shared engine initialization, and pool disposal. Remote TLS handshakes, cloud
  roles, production readiness, Windows DB tests, and database CI remain unverified.
- Alembic and the approved schema remain Milestone 2; full workflow/CI database
  verification remains Milestone 3. The probe table exists only inside the
  disposable test database; it is not an application schema-management mechanism.

### PR #6 integration verification — 2026-11-15

- Branch: `feat/front-back-int`; source commits `d66391a` and `ab6e482`.
  Owner: user with Codex assistance. Merge, review, CI, and deployment not verified.
- macOS, Node **24.22.3**, Python **3.12.16**, uv **0.13.8**. A previously missing
  Python runtime and ignored backend `.venv` were prepared with `uv python install
  3.12` and `uv sync --frozen --all-groups`. No source/dependency/lockfile changes
  were required for this setup.
- Frontend: `npm run lint`, `npm run typecheck`, `npm run test -- --run`, and
  `npm run build` passed. **32 tests**: 16 client, 11 connection UI, and 5 App tests.
  Tests mock network/client boundaries; deadline and race checks use fake timers.
- Backend: `uv lock --check`, Ruff format/check, `mypy app`, and `pytest` passed;
  **3 tests, 1 existing Starlette/HTTPX deprecation warning**. Warning was not
  suppressed and dependencies were not changed. Backend checks used uv 0.13.8
  at its installed absolute path and the same committed lockfile.
- Real, non-mocked Chrome verification started the existing FastAPI app at
  `127.0.0.1:8000` and Vite at `127.0.0.1:5173`. Direct and proxied `/health`
  returned HTTP **200**, `application/json`, and `{"status":"ok"}`.
- Browser status: **Backend connected.** → FastAPI stopped → **The backend
  returned HTTP 502. Check FastAPI and try again.** → FastAPI restarted and
  **Retry connection** clicked → **Backend connected.** without reloading.
- Observed browser health requests all used the frontend origin:
  `http://127.0.0.1:5173/health`, with statuses **200 → 502 → 200**. No browser
  page errors were reported. Backend unavailability is expected to cause a
  proxy HTTP error; its exact status is not a universal contract.
- Verification used temporary Playwright tooling, not an installed project
  dependency or committed e2e suite. Each quality-check subprocess had a
  60-second timeout; the live lifecycle script had a 45-second deadline and
  automatically stopped the servers it created. It neither read local database
  credentials nor controlled PostgreSQL.
- Milestone 2 Chrome checks with simulated responses also verified layout at
  320, 375, 768, and 1440 pixels, visible keyboard focus, and Enter-to-retry.
  Production rendering issues no diagnostic requests; the built JavaScript was
  checked for absence of diagnostic strings and the health URL.
- Developer instructions and manual stop/start/retry steps are in the
  [frontend README](../frontend/README.md#run-the-frontend-and-backend-together).
  Only health liveness is connected. No CORS middleware, backend feature,
  database query, auth, CI, new project dependency, or production serving was added.
- Remaining limits: no Windows live integration, cross-browser/screen-reader
  audit, committed e2e suite, database readiness check, or production deployment
  verification. Historical dependency advisory notes remain in the frontend README.

### PR #4 Milestone 5 CI documentation and verification — 2026-11-16

- Owner: user with Codex assistance, on `chore/github-actions-ci`; user reports
  Milestone 4 complete. Added `docs/CI.md` with the PR flow, workflow/job map,
  exact local commands, lockfiles, troubleshooting, GitHub log navigation,
  security/verification limits, and the reason deployment remains deferred.
  Updated only affected documentation; workflow/application/dependency files
  are unchanged. No commit, push, merge, PR creation, or Milestone 6 work.
- Compared the guide against both workflow files: all 14 `run` command lines
  match. Local Windows execution used existing Python 3.12.16/uv 0.13.8 and
  portable Node 24.22.3/npm 11.19.1. Absolute Python/uv paths and `npm.cmd`
  selected those runtimes; process-local temporary cache paths were used.
  Unlike earlier offline verification, no offline/no-cache command flags were
  added in this milestone. Commands are the ones in the guide and YAML.
- Backend: `uv sync --locked --all-groups` passed (29 resolved, 28 installed
  packages checked); Ruff formatting passed (8 files), Ruff lint passed, mypy
  passed (6 files), pytest passed (3 tests). The existing Starlette/HTTPX
  deprecation warning remains visible and unresolved.
- Frontend: `npm ci --no-audit --no-fund` passed (223 packages), ESLint and
  TypeScript passed, Vitest passed (3 tests in 1 file), and production build
  passed (`tsc -b` followed by Vite 8.3.8). These used existing local downloads
  and an existing backend environment, not a fresh hosted Ubuntu installation.
- `git diff --check` passed. Reviewed documentation changes for credentials,
  generated files, and misleading claims; checked local Markdown link targets.
  Git confirms dependency directories, backend virtual environment, and
  frontend build outputs remain ignored. No credentials or generated files
  were found in the intended diff; this is not a dedicated secret-scanner pass.
- Hosted workflow runs, triggers, cancellation, timeout/required-check
  enforcement, fresh Ubuntu installs, and deployment remain unverified.
  `actionlint` remains unavailable; no dependency security audit was run.

### PR #4 Milestone 4 CI reliability review — 2026-11-16

- Owner: user with Codex assistance, on `chore/github-actions-ci`. User reports
  Milestones 2/3 complete. No commit, push, merge, deployment, application code,
  dependency, lockfile, or infrastructure change made in this milestone.
- Reviewed both workflows against current package/runtime configuration:
  `contents: read`; ordinary PRs targeting `main` and pushes to `main`; no path
  filters, `pull_request_target`, matrices, job dependencies, error suppression,
  application secrets, or production environment variables. Workflow/job names
  remain distinct and stable. Both run for frontend-only or backend-only changes
  by configuration; hosted event execution has not been observed.
- Rechecked upstream latest release pages: checkout v7.0.1, setup-python
  v7.1.0, setup-node v7.1.0, and setup-uv v10.3.3. Existing SHA pins retained.
  Retained `uv sync --locked --all-groups` and `npm ci --no-audit --no-fund`.
  No hosted timing evidence justifies adding cache complexity yet; ten-minute
  limits and workflow-specific concurrency cancellation remain unchanged.
- Added explicit `shell: bash` to both jobs and Python/uv version logging to
  backend CI. [GitHub's shell documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#defaultsrunshell)
  specifies Bash invocation with `-e` and `-o pipefail`. Local Git Bash executed
  `false | true` and `false; exit 0` with `--noprofile --norc -eo pipefail`;
  both exited 1 as expected. No application test was deliberately changed.
- Windows verification: Python 3.12.16/uv 0.13.8; portable Node 24.22.3/npm
  11.19.1 from Milestone 3 with process-local PATH. From `backend/`, ran the
  same five Milestone 2 local commands (`uv --no-cache`, locked sync and
  `run --no-sync`, all with `--offline`): sync passed, Ruff format passed for
  8 files, Ruff lint passed, mypy passed for 6 files, pytest passed 3 tests.
  The existing Starlette/HTTPX deprecation warning remains unsuppressed.
- From `frontend/`, `npm ci --no-audit --no-fund --offline` passed using the
  temporary npm download cache (223 packages), then `npm run lint`,
  `npm run typecheck`, `npm run test -- --run` (3 tests), and `npm run build`
  all passed. Local offline installs do not prove a fresh online Ubuntu install.
- Editor diagnostics for both workflows and `git diff --check` passed.
  `actionlint` is unavailable. Hosted event/action execution, cancellation,
  timeout enforcement, and required-check settings remain unverified.

### PR #4 Milestone 3 frontend CI verification — 2026-11-16

- Owner: user with Codex assistance, on `chore/github-actions-ci`. User approved
  and reported Milestone 2 reviewed before this work. No commit, push,
  deployment, or Milestone 4 work performed by Codex for this milestone.
- Added `Frontend CI` / `Frontend checks` on Ubuntu 24.04 for PRs targeting
  `main` and pushes to `main`, independently of backend CI. Uses root `.nvmrc`
  (Node 24.22.3), bundled npm, `contents: read`, no persisted checkout
  credentials/cache, a ten-minute timeout, and cancellation of superseded runs.
  No application secrets or paid APIs are required.
- Official [setup-node v7.1.0 release](https://github.com/actions/setup-node/releases/tag/v7.1.0)
  and commit `949feb2413d6458794dcd2491c4babbbce0c15c1` verified upstream;
  checkout uses the same v7.0.1 commit as backend CI.
- Node/npm were not on PATH. Downloaded the official portable Windows Node
  24.22.3 archive into a temporary tools directory, checked its SHA-256 against
  the distribution's `SHASUMS256.txt`, and used its bundled npm 11.19.1.
  No global runtime installation or persistent PATH change was made.
- From `frontend/`, with the temporary runtime directory prepended to the
  process PATH, these commands all exited 0 (Windows invoked `npm.cmd`):

  ```text
  node --version
  npm --version
  npm ci --no-audit --no-fund
  npm run lint
  npm run typecheck
  npm run test -- --run
  npm run build
  ```

- Clean installation added 223 packages. Sandbox registry requests initially
  failed with EACCES; the approved network-enabled retry passed. Lint and strict
  TypeScript checks passed; Vitest 5.1.0 passed 3 tests in 1 file; Vite 8.3.8
  built production assets after `tsc -b`. No application source, test framework,
  dependency declarations, lockfiles, or backend workflow changed.
- Workflow editor diagnostics and `git diff --check` passed. `actionlint` was
  unavailable. No fresh Ubuntu/GitHub run, trigger/cancellation test, required
  check enforcement, deployment, or current dependency audit is claimed.
  Generated dependencies and build assets remain ignored. Historical frontend
  advisory results below remain dated observations.

### PR #4 Milestone 2 backend CI verification — 2026-11-16

- Owner: user with Codex assistance, on `chore/github-actions-ci`; no commit,
  push, PR creation, teammate review, merge, or GitHub run performed.
- Workflow: `Backend CI` / `Backend checks`, Ubuntu 24.04, PRs targeting `main`
  and pushes to `main`. Python comes from `backend/.python-version` (3.12),
  uv is pinned to 0.13.8, and dependency installation uses
  `uv sync --locked --all-groups`. No application logic/dependencies changed.
- Official action release tags and full commits were checked against upstream:
  [checkout v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1),
  [setup-python v7.1.0](https://github.com/actions/setup-python/releases/tag/v7.1.0),
  [setup-uv v10.3.3](https://github.com/astral-sh/setup-uv/releases/tag/v10.3.3).
  The workflow pins immutable commits, grants only `contents: read`, disables
  persisted checkout credentials and dependency caching, cancels superseded
  runs, and limits the job to ten minutes. It needs no application secrets,
  PostgreSQL, Docker, deployment, or paid provider calls.
- Local environment: Windows, existing Python 3.12.16 virtual environment,
  uv 0.13.8, Ruff 0.17.5, mypy 1.20.2, pytest 9.2.0. From `backend/`, the
  installed `C:/Users/rohan/.local/bin/uv.exe` executable ran these commands:

  ```text
  uv --no-cache sync --locked --all-groups --offline
  uv --no-cache run --no-sync --offline ruff format --check .
  uv --no-cache run --no-sync --offline ruff check .
  uv --no-cache run --no-sync --offline mypy app
  uv --no-cache run --no-sync --offline pytest
  ```

- All commands exited 0. Sync resolved 29 packages and checked 28 installed
  packages; Ruff reported 8 files already formatted and no lint errors; mypy
  passed for 6 source files; pytest passed all 3 tests. One existing
  Starlette/HTTPX deprecation warning remains visible, with no suppression.
- Offline/no-cache flags avoided network and persistent uv-cache access during
  local verification; the workflow uses normal online dependency installation.
  This is not fresh Linux installation evidence.
- Editor diagnostics found no errors in the workflow; `git diff --check`
  passed. `actionlint` was unavailable, so no actionlint pass is claimed.
  Event triggering, action execution, fresh Ubuntu dependency installation,
  hosted success/failure reporting, concurrency cancellation, and required-check
  settings remain unverified. The broader CI plan remains incomplete.

### PR #5 local database verification — 2026-11-15

- Configuration `f715de3`; verification record `6bb7bea`. Docker Engine **28.1.1**,
  Compose **2.35.1**, official `postgres:18.7-bookworm`; measured server **18.7**.
- Named volume `roam_postgres_data` mounted at `/var/lib/postgresql`; actual
  data directory `/var/lib/postgresql/18/docker`. Host port **55432** was chosen
  only in ignored local configuration because an unrelated host PostgreSQL used
  5432. No unrelated service was stopped.
- Compose validation and health wait passed. Live binding was only
  `127.0.0.1:55432`; correct host password succeeded and incorrect password failed.
- Exact marker row survived both restart (same container ID) and `down`/`up`
  recreation (new container ID, unchanged volume). The disposable verification
  database was removed; the application database had zero public tables.
- Generated local credentials were not printed or committed. `.env` was ignored,
  untracked, and owner-readable/writable only on macOS. Existing application code
  and dependency files were unchanged.
- Security inspection: external-client authentication uses SCRAM-SHA-256;
  internal socket/loopback rules use `trust`; development role is a superuser;
  TLS is off. No container vulnerability scan, backup/restore, upgrade, Windows
  runtime, production deployment, or backend integration was verified.
- Full commands, image digest, container lifecycle evidence, setup, and known
  limitations are in the [local PostgreSQL runbook](runbooks/local-postgres.md).
  This is development infrastructure, not a production security certification.

### PR #3 Milestone 3 local verification — 2026-11-13

- Owner: user with Codex assistance on `feat/backend-foundation`; teammate
  review, merge, and deployment are not verified. No Git commit made by Codex.
- Added [health endpoint tests](../backend/tests/test_health.py) and pytest
  test discovery/import settings in [pyproject.toml](../backend/pyproject.toml).
  The in-process `TestClient` exercises the registered app and separately
  checks HTTP 200, exact JSON body, and JSON content type. No server is required.
- Windows, Python **3.12.16**, pytest **9.2.0**: focused command
  `.venv/Scripts/python.exe -m pytest tests/test_health.py -v` passed **3 tests**.
- Full check commands used `C:/Users/rohan/.local/bin/uv.exe` by absolute path:
  `uv --no-cache sync --frozen --all-groups --offline` and
  `uv --no-cache lock --check --offline` passed. With the prefix
  `uv --no-cache run --locked --offline`, `ruff format --check .` passed
  (8 files already formatted), `ruff check .` passed, `mypy app` passed
  (6 source files), and `pytest` passed **3 tests**.
- Both pytest runs emitted one `StarletteDeprecationWarning`: the installed
  Starlette test client deprecates HTTPX usage and suggests `httpx2`. No warning
  suppression or dependency change was applied. Review compatibility in a
  separate dependency update before relying on a future test-client release.
- Editor diagnostics reported no errors in the test file or dependency
  configuration. No dependency lockfile change, external paid calls, or
  frontend changes were needed. macOS/Linux and CI execution remain unverified.
- This supersedes the earlier pending-endpoint-test status. The three local
  implementation milestones are delivered; PR #3 remains `IN_PROGRESS` pending
  user inspection/commit and team review/merge evidence. Phase 0 is incomplete.

### PR #3 Milestone 2 local verification — 2026-11-13

- Owner: user with Codex assistance, on `feat/backend-foundation`; no commit,
  teammate review, merge, or deployment claimed for this milestone.
- Added a synchronous [health router](../backend/app/api/health.py), registered
  in the application, and a [response schema](../backend/app/schemas/health.py)
  whose status is restricted to `ok`. No dependencies changed.
- Human-approved contract: `GET /health` is dependency-free liveness with
  HTTP 200 and `{"status":"ok"}`. This refines the earlier proposed separate
  health paths; readiness remains planned. See [DESIGN.md](DESIGN.md).
- Using the existing Windows Python 3.12.16 virtual environment:
  `.venv/Scripts/python.exe -m ruff format --check .` passed (7 files already
  formatted), `-m ruff check .` passed, and `-m mypy app` passed (6 source files).
  Editor diagnostics reported no errors in the application package.
- An ephemeral verification script started Uvicorn on loopback port 8765 and
  checked actual HTTP responses: `/health` returned **200**, content type
  **application/json**, and exactly `{"status":"ok"}`; `/openapi.json` returned
  **200**, listed `/health`, and described the response status as constant `ok`.
  The script stopped its verification server afterward.
- No pytest test files were created or executed; Milestone 3 remains pending.
  No frontend files, external provider integrations, or paid calls were involved.

### PR #3 Milestone 1 local verification — 2026-11-13

- Environment: Windows; uv **0.13.8**, CPython **3.12.16**, isolated
  `backend/.venv`. uv was installed into a temporary tools directory without
  modifying PATH; developers should follow the uv installation instructions
  in the [backend README](../backend/README.md).
- Runtime versions installed from [uv.lock](../backend/uv.lock): FastAPI
  **0.162.7**, Pydantic **2.14.3**, Uvicorn **0.54.0**. Development versions:
  HTTPX **0.28.1**, pytest **9.2.0**, Ruff **0.17.5**, mypy **1.20.2**.
- `uv sync --all-groups`: resolved dependencies and created the virtual environment.
  Subsequent `uv --no-cache sync --frozen --all-groups --offline` and
  `uv --no-cache lock --check --offline`: passed using the committed-file candidate
  lockfile. The temporary uv executable was invoked by its absolute path.
- `uv --no-cache run --locked --offline ruff format --check .`: passed
  (3 files already formatted); `ruff check .`: passed; `mypy app`: passed
  (2 source files). The same `uv run` flags were used for each tool.
- `.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`:
  application startup completed. Local HTTP checks returned **200** for `/docs`
  and `/openapi.json`; schema title was `Roam API` and custom path count was **0**.
  The verification server was stopped afterward.
- Editor diagnostics reported no errors in the application entry point or
  dependency configuration. `git diff --check` passed; `git check-ignore`
  confirmed virtual-environment and pytest/Ruff/mypy cache paths are ignored.
- No pytest tests were created or executed; endpoint testing belongs to Milestone 3.
  No macOS/Linux execution, CI, teammate review, merge, or deployment is claimed.

This record supersedes the earlier backend-placeholder snapshot only. It does
not mark the overall scaffold/CI milestone or backend foundation complete.

| Date | Claim | Evidence link/path | Environment/config | Limits/caveats | Approved wording |
|---|---|---|---|---|---|
| 2026-11-07 | Roam has a scoped architecture/documentation plan. | This documentation package | Documentation only at package creation | Historical snapshot; frontend status superseded on 2026-11-12 | “Designed a plan for…” only for unimplemented capabilities |
| 2026-11-12 | Frontend foundation works locally on the feature branch. | `613b8af`, `af4a50e`, `2f49eb8`; [test suite](../frontend/src/App.test.tsx); checks below | macOS, Node 24.22.3, npm 11.5.1 | No merge/CI/deployment claim; no planning functionality | “Built and locally verified a frontend foundation on a feature branch.” |

### PR #2 local verification — 2026-11-12

From `frontend/`, with the pinned runtime supplied using `npm exec --yes --package=node@24.22.3 --`:

- `npm ci`: passed using the committed lockfile.
- `npm run lint`, `npm run typecheck`, `npm run test -- --run`, and `npm run build`: passed; the suite contains **3 passing tests**.
- `npm ls --depth=0`: no dependency conflicts reported during Milestone 1.
- Chrome checks during Milestone 2: no horizontal overflow at widths 320, 375, 768, 1024, and 1440; doubled-text reflow at width 640; visible skip-link focus; Enter focuses main content; next Tab reaches the CTA; CTA navigation works; no page errors reported. Desktop and mobile captures were visually inspected. Temporary Playwright tooling was used, not a committed e2e suite.
- Body, muted, and accent text on the paper background have calculated contrast ratios of **10.71:1**, **5.53:1**, and **5.62:1**. Screen-reader and cross-browser testing remain unverified.
- Full npm audit: **10 moderate findings** associated with the development lint toolchain's `minimatch` dependency. Production-only audit: **0 reported vulnerabilities**. No forced override/downgrade was applied; recheck upstream fixes before merge.

The landing page uses a static, explicitly labeled planner concept with generic activities. It performs no trip generation or backend/provider calls. React Router, TanStack Query, API clients, auth, maps, and PDF packages remain deferred. The original decorative postcard design was superseded by the user-approved simplification in `2f49eb8`.

The frontend documentation milestone was committed as `53250ec` and included in local `main` via `2281737`. This supersedes the earlier documentation-in-progress note. No new architecture decision supersedes D-002; same-origin production serving remains planned.

Examples of acceptable future evidence:

- merged PR and named test proving owner authorization;
- migration and integration test on PostgreSQL;
- CI run for a release commit;
- provider/model benchmark with prompt/model/date and raw summary;
- generated PDF fixture plus layout/text/link check;
- deployment URL, release commit, schema revision, and health output;
- cost dashboard snapshot/ledger with call/token counts; and
- issue/PR showing a failure, root cause, regression test, and fix.

## 8. Cost ledger

The goal is USD $0–$5/month for a low-volume demo. “Free” is not a permanent property.

| Review date | Component/provider | Plan/SKU/model | Free allowance assumption | Hard cap/quota | Actual spend | Evidence |
|---|---|---|---|---|---:|---|
| 2026-11-07 | GitHub | Free | Current pricing page indicates free repositories and Actions allowance | Cancel superseded CI | $0 claimed only for docs | Official pricing link in `handoff.md` |
| 2026-11-07 | Hosting | Unselected | Hobby free service may exist with cold starts | To configure | Not measured | Open O-006 |
| 2026-11-07 | PostgreSQL | Unselected | Managed free allowance may exist | Storage/compute monitor | Not measured | Open O-006 |
| 2026-11-07 | LLM | Unselected | Free/low-cost model may exist | App daily quota + token cap + provider budget | Not measured | Open O-004 |
| 2026-11-07 | Places/Routes | Unselected SKU set | Current per-SKU allowances vary | App counter + provider quota/alert | Not measured | Open O-005/O-010 |
| 2026-11-07 | PDF | Client library | No external call per export | No live provider in export | Not measured | D-010 |

Review pricing/terms before enabling billing and monthly while deployed. Record actual bill even when zero.

## 9. Benchmark ledger

No benchmark has been run.

| Date | Commit | Prompt/model/provider versions | Fixture set | Hard-valid rate | Lock preservation | p50/p95 latency | Cost/success | Notes |
|---|---|---|---|---:|---:|---:|---:|---|
| — | — | — | — | Not measured | Not measured | Not measured | Not measured | Do not invent values |

Benchmark results must separate unknown hours/cost from verified compatibility and state hardware/network/sample size.

## 10. Failure and learning log

Use this for real debugging stories suitable for retrospectives/interviews.

| Date | Symptom/impact | Root cause | Detection gap | Fix and regression evidence | Owner | Follow-up |
|---|---|---|---|---|---|---|
| 2026-11-15 | Local database failed to bind port 5432 | An existing host PostgreSQL already listened there | Port availability was discovered at startup | Changed only ignored `POSTGRES_PORT` to 55432; authenticated SQL and persistence checks passed; [evidence](runbooks/local-postgres.md) | User with Codex assistance | Document port overrides and preserve unrelated services |

Do not manufacture a “biggest challenge.” Record one after it actually happens.

## 11. Interview notes

These are the planned answers; replace generalities with project evidence as implementation proceeds.

### Architecture in one minute

React talks to a same-origin FastAPI modular monolith. FastAPI authenticates the session and authorizes by trip owner. For planning it retrieves a bounded set of real place candidates, sends only those candidates and constraints to a structured-output LLM, obtains routes for consecutive activities, and runs deterministic validation. A complete valid itinerary saves atomically to PostgreSQL with a version/revision. Partial replanning applies a scoped patch and preserves locks. The client renders and exports the saved trip as a PDF.

### Key tradeoff

A modular monolith and synchronous bounded planning are intentionally simpler than microservices/queues for two developers and demo traffic. They make transactions, local debugging, and deployment easier. Measured request-lifetime/concurrency problems would trigger a durable operation queue and horizontal web scaling.

### AI reliability answer

The LLM is not the authority. Grounded candidate IDs, strict schemas, allowlisted patch operations, deterministic validation, locked-record comparison, quotas, and atomic persistence contain failures. Unknown external data remains a warning. This reduces hallucination impact; it does not claim the LLM cannot make mistakes.

### Auth answer

OIDC authenticates identity; Roam creates a revocable opaque session. Authorization is an owner predicate on every resource query. There is no RBAC because there are no roles in the MVP.

### Scaling answer

First measure external cost/latency and database connections/queries. Bound work and optimize queries. Then horizontally scale stateless web instances with pooling. Move planning to a durable queue when it must survive request lifetime or bursts. Add cache/Redis only for proven, license-permitted hot data/coordination. Extract services only for independent scaling/ownership pressure.

## 12. Update protocol

After every merged PR:

1. Update the capability status/evidence.
2. Add ownership details.
3. Add/change a decision only if one was actually made.
4. Update cost/benchmark/failure ledgers only from real measurements.
5. Mark a superseded entry rather than erasing useful history.
6. Remove resolved open questions or link to their ADR.
7. Keep this file concise enough to read at session start; move long reports to `docs/` and link them.

An AI assistant may propose memory edits, but a developer should verify claims and links during review.

