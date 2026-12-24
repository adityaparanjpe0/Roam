# ADR 0023 — Reviewed real-world itinerary generation

2026-12-24 · PR #19 M1 · Owner: Roam developers. Architecture and three
amendments approved; implementation planned. Refines the pilot in
[ADR 0022](0022-itinerary-orchestration.md), not its save rules. The routing
recommendation below is not source clearance or evidence of a successful run.

## One pipeline, two independent choices

Keep the synchronous FastAPI coordinator, existing Places/Routes boundaries,
PostgreSQL and React review UI. Server configuration selects data and model
independently. Synthetic/mock remains the default in development, Compose and
CI. Reviewed/mock proves integration offline; only reviewed/live proves real
AI grounding. Show both modes on preview and reload. Never silently fall back.

1. Authenticate, check CSRF on writes, authorize by owner + trip, replay before
   stale-version rejection, reserve one active generation and detach the trip.
   Preserve legacy hashes. Pin source, policy and model versions on the run.
   Close the transaction before planning.
2. Resolve destination → discover and rank locally → project permitted fields →
   one typed proposal → validate IDs/dates → resolve trusted evidence → run
   existing feasibility and at most one deterministic repair with revalidation.
   Treat all external text as data. The model cannot supply authoritative facts.
3. Fence late completions; recheck owner, lease and version. Save only a
   permitted preview, not canonical changes. Keep the 30-minute acceptance
   window, original replay outcome and explicit atomic acceptance. Preserve
   the prior itinerary on failure. No provider calls on replay, accept or GET.

Keep existing endpoints and request bodies; version reviewed evidence, report
scope and response provenance alongside synthetic v1. A new migration must
extend the [activity](../../backend/app/db/models/activity.py) origin/cost/source
and [run](../../backend/app/db/models/planner_run.py) snapshot checks, not
remove them. No catalog tables, new deployables or changes to authentication.
See [rights and retention](../provider-rights.md) before admitting any source.

## Destination-independent catalog (M3–5)

Chicago, Illinois, US (`America/Chicago`) is the only required pilot. Describe
each supported area in data: stable key, aliases, locality, IANA zone, reviewed
boundary and catalog version. Reject ambiguous, unsupported or mismatched
trips before inference; never silently change the saved zone. No city-specific
branches. A second destination should need data and review, not a new adapter.

