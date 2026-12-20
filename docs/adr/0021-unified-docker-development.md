# ADR 0021: Separate backend development image from production packaging

- Date: 2026-12-20
- Owner: user with Codex assistance
- Status: PR #17 Milestone 1, implemented locally for review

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
