# Roam

Roam is an AI-native travel planner in development by two student developers.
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
details. PR #18 adds **synthetic itinerary planning**: create a trip, open it
from My Trips, choose **Generate itinerary**, review the schedule and warnings,
and choose **Save itinerary**. Reopen the trip or refresh to retrieve the saved
plan. A replacement preview leaves the saved plan unchanged until acceptance.
Demo stops, routes and prices are fictional. PR #19 also supports server-selected
reviewed evidence and separately gated inference. The reviewed flow has been
tested with fictional inputs only; Chicago data and walking routes are not
available. See the [qualification report](docs/pr19-final-review.md).
Maps, itinerary editing, PDF export and production deployment remain future work.

See [Saved trips](docs/SAVED_TRIPS.md) for metadata contracts,
the [itinerary API](docs/DESIGN.md#ai-operations) for planning contracts and
timeouts, and the [PR #18 review packet](docs/pr18-final-review.md) for verification
evidence and limitations.

Follow the [backend setup instructions](backend/README.md) to install
dependencies, start the local server, and run the available checks. Use the
[frontend guide](frontend/README.md), [authentication setup and architecture](docs/AUTH.md),
and [manual login/logout checklist](docs/auth-manual-checklist.md) to run the full
local authentication flow. Keep actual credentials in the ignored root .env;
never share them in chat or Git. [Automated auth tests](docs/auth-testing.md)
use synthetic provider responses and isolated PostgreSQL databases.
