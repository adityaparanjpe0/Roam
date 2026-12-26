# PR #19 — Review grounded itineraries before atomic save

**2026-12-26 · BLOCKED for real-world acceptance and merge.** Offline code
review can proceed. This packet describes local results on
`feat/real-world-itinerary-generation` at M16 `27b4198` plus the M17 working
tree. Local main and origin/main both pointed to `5bb2663`; no fetch or hosted
CI check. The remote base may have advanced. No release or merge is implied.

## GitHub-ready description

### Summary and motivation

Extend the synthetic planner with a reviewed-data path so users can inspect
the source, dates, uncertainty and walking evidence behind a proposal before
replacing a saved itinerary. A real place and a live AI call are independent
claims. The UI reports them separately. Synthetic/mock remains the default.
**All reviewed verification below uses fictional places, not Chicago.**

### Architecture and changes

- Keep the synchronous FastAPI modular monolith. Resolve destination and
  timezone, load a versioned local catalog, check field permissions, rank a
  bounded shortlist and send only cleared facts to a typed proposal adapter.
  Use the included IDs, not the larger initial list, to validate the response.
- Verify same-day directed walks, buffers, local times, availability and
  group costs deterministically. Recheck any bounded repair. Missing walks
  block saving; unknown hours/costs remain warnings, not fabricated values.
- Reserve generation in a short transaction, plan outside SQL, then fence
  completion by ownership, version, lease and evidence expiry. Keep previews
  separate from canonical data. A failed replacement must leave the old plan.
- React parses synthetic and reviewed preview/saved variants, shows attribution
  as inert text and preserves per-person versus group, estimate versus confirmed,
  and null versus zero. Only a confirmed save changes the saved view. Explicit
  acknowledgement resets with a new proposal; ambiguous retries reuse the key.
- M17 fixes strict mypy inference on two Pydantic union adapters using typed
  RootModel validation with the same discriminators. Adds missing-walk
  replacement and provider failure/replay regressions, and an offline
  three-day evaluation in backend CI. No API or migration change in M17.

### Database and rollback

