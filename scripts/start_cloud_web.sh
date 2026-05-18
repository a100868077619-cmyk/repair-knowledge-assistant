#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$ROOT_DIR/.venv/bin/python}"
HOST_NAME="${HOST_NAME:-127.0.0.1}"
PORT="${PORT:-8080}"
CHUNKS_PATH="${CHUNKS_PATH:-$ROOT_DIR/data/cloud-search/combined_chunks.jsonl}"

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Python not found: $PYTHON_BIN" >&2
  echo "Create the WSL virtual environment first." >&2
  exit 1
fi

cd "$ROOT_DIR"

echo "Syncing cloud chunks from OSS..."
"$PYTHON_BIN" infra/aliyun/cloud_search_sync.py

if [[ ! -f "$CHUNKS_PATH" ]]; then
  echo "Cloud chunks file not found: $CHUNKS_PATH" >&2
  exit 1
fi

echo "Starting API with chunks:"
echo "$CHUNKS_PATH"
echo
echo "API URL: http://$HOST_NAME:$PORT"
echo "Press Ctrl+C to stop."
echo

exec "$PYTHON_BIN" services/api-query/src/api_query/server.py --host "$HOST_NAME" --port "$PORT" --chunks "$CHUNKS_PATH"