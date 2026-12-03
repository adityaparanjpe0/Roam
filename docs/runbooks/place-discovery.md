# Places discovery: development and verification

PR #13 provides backend-only discovery, not itinerary generation. The React
form does not call this endpoint. Default development and tests are offline.
See [ADR 0017](../adr/0017-google-places-discovery.md) for the provider decision,
current official references and unresolved AI/persistence/PDF licensing gate.

## Responsibilities

| Component | Responsibility |
| --- | --- |
| [Route](../../backend/app/api/places.py) | Existing session/CSRF checks, HTTP status and safe errors |
| [Service](../../backend/app/services/places.py) | Settings, adapter selection, allowance reservation |
| [Guard](../../backend/app/core/places_limits.py) | Atomic process-local user/live attempt counters |
| [Google adapter](../../backend/app/providers/google_places.py) | One bounded HTTPS Text Search request and normalization |
| [Fake adapter](../../backend/app/providers/fake_places.py) | Clearly fictional deterministic samples |
| [Schemas](../../backend/app/schemas/places.py) | Runtime input/response validation |

Authentication closes its transaction before provider work. Discovery does not
query trips, persist provider content, or open a database transaction. The guard
releases its lock before I/O. Pydantic validates values at boundaries; Python
type hints alone cannot validate JSON.

## Offline checks: no credentials, database or network needed

From `backend/`, using the existing installed environment:

```sh
uv run --locked python -m scripts.evaluate_places
uv run --locked pytest tests/test_places_config.py tests/test_places_schemas.py tests/test_fake_places.py tests/test_google_places.py tests/test_places_limits.py tests/test_places_service.py tests/test_places_api.py tests/test_places_evaluation.py
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy app scripts
uv run --locked pytest
```

Install the locked environment first only if needed, following the existing
[backend instructions](../../backend/README.md). The evaluator defaults to fake
data even if live settings/credentials exist in the environment. It prints
aggregate JSON: four local searches, zero outbound attempts, and mock provenance.
Toronto's Italian keyword deliberately has no match in the tiny fixture set.
Fake coordinates `(0, 0)` are synthetic, not estimates of the destination.

The existing pytest fixture blocks real sync/async HTTPX transports. Adapter
tests inject MockTransport; auth boundary tests use synthetic session persistence
and the real CSRF/security code. Ordinary tests and GitHub Actions must never
make live provider calls. PostgreSQL tests remain explicitly opted in and use
isolated scratch databases; do not infer their execution from a skipped count.

## Manual authenticated HTTP check, staying offline

1. Keep these actual backend environment values (the settings loader does not
   load `.env` automatically):

   ```text
   PLACES_MODE=mock
   PLACES_LIVE_ACCESS_APPROVED=false
   GOOGLE_PLACES_API_KEY=
   ```

   Do not overwrite an existing environment file. Key presence alone cannot
   enable Google access. [The example](../../.env.example) contains placeholders.
2. Start/migrate PostgreSQL and start the backend/frontend using the existing
   [auth/local workflow](../AUTH.md) and [PostgreSQL runbook](local-postgres.md).
   Existing session authentication needs the database even when Places is mock.
   No new service or database setup is required for discovery.
3. Use an existing authenticated Roam browser session on the configured frontend
   origin, normally `http://127.0.0.1:5173`. Sign-in is the existing OAuth feature,
   separate from Places. Do not disable authentication for this check.
4. In that local page's developer console, make one same-origin request. The
   browser supplies cookies and Origin; the snippet supplies the readable CSRF
   cookie value as a header without logging credentials:

   ```js
   const csrfName = location.protocol === 'https:' ? '__Host-roam_csrf' : 'roam_csrf';
   const csrfCookie = document.cookie.split('; ').find(v => v.startsWith(csrfName + '='));
   if (!csrfCookie) throw new Error('Sign in before testing discovery.');
   const response = await fetch('/api/v1/places/search', {
     method: 'POST',
     credentials: 'same-origin',
     headers: {
       'Content-Type': 'application/json',
       'X-CSRF-Token': decodeURIComponent(csrfCookie.slice(csrfName.length + 1)),
     },
     body: JSON.stringify({ destination_label: 'New York City, NY, USA', category: 'museum', limit: 5 }),
   });
   const result = await response.json();
   console.log(response.ok
     ? { status: response.status, mode: result.mode, count: result.places.length, warnings: result.warnings }
     : { status: response.status, code: result.error?.code });
   ```

   Expect 200, mode mock, one fictional museum and SIMULATED_RESULTS. The
   response has Cache-Control: no-store. Do not log full live result objects.
