#!/usr/bin/env bash
# Start the factory service (port 8000) and the web app (port 3000) together.
# Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .venv/bin/activate ]]; then
  # shellcheck disable=SC1091
  . .venv/bin/activate
fi
uvicorn content_lab_factory.server:app --host 127.0.0.1 --port 8000 &
SERVICE=$!
trap 'kill $SERVICE 2>/dev/null || true' EXIT
pnpm dev
