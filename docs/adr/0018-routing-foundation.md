# ADR 0018: Offline-first directed routing foundation

- Date: 2026-12-04
- Status: Milestones 1–3 human-committed; Milestone 4 offline work local review; live evaluation pending
- Owner: user with Codex assistance
- Base: main `3d67dae`, PR #13 merge; branch `feat/routing-integration`

## Decision and scope

Define one directed, provider-neutral route estimate and a deterministic fake
before integrating Google Compute Routes. Milestone 1 implements contracts,
configuration and fake fixtures. Milestone 2 now adds the Google routing adapter,
verified only with synthetic HTTP. Milestone 3 now wires an authenticated service
and REST route. Milestone 4 adds an offline-default evaluator and runbook. No
scheduling, matrix, database table, frontend or executed live evaluation exists.
Existing Places behavior is unchanged. No dependency is added.

## Milestone 2 implementation (2026-12-04)

Milestone 1 was human-committed as `806f42a`. GoogleRoutesProvider implements the
existing RoutesProvider interface and rejects offline/unapproved settings at
construction. It revalidates internal queries before any I/O. Tests inject
HTTPX MockTransport and a frozen observation clock; no real key or network.

One POST to https://routes.googleapis.com/directions/v2:computeRoutes contains
only coordinate waypoints, WALK/DRIVE, computeAlternativeRoutes=false and, for
driving only, routingPreference=TRAFFIC_UNAWARE. No IDs, source labels, user/trip
data, addresses, intermediate waypoints, departure time or geometry requests.
Fixed mask: routes.distanceMeters,routes.duration,fallbackInfo.

Normalize at most one route. Empty routes or an empty protobuf JSON object mean
unavailable with null measurements. Nonempty malformed/partial responses fail;
missing duration/distance never becomes zero. Parse canonical nonnegative
protobuf seconds with up to nine fractional digits, bound to seven days before
rounding, then ceil with Decimal. Validate integer distance using the approved
schema bounds. Explicit 0 meters/0s is valid. Directed IDs are retained; reverse
requests are independent and no cache is introduced.

All live results carry Google attribution, current UTC observation and estimate/
mode limitations. Explicit fallback requires FALLBACK_TRAFFIC_UNAWARE and a known
SERVER_ERROR/LATENCY_EXCEEDED reason; disclose PROVIDER_FALLBACK. Traffic-aware,
unspecified or malformed fallback is rejected rather than silently claiming no
traffic awareness. These are Google's documented FallbackInfo enum values.

HTTPX uses five-second connect/read/write/pool limits, an elapsed deadline
checked between decoded chunks and after completion, and a 64 KiB retained
decoded-body cap. As with Places, this is not a preemptive five-second wall-clock
guarantee; an in-progress phase can last until its timeout. Context managers
close streams/clients. No retries, redirect following or proxy/certificate
environment inheritance; TLS verification remains enabled. No error bodies or
retry/redirect headers are parsed or exposed. Decoding errors map to malformed
response; other network failures to unavailable; timeouts remain distinct.

Provider-neutral fixed errors cover configuration, quota, timeout, unavailable
and invalid response. No HTTP status dependency enters the domain. HTTP mapping,
authentication, service selection and usage reservation belong to Milestone 3.
Milestone 2 did not register an endpoint; Milestone 3 adds that wiring below.
No live evaluation was authorized.

## Milestone 3 implementation (2026-12-04)

Milestone 2 was human-committed as `eb3db2d`. A synchronous internal routing
service now selects the configured provider after auth/input validation, reserves
allowance and calls estimate exactly once. It opens no database transaction.
POST /api/v1/routes/estimate reuses get_current_user and therefore the existing
session, CSRF cookie/header and trusted Origin/Referer validation. No auth rewrite,
CORS change or new endpoint ownership mechanism. Quotas use the verified user
UUID, never request location IDs or a client-supplied owner. Coordinates are
caller-provided; no private trip/resource lookup is performed by this endpoint.

Reuse PlacesRequestLimiter unchanged with a separate, import-initialized routing
instance. Five estimates/user/fixed 60-second window; fifty live attempts per
UTC day/process. The user guard applies in mock mode but mock does not consume
live allowance. Configuration/input failures reserve nothing. Reserve before I/O;
failed calls count, quota rejection causes no outbound call. The existing atomic
lock, expiry and bounded active-user behavior remain. No lock or auth transaction
spans provider I/O. One point-to-point request is one provider usage unit; future
matrices would require explicit weighted-unit admission, not this counter.
Separate instances avoid consuming Places' allowance. Restarts/multiple workers
reset process counters: no durable quota or financial-cap claim.

