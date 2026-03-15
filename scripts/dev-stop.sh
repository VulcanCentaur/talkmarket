#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT_DIR/.dev-pids"

if [[ ! -f "$PID_FILE" ]]; then
  echo "No PID file found at $PID_FILE. Nothing to stop." >&2
  exit 0
fi

read -r LLM_PID API_PID WEB_PID < "$PID_FILE" || true

stop_pid() {
  local pid="$1"
  if [[ -n "${pid:-}" ]] && kill -0 "$pid" 2>/dev/null; then
    kill "$pid" 2>/dev/null || true
    sleep 0.5
    if kill -0 "$pid" 2>/dev/null; then
      kill -9 "$pid" 2>/dev/null || true
    fi
  fi
}

stop_pid "${WEB_PID:-}"
stop_pid "${API_PID:-}"
stop_pid "${LLM_PID:-}"

rm -f "$PID_FILE"

echo "Stopped TalkMarket dev services."
