#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ALIYUN_CLI="${ALIYUN_CLI:-aliyun}"
REGION="${ALIYUN_REGION:-cn-beijing}"
BUCKET="${OSS_BUCKET:-repair-knowledge-web-test}"
PREFIX="${WEB_OSS_PREFIX:-}"
API_BASE="${REPAIR_API_BASE:-https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run}"
PUBLIC_WEB_URL="${PUBLIC_WEB_URL:-}"
ENABLE_OSS_WEBSITE="${ENABLE_OSS_WEBSITE:-0}"
WEB_DIR="$ROOT_DIR/apps/web-repair"
BUILD_DIR="$ROOT_DIR/data/deploy/web-repair"
WEBSITE_XML="$BUILD_DIR/website.xml"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"

cp "$WEB_DIR"/index.html "$BUILD_DIR"/
cp "$WEB_DIR"/app.js "$BUILD_DIR"/
cp "$WEB_DIR"/duplicate-upload.js "$BUILD_DIR"/
cp "$WEB_DIR"/styles.css "$BUILD_DIR"/
cp "$WEB_DIR"/manifest.webmanifest "$BUILD_DIR"/
cp "$WEB_DIR"/sw.js "$BUILD_DIR"/
cp "$WEB_DIR"/icon.svg "$BUILD_DIR"/

cat >"$BUILD_DIR/config.js" <<EOF
window.REPAIR_API_BASE = "${API_BASE}";
EOF

cat >"$WEBSITE_XML" <<EOF
<WebsiteConfiguration>
  <IndexDocument>
    <Suffix>index.html</Suffix>
  </IndexDocument>
  <ErrorDocument>
    <Key>index.html</Key>
  </ErrorDocument>
</WebsiteConfiguration>
EOF

if [[ -n "$PREFIX" ]]; then
  DEST="oss://$BUCKET/${PREFIX%/}/"
  OSS_URL="https://$BUCKET.oss-$REGION.aliyuncs.com/${PREFIX%/}/index.html"
else
  DEST="oss://$BUCKET/"
  OSS_URL="https://$BUCKET.oss-$REGION.aliyuncs.com/"
fi

echo "Uploading web static files to $DEST"
echo "Region: $REGION"
echo "API base: $API_BASE"
echo
echo "This script publishes only frontend files. Do not point OSS_BUCKET at a raw-data bucket."
echo "It does not change bucket/object ACLs."

BUCKET_STAT="$("$ALIYUN_CLI" oss stat "oss://$BUCKET" --region "$REGION" 2>/dev/null || true)"
if [[ -z "$BUCKET_STAT" ]]; then
  echo "Creating bucket: oss://$BUCKET"
  "$ALIYUN_CLI" oss mb "oss://$BUCKET" --region "$REGION"
else
  echo "Bucket already exists or is accessible: oss://$BUCKET"
fi

if [[ "$ENABLE_OSS_WEBSITE" == "1" ]]; then
  echo "Configuring OSS static website index."
  "$ALIYUN_CLI" oss website --method put "oss://$BUCKET" "$WEBSITE_XML" --region "$REGION"
else
  echo "Skipping OSS static website configuration (ENABLE_OSS_WEBSITE=0)."
fi

"$ALIYUN_CLI" oss cp "$BUILD_DIR/" "$DEST" \
  --region "$REGION" \
  --exclude "website.xml" \
  --recursive \
  --force

echo
echo "Uploaded. OSS static web target:"
echo "$DEST"
echo
if [[ -n "$PUBLIC_WEB_URL" ]]; then
  echo "Open through public entry:"
  echo "$PUBLIC_WEB_URL"
else
  echo "Direct OSS URL (may stay private / 403 by policy):"
  echo "$OSS_URL"
  echo
  echo "For a WeChat-ready public entry, bind a custom domain or CDN to this bucket"
  echo "and rerun with PUBLIC_WEB_URL set to that final HTTPS address."
fi