Success, including unavailable/null, is 200 with no-store JSON. Shared errors
retain UUID request correlation and no-store headers:

| Status | Code | Condition |
| --- | --- | --- |
| 401/403 | Existing auth/CSRF codes | Invalid session or request verification |
| 422 | VALIDATION_FAILED | Invalid pair/coordinates/mode or forbidden fields |
| 429 | ROUTES_RATE_LIMITED | Local or provider allowance exhausted |
| 502 | ROUTES_INVALID_RESPONSE | Malformed/incomplete provider response |
| 503 | ROUTES_NOT_CONFIGURED | Settings/credentials unavailable or invalid |
| 503 | ROUTES_UNAVAILABLE | Network/upstream failure |
| 504 | ROUTES_TIMEOUT | Provider timeout/deadline |

Existing auth storage failures remain DATABASE_UNAVAILABLE. Local 429 errors
include a conservative retry_after_seconds detail; provider Retry-After/body is
not exposed. Log only safe codes/status/request IDs, not locations or secrets.
The shared validation field allowlist gains origin/destination/travel_mode;
nested/unknown field names and rejected input values are not reflected.

Discovery of one transient route is not generation/replan or a saved mutation.
It accepts no owner ID, base_version or idempotency key; repeated admitted
estimates count again. Future generation/replan keeps its separate mandatory
idempotency/version rules. No checked-in OpenAPI snapshot/client generator
exists; tests inspect actual generated-in-memory OpenAPI. No frontend scaffolding.
Future orchestration calls the internal service directly, without self-HTTP.

Tests use fake session persistence with real CSRF logic. A separate boundary test
uses the actual authentication service, fake SQLAlchemy context and the actual
Google adapter with MockTransport to prove transaction/session exit precedes HTTP.
This is synthetic persistence evidence, not a PostgreSQL run or real Google test.
Milestone 4 runbook/evaluation remains pending.

Reuse the existing domain Coordinates and Pydantic CoordinatesInput without
moving/refactoring those shared files while PR #15 develops in parallel. Domain
dataclasses/protocol import no FastAPI, Pydantic, HTTPX or ORM code. External
inputs must pass through schemas before becoming trusted internal values.

## Milestone 4 offline implementation (2026-12-06)

Milestone 3 was human-committed as `0cfecd0`. The
[routing runbook](../runbooks/routing.md) and backend README document actual
payloads, local authenticated checks, errors, limits, tests and remaining gates.
The explicit scripts.evaluate_routes command is outside automatic pytest
collection. Its default always uses the fake, even with ambient live settings.
Live mode is blocked in CI and requires separate approval, confirmation of at
most five calls and an unbilled Demo project, plus validated development settings.
These acknowledgments cannot verify permission or the Google project's billing.

The evaluator makes at most five pair estimates and stops on the first provider
error, without retries/fallback. It calls the provider directly and uses a fresh
guard, not the running API's shared process state. No session/database or claim
of end-to-end authentication verification. Its requests use no matrix, geocoding,
Places call, hidden fan-out or extra field mask. Offline cases exercise four
explicit directed/mode fixtures and one unavailable pair. Live cases are fixed
approximate public coordinates for nearby walking/driving, reversed driving,
longer road travel and a disconnected driving scenario, subject to human review.

Report only attempts, availability counts/rate, elapsed adapter time, mode and
fallback metadata. Request-unit upper bounds are not verified Google receipt,
quota consumption or billing. All-queries-completed includes valid unavailable
routes, not a claim every case has a useful route. Raw distance/duration,
coordinates, IDs and payloads are not printed/persisted; the runbook explains
in-memory review after latency capture. Mode/measurement review and actual usage/
charges remain pending in machine output. Never invent real measurements or
benchmark improvements from fake data or theoretical N−1 versus N² counts.

No live call or billing change was authorized or executed. Remaining live and
licensing gates are unchanged; see memory for actual offline check evidence.

## Shared request contract for PR #15 and PR #16

