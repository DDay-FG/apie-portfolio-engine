#!/bin/bash
set -euo pipefail

API_PORT="${API_PORT:-8000}"
PORT="${PORT:-3000}"
HOSTNAME="${HOSTNAME:-0.0.0.0}"

cleanup() {
  kill "${api_pid:-}" "${web_pid:-}" 2>/dev/null || true
  wait "${api_pid:-}" "${web_pid:-}" 2>/dev/null || true
}

trap cleanup INT TERM EXIT

uvicorn app.main:app --app-dir /app/apps/api --host 0.0.0.0 --port "$API_PORT" &
api_pid=$!

HOSTNAME="$HOSTNAME" PORT="$PORT" node /app/apps/web/server.js &
web_pid=$!

wait -n "$api_pid" "$web_pid"
status=$?
cleanup
exit "$status"
