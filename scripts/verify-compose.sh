#!/usr/bin/env bash
# Isolated development checks. Never target the caller's project or read its .env.
set -euo pipefail
set +x
cd "$(dirname "$0")/.."

mode=${1:-all}
if [[ $# -gt 1 || ! $mode =~ ^(all|database|smoke|benchmark)$ ]]; then
  echo "Usage: scripts/verify-compose.sh [all|database|smoke|benchmark]" >&2
  exit 2
fi

run_id=$(openssl rand -hex 8)
project="roam-verify-$run_id"
ROAM_TEST_PASSWORD=$(openssl rand -hex 32)
export ROAM_TEST_PASSWORD
unset COMPOSE_ENV_FILES COMPOSE_PROFILES COMPOSE_PROJECT_NAME
unset TEST_DATABASE_ADMIN_URL GOOGLE_PLACES_API_KEY GOOGLE_ROUTES_API_KEY GROQ_API_KEY

database_compose() {
  docker compose --env-file /dev/null -p "$project-tests" -f compose.test.yml "$@"
}

smoke_compose() {
  docker compose --env-file /dev/null -p "$project" \
    -f docker-compose.yml -f compose.smoke.yml "$@"
}

holder=
cleanup() {
  local result=$?
  trap - EXIT
  if [[ -n "$holder" ]]; then
    if [[ -n "${ROAM_SMOKE_VOLUME:-}" ]]; then
      smoke_compose down --timeout 15 --rmi local || result=1
      # Some Compose versions retain explicitly tagged images.
      if docker image inspect "$project-backend:dev" >/dev/null 2>&1; then
        docker image rm "$project-backend:dev" >/dev/null || result=1
      fi
    fi
    docker stop --timeout 5 "$holder" >/dev/null || result=1
  fi
  if [[ $mode == all || $mode == database ]]; then
    database_compose down --timeout 15 --rmi local || result=1
  fi
  exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [[ $mode == all || $mode == database ]]; then
  echo "Running isolated PostgreSQL tests ($project-tests)"
  database_compose config --quiet
  database_compose up --build --no-attach test-db --exit-code-from backend-tests
fi
if [[ $mode == database ]]; then exit 0; fi

echo "Preparing isolated $mode stack ($project)"
export POSTGRES_DB="roam_smoke_$run_id" POSTGRES_USER=roam_smoke POSTGRES_PORT=5432
export POSTGRES_PASSWORD="$ROAM_TEST_PASSWORD"
export DATABASE_URL="postgresql+psycopg://roam_smoke:$ROAM_TEST_PASSWORD@127.0.0.1:5432/$POSTGRES_DB"
export APP_ENV=test APP_BASE_URL=http://127.0.0.1:5173
export GOOGLE_OIDC_CLIENT_ID= GOOGLE_OIDC_CLIENT_SECRET= GOOGLE_OIDC_REDIRECT_URI=

# An idle --rm container owns an anonymous volume across two complete stack
# lifetimes. Docker releases it when the owner exits; no volume deletion command.
unset ROAM_SMOKE_VOLUME
holder=$(docker run --rm -d --network none postgres:18.7-bookworm sleep 1800)
ROAM_SMOKE_VOLUME=$(docker inspect --format \
  '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql"}}{{.Name}}{{end}}{{end}}' "$holder")
[[ $ROAM_SMOKE_VOLUME =~ ^[0-9a-f]{64}$ ]] || exit 1
export ROAM_SMOKE_VOLUME
smoke_compose config --quiet

# Opt-in only: bypass layer reuse once, without pruning any developer caches.
if [[ $mode == benchmark ]]; then
  TIMEFORMAT='Uncached build: %3R s'
  time smoke_compose build --no-cache backend frontend
  for run in 1 2 3; do
    TIMEFORMAT="Cached build $run: %3R s"
    time smoke_compose build backend frontend
  done
  for run in fresh existing-1 existing-2 existing-3; do
    TIMEFORMAT="Startup $run: %3R s"
    time smoke_compose up -d --no-build --wait --wait-timeout 120
    if [[ $run != existing-3 ]]; then
      smoke_compose down --timeout 15
    fi
  done
  smoke_compose ps -a --format '{{.Service}} {{.State}} {{.Health}} {{.ExitCode}}'
  exit 0
fi

echo "Checking startup, failure handling and persistence"
smoke_compose build backend frontend

# A missing URL must fail in the migration job, not disable database-only use.
if DATABASE_URL='' smoke_compose up -d --wait --wait-timeout 120 >/dev/null 2>&1; then
  echo "Unexpected startup without DATABASE_URL" >&2
  exit 1
fi
job=$(smoke_compose ps -aq migrate)
if [[ -z "$job" || $(docker inspect -f '{{.State.ExitCode}}' "$job") != 2 ||
      $(smoke_compose ps --services --status running) != db ]]; then
  echo "Expected a configuration failure with only PostgreSQL running." >&2
  exit 1
fi

smoke_compose up -d --wait --wait-timeout 120
first_db=$(smoke_compose ps -q db)
smoke_compose exec -T frontend node -e '
  const privateKey = /^(POSTGRES_|DATABASE_URL|TEST_DATABASE_|GOOGLE_|GROQ_|VITE_.*(KEY|SECRET|TOKEN))/
  if (Object.keys(process.env).some(name => privateKey.test(name))) {
    throw Error("Unexpected private settings in the frontend")
  }
'
created=$(smoke_compose exec -T backend timeout 120 python -m scripts.smoke_compose create)
logs=$(smoke_compose logs --no-color)
if [[ $logs == *"$ROAM_TEST_PASSWORD"* || $logs == *ROAM_SMOKE_CALLBACK* ]]; then
  echo "Synthetic password or OAuth code appeared in Compose logs." >&2
  exit 1
fi
smoke_compose down --timeout 15
smoke_compose up -d --wait --wait-timeout 120
second_db=$(smoke_compose ps -q db)
if [[ -z "$first_db" || -z "$second_db" || "$second_db" == "$first_db" ]]; then
  echo "Expected PostgreSQL to run in a new container." >&2
  exit 1
fi
retrieved=$(smoke_compose exec -T backend timeout 60 python -m scripts.smoke_compose retrieve)
if [[ ! $created =~ ^[0-9a-f]{64}$ || $created != "$retrieved" ]]; then
  echo "The canonical itinerary changed after container recreation." >&2
  exit 1
fi
echo "Canonical itinerary matches after container recreation."
echo "Compose smoke checks passed."
