#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$ROOT_DIR/.venv/bin/python}"
WEB_HOST="${WEB_HOST:-127.0.0.1}"
WEB_PORT="${WEB_PORT:-8000}"
API_HOST="${API_HOST:-127.0.0.1}"
API_PORT="${API_PORT:-8080}"
CHUNKS_PATH="${CHUNKS_PATH:-$ROOT_DIR/data/cloud-search/combined_chunks.jsonl}"

WEB_LOG="${WEB_LOG:-$ROOT_DIR/data/web-8000.log}"
API_LOG="${API_LOG:-$ROOT_DIR/data/api-query.log}"
START_TIMEOUT_SECONDS="${START_TIMEOUT_SECONDS:-15}"

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Python not found: $PYTHON_BIN" >&2
  exit 1
fi

mkdir -p "$(dirname "$WEB_LOG")" "$(dirname "$API_LOG")"

find_listener_pids() {
  local port="$1"
  local listeners
  listeners="$(ss -ltnp 2>/dev/null || true)"
  printf '%s\n' "$listeners" \
    | grep -E "[[:space:]]:$port[[:space:]]" \
    | grep -o 'pid=[0-9]\+' \
    | cut -d= -f2 \
    | sort -u \
    || true
}

is_pid_ours() {
  local pid="$1"
  local pattern="$2"
  local cmdline
  cmdline="$(ps -p "$pid" -o args= 2>/dev/null || true)"
  [[ -n "$cmdline" && "$cmdline" == *"$pattern"* ]]
}

fail_if_port_in_use_by_other() {
  local port="$1"
  local expected_pattern="$2"
  local service_name="$3"
  local pids
  pids="$(find_listener_pids "$port")"

  if [[ -z "$pids" ]]; then
    return 0
  fi

  while IFS= read -r pid; do
    [[ -z "$pid" ]] && continue
    if ! is_pid_ours "$pid" "$expected_pattern"; then
      echo "$service_name port $port is already in use by another process:" >&2
      ps -fp "$pid" >&2 || true
      echo "Choose another port, for example:" >&2
      echo "  WEB_PORT=8010 API_PORT=8081 ./scripts/start_local_web_loop.sh" >&2
      exit 1
    fi
  done <<< "$pids"
}

wait_for_http() {
  local url="$1"
  local name="$2"
  local timeout_seconds="$3"
  local start_ts
  start_ts="$(date +%s)"

  while true; do
    if curl --silent --show-error --max-time 2 "$url" >/dev/null 2>&1; then
      echo "$name is healthy: $url"
      return 0
    fi

    if (( "$(date +%s)" - start_ts >= timeout_seconds )); then
      echo "$name failed to become healthy within ${timeout_seconds}s: $url" >&2
      return 1
    fi
    sleep 1
  done
}

echo "Stopping previous local web loop processes (if any)..."
pkill -f "http.server $WEB_PORT" >/dev/null 2>&1 || true
pkill -f "services/api-query/src/api_query/server.py" >/dev/null 2>&1 || true
sleep 1

fail_if_port_in_use_by_other "$WEB_PORT" "http.server $WEB_PORT" "Web"
fail_if_port_in_use_by_other "$API_PORT" "services/api-query/src/api_query/server.py" "API"

echo "Starting API on http://$API_HOST:$API_PORT ..."
nohup "$PYTHON_BIN" "$ROOT_DIR/services/api-query/src/api_query/server.py" \
  --host "$API_HOST" \
  --port "$API_PORT" \
  --chunks "$CHUNKS_PATH" \
  >"$API_LOG" 2>&1 &
API_PID=$!

echo "Starting Web on http://$WEB_HOST:$WEB_PORT ..."
nohup "$PYTHON_BIN" -m http.server "$WEB_PORT" --bind "$WEB_HOST" \
  --directory "$ROOT_DIR/apps/web-repair" \
  >"$WEB_LOG" 2>&1 &
WEB_PID=$!

if ! wait_for_http "http://$API_HOST:$API_PORT/health" "API" "$START_TIMEOUT_SECONDS"; then
  echo >&2
  echo "Recent API log:" >&2
  tail -n 80 "$API_LOG" >&2 || true
  kill "$API_PID" >/dev/null 2>&1 || true
  kill "$WEB_PID" >/dev/null 2>&1 || true
  exit 1
fi

if ! wait_for_http "http://$WEB_HOST:$WEB_PORT/" "Web" "$START_TIMEOUT_SECONDS"; then
  echo >&2
  echo "Recent Web log:" >&2
  tail -n 80 "$WEB_LOG" >&2 || true
  kill "$API_PID" >/dev/null 2>&1 || true
  kill "$WEB_PID" >/dev/null 2>&1 || true
  exit 1
fi

echo
echo "Local web loop is up:"
echo "  Web: http://$WEB_HOST:$WEB_PORT/"
echo "  API: http://$API_HOST:$API_PORT/health"
echo
echo "Logs:"
echo "  $WEB_LOG"
echo "  $API_LOG"
echo
echo "Tip: run 'ss -ltnp | grep \":$WEB_PORT\\|:$API_PORT\"' to verify listeners."