5. Confirm missing session gives 401, missing CSRF header gives 403, and invalid
   `limit: 0` gives 422. A sixth admitted search in the same user window gives
   429; wait for the window rather than restarting to bypass limits.

`/docs` and `/openapi.json` describe the contract. Swagger's automatic Try it out
does not supply our CSRF header, and port 8000 is a different Origin from 5173.
Use the same-origin flow above rather than loosening origin/CORS rules.

## API contract

`POST /api/v1/places/search`, existing session + CSRF required:

```json
{
  "destination_label": "Toronto, Ontario, Canada",
  "category": "restaurant",
  "keyword": "Italian",
  "limit": 5
}
```

Destination is trimmed 2–200 characters; keyword is optional 1–80 characters;
category is restaurant/museum/tourist_attraction/park; limit is a strict integer
1–10, default 5. Optional bounds have southwest/northeast coordinates in valid
ranges and positive extent; antimeridian crossing is unsupported. Unknown fields
and text controls are rejected. Send no user ID, credentials, free-text trip
constraints, URL or field mask. Existing form interests need deliberate category
selection later; no automatic per-interest provider fan-out is implemented.

Success returns mode, provider, places, attribution and warnings. Each place has
external_id, name, nullable address, latitude/longitude, categories and third-party
attributions. Provider IDs are not Roam database UUIDs. Mock IDs start `mock:`.
Live data requires Google Maps attribution on any future display. Missing data
is unknown; never infer opening hours, price, availability or reservation status.

Google uses a fixed Pro mask: id, displayName, formattedAddress, location, types
and attributions. One request, at most ten normalized results, no pagination,
details fan-out, retries or fallback. IDs are deduplicated. No bounds means a
GEOGRAPHY_UNVERIFIED warning. Caller bounds become a provider restriction; Roam
does not resolve a city or independently prove location correctness. Incomplete
or rejected candidates warn INCOMPLETE_RESULTS; all-unusable nonempty responses
fail instead of masquerading as valid empty results.

| Status/code | Next action |
| --- | --- |
| 401 AUTHENTICATION_REQUIRED | Sign in again; never paste session tokens into chat |
| 403 CSRF_FAILED | Check CSRF cookie/header and exact configured Origin/Referer |
| 422 VALIDATION_FAILED | Fix bounded request fields; input values are not echoed |
| 429 PLACES_RATE_LIMITED | Wait; local details include a conservative retry hint |
| 502 PLACES_INVALID_RESPONSE | Record the safe request ID; do not log upstream payloads |
| 503 AUTH_NOT_CONFIGURED / DATABASE_UNAVAILABLE | Follow existing auth/database runbooks |
| 503 PLACES_NOT_CONFIGURED | Return to mock; check settings privately, do not enable billing |
| 503 PLACES_UNAVAILABLE / 504 PLACES_TIMEOUT | Provider failure; no automatic retry |

Errors use `{ "error": { "code", "message", "request_id", "details" } }`,
with a matching X-Request-ID and no-store headers. A successful empty result is
200, not an error. Inspect only safe error codes/request IDs during diagnosis.

The guard admits five searches/user/fixed 60-second window and fifty live
attempts/UTC day/process. Failures count. Mock requests do not consume live
allowance. At most 1024 active user counters are retained; capacity fails closed
for new users until expired entries can be reclaimed. No network I/O holds its
lock. Fixed windows permit boundary bursts; restarts/multiple workers reset
process state. This is prototype abuse protection, not a financial cap.

## Optional live evaluation: not approved or executed yet

