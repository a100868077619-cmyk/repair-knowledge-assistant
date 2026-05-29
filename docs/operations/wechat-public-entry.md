# WeChat Public Entry

This note defines the current formal mobile-web entry path for WeChat testing.
Keep scope narrow: frontend public entry only, no policy rollback on the private
data bucket.

## Fixed Constraints

- Keep `repair-knowledge-dev` private. It remains the raw-data and FC code
  bucket.
- Keep the local MVP baseline locked at tag `mvp-web-baseline-2026-05-24`.
- The default FC trigger URL is not suitable as the WeChat page entrance because
  the response adds `Content-Disposition: attachment`.
- Account policy can block public object ACL changes, so direct OSS public URLs
  for `repair-knowledge-web-test` may still return `403`.

## Chosen Path

Use a frontend-only bucket plus a public HTTPS layer in front of it:

1. Build and upload the static web files to `repair-knowledge-web-test`.
2. Put a custom domain or Aliyun CDN in front of that bucket.
3. Keep API calls pointed at the existing FC test function until API-domain
   work is separately required.

This gives WeChat a normal HTML page entrance without changing the private
policy of `repair-knowledge-dev`.

## Build And Upload

From WSL project root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
REPAIR_API_BASE="https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run" \
PUBLIC_WEB_URL="https://repair-query-test.example.com/" \
./scripts/deploy_web_static_oss.sh
```

Notes:

- `PUBLIC_WEB_URL` is the final public HTTPS entry you expect mechanics to open
  in WeChat.
- The script uploads frontend assets only and does not change bucket/object ACLs.
- If OSS static website hosting is explicitly needed for your bucket policy, run
  with `ENABLE_OSS_WEBSITE=1`.

## CDN Or Custom Domain Requirements

The public entry should satisfy all of these:

- HTTPS enabled
- returns `text/html` for `index.html`
- top-level page opens inline in the browser, not as an attachment
- forwards `app.js`, `styles.css`, `manifest.webmanifest`, `sw.js`, and
  `icon.svg`
- allows normal cross-origin requests from the page to:
  `https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run`

Recommended layout:

- page entry: `https://repair-query-test.<your-domain>/`
- API base: `https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run`

If later WeChat/domain policy requires the API to share the same registrable
domain, add a separate FC custom domain at that time. Do not expand scope now.

## WeChat-Focused Checks

After the public entry is bound:

1. Run the scripted gate first:

   ```bash
   cd /home/hj/projects/repair-knowledge-assistant
   .venv/bin/python scripts/check_wechat_public_entry.py \
     --page-url "https://repair-query-test.example.com/" \
     --api-base "https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run"
   ```

2. Open the HTTPS page directly in a mobile browser.
3. Open the same URL inside WeChat chat and confirm it renders instead of
   downloading.
4. Run one smoke query such as `C113486`.
5. Confirm the page can refresh and reopen without stale-shell breakage.
6. Confirm the image viewer opens original page images on mobile.

## Temporary Fallback

If the custom domain/CDN is not ready yet, keep using the standalone single-file
HTML plus OSS signed URL for temporary testing. That is still the fallback, not
the final entrance.
