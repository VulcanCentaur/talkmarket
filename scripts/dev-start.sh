#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT_DIR/.dev-pids"

if [[ -f "$PID_FILE" ]]; then
  echo "Existing PID file found. Stopping previous dev services..."
  "$ROOT_DIR/scripts/dev-stop.sh" || true
fi

free_port() {
  local port="$1"
  local pids
  pids="$(lsof -ti:"$port" 2>/dev/null || true)"
  if [[ -n "$pids" ]]; then
    echo "Freeing port $port (killing: $pids)"
    echo "$pids" | xargs -r kill -9 2>/dev/null || true
  fi
}

free_port 8000
free_port 5001
free_port 5173

cd "$ROOT_DIR"

echo "Starting TalkMarket dev services..."

# LLM (FastAPI)
(
  cd "$ROOT_DIR"
  source "$ROOT_DIR/.venv/bin/activate"
  exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --app-dir services/llm
) &
LLM_PID=$!

echo "LLM started (pid=$LLM_PID) on :8000"

# API (Express)
(
  cd "$ROOT_DIR/apps/api"
  exec node --watch src/server.js
) &
API_PID=$!

echo "API started (pid=$API_PID) on :5001 (per .env)"

# Web (Vite)
(
  cd "$ROOT_DIR/apps/web"
  exec npm run dev
) &
WEB_PID=$!

echo "Web started (pid=$WEB_PID) on :5173"

echo "$LLM_PID $API_PID $WEB_PID" > "$PID_FILE"

echo "PIDs written to $PID_FILE"

cleanup() {
  echo "Stopping dev services..."
  "$ROOT_DIR/scripts/dev-stop.sh" || true
}

trap cleanup INT TERM

wait
