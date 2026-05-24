#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ALIYUN_CLI="${ALIYUN_CLI:-aliyun}"
REGION="${ALIYUN_REGION:-cn-beijing}"
BUCKET="${OSS_BUCKET:-repair-knowledge-web-test}"
PREFIX="${WEB_OSS_PREFIX:-}"
API_BASE="${REPAIR_API_BASE:-https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run}"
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
  PUBLIC_URL="https://$BUCKET.oss-$REGION.aliyuncs.com/${PREFIX%/}/index.html"
else
  DEST="oss://$BUCKET/"
  PUBLIC_URL="https://$BUCKET.oss-$REGION.aliyuncs.com/"
fi

echo "Uploading web static files to $DEST"
echo "Region: $REGION"
echo "API base: $API_BASE"
echo
echo "This script publishes only frontend files. Do not point OSS_BUCKET at a raw-data bucket."

BUCKET_STAT="$("$ALIYUN_CLI" oss stat "oss://$BUCKET" --region "$REGION" 2>/dev/null || true)"
if [[ -z "$BUCKET_STAT" ]]; then
  echo "Creating bucket: oss://$BUCKET"
  "$ALIYUN_CLI" oss mb "oss://$BUCKET" --region "$REGION" --acl public-read
  BUCKET_STAT="$("$ALIYUN_CLI" oss stat "oss://$BUCKET" --region "$REGION" 2>/dev/null || true)"
else
  echo "Bucket already exists or is accessible: oss://$BUCKET"
fi

if grep -q "ACL[[:space:]]*:[[:space:]]*public-read" <<<"$BUCKET_STAT"; then
  echo "Bucket ACL is already public-read."
else
  echo "Setting bucket ACL to public-read for static web test files."
  "$ALIYUN_CLI" oss set-acl "oss://$BUCKET" public-read --region "$REGION" --bucket --force
fi

echo "Configuring static website index."
"$ALIYUN_CLI" oss website --method put "oss://$BUCKET" "$WEBSITE_XML" --region "$REGION"

"$ALIYUN_CLI" oss cp "$BUILD_DIR/" "$DEST" \
  --region "$REGION" \
  --exclude "website.xml" \
  --recursive \
  --force

echo
echo "Uploaded. OSS static web target:"
echo "$DEST"
echo
echo "Open:"
echo "$PUBLIC_URL"
