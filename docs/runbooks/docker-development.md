# Local Docker development

The root [Compose file](../../docker-compose.yml) runs development servers, not
the planned production image. No host Node, Python, uv or PostgreSQL is needed.

## One-time setup

1. Start Docker Desktop with Linux containers (Engine 28+ and Compose v2 with
   `up --wait`; tested with 28.1.1 and 2.35.1). Run commands from the repository
   root. The first build needs network access for images and locked packages.
2. Follow the [database setup](local-postgres.md#first-time-setup). Only if
   `.env` is absent, copy [.env.example](../../.env.example) to it and choose a
   unique local password. Keep the original project directory and Compose
   project name if you have data. In the original `roam` project the volume is
   `roam_postgres_data`, mounted at `/var/lib/postgresql`. A different project
   can create an empty volume. If data seems missing, stop and check the
   project and mount before writing anything. Never reset the volume to fix login.
3. Set `DATABASE_URL` privately using the example's host URL format. Use loopback,
   the published `POSTGRES_PORT` (default 5432), and the same database as
   `POSTGRES_DB`. Percent-encode reserved characters in credentials. The URL's
   role must be able to apply the migrations. The [runner](../../backend/scripts/compose_dev.py)
   switches to `db:5432` inside containers. Do not change URLs between host
   and Docker runs. Shell exports can override the ignored file.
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

## Daily commands

| Need | Command or action |
|---|---|
| Inspect | `docker compose ps -a`, `docker compose logs --tail=50 migrate backend` |
| Stop | Ctrl+C when attached, or `docker compose stop` |
| Remove containers and network, **keep data** | `docker compose down` without volume flags |
| Database only | `docker compose up -d --wait --wait-timeout 90 db` (no application URL required) |
| API and dependencies | `docker compose up -d --build backend` |
| Apply a new revision explicitly | Build the shared image with `docker compose build backend`, then `docker compose run --rm migrate` |
| Refresh changed dependencies, Dockerfiles or configuration | `docker compose up -d --build`; a plain restart does not apply new environment settings |
| Debug outside Docker | [Host backend](../../backend/README.md#complete-local-database-workflow--pr-7-milestone-3) and [host Vite](../../frontend/README.md#run-the-frontend-and-backend-together); avoid running duplicate listeners |

Edit React source and Python application files on the host. Read-only bind
mounts propagate edits without replacing Linux dependencies. Vite performs hot
updates and Uvicorn reloads Python files. Migration files are mounted too, but
saving one does not apply it. Do not run host Alembic concurrently with the job.
For tests without application credentials use the standalone image commands
for [frontend](../../frontend/README.md#standalone-development-image) and
[backend](../../backend/README.md#standalone-development-image). Never point
database tests at the development database.

## Troubleshooting

- Port conflict: stop only your own conflicting listener. If 5432 is occupied,
  change the host port **and** matching URL port. Leave the internal port 5432.
  Keep 5173 and 8000 free; changing the browser origin also affects OAuth and CSRF.
- Failed migration: inspect its exit code and sanitized logs. Configuration
  validation alone does not check the URL or password. Correct the settings or
  resolve the [migration error](../../backend/README.md#docker-database-commands-pr-17-milestone-3)
  and rerun `up`. Initialization variables do not change an existing database.
- Proxy failures: check backend status and <http://127.0.0.1:8000/health>.
  Docker DNS names belong inside the network, not in the browser or Google console.
- Never share raw Compose configuration, container inspection output, or
  unreviewed logs. They can contain credentials or identifying data.