RouteEstimateRequest has origin, destination and explicit travel_mode. Each
location has a stable opaque location_id (1–256 characters, no whitespace or
controls), coordinates and declared coordinate_source (google_places,
user_provided or synthetic). Source metadata is not proof of rights, ownership
or geographic correctness. Do not replace IDs with array positions or alter
provider-scoped identifiers. Future activity UUIDs can be carried as strings.

Coordinates reuse finite strict numeric latitude/longitude bounds from Places;
zero is valid, booleans/strings/non-finite/out-of-range values are rejected.
No free-text address resolution, hidden geocoding call or Place-ID lookup occurs.
Two locations must have distinct IDs and distinct coordinate values. Identical
points and conflicting identity are rejected before provider work. Reject unknown
fields, credentials, client URLs, field masks and departure-time options.

Initial modes: walking and driving. Driving is traffic-unaware. Transit/cycling
are deferred until their service/departure-time/access behavior is evaluated.
Future time-dependent requests must use timezone-aware instants normalized to
UTC; trip calendar dates and IANA display zones remain the existing convention.

## Response semantics

RouteEstimate carries directed origin_id/destination_id, travel_mode, status,
distance_meters, duration_seconds, provider, mock/live mode, traffic_aware,
observed_at and warnings. The wire response adds the Google Maps attribution
requirement. No raw provider payload or geometry belongs in this DTO.

- Available: both measurements required. Explicit zero is valid; absent/null
  measurements are not successful zero travel. Integer meters/seconds avoid
  ambiguous units; reject bool/string/fractional values at this boundary.
- Unavailable: both measurements must be null. An absent estimate means unknown/
  not evaluated; a provider exception is not proof that no route exists.
- Sanity limits: 20,000,000 meters and 604,800 seconds (seven days), nonnegative.
  These are normalization safety bounds, not feasibility guarantees.
- Decimal provider durations will be parsed/rounded upward in Milestone 2,
  independently of any future schedule buffer. No conversion code is needed yet.
- Mock: provider mock, SIMULATED_ROUTE warning, observed_at null and no Google
  attribution. Live: provider google_routes, aware observation converted to UTC,
  Google attribution required and no SIMULATED_ROUTE warning.
- Every response warns ESTIMATE_NOT_GUARANTEE. Future Google walking results
  require WALKING_ROUTE_BETA; driving results require NO_LIVE_TRAFFIC.
  PROVIDER_FALLBACK is reserved for provider-declared fallback. Traffic-aware
  responses and duplicate/missing required warnings are rejected in this slice.

The future route_legs design table is not an implemented cache or authorization
to store Google data. Its target must permit explicit zero/unknown semantics;
no migration is introduced in PR #14.

## Deterministic fake

FakeRoutesProvider validates internal queries too. The fixed synthetic locations
are mock:routing:a at (0,0) and mock:routing:b at (0.01,0.02), with source
synthetic. These are deliberately separate from Places' fictional samples.

| Direction | Mode | Fictional meters | Fictional seconds |
| --- | --- | --- | --- |
| a → b | walking | 900 | 700 |
| b → a | walking | 950 | 760 |
| a → b | driving | 1300 | 180 |
| b → a | driving | 1700 | 240 |

O(1) lookup keyed by both complete locations and mode. Changing an ID,
coordinate, source or unrecognized pair yields unavailable with null metrics.
No speed formula, Haversine duration, implicit reverse lookup, observed timestamp,
real-world accuracy claim or network access. This deliberately demonstrates
direction/mode differences, not Google's measured behavior.

## Configuration and zero-cost invariant

ROUTING_MODE defaults to mock, ROUTING_LIVE_ACCESS_APPROVED to false and no key
is required. A key alone cannot activate live mode and is ignored in mock mode.
Future google_demo mode requires APP_ENV=development, exact true approval and a
header-safe GOOGLE_ROUTES_API_KEY. Production/test demo access, unknown modes,
malformed flags and live settings under CI/GITHUB_ACTIONS fail closed. Key values
are excluded from settings repr/serialization and errors. No automatic .env read,
client construction, Google account check or provider operation occurs on load.

Implementation approval is not permission to configure real credentials, make
live calls, upgrade a project or enable billing. The human requires $0 actual
charges; the old $5 ceiling is not a spending allowance. Google key strings do
not prove an unbilled Demo project; its owner must verify that separately.