M4A's [offline import CLI](../runbooks/reviewed-place-import.md) takes a
destination ID, local JSONL, independent review (including the category
mapping), catalog version and output path. M4B supplies the reviewed Chicago
inputs. Accept a bounded local
subset of [Wikidata structured dumps](https://www.wikidata.org/wiki/Wikidata:Database_download)
or equivalent reviewed records. Keep acquisition separate; no public query
service, full dump download, cron or network dependency in the importer.

- Record source URL/revision, observation date, license, input checksum,
  mapping and importer versions. Normalize labels and map allowlisted entity
  types to Roam categories/tags. Never infer precise costs from price levels.
- Validate finite coordinate ranges, locality and boundary membership. Derive
  stable proposal IDs from namespaced source identity (not order, labels or
  coordinates); preserve the reverse mapping and reject collisions. Collapse
  identical duplicates; quarantine conflicting IDs and likely spatial/name
  duplicates for review rather than merging nearby businesses automatically.
- Sort by stable ID, serialize canonically without wall-clock fields, emit
  counts/rejections and a diff against the prior snapshot. Same pinned inputs
  must yield identical bytes. Review provenance exceptions, moves, removals,
  uncertain matches and coverage; publish an immutable version only after
  validation. Invalidate affected legs. Never rewrite accepted history.

Rank by interests, proximity, diversity, budget compatibility, availability
and completeness with stable tie-breaking. Keep at most four local searches,
min(6 × days, 56) candidates and four activities/day. Prefer walkable clusters;
distance can filter candidates but cannot verify a route.

## Walking evidence decision (M6)

| Option | Rights and incremental cost | Quality, complexity and scale |
|---|---|---|
| Team observations | $0 API cost; require original, permissioned records | Credible spot checks with date, endpoints and method; variable pace and poor all-pairs scaling. Use for QA or limited gaps. |
| Hosted GraphHopper | Free non-commercial tier, credits and attribution; see [rights](../provider-rights.md) | Low setup, network/quota dependency. Foot access and durable reuse need confirmation. Not the default. |
| Local pedestrian routing at request time | OSM obligations; $0 vendor fees | Flexible coverage but graph loading, packaging and runtime cost. Avoid a permanent router for this pilot. |
| **Precompute directed routes offline** | Same data obligations, no hosted calls | Small deterministic runtime lookups; requires an offline build, QA, freshness checks and rebuilds. Recommended. |

Use a pinned [Illinois OSM extract](https://download.geofabrik.de/north-america/us/illinois.html)
with a buffered pilot area and pinned [OSRM](https://github.com/Project-OSRM/osrm-backend)
[foot profile](https://github.com/Project-OSRM/osrm-backend/blob/master/profiles/foot.lua)
as a **build tool only**. M6 should first prove local resource fit and inspect
representative paths. Use the local [Table service](https://project-osrm.org/docs/v5.24.0/api/#table-service)
in bounded batches within walking clusters; add reviewed cross-cluster links
where needed. No public demo server. Disable fallback speed and reject fallback
cells. A full 30-stop set has 870 directed non-self pairs; bound cluster size
and regenerate affected clusters on input changes rather than hand-timing pairs.

Keep a separate versioned route artifact keyed by stable origin, destination,
mode and catalog version. Record extract date/hash, engine/profile version,
endpoint coordinates and snaps, build date, duration rounded up to seconds
and freshness policy. Check entrances, snap distance, bridge/river crossings,
access restrictions, disconnected paths and both directions against independent
samples. Never mirror a leg. These are network estimates, not guaranteed times.

Preflight usable coverage before inference. Look up only distinct directed
same-day adjacencies (at most A − D for A stops over D populated days), reuse
on repair and add the existing 15-minute buffer separately. Missing, stale,
wrong-mode, implausible or disconnected evidence blocks acceptance. If licensing
or local build quality fails, use only cleared observed legs or block the pilot.
Do not waive travel checks. Preserve previous-day hours, DST handling, USD
minor-unit cost basis and ADR 0022's exact warning/acknowledgement policy.

## Offline input experiment (2026-12-24, base 5bb2663)

Python 3.12.16, no provider. Reproduce from the backend with
[snapshot_for](../../backend/tests/test_synthetic_discovery.py) for three
days and interests `("food","sightseeing","culture")`. Use dataclass replacement
for Chicago, America/Chicago and 40000 cents/person (two travelers, March 1–3
2027, no free text). Pass [synthetic discovery](../../backend/app/services/synthetic_discovery.py)
context to [prepare_proposal](../../backend/app/services/proposal_context.py).
Measure compact UTF-8 JSON including escaping inside the prepared envelope.

| Component | Bytes counted |
|---|---:|
| v2 system text (1,142 raw) | 1,178 |
| Projected response schema | 858 |
| Outer message/schema framing | 93 |
| User content with empty candidate array, for accounting only | 347 |
| Increment for 18 full candidates (array 3,506 raw) | 3,936 |
| **Prepared total** | **6,412** |

8,000 − 4,096 completion (including reasoning) − 512 margin = **3,392 input
bytes** under the current guard. Fixed cost 2,476 leaves 916. Reservation
11,020 exceeds the limit by 3,020. Full discovery prefixes of 3/4/5 cost
3,126/3,340/3,558 bytes: four fit but cannot offer nine distinct stops.

For sizing only, parse the prepared user JSON, replace its sorted candidates
with arrays of the fields below, reserialize with the same compact encoder,
and substitute the escaped user length in the total. No production changes.

| Hypothetical row | 18 rows | 9 rows |
|---|---:|---:|
| ID only (insufficient semantics) | 2,810 | 2,642 |
| ID, category, estimated minutes | 3,086 | 2,776 |
| ID, label, category, estimated minutes | 3,568 | 3,013 |

M9 should test all 18 compact rows first (306 bytes spare), then a smaller
ranked, diverse shortlist if needed. Keep private facts in the lookup. Include
the new row legend, real IDs, Unicode and worst-case preferences in final
measurement. Reject oversize before dispatch; never silently truncate.
These are byte projections, not actual tokens, model quality or live success.
