# Routing development and verification

PR #14 adds a backend-only point-to-point foundation. It does not add routing
UI, matrices, itinerary generation, scheduling, route optimization or persistence.
Default development/CI uses fictional fixtures and makes zero external calls.
See [ADR 0018](../adr/0018-routing-foundation.md) for decisions and official
sources, and [the Places runbook](place-discovery.md) for the related PR #13 slice.

## Architecture and units

Existing session + CSRF → validated request → routing service → allowance →
fake/Google adapter → normalized estimate. The auth transaction closes before
provider work; the routing service opens no transaction. The small limiter's
lock is released before I/O. Future PR #15/#16 calls the service directly, not
Roam over loopback HTTP, and remains responsible for authenticating/authorizing
any trip before using its data.

| Component | Responsibility |
| --- | --- |
| [API](../../backend/app/api/routing.py) | Existing session/CSRF and safe HTTP translation |
| [Service](../../backend/app/services/routing.py) | Server configuration, adapter choice and reservation |
| [Schemas](../../backend/app/schemas/routing.py) | Runtime coordinate/pair/mode/result validation |
| [Domain](../../backend/app/domain/routing.py) | Stable directed IDs, estimate values and provider interface |
| [Google adapter](../../backend/app/providers/google_routes.py) | One bounded Compute Routes call, precise normalization |
| [Fake](../../backend/app/providers/fake_routes.py) | Four explicit asymmetric, mode-specific fictional entries |

Internal units are integer meters/seconds. Google duration strings are bounded
then rounded upward with Decimal: 840.1s becomes 841s. A scheduling buffer is
future application policy, not hidden in conversion. Available requires both
measurements; explicit zero is distinct from missing. Unavailable requires nulls.
No estimate means not evaluated, not zero or proven unreachable.

## Offline verification: no database or real credential required

From `backend/`, after installing the existing locked environment if needed
using the [backend instructions](../../backend/README.md):

```sh
uv run --locked python -m scripts.evaluate_routes
uv run --locked pytest tests/test_routing_schemas.py tests/test_routing_config.py tests/test_fake_routes.py tests/test_google_routes.py tests/test_routing_service.py tests/test_routing_api.py tests/test_routing_evaluation.py
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy app scripts
uv run --locked pytest
```

The CLI defaults to the fake even if ambient routing mode/keys request live
access. Expect mock mode, five queries, four available and one unavailable,
and zero outbound attempts/request-unit upper bound. The synthetic 0.8 retrieval
rate is fixture behavior, not provider accuracy or a benchmark. No database,
running API, user session, Places search or Google account is needed for this CLI.

Tests use MockTransport and synthetic session persistence with actual CSRF logic.
The existing autouse pytest fixture denies live sync/async HTTPX transports.
Google/CLI live gates are tested with fakes, never real keys. PostgreSQL tests
remain explicitly opted in against isolated scratch databases, not development
data. A skipped count is not PostgreSQL verification. Existing Places, auth,
health and Trip CRUD regressions remain part of the full suite.

## Manual authenticated HTTP check, still offline

In the backend's actual loaded environment, keep:

```text
ROUTING_MODE=mock
ROUTING_LIVE_ACCESS_APPROVED=false
```

A key is unnecessary and ignored in mock mode. Do not overwrite an existing
environment file; [the example](../../.env.example) contains placeholders only.
Settings do not load `.env` automatically. Start the existing PostgreSQL,
migrations, backend and React using the [local auth workflow](../AUTH.md) and
[database runbook](local-postgres.md). Actual session authentication needs the
database even when routing is mock. No new service or migration is required.

