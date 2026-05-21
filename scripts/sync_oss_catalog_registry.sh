#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ALIYUN_CLI="${ALIYUN_CLI:-aliyun}"
OSS_BUCKET="${OSS_BUCKET:-repair-knowledge-dev}"
ALIYUN_REGION="${ALIYUN_REGION:-cn-beijing}"
STAMP_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

CATALOG_DIR="$ROOT_DIR/config/catalog"
REGISTRY_FILE="$ROOT_DIR/data/registry/document_registry.jsonl"
OUT_DIR="$ROOT_DIR/data/registry"
MANIFEST_FILE="$OUT_DIR/oss_catalog_registry_manifest.json"

if [[ ! -f "$REGISTRY_FILE" ]]; then
  echo "Registry file not found: $REGISTRY_FILE" >&2
  exit 1
fi

mkdir -p "$OUT_DIR"

cat >"$MANIFEST_FILE" <<EOF
{
  "generated_at_utc": "$STAMP_UTC",
  "bucket": "$OSS_BUCKET",
  "region": "$ALIYUN_REGION",
  "catalog_files": [
    "vehicle_catalog.cn.nev.seed.json",
    "repair_system_tree.cn.json",
    "material_mapping.schema.json",
    "query_intent.schema.json",
    "vehicle_catalog.schema.json"
  ],
  "registry_files": [
    "document_registry.jsonl"
  ]
}
EOF

echo "Uploading catalog baseline to oss://$OSS_BUCKET/catalog/ ..."
"$ALIYUN_CLI" oss cp "$CATALOG_DIR/vehicle_catalog.cn.nev.seed.json" "oss://$OSS_BUCKET/catalog/vehicle_catalog.cn.nev.seed.json" --region "$ALIYUN_REGION" --force
"$ALIYUN_CLI" oss cp "$CATALOG_DIR/repair_system_tree.cn.json" "oss://$OSS_BUCKET/catalog/repair_system_tree.cn.json" --region "$ALIYUN_REGION" --force
"$ALIYUN_CLI" oss cp "$CATALOG_DIR/material_mapping.schema.json" "oss://$OSS_BUCKET/catalog/material_mapping.schema.json" --region "$ALIYUN_REGION" --force
"$ALIYUN_CLI" oss cp "$CATALOG_DIR/query_intent.schema.json" "oss://$OSS_BUCKET/catalog/query_intent.schema.json" --region "$ALIYUN_REGION" --force
"$ALIYUN_CLI" oss cp "$CATALOG_DIR/vehicle_catalog.schema.json" "oss://$OSS_BUCKET/catalog/vehicle_catalog.schema.json" --region "$ALIYUN_REGION" --force

echo "Uploading registry baseline to oss://$OSS_BUCKET/registry/ ..."
"$ALIYUN_CLI" oss cp "$REGISTRY_FILE" "oss://$OSS_BUCKET/registry/document_registry.jsonl" --region "$ALIYUN_REGION" --force

echo "Uploading manifest to oss://$OSS_BUCKET/registry/ ..."
"$ALIYUN_CLI" oss cp "$MANIFEST_FILE" "oss://$OSS_BUCKET/registry/oss_catalog_registry_manifest.json" --region "$ALIYUN_REGION" --force

echo "Done."
echo "  - oss://$OSS_BUCKET/catalog/vehicle_catalog.cn.nev.seed.json"
echo "  - oss://$OSS_BUCKET/catalog/repair_system_tree.cn.json"
echo "  - oss://$OSS_BUCKET/catalog/material_mapping.schema.json"
echo "  - oss://$OSS_BUCKET/catalog/query_intent.schema.json"
echo "  - oss://$OSS_BUCKET/catalog/vehicle_catalog.schema.json"
echo "  - oss://$OSS_BUCKET/registry/document_registry.jsonl"
echo "  - oss://$OSS_BUCKET/registry/oss_catalog_registry_manifest.json"
