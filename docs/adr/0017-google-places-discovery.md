# ADR 0017: Offline-first Google Places discovery and licensing boundaries

- Date: 2026-12-03
- Status: Milestones 1–3 human-committed; Milestone 4 offline work local review; live verification pending
- Owner: user with Codex assistance
- Supersedes: the earlier conversational Geoapify recommendation and the broader
  PR #13 limiter proposal; neither was implemented in the repository

## Context and decision

Use Google Places API (New) Text Search for structured place discovery. Reuse
the installed synchronous HTTPX and Pydantic dependencies; add no SDK, database
table, migration, frontend change, or paid infrastructure. Search is separate
from persistence, scheduling validation and future LLM orchestration.

The human requires **$0 actual external API charges**. The previously discussed
$5 ceiling does not authorize spending. Do not enable billing, attach payment
information, upgrade a project, or make live provider calls without explicit
approval. An approved implementation milestone is not approval for live calls.

Milestone 1 contains domain values/provider protocol, Pydantic wire contracts,
explicit configuration and a deterministic fake. It registers no endpoint and
contains no Google HTTP adapter. Its dataclasses have no HTTP/database/vendor
dependencies. The schema validates external values before conversion to domain
values; type annotations alone are not runtime validation.

### Milestone 2 implementation (2026-12-03)

Milestone 1 was human-committed as `5e13003`. Milestone 2 adds
`GooglePlacesProvider`, implementing the existing protocol. No endpoint,
application wiring, limiter or live evaluation is included in this milestone.
The constructor rejects offline/unapproved settings and takes an optional HTTPX
transport so tests use synthetic responses without credentials or network.

One fixed-host POST uses the approved field mask, `pageSize`, strict type
filtering, English output and no pure service-area businesses. Optional bounds
become Google's rectangular `locationRestriction`; no hidden geocoding call or
local polygon analysis is added. No-bounds results warn `GEOGRAPHY_UNVERIFIED`.
Caller-supplied bounds are not evidence that the destination was resolved.

Provider `providerUri` attribution maps to the internal `uri` field. Preserve
usable attribution, unknown address/category information and first-seen ID order.
Discard invalid candidates (including malformed/unsafe attribution or a known
category mismatch) with `INCOMPLETE_RESULTS`; warn `DUPLICATE_RESULTS_REMOVED`
for duplicate IDs. If every candidate is unusable, fail rather than claiming a
valid empty search. Empty protobuf JSON `{}` and `places: []` are valid empty
results. Inspect at most twenty provider candidates and return at most the
validated request limit (ten maximum). Do not follow a next-page token.

Each HTTP phase has a five-second timeout. Check an elapsed deadline between
decoded chunks and after completion, and cap retained decoded content at 64 KiB.
This follows the OAuth adapter's bounded-I/O approach without refactoring auth.
It is not a preemptive hard wall-clock timeout: an in-progress read can last
until its phase timeout. No redirects, retries, proxy/certificate environment
inheritance, raw upstream logs or error-body parsing. Provider errors expose only
fixed safe messages and codes: configuration, timeout, rate-limited, unavailable
or invalid response. HTTP status/envelope mapping belongs to Milestone 3.

The implementation is exercised exclusively through mocked HTTP. Real Demo
eligibility, response behavior, latency/geographic relevance and $0 account
evidence still require the separately approved evaluation in Milestone 4.

## Contracts and offline behavior

### Milestone 3 implementation (2026-12-03)

Milestone 2 was human-committed as `e9dd3fd`. The synchronous search route now
reuses `get_current_user`; its existing unsafe-method dependency checks the
session, CSRF cookie/header and trusted Origin/Referer. No OAuth change or CORS
relaxation. Authentication's transaction exits before the Places service runs;
the service opens no database transaction and stores no provider content.

The service loads validated settings, builds either the fake or Google adapter,
reserves allowance, and calls the provider exactly once. Mock mode remains the
default. Configuring a key alone cannot activate Google. Invalid configuration
or requests never reserve allowance; provider failures do not refund it.

The single process-local guard uses fixed 60-second windows beginning at each
user's first admitted search and a global live counter resetting on a newer UTC
date. Reserve both atomically under a lock, releasing it before provider I/O.
Track at most 1024 active users, remove expired windows and fail closed rather
than evict an active user's counter to admit a new identity. There is no shared
state, background cleanup, network queue or custom concurrency gate. Fixed
windows allow boundary bursts, and restarts/multiple workers reset allowances;
this is an explainable local guard, not production/distributed quota or a dollar
cap. Mock calls use the user guard but not the live counter.

Success returns 200 with no-store JSON, including empty collections. Existing
401/403/session-database 503 errors are unchanged. Pydantic failures return the
shared safe 422 `VALIDATION_FAILED`; the error-field allowlist now includes
category, keyword and bounds. Other public errors are:

