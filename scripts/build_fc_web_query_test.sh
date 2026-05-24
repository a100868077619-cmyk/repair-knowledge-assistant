#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_DIR="$ROOT_DIR/data/deploy/fc-web-query-test"
DIST_DIR="$ROOT_DIR/infra/aliyun/dist"
ZIP_PATH="$DIST_DIR/fc-web-query-test.zip"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR" "$DIST_DIR"

cp "$ROOT_DIR/services/fc-web-query-test/src/index.py" "$BUILD_DIR/index.py"
mkdir -p "$BUILD_DIR/apps" "$BUILD_DIR/services" "$BUILD_DIR/packages" "$BUILD_DIR/data/cloud-search" "$BUILD_DIR/data/registry" "$BUILD_DIR/config"

cp -r "$ROOT_DIR/apps/web-repair" "$BUILD_DIR/apps/web-repair"
cp -r "$ROOT_DIR/services/api-query" "$BUILD_DIR/services/api-query"
cp -r "$ROOT_DIR/packages/retriever" "$BUILD_DIR/packages/retriever"
cp -r "$ROOT_DIR/packages/verification" "$BUILD_DIR/packages/verification"
cp -r "$ROOT_DIR/packages/observability" "$BUILD_DIR/packages/observability"
cp -r "$ROOT_DIR/packages/catalog" "$BUILD_DIR/packages/catalog"
cp -r "$ROOT_DIR/config/catalog" "$BUILD_DIR/config/catalog"
cp "$ROOT_DIR/data/cloud-search/combined_chunks.jsonl" "$BUILD_DIR/data/cloud-search/combined_chunks.jsonl"

if [[ -f "$ROOT_DIR/data/cloud-search/combined_material_mappings.jsonl" ]]; then
  cp "$ROOT_DIR/data/cloud-search/combined_material_mappings.jsonl" "$BUILD_DIR/data/cloud-search/combined_material_mappings.jsonl"
fi
if [[ -f "$ROOT_DIR/data/registry/document_registry.jsonl" ]]; then
  cp "$ROOT_DIR/data/registry/document_registry.jsonl" "$BUILD_DIR/data/registry/document_registry.jsonl"
fi

find "$BUILD_DIR" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$BUILD_DIR" -type f -name "*.pyc" -delete

"$ROOT_DIR/.venv/bin/python" - "$BUILD_DIR" "$ZIP_PATH" <<'PY'
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

build_dir = Path(sys.argv[1])
zip_path = Path(sys.argv[2])
with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(build_dir.rglob("*")):
        if path.is_file():
            archive.write(path, path.relative_to(build_dir).as_posix())
PY

echo "$ZIP_PATH"
du -h "$ZIP_PATH"
