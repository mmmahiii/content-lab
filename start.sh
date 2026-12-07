#!/usr/bin/env bash
# One command to run Content Lab locally (macOS / Linux).
#
#   ./start.sh            start everything and open http://127.0.0.1:3000
#   ./start.sh --no-open  same, without opening a browser
#
# Only Postgres, Redis and MinIO run in Docker (prebuilt images, seconds to start). The API
# and the web app run directly from this checkout, so code changes need no image rebuild.
# Ctrl+C stops the API and web app; `docker compose -f infra/docker-compose.yml down` stops
# the containers.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"
LOGS="$ROOT/.dev-stack"
mkdir -p "$LOGS"
OPEN_BROWSER=1
[[ "${1:-}" == "--no-open" ]] && OPEN_BROWSER=0

step() { printf '\n\033[36m==> %s\033[0m\n' "$*"; }
die() { printf '\n\033[31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

step "Checking tools"
for tool in docker poetry pnpm ffmpeg; do
  command -v "$tool" >/dev/null 2>&1 || die "'$tool' is not installed or not on PATH (see README prerequisites)."
done
docker info >/dev/null 2>&1 || die "Docker is not running. Start Docker Desktop (or dockerd) and run ./start.sh again."

[[ -f .env ]] || { cp infra/.env.example .env; echo "Created .env from infra/.env.example"; }

step "Starting Postgres, Redis and MinIO"
docker compose -f infra/docker-compose.yml up -d postgres redis minio minio-init >/dev/null
for _ in $(seq 1 60); do
  [[ "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose -f infra/docker-compose.yml ps -q postgres)")" == healthy ]] && break
  sleep 1
done

step "Installing dependencies (first run only)"
(cd apps/api && poetry env info -p >/dev/null 2>&1 || poetry install --no-interaction)
[[ -d node_modules ]] || pnpm install --frozen-lockfile

step "Database migrations + demo data"
(cd apps/api && poetry run alembic upgrade head && poetry run python ../../scripts/seed_quick_reel_demo.py)

# Voice: real speech with ELEVENLABS_API_KEY in .env, otherwise a test tone so reels are never silent.
if ! grep -qE '^ELEVENLABS_API_KEY=.+' .env && ! grep -qE '^TTS_PROVIDER=' .env; then
  export TTS_PROVIDER=mock
fi

step "Starting API (:8000) and web app (:3000) - logs in .dev-stack/"
(cd apps/api && exec poetry run uvicorn content_lab_api.main:app --port 8000) >"$LOGS/api.log" 2>&1 &
API_PID=$!
pnpm --filter web dev >"$LOGS/web.log" 2>&1 &
WEB_PID=$!
trap 'echo; echo "Stopping..."; kill $API_PID $WEB_PID 2>/dev/null; wait 2>/dev/null; exit 0' INT TERM

for _ in $(seq 1 120); do
  curl -sf http://127.0.0.1:8000/health >/dev/null 2>&1 && curl -s -o /dev/null http://127.0.0.1:3000 && break
  kill -0 $API_PID 2>/dev/null || die "API stopped; see .dev-stack/api.log"
  kill -0 $WEB_PID 2>/dev/null || die "Web app stopped; see .dev-stack/web.log"
  sleep 1
done

printf '\n\033[32mContent Lab is running: http://127.0.0.1:3000  (Ctrl+C to stop)\033[0m\n'
if [[ $OPEN_BROWSER == 1 ]]; then
  (command -v open >/dev/null && open http://127.0.0.1:3000) || (command -v xdg-open >/dev/null && xdg-open http://127.0.0.1:3000) || true
fi
wait