| Status | Code | Condition |
| --- | --- | --- |
| 429 | PLACES_RATE_LIMITED | Local guard or provider quota |
| 502 | PLACES_INVALID_RESPONSE | Unusable provider response |
| 503 | PLACES_NOT_CONFIGURED | Missing/invalid settings or provider credentials |
| 503 | PLACES_UNAVAILABLE | Network or upstream service failure |
| 504 | PLACES_TIMEOUT | Provider phase/deadline timeout |

Errors include the shared UUID request ID and no-store headers. Local 429
details include a conservative retry_after_seconds hint (up to 24 hours for the
daily allowance); no retry is automatic. POST is used because discovery consumes
allowance and should require CSRF. It is not a saved mutation, generation or
replan; it requires no base_version/idempotency key and repeated calls count
again. Future generation/replan keeps its separate mandatory idempotency rules.

The endpoint and actual generated-in-memory OpenAPI are covered by tests. No
checked-in OpenAPI snapshot or frontend client generator currently exists;
there is no Places frontend consumer and no client scaffolding added in this
backend-only slice. Milestone 4 owns the complete developer runbook and final
verification, including any separately approved live experiment.

The implemented endpoint is authenticated, CSRF-protected
`POST /api/v1/places/search`. Request fields:

- `destination_label`: trimmed 2–200 characters; qualify ambiguous cities.
- `category`: restaurant, museum, tourist_attraction, or park; one per request.
- `keyword`: optional, trimmed 1–80 characters when supplied.
- `limit`: strict integer 1–10, default 5.
- `bounds`: optional southwest/northeast latitude/longitude pairs; finite JSON
  numbers within valid coordinate ranges, with positive rectangle extent.
  Antimeridian-crossing rectangles are deliberately unsupported in this slice.

Reject unknown fields and search-text control/format/surrogate characters.
Do not accept client URLs, owner IDs, credentials, field masks or private trip
constraints. The existing form has destination text and broad interests, not
resolved bounds. Timezone is not a geographic identifier. Category selection
from interests remains a future caller concern; no fan-out across all interests.

Results contain mode, provider, provider-scoped external ID, name, nullable
address, coordinates, category list, third-party attribution, Google attribution
requirement and warnings. External IDs are not Roam database UUIDs. No hours,
rating, cost, freshness or reservation claim is fabricated.

The fake has one explicitly fictional sample per category at synthetic `(0, 0)`.
It filters by category, optional case-insensitive name keyword and supplied
bounds, but **does not resolve or match destinations**. Nonmatching searches
return an empty collection. IDs remain stable, unknown addresses are null,
vendor attribution is absent, and every result (including empty) carries
`mode=mock`, `provider=mock`, `SIMULATED_RESULTS` and `GEOGRAPHY_UNVERIFIED`.
These fixtures demonstrate contracts, not useful real-world search quality.

## Configuration and cost boundary

- `PLACES_MODE=mock` is the default, with no credentials required.
- `PLACES_LIVE_ACCESS_APPROVED=false` is the default. Only exact `true`/`false`
  values are accepted; unknown modes fail closed.
- Future `google_demo` mode requires `APP_ENV=development`, explicit approval
  and `GOOGLE_PLACES_API_KEY`. Test/production live modes are rejected.
- The loader does not read `.env` automatically, create a client, or call Google.
  A key in the environment is ignored in mock mode. It is excluded from settings
  serialization and representation; configuration errors contain no values.
- `google_demo` expresses operator intent, not verification of the key's tier.
  Attaching billing can upgrade the same Google key outside application control.
  No standard-key mode or automatic fallback is implemented or approved.

Google currently documents Demo support for both Places API (New) and Maps
Experience Agent Tools without billing information. Personal accounts are
eligible; Workspace accounts are not. Demo is testing-only, production use is
prohibited, quotas can change, and there is no SLA. AI Studio documentation
currently states 100 calls/day/API; verify the issued project's limits before
any separately approved experiment. An external LLM has its own costs.

The planned fixed Text Search mask is:

```text
places.id,places.displayName,places.formattedAddress,places.location,places.types,places.attributions
```

This is Pro, not Enterprise. Standard global Text Search Pro pricing currently
has 5,000 free monthly events and then $32/1,000 at the first paid tier. This is
research context, not permission to use billing. No pagination, details fan-out,
wildcard masks or retries are planned. One search causes at most one request.

Milestone 3 adds one small thread-safe in-memory guard: five requests per
minute per authenticated user and fifty outbound live attempts/day/process,
including failed attempts. Expire inactive user counters and bound state. No
separate user/day allowance, custom concurrency gate, Redis or quota table.
Restarts/multiple workers bypass process totals; this is local prototype abuse
protection, not a dollar cap. The unbilled Demo configuration is the financial
boundary. Standard-key deployment needs a separate operations/cost decision.
Provider quotas restrict usage; billing alerts do not stop spending.

## AI, persistence and PDF decision gate

