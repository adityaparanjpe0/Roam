# Local Docker development

The root [Compose file](../../docker-compose.yml) runs development servers, not
the planned production image. No host Node, Python, uv or PostgreSQL is needed.

## One-time setup

1. Start Docker Desktop with Linux containers (Engine 28+ and Compose v2 with
   `up --wait`; tested with 28.1.1 and 2.35.1). From the repository root,
   check `docker info` and `docker compose version`. The first build needs
   network access for images and locked packages, not a planning provider account.
2. Follow the [database setup](local-postgres.md#first-time-setup). Only if
   `.env` is absent, copy [.env.example](../../.env.example) to it and choose a
   unique local password. Keep the original project directory and Compose
   project name if you have data. In the original `roam` project the volume is
   `roam_postgres_data`, mounted at `/var/lib/postgresql`. A different project
   can create an empty volume. If data seems missing, stop and check the
   project and mount before writing anything. For an existing checkout, compare
   `docker compose config --volumes` (logical name) and `docker volume ls`
   (actual volume names). Never reset the volume to fix login.
3. Set `DATABASE_URL` privately using the example's host URL format. Use loopback,
   the published `POSTGRES_PORT` (default 5432), and the same database as
   `POSTGRES_DB`. Percent-encode reserved characters in credentials. The URL's
   role must be able to apply the migrations. The [runner](../../backend/scripts/compose_dev.py)
   switches to `db:5432` inside containers. Do not change URLs between host
   and Docker runs. Shell exports can override the ignored file. The URL format is:

   ```text
   postgresql+psycopg://<user>:<encoded-password>@127.0.0.1:<published-port>/<database>
   ```

   Use the existing database login for initialized storage. For a fresh setup,
   use the values you chose for `POSTGRES_USER`, `POSTGRES_PASSWORD` and
   `POSTGRES_DB`. Do not put `db` or the separate test admin URL here.
4. Keep the browser origin at `http://127.0.0.1:5173`. The
   [Google setup](google-oauth-local.md) is needed only for actual sign-in,
   not startup. Without it, expect signed-out browsing and an unavailable
   login, not a test user. The stack uses mock planning modes and does not
   pass planning keys, live approvals or test administrator settings.

## Start and verify

```sh
docker compose config --quiet
docker compose up --build
```

Open <http://127.0.0.1:5173/>. For detached startup use
`docker compose up -d --build --wait --wait-timeout 120`. Once built,
`docker compose up -d` reuses images. The wait timeout is not a build deadline.

Run `docker compose ps -a`: expect **db**, **backend** and **frontend**
healthy, **migrate** exited with code 0. PostgreSQL first accepts connections;
the one-shot job then authenticates and upgrades to Alembic head. Only a
successful job lets a new backend start. Its dependency-free `/health` lets
Vite start; the frontend check requests its own HTML. The in-page connection
check exercises the proxy, not current database availability or external APIs.
Startup conditions do not stop an already running service if a dependency fails.

| From | To | Address |
|---|---|---|
| Browser | Vite | `http://127.0.0.1:5173`; relative `/health`, `/api`, `/auth` |
| Vite | API | `http://backend:8000` in Compose, `http://127.0.0.1:8000` on the host |
| API and migration job | PostgreSQL | `db:5432` in Compose, published loopback port on the host |

Use the same browser hostname throughout. The Google callback stays
`http://127.0.0.1:5173/auth/google/callback`. Neither Google nor React needs
to resolve Docker service names.

## Daily commands

| Need | Command or action |
|---|---|
| Inspect | `docker compose ps -a`, `docker compose logs --tail=50 migrate backend` |
| Stop | Ctrl+C when attached, or `docker compose stop` |
| Start again | `docker compose up -d --wait --wait-timeout 120` to reapply startup checks |
| Remove containers and network, **keep data** | `docker compose down` without volume flags |
| Database only | `docker compose up -d --wait --wait-timeout 90 db` (no application URL required) |
| API and dependencies | `docker compose up -d --build backend` |
| UI without the API | Use the [standalone Vite command](../../frontend/README.md#standalone-development-image). Expect a disconnected status. |
| Apply a new revision explicitly | Build the shared image with `docker compose build backend`, then `docker compose run --rm migrate` |
| Refresh changed dependencies, Dockerfiles or configuration | `docker compose up -d --build`; a plain restart does not apply new environment settings |
| Debug outside Docker | [Host backend](../../backend/README.md#complete-local-database-workflow--pr-7-milestone-3) and [host Vite](../../frontend/README.md#run-the-frontend-and-backend-together); avoid running duplicate listeners |

Edit React source and Python application files on the host. Read-only bind
mounts propagate edits without replacing Linux dependencies. Vite performs hot
updates and Uvicorn reloads Python files. Migration files are mounted too, but
saving one does not apply it. Do not run host Alembic concurrently with the job.
Use the job rather than `docker compose exec backend alembic ...`: the server
process rewrites the URL, but a new exec process sees the original host URL.

## Ordinary checks

Use separate one-off containers without host dependencies, application
credentials or runtime network access. Rebuild to test the current source:

```sh
docker build -t roam-backend:dev ./backend
docker run --rm --network none roam-backend:dev sh -ec 'ruff format --check . && ruff check . && mypy app scripts && pytest -q'
docker build -t roam-frontend:dev ./frontend
docker run --rm --network none roam-frontend:dev sh -ec 'npm run lint && npm run typecheck && npm run test -- --run && npm run build'
```

Default pytest skips the PostgreSQL tests. Use the next section for those;
never point them at the development database.

## Isolated verification

From the repository root use Bash, OpenSSL and a running local Docker engine
with Compose v2 supporting `!reset` (tested with 2.35.1). No running app,
free host ports, host language runtimes or configured `.env` are required.
Image and dependency downloads may need network access during builds.

| Command | Checks |
|---|---|
| `./scripts/verify-compose.sh` | Both phases; exits nonzero on failure |
| `./scripts/verify-compose.sh database` | Only the opt-in PostgreSQL pytest suite |
| `./scripts/verify-compose.sh smoke` | Only the application startup and persistence checks |
| `./scripts/verify-compose.sh benchmark` | Optional [local build and readiness measurements](../benchmarks/docker-development.md); not part of the default checks |

The [runner](../../scripts/verify-compose.sh) supplies synthetic credentials,
unique project names and explicit files instead of the developer's environment
file or local overrides. Do not run the overlays manually against your project.

- **Database:** [test services](../../compose.test.yml) run
  `pytest --run-db-tests -m database` on an isolated PostgreSQL 18.7 instance.
  The generated administrator URL targets the loopback maintenance database;
  the fixtures still create and drop only their own UUID databases. The runner
  has no external network, and the database uses temporary memory storage.
- **Smoke:** the [overlay](../../compose.smoke.yml) reuses the development
  services on an internal network. The first missing-URL startup is deliberately
  rejected. A corrected startup must reach Alembic head. A synthetic identity
  exercises real sessions, CSRF, trip creation, typed generation, required
  warning acknowledgement, explicit acceptance and same-key replay through
  Vite. It tests stale regeneration and verifies the saved itinerary stays
  unchanged. It then applies and replays a zero-cost, whole-group manual edit
  and verifies the original activity and generation IDs still match. The
  runner checks frontend settings and logs without printing
  credentials or OAuth callback query values. It recreates the full stack
  on the same isolated PostgreSQL volume and compares the typed canonical
  itinerary fingerprint, including stable activity IDs, cost certainty and
  warnings. It emits only allowlisted generation counts and timings.

The database test command has a 300-second timeout. Smoke readiness waits
are capped at 120 seconds per startup. The creation probe has 120 seconds
and the retrieval probe has 60 seconds.
The script cleans up its own test resources on exit, including on normal
interrupts. If Docker itself stops or the script is forcibly killed, inspect
only the printed random test projects before taking action. Never prune
volumes or reset the development database to fix a test failure.

These commands supplement the ordinary frontend and backend suites; the
automated Compose smoke uses HTTP, not a browser. The [PR #18 review packet](../pr18-final-review.md)
distinguishes browser evidence from smoke and regression checks. Neither the
isolated runner nor the browser fixtures require live Google login.
To check hot updates manually, change a visible heading in a local branch and
confirm the browser updates without a page reload. Save a harmless Python
edit under `backend/app`, watch `docker compose logs -f backend` for Uvicorn
reload, then use **Check again** in the UI. Revert only your probe edits.

## Troubleshooting

### Acceptance 503

For `POST /api/v1/trips/{trip_id}/itinerary/accept`, record UTC time, duration,
status, error code and `X-Request-ID` only. Do not copy headers, cookies,
payloads, SQL or raw exceptions. Match the ID to the backend log:

- `auth_failure`: check session configuration (`AUTH_NOT_CONFIGURED`) or
  session DB access (`DATABASE_UNAVAILABLE`). Acceptance has not run.
- `api_failure` with `diagnostic=ACCEPT_…`: `CONFIGURATION` means DB settings;
  `POOL_TIMEOUT` means checkout timed out; `LOCK`, `DEADLOCK` and
  `SERIALIZATION` identify PostgreSQL contention. Check pool use, transaction
  ages and blocking sessions at that time. `INTEGRITY` means a non-replay
  integrity failure; `DATABASE` covers other SQLAlchemy errors, including
  possible disconnects. `SNAPSHOT` means a stored-data invariant or model
  validation failed, not necessarily a DB outage. Check migration and server
  versions and reproduce with a fictional fixture before changing data.
- No matching ID: check proxy and process restart events and DB readiness.
  A green `/health` tests liveness only. Do not infer rollback or a provider outage.

Read the canonical itinerary. For an ambiguous save, retry only the original
body and key via the existing retry action; a replay can return a historical
result. Reload to see current state. Do not regenerate or rotate the key to
recover an uncertain write. See the [offline investigation](../pr20-final-review.md#acceptance-503-follow-up).

### Local stack issues

- If Docker reports a daemon connection error, start Docker Desktop and wait
  for `docker info` to succeed. No host PostgreSQL service is required.
- Port conflict: stop only your own conflicting listener. If 5432 is occupied,
  change the host port **and** matching URL port. Leave the internal port 5432.
  Keep 5173 and 8000 free; changing the browser origin also affects OAuth and CSRF.
  Check `docker ps --format '{{.Names}} {{.Ports}}'` for other projects, and
  `docker compose port db 5432` for this binding. On macOS, use
  `lsof -nP -iTCP:5173 -sTCP:LISTEN` (substitute the port in question) for
  native listeners. A healthy container checks its own network namespace,
  **not** which service answers on the host. Resolve any duplicate bindings
  before connecting with credentials. Verify the UI and proxied
  [liveness response](http://127.0.0.1:5173/health) from the host.
- Failed migration: inspect its exit code and sanitized logs. Configuration
  validation alone does not check the URL or password. Correct the settings or
  resolve the [migration error](../../backend/README.md#docker-database-commands-pr-17-milestone-3)
  and rerun `up`. Initialization variables do not change an existing database.
- Proxy failures: check backend status and <http://127.0.0.1:8000/health>.
  Docker DNS names belong inside the network, not in the browser or Google console.
- If updates are missing, confirm Docker Desktop can share the checkout and the
  changed file is under a mounted path. Rebuild for unmounted configuration and
  dependency changes. Do not mount a host virtual environment or `node_modules`.
- Never share raw Compose configuration, container inspection output, or
  unreviewed logs. They can contain credentials or identifying data.
