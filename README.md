# Roam

Roam is a planned AI-native travel planner built by two student developers.
See the [product handoff](docs/handoff.md) and [technical design](docs/DESIGN.md)
for the MVP scope and architecture.

## Local development with Docker

With Docker Desktop running, follow the [one-time database setup](docs/runbooks/docker-development.md#one-time-setup)
to configure the ignored root `.env`. Preserve any existing file and database
volume. From the repository root:

```sh
docker compose up --build
```

Open <http://127.0.0.1:5173/>. Compose runs PostgreSQL, applies pending
migrations, then starts FastAPI and Vite. Planning providers stay mocked;
Google credentials are optional for startup and required for real sign-in.
See the [development runbook](docs/runbooks/docker-development.md) for status,
shutdown, debugging and the alternative host workflows.

Run `./scripts/verify-compose.sh` to [verify the stack in isolation](docs/runbooks/docker-development.md#isolated-verification).
No local database setup, root `.env` or provider credentials are needed for this check.
For the optional timing command and measured results, see the
[local Docker benchmark](docs/benchmarks/docker-development.md).

## Current scope

Current code includes FastAPI trip CRUD with owner-scoped queries,
PostgreSQL/SQLAlchemy migrations, Google OIDC/database-backed sessions, the
authenticated creation form, My Trips dashboard and individual saved metadata
details. See [Saved trips](docs/SAVED_TRIPS.md) for implemented contracts,
launch instructions, verification and limitations. AI planning/maps/editing/PDF
controls and production deployment remain planned. Automated frontend fixtures
do not prove live authentication or backend ownership; real-service verification
and current blockers are recorded separately in [project memory](docs/memory.md).

Follow the [backend setup instructions](backend/README.md) to install
dependencies, start the local server, and run the available checks. Use the
[frontend guide](frontend/README.md), [authentication setup and architecture](docs/AUTH.md),
and [manual login/logout checklist](docs/auth-manual-checklist.md) to run the full
local authentication flow. Keep actual credentials in the ignored root .env;
never share them in chat or Git. [Automated auth tests](docs/auth-testing.md)
use synthetic provider responses and isolated PostgreSQL databases.