Alembic 0004 (from 0003) stores bounded reviewed provenance and enforces
valid combinations alongside legacy synthetic rows. Acceptance locks the owned
trip, checks the preview and persistence clearance, and commits day/activity
replacement, version and replay record together. Reads use saved relational
rows and historical evidence, not today's catalog. Test fresh and prior-schema
upgrades, legacy preservation and downgrade refusal before release. Do not
force 0003 over reviewed data: keep 0004 or restore a compatible backup after
review. See [design](DESIGN.md#trips) and [migration tests](../backend/tests/integration/test_migrations.py).

### AI, security and cost

The model proposes; it never authorizes, computes authoritative costs, supplies
route facts or writes SQL. The reviewed v3 context is bounded, omits uncleared
fields and fails closed. Groq is server-only and disabled in CI. No live calls,
dataset acquisitions or incremental provider spend in this qualification.
Session cookies, trusted origin and CSRF checks protect writes; both planning
POSTs require one UUID idempotency key. Cross-owner resources return 404.
No login bypass or browser provider switch was added.

Focused inspection and controlled tests covered expired sessions, CSRF,
ownership, input validation, redirects, allowlisted errors, output bounds,
malformed JSON/schema, omitted or invented IDs, duplicate/invalid schedules,
stale writes, concurrency, rollback, raw text rendering and failed requests.
Environment files are ignored; no tracked local dotenv file or obvious key
pattern found in PR additions. This is not a full secret-history audit,
penetration test or certification. No production systems were tested.

### Testing evidence and checklist

| Local gate | Passed | Failed | Skipped | Notes |
|---|---:|---:|---:|---|
| Backend default pytest | 1,903 | 0 | 287 | 16.41 s; DB opt-in only |
| Isolated PostgreSQL 18.7 | 287 | 0 | 0 | 71.30 s; 1,903 non-DB deselected |
| Frontend Vitest | 525 | 0 | 0 | 27 files, 22.40 s; current config |
| Geographic subset | 103 | 0 | 0 | Included in backend total |
| AI/constraints subset | 111 | 0 | 0 | Included in backend total |
| Mock v2 proposal evaluator | 8 | 0 | 0 | All JSON/schema/reference/date checks passed |
| Chrome application scenarios | 4 | 0 | 0 | Synthetic, reviewed, blocked, unsupported; see scope below |

Both pytest suite runs reported one Starlette TestClient/httpx deprecation
warning each. No frontend suite warnings reported on the final run. The
fixture script imports test helpers and is not a production entry point.

- [x] Locked backend environment check; Ruff format/lint (213 files formatted),
  strict mypy (99 app files), frontend ESLint, TypeScript and production build.
- [x] PostgreSQL fresh and legacy migration paths, guarded downgrade, constraints,
  cascade deletion, concurrent generation/acceptance, replay and rollback.
- [x] Isolated Compose smoke: Vite proxy, sign-in substitute, CSRF, synthetic
  generation, save, container recreation and matching canonical retrieval.
- [x] Chromium with real HTTP, mock inference and disposable PostgreSQL. No
  browser fetch stubs. Keyboard acknowledgement and focus, loading, error
  feedback and overflow checked; screenshots below.
- [ ] Manual VoiceOver/NVDA listening pass, hosted CI, teammate walkthrough of
  authorization, migration, data rights and provider opt-in.
- [ ] Approved Chicago records, walking coverage, server profile and genuine
  three-day demonstration. Separate authorization required for live inference.

### Known limitations and screenshots

Ordinary startup does **not** load a reviewed profile. There are zero approved
Chicago places and zero walking records. Neither the real geographic exit
criterion nor live Groq quality has been demonstrated. No public sharing,
editing, PDF, booking, deployment or new infrastructure in this PR.

![Fictional reviewed preview with historical evidence](screenshots/pr19/reviewed.png)
![Fictional preview blocked by absent walks](screenshots/pr19/blocked.png)

---

## Reproduction and scope of evidence

| Tool | Required or CI baseline | Observed |
|---|---|---|
| Node | 24.22.3 per root .nvmrc; package >=24.22.3 and <25 | Container 24.22.3; host 24.6.0 unsupported |
| npm | npm ci with tracked lock; no separate engine pin | Container 11.19.1; host 11.5.1 |
| Python / uv | 3.12 in CI, project >=3.12; uv 0.13.8 | 3.12.16 / 0.13.8 |
| Docker / Compose | Engine 28+, Compose v2 with wait | 28.1.1 / 2.35.1 |
| PostgreSQL | 18.7-bookworm for CI and isolated checks | 18.7 container; host 14.18 not used |

The frontend container lock matched the checkout. Mounting only current src
over a stale image produced 522 passes and three proxy failures: the image
lacked the 75-second generation rule. A focused comparison reproduced all
three. Using current Vite/Vitest configs fixed them without changing tests.
Earlier Electron could not load the unsigned Darwin Rolldown binding; actual
Linux Node built the bundle successfully. Do not sign dependencies, mix
platform node_modules or lower the engine floor. Use the pinned image, or
use an existing version manager with the root .nvmrc then run npm ci in a
fresh frontend checkout. No host runtime was changed.

From the root, use the [Docker runbook](runbooks/docker-development.md).
Inspect the isolated Compose scripts first; use bash with Docker available.
These commands use randomly named test projects, not development storage.
Image/package installation may require a populated cache or registry access.

```sh
bash scripts/verify-compose.sh database
bash scripts/verify-compose.sh smoke
docker build -t roam-pr19-check ./frontend
docker run --rm --network none roam-pr19-check sh -ec 'npm run lint && npm run typecheck && npm run test -- --run && npm run build'
```

From backend with the locked environment installed (CI uses
`uv sync --locked --all-groups`; the local offline check needed no changes):

```sh
uv sync --offline --locked --all-groups --check
uv run --offline --no-sync ruff format --check .
uv run --offline --no-sync ruff check .
uv run --offline --no-sync mypy app
uv run --offline --no-sync pytest -q
uv run --offline --no-sync alembic heads
uv run --offline --no-sync python -m scripts.evaluate_itinerary_proposals
uv run --offline --no-sync python -m scripts.evaluate_reviewed_itinerary
uv run --offline --no-sync python -m scripts.evaluate_feasibility --repetitions 5 --warmups 1 --output ../tmp/pr19-feasibility.json
```

Run the last command only with a new output path. The two GitHub workflows
cover locked installs, frontend gates, Ruff/mypy, ordinary pytest and a
separate DB suite. The M17 evaluator also ran locally with CI mode enabled.
The browser check was a one-off local harness, **not** part of hosted CI or
the Compose smoke script. Neither ordinary CI nor the evaluator needs keys.

### Application scenarios

The temporary harness served the built React bundle on the test FastAPI
origin, migrated a new PostgreSQL 18.7 tmpfs database, issued a real opaque
session for a fictional identity via the normal session service, and placed
session/CSRF cookies in an isolated Chrome profile. A session-authenticated
HTTP POST created each trip (not the browser creation form). The browser
opened the trip URL and used the normal API. No live OAuth, mocked HTTP or
production test endpoint. The production bundle had the same asset hashes
as the pinned build. The [fixture setup](../backend/tests/integration/test_reviewed_generation.py)
selects the server profile; do not expose this choice to clients.

| Scenario | Result and boundary |
|---|---|
| A | Synthetic/mock: browser generated, acknowledged, saved and refreshed; Compose separately proved persistence across recreation. |
| B | Fictional Borough, mock: 3 shortlisted, 2/2 required walks, review → save → refresh. Not real-world B. |
| C | B retained free and unknown costs after refresh; required acknowledgement disabled save until keyboard Space. Unknown hours shown. |
| D | Without walks, 0/2 supplied and no save form. Separate API test forced acceptance and verified 409 and unchanged prior save/version. |
| E | API fixture advanced version, rejected stale accept; component tests cover recovery and expiry. Not a browser race. |
| F | Component duplicate suppression, API replay, PostgreSQL competing writes and unique records; not a browser load test. |
| G | Injected timeout, unavailable, invalid response, rate and capacity errors; same-key replay, no result snapshot and fresh-key recovery. Separate invalid JSON/ID tests and UI error mappings. Chrome exercised an unsupported destination with focused feedback. |
| H | Two session-backed API clients on scratch PostgreSQL, own trips accessible and foreign reads/generation/acceptance rejected. Not two live OAuth users. |

Chrome checked no horizontal overflow at 320, 375, 768 and 1280 CSS pixels.
At 200% browser zoom, 756 outer pixels yielded 378 inner pixels and DPR 2;
the same four effective widths passed after adjusting physical widths. An
extra attempt at 320 physical pixels at 200% (about 160 CSS pixels) overflowed;
that narrower layout is **not** qualified. Tab showed a solid outline.
Preview and save headings received focus; the loading status and unsupported
destination alert were observed. To finish manual review, use a screen reader
and keyboard: listen for loading, error and save announcements, inspect source
disclosure and day controls, confirm the checkbox starts unchecked, then
refresh and check that warnings and attribution persist. Test a blocked plan
with the fixture route table omitted. Do not use development data for faults.

### Measurements, not service-level targets

One local three-day fictional run: 18 ranked/18 retained, 9 activities,
6/6 required directed walks, 7 unknown costs, 11 findings, no repair.
Eligible **with acknowledgement**, not fully verified. Ranking 1.291 ms,
proposal validation 0.696 ms, feasibility/repair 0.803 ms, whole detached
planning 22.349 ms. Input 3,232 UTF-8 bytes, 7,840 reserved units, one mock
attempt. These are not model tokens. A different [M9 fixture](memory.md)
measured 6,422 → 3,251 bytes for three days, retaining 18 candidates.
The separate six-place importer fixture covered 5/30 directed pairs and 3/3
selected legs. Neither ratio estimates Chicago coverage.

In the first local browser run the reviewed coordinator recorded 70 ms
through final write preparation; browser generation/save polling observed
179/179 ms (synthetic 175/192 ms). These include UI and polling overhead,
not isolated SQL commit latency. No production or live performance measured.
The feasibility evaluator returned 21 candidates with 21/21 identities and
270/270 durations preserved, reducing overlap findings from 99 to 6 and travel
findings from 3 to 0. Residual failures were not counted as accepted plans.

### Open gates in priority order

1. **Geography.** Only Chicago identity and timezone are registered. No approved
   rectangle, receipts, manifest, digest, grants, eligible rows, supported
   category set or sourced prices/hours. Zero genuine records available;
   rejection, freshness and unknown rates undefined, not zero percent. After
   separate permission, make **one** bounded Wikidata structured-data request
   using the [exact export and dry-run commands](data/chicago-provenance.md).
   CC0 structured facts, retain QIDs and credit; 150 rows maximum, 1 MiB export
   limit, no retries, expected vendor charge $0. Review 20–30 coherent venues
   across at least three interest groups, source statements, access and bounds.
   Keep the unapproved snapshot separate; the loader caps files at 8 MiB.
   Recheck [field rights](provider-rights.md) for display, planning, persistence
   and inference independently. Google content is not a fallback.
2. **Walking.** Zero records, zero candidate pairs; no meaningful coverage
   denominator. Prefer permissioned, dated team observations for a small
   directed demonstration, or separately approve one pinned Geofabrik Illinois
   OSM PBF download and a local OSRM foot build. No public routing requests.
   Expected vendor charge $0; reserve local storage for extract, buffered
   subset, graph, matrices and manifests. Actual size is unknown; confirm disk
   and release before downloading. Use the [exact build, matrix and dry-run
   commands](data/chicago-routing.md). Resolve ODbL, credit and redistribution
   obligations first. Check entrances, snaps and both directions, reject stale
   or fallback legs, report missing pairs, and require every scheduled leg.
   Label engine estimates separately from observed walks.
3. **Activation and AI.** After those gates, supply an approved server-owned
   ReviewedProfile before startup and run the three-day authenticated mock
   exit case. There is no shipped Chicago profile loader or reviewed-live CLI.
   The old synthetic experiment command is **not** a substitute. A runnable
   reviewed opt-in command depends on actual approved files and a trusted
   bootstrap; do not invent paths or enable a browser switch.
   Only after independent free-account, retention, quota, rights and human
   approval: start with one sightseeing day using openai/gpt-oss-20b. At
   most two further separately cleared cases (two days food/culture, then
   uncertainty); maximum three calls, no retries. Reserve at most 8,000
   units per call including 4,096 completion tokens, serially ≥60 seconds
   apart or longer per account. Stop on any invalid output, missing rights,
   quota, timeout, charge risk or unexpected usage. Record actual input,
   completion, total, latency, reference validity and feasibility separately.
   See [server gates](runbooks/itinerary-proposals.md). No live tokens or
   account limits were measured. Target $0; process counters are not billing
   controls. Never send raw user constraints or route data.
4. **Review.** Complete assistive technology checks, verify the actual remote
   base and hosted CI, and obtain teammate review before merge. Keep the
   monolith: the process limiter is sufficient for this offline scope, not
   shared across replicas. Revisit centralized admission only if multi-process
   deployment is actually needed. The evaluator depends on private coordinator
   and fixture helpers; update them together when the pipeline changes.

### Interview and resume evidence

Five decisions to defend: separate source and inference modes to prevent
misleading claims; keep an exact candidate allowlist to reject hallucinations;
plan outside SQL and fence late results to avoid long locks; replay matching
keys before version checks to resolve lost responses; and atomically save
historical evidence with the schedule so later catalog changes cannot rewrite it.

Supported project-level resume evidence: implemented and tested a typed
reviewed-itinerary workflow with explicit acceptance, ownership and replay;
verified fictional browser save/reload against PostgreSQL and measured a
three-day mock plan with 18 candidates and six required walks. Cite the test
matrix above. Do not claim production scale, real Chicago coverage, live AI
quality or a personal contribution to all historical tests.
