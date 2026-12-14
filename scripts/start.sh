#!/usr/bin/env bash
# Start the factory service (port 8000) and the web app (port 3000) together.
# Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .venv/bin/activate ]]; then
  # shellcheck disable=SC1091
  . .venv/bin/activate
fi
# An older copy of the service left running would keep port 8000 and keep serving old
# code, so stop it first.
if command -v lsof >/dev/null 2>&1; then
  for PID in $(lsof -ti tcp:8000 -sTCP:LISTEN || true); do
    # Only ever stop our own service; anything else on the port is left alone.
    if ps -p "$PID" -o args= 2>/dev/null | grep -q "content_lab_factory.server:app"; then
      echo "Stopping an older copy of the factory service on port 8000..."
      kill "$PID" 2>/dev/null || true
      sleep 2
    fi
  done
fi
uvicorn content_lab_factory.server:app --host 127.0.0.1 --port 8000 &
SERVICE=$!
sleep 3
if ! kill -0 "$SERVICE" 2>/dev/null; then
  echo "The factory service didn't start (is something else using port 8000?)." >&2
  exit 1
fi
trap 'kill $SERVICE 2>/dev/null || true' EXIT
pnpm dev
