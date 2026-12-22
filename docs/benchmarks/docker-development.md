# PR #17 local Docker measurements

Measured 2026-12-21 on `feat/unified-docker-environment`, using the images and
Compose services at `a4803ca` plus the Milestone 6 benchmark command. These are
local wall-clock observations, not CI targets or production latency.

| Operation | Seconds, in run order | Median |
|---|---|---:|
| Both application builds, cache bypassed | 63.561 | — |
| Same builds, normal layer reuse | 4.306, 3.331, 7.222 | 4.306 s |
| Prebuilt stack, empty PostgreSQL storage | 32.137 | — |
| Prebuilt stack, initialized storage | 33.679, 28.391, 28.976 | 28.976 s |

Both dependency steps (`uv sync` and `npm ci`) were marked cached on each
repeat. The cache helps with rebuilding; it does not eliminate the database,
migration and health-check waits. The fresh-storage observation falls inside
the range for initialized storage. These samples do not isolate migration cost.

## Reproduce

Use the [verification prerequisites](../runbooks/docker-development.md#isolated-verification).
From the repository root, run:

```sh
./scripts/verify-compose.sh benchmark
```

The [runner](../../scripts/verify-compose.sh) uses Bash elapsed time. Run it
without competing builds, keep the checkout unchanged and report all samples
with the host, Docker resources and versions. No manual cache or volume cleanup
is required. The benchmark is separate from normal verification.

1. Build backend and frontend together with `--no-cache`, then normally three
   times. The first run repeats dependency downloads and installation. It is
   **not** a clean-machine installation: Docker was running, base images and
   PostgreSQL were already present, and no caches were pruned.
2. Time `up -d --no-build --wait --wait-timeout 120` on the internal smoke
   network. The first run initializes an empty disposable database and applies
   the checked-in revisions. Tear down containers and the network **outside**
   each interval; repeat three times with the same storage. This measures
   recreation, not starting previously stopped containers.
3. Readiness includes the Compose invocation, successful migration job and
   healthy PostgreSQL, FastAPI and Vite. The final status showed all three
   healthy and migration exit 0. The smoke overlay publishes no host ports.
   Browser rendering, provider requests and shutdown are outside these timings.

Environment: macOS 15.7.9, Intel Core i5-8259U, 8 GiB host RAM; Docker Desktop
Linux amd64 engine 28.1.1, 8 virtual CPUs, 4,103,405,568 bytes of VM memory;
Compose 2.35.1-desktop.1; Bash 3.2.57. No ARM64 timings were collected.

## Workflow comparison

After setup, the [host workflow](../SAVED_TRIPS.md#launch-locally) starts
PostgreSQL, applies migrations, launches Uvicorn and starts Vite. Counting
those four invocations (not directory changes, installations or diagnostics),
the [Compose workflow](../runbooks/docker-development.md#start-and-verify)
uses **one command instead of four**. When no manual migration was needed,
the host comparison is three versus one. Docker and the local environment
file are still needed; host Node, Python and uv are not. This comparison
counts commands, not developer time saved.
