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

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Python not found: $PYTHON_BIN" >&2
  exit 1
fi

mkdir -p "$(dirname "$WEB_LOG")" "$(dirname "$API_LOG")"

echo "Stopping previous local web loop processes (if any)..."
pkill -f "http.server $WEB_PORT" >/dev/null 2>&1 || true
pkill -f "services/api-query/src/api_query/server.py" >/dev/null 2>&1 || true
sleep 1

echo "Starting API on http://$API_HOST:$API_PORT ..."
nohup "$PYTHON_BIN" "$ROOT_DIR/services/api-query/src/api_query/server.py" \
  --host "$API_HOST" \
  --port "$API_PORT" \
  --chunks "$CHUNKS_PATH" \
  >"$API_LOG" 2>&1 &

echo "Starting Web on http://$WEB_HOST:$WEB_PORT ..."
nohup "$PYTHON_BIN" -m http.server "$WEB_PORT" --bind "$WEB_HOST" \
  --directory "$ROOT_DIR/apps/web-repair" \
  >"$WEB_LOG" 2>&1 &

sleep 1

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