Ordinary Text Search is the right fit for structured fields. Maps Experience
Agent Tools offers REST/MCP grounded summaries, supporting place references and
source links. It is a different contract, not a drop-in replacement for a list
of unrestricted place records. No Agent Tools adapter is added in PR #13.

The reviewed non-EEA terms allow Place ID caching and up to 30 days of Places
coordinate caching. They do not authorize a permanent catalog of copied Google
business names/addresses. Results displayed without a map still need required
Google Maps attribution; ordinary Places content cannot accompany non-Google
maps under those terms. No Google responses are persisted by this slice.

Agent Tools has an explicit exception for grounding LLMs with associated source
links. Its grounded-output caching exceptions are up to 30 days for evaluation/
display optimization and up to two years specifically for end-user chat history.
Those are not unrestricted saved-trip retention rights. Extraction of Maps
content from grounded output, output modifications/interspersing, model
improvement, LLM retention and attribution requirements also need attention.

Do not assume ordinary Places data may be sent to an LLM to produce editable,
permanently saved activities or downloadable PDFs. This exact workflow remains
**unverified and blocked pending permission/clarification or independently
licensed data**. Attribution or LLM paraphrasing does not establish export rights.
Future Agent Tools output needs a separate grounded-response contract preserving
summaries/source links, rather than discarding them into this place DTO. Neither
summary text nor model claims are authoritative scheduling facts. Apply the
appropriate EEA terms if the intended billing address makes them applicable.

## Alternatives and consequences

- Geoapify was considered for cost safety; the human explicitly selected Google.
- Agent Tools fits future grounding, but does not resolve persistence/PDF rights
  and is less suitable for PR #13's structured search contract.
- A Google SDK adds no value over the existing HTTPX dependency for one method.
- A distributed limiter would add infrastructure without a measured need.

Provider isolation limits code coupling, but cannot eliminate rework caused by
license/product constraints. Future saved planning/export work must resolve this
gate before implementing the originally proposed Google-content workflow.

## Verification and remaining milestones

Milestone 1 tests validate inputs, settings, safe provenance/attribution links,
fictional deterministic results, empty results, and no credential requirement.
The existing autouse HTTPX transport denial remains in force for all tests.
Tests, fixtures and ordinary CI must make zero live provider calls.

Milestone 2 implemented the bounded Google adapter with mocked transport tests.
Milestone 3 now adds the authenticated endpoint, existing CSRF checks and simple
limiter; fake-persistence tests also verify the auth transaction closes before
the actual adapter's mocked HTTP call. These are not real PostgreSQL assertions.
Milestone 4 adds the [runbook](../runbooks/place-discovery.md), backend README and
explicit `scripts.evaluate_places` developer command outside automatic pytest
collection. Its default ignores live environment settings and uses fictional
data. Live mode is blocked if CI/GITHUB_ACTIONS is set and requires two explicit
acknowledgment flags plus validated development Demo settings. These are operator
acknowledgments, not verification of permission or the Google billing account.
The tool uses the provider directly, not REST auth, and a fresh local guard;
it does not replace endpoint verification or share the API's process counters.
Four fixed requests, five results each, no retries or continuation after failure.

The tool prints only aggregate metrics and fixed test destinations, never vendor
result data or credentials. Attempts are adapter invocations, not proof of Google
receipt/billing. Missing optional-field counts and incomplete/duplicate flags
come from normalized results; discarded-field/raw duplicate counts cannot be
recovered. Geography/category/billing stay manual-review-pending. The runbook
explains in-memory debugger review of the same responses, after latency capture,
without more calls or committing vendor data. All tests use fakes.

The separately approved real-data evaluation remains unexecuted.
Record counts, correctness observations, latency, missing/duplicate counts and
Demo/$0 evidence without committing raw vendor responses. Real functionality is
not verified until the approved evaluation runs. Stop after every milestone.

See [memory](../memory.md) for actual executed checks, not predicted passes.

## Official sources reviewed 2026-12-03

- [Demo eligibility and capabilities](https://developers.google.com/maps/demo-key)
- [Demo limits](https://developers.google.com/maps/ai/ai-studio)
- [Demo Project terms](https://cloud.google.com/terms/maps-platform/demo-project-terms)
- [Text Search and field masks](https://developers.google.com/maps/documentation/places/web-service/text-search)
- [Global pricing](https://developers.google.com/maps/billing-and-pricing/pricing)
- [Cost controls](https://developers.google.com/maps/billing-and-pricing/manage-costs)
- [Places policies](https://developers.google.com/maps/documentation/places/web-service/policies)
- [Platform terms](https://cloud.google.com/maps-platform/terms)
- [Service-specific terms, sections 10 and 15](https://cloud.google.com/maps-platform/terms/maps-service-terms)
- [Agent Tools comparison and Demo support](https://developers.google.com/maps/ai/maps-experience-agent-tools/quick-reference)
- [Grounded-output attribution](https://developers.google.com/maps/ai/maps-experience-agent-tools/attribution)
