# PR #20 — Approved implementation checkpoints

Follow [ADR 0024](adr/0024-manual-itinerary-mutations.md). Implement only the
explicitly approved checkpoint. Read [memory](memory.md) for actual status.
Use synthetic and reviewed fixtures only; no providers, charges or development DB.

| M | Objective and scope | Requires | Verification before handoff | Suggested commit | Model / effort |
|---|---|---|---|---|---|
| 1 | ADR, design, backend request and acknowledgement schemas | Approval | Discriminator, strict fields, clearing, forbidden data | docs: define manual itinerary mutation contracts | Sol / medium |
| 2 | Activity/metadata/receipt constraints and new Alembic migration | 1 | Fresh/prior upgrade, legacy data, downgrade guards, cost provenance | feat(db): support manual itinerary persistence | Astra / medium |
| 3 | Mixed saved schemas and canonical reader | 2 | Legacy synthetic/reviewed, mixed origin, empty vs never saved | feat(api): read mixed saved itineraries | Sol / medium |
| 4 | Pure commands over in-memory itinerary | 3 | Add/edit/remove/move, stable IDs, ordering, bounds, empty confirmation | feat(planner): apply manual itinerary commands | Sol / medium |
| 5 | Lock commands and preservation invariants | 4 | Explicit unlock, forbidden update/move/delete, unaffected lock | feat(planner): enforce activity lock invariants | Astra / medium |
| 6 | Evidence projection and provenance policy | 5 | Changed adjacency, stale evidence, identity conversion, cost-only override or explicit deferral | feat(planner): preserve applicable itinerary evidence | Astra / high |
| 7 | Deterministic manual feasibility and scoped acknowledgement | 6 | DST, overlap, travel, closure, budget, stale token and generated-policy regression | feat(planner): validate manual itinerary feasibility | Astra / high |
| 8 | Service transaction and canonical persistence | 7 | One commit, rollback on fault, correct canonical data | feat(planner): persist manual itinerary edits atomically | Astra / medium |
| 9 | Receipts and version/race handling | 8 | Same/different key, stale tabs, edit vs generate/accept | feat(planner): fence and replay manual edits | Astra / high |
| 10 | Authenticated PATCH and backend checkpoint | 9 | CSRF, cross-owner, errors/OpenAPI, full offline backend and isolated PostgreSQL | feat(api): expose authenticated itinerary mutations | Astra / medium |
| 11 | Typed frontend client and runtime parsers | 10 | Request/header integrity, edited/legacy reads and typed errors | feat(frontend): add typed itinerary mutation client | Sol / medium |
| 12 | React editing lifecycle | 11 | Server-confirmed state, duplicate prevention, retries and version sync | feat(frontend): handle itinerary edit lifecycle | Sol / medium |
| 13 | Editor and lock actions | 12 | Add/edit/move/remove, empty confirmation, lock/unlock, acknowledgements | feat(frontend): add itinerary editor controls | Sol / medium |
| 14 | Recovery, accessibility and responsive styling | 13 | Keyboard/focus, warnings, stale draft recovery, responsive fixture review | fix(frontend): make itinerary edit recovery accessible | Sol / medium |
| 15 | Full-stack and documentation checkpoint | 14 | Authenticated offline browser flow over disposable PostgreSQL; full regression gates and evidence | test: verify manual itinerary editing end to end | Astra / medium |

At each checkpoint record the exact evidence, limitations and next step in memory.
Do not start PR #21 or #22 from this roadmap.