Implementation approval does not authorize this section's external calls.
Ask for separate approval for **at most four Demo requests, five results each**.
No billing-enabled/standard key or paid upgrade is approved, even under $5.

After that separate approval only:

1. Follow Google's [Demo Key instructions](https://developers.google.com/maps/demo-key)
   with an eligible personal account. Do not attach billing/payment information,
   reuse a billing-enabled key, or upgrade when quota is exhausted. Stop at any
   billing prompt. Verify the project has no billing account and record its
   actual quota privately. Key text alone cannot prove the project's billing tier.
2. Place the key only in ignored backend environment configuration. Use
   APP_ENV=development, PLACES_MODE=google_demo and
   PLACES_LIVE_ACCESS_APPROVED=true. Those settings acknowledge intent; they do
   not replace permission or verify the account. Never use a VITE_ secret.
3. From `backend/`, the separately approved command is:

   ```sh
   uv run --env-file ../.env --locked python -m scripts.evaluate_places --live-demo --confirm-four-calls --confirm-unbilled-demo
   ```

   The tool refuses live mode when CI or GITHUB_ACTIONS is set. It calls the
   provider directly, not the authenticated REST endpoint, so it needs no user
   session/database. This does not replace authenticated endpoint verification.
   Its fresh local guard is not shared with a running API or earlier runs.
4. It evaluates NYC museums, Toronto Italian restaurants, Washington DC
   attractions and San Francisco parks. It stops at the first provider failure,
   makes no retries and never upgrades/falls back. Do not rerun it without
   renewed approval; repeated runs create more attempts.
5. For geographic/category review of the **same four responses**, run the module
   under VS Code's existing Python debugger and pause at `rows.append` after
   the provider returns. Inspect `result` locally in memory and compare each
   place with the intended city/category. `elapsed_ms` is captured before this
   pause, so review time is excluded. Do not export response objects, copy them
   into fixtures, or commit names/addresses/coordinates. No extra API calls are
   needed for this review. Without this step, keep manual review pending.
6. Keep only aggregate measurements/observations, then restore mock/false settings
   and restart any affected server. The CLI prints no provider IDs, names,
   addresses, coordinates, credentials or raw responses.

The report counts adapter attempts, not proof Google received or billed them.
It reports retained optional-field missing counts and duplicate/incomplete
warning flags; raw duplicate and discarded-field counts are unavailable after
normalization and must not be invented. Geographic correctness and category
relevance remain manual-review-pending in tool output. All-searches-succeeded
means calls parsed successfully, not that relevance, billing or licensing passed.

Record a dated evidence table for the approved run, without account identifiers:

| Case | Attempts | Latency | Count / missing fields / duplicate flag | Geographic/category observations | Billing evidence |
| --- | --- | --- | --- | --- | --- |
| NYC museums | Pending | Pending | Pending | Pending | Pending |
| Toronto Italian restaurants | Pending | Pending | Pending | Pending | Pending |
| DC attractions | Pending | Pending | Pending | Pending | Pending |
| SF parks | Pending | Pending | Pending | Pending | Pending |

Verify unbilled Demo status and account-side usage/charges; the tool deliberately
does not report a fabricated `$0` for live runs. Demo is evaluation-only and not
production-permitted. See the ADR for current limits and official pricing/terms.

## Acceptance and remaining gates

- Offline CLI and all automated tests make zero live calls, without real keys.
- Runtime/schema/provider/CSRF/error/limiter tests and backend quality gates pass.
- Mock/live provenance, attribution and missing-data warnings are preserved.
- No database transactions span provider I/O; no provider persistence is added.
- Separate four-call approval, useful real-data review and actual billing evidence
  are still required before claiming Google integration verified end-to-end.
- Teammate review and hosted CI remain human merge gates.

Future LLM use, permanent Google-derived saved activities and PDF export still
need clarification/permission or independently licensed data. Agent Tools has a
different grounded-output contract and narrow retention exceptions; it is not
a blanket export/storage license. No LLM, routing, maps UI, scheduling or PDF
feature is implemented here. Production requires a separate cost/security/
licensing decision; do not deploy the Demo Key or claim this guard caps dollars.