Open the configured frontend origin (normally http://127.0.0.1:5173) and use an
existing signed-in session. This is the existing OAuth feature, not a Routes
provider request. In that local page's browser console:

```js
await (async () => {
  const name = location.protocol === 'https:' ? '__Host-roam_csrf' : 'roam_csrf';
  const cookie = document.cookie.split('; ').find(v => v.startsWith(name + '='));
  if (!cookie) throw new Error('Sign in before testing routing.');
  const response = await fetch('/api/v1/routes/estimate', {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRF-Token': decodeURIComponent(cookie.slice(name.length + 1)),
    },
    body: JSON.stringify({
      origin: {
        location_id: 'mock:routing:a',
        coordinates: { latitude: 0, longitude: 0 },
        coordinate_source: 'synthetic',
      },
      destination: {
        location_id: 'mock:routing:b',
        coordinates: { latitude: 0.01, longitude: 0.02 },
        coordinate_source: 'synthetic',
      },
      travel_mode: 'walking',
    }),
  });
  const result = await response.json();
  console.log({
    status: response.status, mode: result.mode, route_status: result.status,
    duration_seconds: result.mode === 'mock' ? result.duration_seconds : 'not_logged',
    distance_meters: result.mode === 'mock' ? result.distance_meters : 'not_logged',
    error: result.error?.code,
  });
})();
```

Expect 200, mock/available, 900 fictional meters and 700 fictional seconds.
The response includes SIMULATED_ROUTE, null observed_at, no required Google
attribution and Cache-Control: no-store. No credential is printed. Coordinates
must match the fake's exact fixture; real-world points do not produce a fictional
speed estimate. Reversing walking gives 950m/760s; driving a→b gives 1300m/180s,
and driving b→a gives 1700m/240s. Those are deliberate fixtures, not measurements.

| Manual change | Expected |
| --- | --- |
| Unknown destination ID/coordinates | 200 unavailable with null measurements |
| Same origin/destination or unsupported mode | 422, no provider call |
| Sign out / remove CSRF header | 401 / 403 |
| Sixth admitted query in one user window | 429; wait rather than restart to bypass |

Use `/docs` or `/openapi.json` to inspect the contract. Swagger does not supply
our CSRF header and port 8000 is a different Origin from 5173. Do not loosen
CSRF/CORS to make Try it out work. POST is intentional because estimates consume
allowance. No base version/idempotency key is accepted for this transient lookup;
generation/replan keeps its separate requirements. The React form is not wired
to this endpoint and no visible routing page is added.

## Contract, limits and troubleshooting

Origin/destination each require a stable opaque location_id (1–256 characters,
no whitespace/controls), finite numeric coordinates and declared coordinate_source
(google_places/user_provided/synthetic). The source is metadata, not proof of
ownership/license. Modes are walking/driving only. Reject unknown fields, numeric
strings/booleans, credentials, URLs, addresses, departure times, provider options,
identical coordinate values or duplicate IDs. No matrix/batch is accepted.

Success exposes directed IDs, mode, available/unavailable status, nullable
measurements, provider/mock-live provenance, traffic_aware=false, observation,
attribution and warnings. Live observation is UTC and is not cache permission.
Required Google display attribution and walking-beta/no-live-traffic limitations
must be rendered by any future UI. No real result silently becomes fake data.

The adapter sends a fixed mask (routes.distanceMeters,routes.duration,fallbackInfo)
and no alternatives, steps, geometry or traffic-aware option. No route means
unavailable; malformed or missing measurements fail rather than become zero.
Accepted provider fallback is disclosed and must be explicitly traffic-unaware.
Five-second HTTP phases, elapsed checks between decoded chunks/after completion,
and 64 KiB retained decoded content bound work. A phase can last until its own
timeout; no preemptive five-second total wall-clock guarantee. No retries,
redirects, proxy/certificate environment inheritance, cache or persistence.

Reuse the existing limiter implementation with routing-specific state: five
queries/user/fixed 60 seconds and fifty live attempts/UTC day/process. Failures
count; mock uses user limits but not live allowance. Input/config failures reserve
nothing. Routing counters do not consume Places counters. State is bounded to
1024 active users, expired windows are reclaimed, and capacity fails closed.
Restart/multiple-worker resets and fixed-window bursts mean this is local abuse
protection, not a production quota or financial cap. One pair equals one provider
request unit; a future matrix would need element accounting instead.

| Status/code | Action |
| --- | --- |
| 401 AUTHENTICATION_REQUIRED | Sign in again; never share session tokens |
| 403 CSRF_FAILED | Check cookie/header and exact configured Origin/Referer |
| 422 VALIDATION_FAILED | Fix bounded input; values are not echoed |
| 429 ROUTES_RATE_LIMITED | Wait; local details contain a conservative retry hint |
| 502 ROUTES_INVALID_RESPONSE | Keep the safe request ID, not upstream content |
| 503 ROUTES_NOT_CONFIGURED | Return to mock; inspect settings privately, never enable billing as a fix |
| 503 ROUTES_UNAVAILABLE / 504 ROUTES_TIMEOUT | Stop; no automatic retry |
| 503 AUTH_NOT_CONFIGURED / DATABASE_UNAVAILABLE | Follow existing auth/database runbooks |

Errors use the existing error envelope with stable code, safe message, UUID
request_id and details; X-Request-ID matches and Cache-Control is no-store.
Do not diagnose failures by printing private coordinates, keys or raw responses.

## Optional live experiment — not approved or executed

Separate approval is required for the provider, unbilled Demo configuration,
the five fixed coordinate pairs and **at most five Compute Routes requests**.
Implementation approval and command flags do not grant that permission. No
standard/billing-enabled key, payment details, upgrade or charge is approved.

After separate approval only:

1. Follow [Google's Demo instructions](https://developers.google.com/maps/demo-key),
   verify eligibility, no attached billing account and the actual Routes access/
   quota. Stop at billing prompts or exhausted quota. Key strings cannot prove
   tier; a project can be upgraded externally without changing its key. Demo
   access is evaluation-only and cannot serve the eventual production app.
2. Store the key only in ignored backend environment configuration. Set
   APP_ENV=development, ROUTING_MODE=google_demo,
   ROUTING_LIVE_ACCESS_APPROVED=true and GOOGLE_ROUTES_API_KEY privately.
   Do not change Places settings, share keys, or use VITE_ variables.
3. Inspect [the fixed cases](../../backend/scripts/evaluate_routes.py) before
   approval. They are developer-selected approximate public coordinates, not
   retrieved/verified Google places: nearby Manhattan walking, the same pair
   driving, reversed driving, Manhattan→Philadelphia, Honolulu→Manhattan driving.
   Actual availability/direction/mode differences are observations, not promised
   numeric outcomes. No geocoding or Places request is made.
4. From `backend/`, the separately approved command is:

   ```sh
   uv run --env-file ../.env --locked python -m scripts.evaluate_routes --live-demo --confirm-five-calls --confirm-unbilled-demo
   ```

   CI/GITHUB_ACTIONS blocks live mode. The tool calls the provider directly,
   not the authenticated HTTP API, and needs no database/session. It uses a fresh
   guard that is not shared with a running API or earlier CLI runs. Never use it
   as authentication evidence or a durable quota. Stop at the first provider
   error; no retry, fallback, matrix or unapproved rerun. Unavailable is a valid
   normalized response and does not stop the remaining approved cases.
5. Review the same returned distances/durations and mode handling **in memory**
   under the existing VS Code Python debugger: pause at the successful
   `rows.append` after elapsed_ms is captured, inspect result and query, then
   continue. No extra calls are required and review time is excluded from the
   adapter latency. The CLI deliberately does not print/persist Google distances,
   durations, coordinates, IDs, raw payloads or secrets. Do not copy them into
   fixtures, reports or PDFs without resolving rights. The tool is developer
   verification, not an attributed end-user route display.
6. Compare attempt counts with account-side usage and verify actual billing
   impact privately. The CLI reports request_units_upper_bound, not verified
   Google usage or charges. Its all_queries_completed flag includes valid
   unavailable results and does not prove route usefulness or billing. Human
   mode/measurement review stays pending in machine output even after a human
   records their observations separately. Restore mock/false settings afterward.

Record date/commit, cases attempted, available/unavailable/error counts, adapter
latency, mode/direction observations, request-unit upper bound and verified
account-side usage/charge evidence. Keep raw provider measurements transient
unless appropriate rights are established. Do not publish unsupported accuracy/
performance claims or account identifiers. Do not assume Google billed only
successful routes or that a failed connection necessarily reached Google.

## Efficiency baseline for future PR #21

For N=20 activities: consecutive retrieval needs 19 requests, individual directed
off-diagonal retrieval needs 380, and a square Google matrix can account for 400
elements. These are theoretical counts, not measured speed/cost improvements.
Roam currently estimates a single pair; the future scheduler chooses which
consecutive edges to request. No matrix, Haversine prefilter or optimizer is added
in PR #14. Keep A→B distinct from B→A and include future departure context in
time-dependent lookups. Missing matrix entries must never become zero.

## Acceptance and remaining gates

- Offline tests/CLI make zero provider calls and need no real key.
- Contract, mocked adapter, service, auth/CSRF, limiter and backend gates pass.
- No transaction/limiter lock spans network I/O; no provider persistence is added.
- Separately approved five-call evaluation, useful route/mode observations and
  actual account-side usage/$0 evidence are still required for live verification.
- PostgreSQL checks, hosted CI and teammate review require their own evidence;
  fake persistence and a skipped count do not prove them.
- Google duration/matrix retention, optimization, third-party LLM use and PDF
  export remain gated on clarified permission or independently licensed data.
  No normalization/paraphrasing bypass. See ADR 0018 and ADR 0017.

Do not call the integration live-verified, production-ready or universally
zero-cost based on offline tests. No Demo production deployment is authorized.
