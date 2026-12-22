# ADR 0021: Separate development images from production packaging

- Date: 2026-12-20
- Owner: user with Codex assistance
- Status: PR #17 Milestones 1–5 committed; Milestone 6 local review, 2026-12-22

## Decision

Support backend development without installing Python or uv on the host. Build
the [image](../../backend/Dockerfile) from the backend directory only. Pin the
Python 3.12 Debian slim and uv 0.13.8 multi-platform manifests by digest. Review
and refresh those digests explicitly for security fixes and CI version changes.

Install the locked runtime and development groups before copying source. Keep
the environment in `/opt/venv` so mounting application code cannot mask Linux
dependencies. Run Uvicorn directly as a non-root user, watching only `app/`.
The [allowlist](../../backend/.dockerignore) includes Python sources, prompt
templates, migration assets and dependency inputs, not local configuration.

Build the [frontend image](../../frontend/Dockerfile) separately from the
frontend directory. Pin the Node 24.22.3 Debian slim multi-platform manifest.
Run locked `npm ci` before copying application source and run Vite directly
as the Node image's unprivileged user. Bind-mount only source for hot updates:
a whole-project mount would hide Linux dependencies, while a dependency volume
could retain stale packages after lockfile changes. Use native file watching
unless a reproducible missed update justifies polling.

The [Vite proxy](../../frontend/vite.config.ts) uses a server-only boolean
switch, not a configurable URL that could redirect cookies or OAuth codes.
Docker DNS names belong on the server side, not in React. Keep the existing
browser origin and proxy privacy checks; only the container command changes
the listener to `0.0.0.0`. See the [UI-only workflow](../../frontend/README.md#standalone-development-image)
for a container without a shared backend network.

## Development database commands

Keep the host URL as the single source of connection credentials. The
[container runner](../../backend/scripts/compose_dev.py) checks the configured
loopback endpoint and database before replacing host and port with SQLAlchemy's
URL API. This avoids duplicate secrets and fragile string substitution. The
runner accepts only an optional single SSL mode and rejects libpq address,
service and options overrides. Do not forward the full host environment.

Use separate `migrate` and `serve` commands in the same image. The
one-shot job avoids relying on manual upgrades or coupling migrations to reload.
It begins one transaction, acquires a database-local PostgreSQL advisory lock,
then passes that connection to Alembic for version lookup and upgrade to head.
Commit or rollback releases the lock. The existing engine limits lock waits to
three seconds and individual statements to ten seconds, not the entire job.
The lock coordinates only participating runners. Do not run raw Alembic
concurrently. The current revisions use transactional DDL; reconsider the
transaction boundary before adding migrations requiring autocommit or long
backfills. Reaching head does not prove arbitrary manual schema drift is absent.

## Compose startup

The [development stack](../../docker-compose.yml) starts a healthy database →
successful migration → healthy backend → frontend. Only the backend defines
the Python build: building both services exported the same tag twice in
Compose 2.35.1. The migration job reuses the project-scoped local image without
pulling it. Build the backend first if running the job alone on a fresh machine.
The database service, volume identity and standalone commands remain unchanged.

Read-only source mounts leave container dependencies intact. Port publishing is
loopback-only. The frontend gets no backend settings, the job gets only database
settings and the backend gets explicit database, origin, optional OIDC and mock
mode settings. No blanket environment-file forwarding or automatic restarts.
Use [the runbook](../runbooks/docker-development.md) to recover from a failed
startup. Health checks do not imply database or provider readiness after startup.

## Isolated verification

Use two test lifetimes rather than run destructive migration fixtures against
the application database. The [database suite](../../compose.test.yml) puts
PostgreSQL on tmpfs with networking disabled. The test container shares that
network namespace, so the existing loopback-only admin URL guard, address pin
and UUID database ownership checks remain intact. PostgreSQL must enforce
SCRAM on TCP loopback: trusting it made the bad-password test meaningless.

The [smoke overlay](../../compose.smoke.yml) instead needs storage that survives
database container replacement. An idle, auto-removed PostgreSQL image container
owns a new anonymous volume without starting a server. The test project uses
that exact volume as external storage until the second stack is torn down.
This avoids deleting named volumes or requiring free host ports. It tests
service DNS and HTTP through Vite, not the host browser, host port publishing
or Google account configuration. No smoke service runs during ordinary startup.

The optional [benchmark](../benchmarks/docker-development.md) reuses the
isolated smoke setup. Measure builds independently from startup: bypass the
build cache once, then use it normally. With the images fixed, time startup
on new and initialized storage. A local timing is not a deployment target.

## Alternatives and limits

Installing on every launch would add network and package-manager work to startup.
Mounting a host virtual environment would also mix platform-specific binaries.
The image instead requires a rebuild for dependency changes, and new asset types
may require allowlist updates. Tests and tools increase image size; keep them
and reload out of the planned same-origin production runtime.

The [verification commands](../../backend/README.md#standalone-development-image)
need no database or provider accounts. This decision does not change schema,
authentication, production services or provider modes. Revisit the reload mechanism
only if host bind-mount testing shows missed edits or excessive resource use.
