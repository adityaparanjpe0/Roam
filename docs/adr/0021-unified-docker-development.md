# ADR 0021: Separate development images from production packaging

- Date: 2026-12-20
- Owner: user with Codex assistance
- Status: PR #17 Milestone 1 committed; Milestone 2 implemented locally for review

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

## Alternatives and limits

Installing on every launch would add network and package-manager work to startup.
Mounting a host virtual environment would also mix platform-specific binaries.
The image instead requires a rebuild for dependency changes, and new asset types
may require allowlist updates. Tests and tools increase image size; keep them
and reload out of the planned same-origin production runtime.

The [verification commands](../../backend/README.md#standalone-development-image)
need no database or provider accounts. This decision does not change schema,
authentication, Compose services or provider modes. Revisit the reload mechanism
only if host bind-mount testing shows missed edits or excessive resource use.
