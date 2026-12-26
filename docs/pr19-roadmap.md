# PR #19 — Real-world generation: 17 review units

Approved 2026-12-24. Read the latest [memory entry](memory.md), the relevant
part of [ADR 0023](adr/0023-real-world-generation.md) and [rights gates](provider-rights.md).
This is the original scope, not a completion ledger. See the
[M17 qualification report](pr19-final-review.md) for current evidence and blockers.
One approval per milestone. No editing, replanning, PDF or deployment.

**Checks:** B = from backend, `uv run --frozen pytest -q tests/test_NAME.py`
for each listed suffix (new tests belong to their milestone). F = from
frontend, `npm run test -- --run FILTER` then `npm run typecheck`.
DB = root `./scripts/verify-compose.sh database` on disposable PostgreSQL
only. Use [isolated verification](runbooks/docker-development.md), never the
development database. Run `git diff --check` and record evidence each time.

| M | Requires | Scope → acceptance | Focused check | Suggested commit |
|---|---|---|---|---|
| 1 | — | ADR, rights, Chicago strategy, routing comparison and 18-candidate sizing; no runtime change | Links, diff, ADR probe | docs: define real-world generation boundaries and feasibility |
| 2 | 1 | Domain + schema reviewed_sources: stable identity, permissions, version, dated evidence and unknowns; reject invalid/mixed input | B reviewed_sources | feat: define reviewed source contracts |
| 3 | 2 | destination_resolution + registry: aliases, boundary, ambiguity, unsupported zone mismatch before inference | B destination_resolution, generation_snapshot | feat: resolve reviewed destinations |
| 4 | 2,3 | Offline import_catalog + reviewed_places + Chicago snapshot/manifest: reproducible diff, provenance, geographic and duplicate checks; second synthetic destination without code edits | B reviewed_places, import_catalog | feat: import versioned destination catalogs offline |
| 5 | 2,4 | candidate_ranking + reviewed_discovery: bounded, deterministic, relevant and diverse; reject shortages | B candidate_ranking, reviewed_discovery, synthetic_discovery | feat: rank reviewed places |
| 6 | 2,4 | Offline walking build + reviewed_routes: prove rights, resource fit, directional coverage, freshness and sample accuracy; reject fallback | B reviewed_routes, routing_service | feat: precompute reviewed walking evidence |
| 7 | 2,6 | Feasibility schemas/domain + reviewed_evidence: same-day adjacency only, reuse legs, block missing or mixed evidence, preserve v1 | B reviewed_evidence, feasibility_contracts, feasibility_travel | feat: validate reviewed route evidence |
| 8 | 7 | Availability, temporal and budget regression cases: overnight/DST, unknowns, group basis and overruns; change validators only for demonstrated gaps | B reviewed_constraints, feasibility_availability, feasibility_budget, feasibility_temporal | test: verify real-world uncertainty rules |
| 9 | 2,5 | proposal_context + reviewed schema/prompt: measure complete compact envelope, bound untrusted text, preserve lookup and v2 | B reviewed_proposal_context, proposal_context, proposal_prompt_v2 | feat: bound reviewed proposal contexts |
| 10 | 9 | llm_config, llm_limits, Groq adapter and proposal service: explicit opt-in, deadline, CI denial, no retries; mocked HTTP only | B live_generation_guards, groq_llm, proposal_service, network_guard | feat: gate pilot inference |
| 11 | 2 | Activity + planner_run models and new 0004 migration: retain v1, reject invalid combinations; rehearse upgrade and document downgrade limits | DB: migrations, planner_storage | feat: constrain reviewed itinerary storage |
| 12 | 2,7,9 | Itinerary schemas, generation_preview and shared review policy: accurate modes, attribution, eligibility, warnings and OpenAPI | B reviewed_preview, itineraries, synthetic_review | feat: expose reviewed previews |
| 13 | 5–12 | Generation coordinator, admission, trip snapshot and API: offline reviewed preview, replay, stale fencing, safe metrics, no external I/O under SQL | B generation_snapshot, synthetic_proposals; DB: itinerary_generation | feat: orchestrate reviewed generation |
| 14 | 11–13 | Acceptance + run repository: owner-only atomic save/replacement and historical reload; no external calls | DB: itinerary_acceptance, itinerary_api | feat: persist reviewed itineraries atomically |
| 15 | 12,13 | Frontend itinerary client, parsers and fixtures: synchronize OpenAPI, validate modes, map errors, retain legacy reads | F itineraries.test.ts | feat: parse reviewed itinerary responses |
| 16 | 14,15 | ItinerarySection, ItineraryPlan, hook, CSS and related copy: accessible labels, freshness, acknowledgement and recovery across reload | F ItinerarySection useItinerary; lint, build, visual review | feat: present reviewed itineraries |
| 17 | 1–16 | Compose smoke, evaluation script, runbook and review packet: prove full offline flow, then separately approved free live qualification | Full backend/frontend gates, DB and `./scripts/verify-compose.sh smoke` | test: qualify real-world generation end to end |

**Parallel work:** after M2, M11 can proceed alongside M3–4. After M4,
M5→9→10 and M6→7→8 can proceed separately. M12 waits for M7 and M9;
M14 and M15 can overlap after M13. Coordinate shared schema edits.

**Human checkpoints:** agree on evidence expiry at M2, verify Chicago inputs
and exception diffs at M3–4, review route rights/paths at M6, inspect prompt
fit and controls at M9–10, walk through migration and contracts at M11–12,
review UI at M16. At M17 verify free account and authorize one bounded call
separately. If blocked, report partial verification, not completed live AI.

**Exit:** demonstrate an authenticated three-day Chicago trip through preview,
acceptance and reload. Report candidate validity, geographic relevance, known
violations, route coverage, unknown rates, latency, attempts, actual tokens,
cost and success denominators separately for mock and live. Require all
delivered IDs in scope, every accepted leg covered, no known hard violations,
no live CI calls, $0 additional spend and teammate review.
