#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
BUILD_ROOT="$SCRIPT_DIR/build/fc-oss-ingest"
DIST_ROOT="$SCRIPT_DIR/dist"
OUTPUT_ZIP="$DIST_ROOT/fc-oss-ingest.zip"

rm -rf "$BUILD_ROOT"
mkdir -p "$BUILD_ROOT" "$DIST_ROOT"
rm -f "$OUTPUT_ZIP"

cp -R "$PROJECT_ROOT/services/fc-oss-ingest/src/." "$BUILD_ROOT/"
cp -R "$PROJECT_ROOT/packages/schema/repair_schema" "$BUILD_ROOT/"

(
  cd "$BUILD_ROOT"
  zip -qr "$OUTPUT_ZIP" .
)

echo "Built $OUTPUT_ZIP"