## Provider comparison and licensing gate

Choose Google Compute Routes for a bounded development adapter, not as approval
for the eventual deployed product. General Demo docs list Compute Routes; newer
AI Studio docs also list Compute Route Matrix, with a 100 calls/day/API allowance.
Actual key capabilities and matrix-specific allowance accounting are unverified.
Demo is evaluation-only, cannot be used in production and has changeable limits.

Standard Essentials Compute Routes has 10,000 monthly free request events then
$5/1,000 in the first paid tier. Matrix Essentials has the same listed allowance/
price per element, not per HTTP request. Traffic-aware options can select higher
SKUs. These figures are research, not approval to enable billing. Quotas/alerts
and process counters are not a universal dollar cap.

ORS hosted Standard is a viable alternative: currently €0 with 2,000 directions
requests/day (40/minute) and 500 matrix requests/day (40/minute). Its current
terms license results under CC-BY-SA 4.0, require attribution and prohibit sending
personal data. Those conditions and independently licensed location inputs need
review before adoption. No ORS adapter is included. OSRM/Valhalla public demos
have fair-use restrictions; self-hosting requires graph/storage/compute resources.
Open-source software is not a guarantee of free hosting or unrestricted API use.

Google permits attributed display under applicable conditions and grants limited
ID/coordinate caching exceptions. No general right to persist durations or
matrices was identified. Do not assume deterministic optimization, third-party
LLM transmission or downloadable Google-derived PDF content is licensed.
The exact future workflow needs clarification/permission or independently
licensed data. A different routing provider cannot erase upstream Places rights.
No persistence, LLM input or export is implemented in this milestone. Review
EEA-specific terms if applicable. See ADR 0017's existing related gate.

## Subsequent milestones and alternatives

2. Implemented locally: fixed-host Google adapter with a minimal field mask,
   finite timeout/response limits, conservative conversion and mocked tests.
3. Implemented locally: internal service and authenticated POST /api/v1/routes/estimate, existing CSRF,
   safe errors, no transaction around I/O and reuse of the existing limiter
   implementation with a routing-specific process instance. One call = one unit.
4. Offline deliverables implemented: developer runbook, guarded evaluator and
   final checks. The separately approved, at-most-five-request live experiment
   remains unexecuted. No automatic CI/live call or billing activation.

No matrix now: N consecutive activities need N−1 legs; full directed retrieval
needs N(N−1) edges and a square matrix may charge N² elements. Keep asymmetric
edges distinct. Future matrix work must budget elements before dispatch and
handle indexes/partial failures; no missing cell may become zero. Defer geographic
prefiltering until data rights and a measured need justify it. Roam does not
implement the provider's shortest-path algorithm or a tour optimizer.

Google SDKs, a second production adapter, a distributed quota system and shared
coordinate refactoring add complexity without solving a current problem.
Approve/review each milestone independently; no automatic commits or next step.
See [memory](../memory.md) for actual verification, not predicted test passes.

## Official sources reviewed 2026-12-04

- [Demo capabilities](https://developers.google.com/maps/demo-key)
- [AI Studio Demo table](https://developers.google.com/maps/ai/ai-studio)
- [Compute Routes contract](https://developers.google.com/maps/documentation/routes/reference/rest/v2/TopLevel/computeRoutes)
- [Modes and beta warnings](https://developers.google.com/maps/documentation/routes/reference/rest/v2/RouteTravelMode)
- [Fallback modes/reasons](https://developers.google.com/maps/documentation/routes/reference/rest/v2/FallbackInfo)
- [Traffic-unaware semantics](https://developers.google.com/maps/documentation/routes/reference/rest/v2/RoutingPreference)
- [Pricing](https://developers.google.com/maps/billing-and-pricing/pricing)
- [Billing units](https://developers.google.com/maps/documentation/routes/usage-and-billing)
- [Routes policies](https://developers.google.com/maps/documentation/routes/policies)
- [Service-specific terms](https://cloud.google.com/maps-platform/terms/maps-service-terms)
- [ORS plans](https://account.heigit.org/info/plans)
- [ORS terms](https://account.heigit.org/info/tos)
- [OSRM operator policy](https://routing.openstreetmap.de/about.html)
- [Valhalla documentation](https://valhalla.github.io/valhalla/)
