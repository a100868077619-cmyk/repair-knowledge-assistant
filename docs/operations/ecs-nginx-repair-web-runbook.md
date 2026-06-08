# ECS Nginx Repair Web Runbook

This runbook is the shortest safe path to operate the current public ECS
deployment without relying on chat history.

Use it for the live public loop on:

- `http://repair.xinhangjia.cn`
- `http://api.xinhangjia.cn/health`

Keep scope narrow:

- static mechanic web under Nginx
- same-origin `/kb/api` proxy
- manual-viewer/manual asset routes
- query API restart and health checks

Do not change cloud resources or bucket policy here unless the change is
explicitly required and risk has been reviewed first.

## Current Verified Public Paths

Server:

- ECS public IP: `8.140.213.174`
- OS: `Ubuntu 22.04`

Web/API roots:

- repair web root: `/var/www/xhj-repair`
- admin web root: `/var/www/xhj-admin`
- landing page root: `/var/www/xinhangjia`
- query API app root: `/opt/repair-knowledge-assistant`
- Nginx site config: `/etc/nginx/sites-available/xinhangjia.conf`
- API log: `/var/log/repair-query-api.log`

Data paths used by manual access:

- `/opt/repair-knowledge-assistant/data/web-parse-latest`
- `/opt/repair-knowledge-assistant/data/registry`

## Before You Touch Anything

1. Confirm the current public health:

   ```bash
   curl -fsS http://repair.xinhangjia.cn/kb/api/health
   curl -fsS http://api.xinhangjia.cn/health
   ```

2. Re-check one real manual result in the public site before changing manual
   behavior.

3. If the task involves PDF preview, remember the current ECS runtime depends
   on:

   ```bash
   poppler-utils
   fonts-noto-cjk
   fontconfig
   ```

4. Keep GitHub remote work separate from ECS operations.

## Static Frontend Deploy

Use this when `apps/web-repair/` changed and the public site should reflect the
new static shell.

From local WSL project root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
```

The public frontend must keep same-origin API config:

- `apps/web-repair/config.js` should point to `/kb/api`
- service worker changes should preserve cache busting for new shells
- dynamic routes such as `/kb/api/`, `/manual-viewer/`, `/manuals/`,
  `/documents/`, and `/page-images/` must not be cached as static shell assets
- if `apps/web-repair/app.js`, `styles.css`, or `sw.js` changed, also bump the
  visible static asset version strings / cache key so browsers cannot keep an
  older shell that points at outdated API behavior

Sync the built/static frontend to ECS web root:

```bash
rsync -av --delete apps/web-repair/ <ecs-host>:/var/www/xhj-repair/
```

After sync, verify the deployed files are present:

```bash
ssh <ecs-host> 'ls /var/www/xhj-repair'
```

## Query API Restart

Use this when `services/api-query/`, search data, or manual-serving behavior has
changed on ECS.

Restart from ECS shell inside the deployed app root:

```bash
cd /opt/repair-knowledge-assistant
```

If there is an existing service wrapper on the server, use that wrapper first.
If not, restart the current query API process with the server's established
method and then tail the API log:

```bash
tail -n 100 /var/log/repair-query-api.log
```

The API must come back healthy on:

```bash
curl -fsS http://127.0.0.1:<api-port>/health
curl -fsS http://api.xinhangjia.cn/health
curl -fsS http://repair.xinhangjia.cn/kb/api/health
```

Expected health shape:

- `status: ok`
- non-zero `chunk_count`

## Nginx Check And Reload

Use this after changing static roots, reverse proxy rules, or manual-serving
routes.

Inspect config:

```bash
sudo nginx -t
```

Reload only if config test passes:

```bash
sudo systemctl reload nginx
```

Key routes that must keep working through Nginx:

- `/kb/api/`
- `/manual-viewer/`
- `/manual-open/`
- `/manuals/`
- `/documents/`
- `/page-images/`

## Public Verification Script

After any public patch, re-check the smallest live loop in this order:

1. Health:

   ```bash
   curl -fsS http://repair.xinhangjia.cn/kb/api/health
   ```

2. Site shell:

   ```bash
   curl -I http://repair.xinhangjia.cn/
   ```

3. Manual viewer route:

   ```bash
   curl -I http://repair.xinhangjia.cn/manual-viewer/
   ```

4. Upload classification/schema route:

   ```bash
   curl -fsS http://repair.xinhangjia.cn/kb/api/catalog/upload-schema | head
   ```

5. One real query in browser on `repair.xinhangjia.cn`

6. Confirm returned evidence includes:
   - evidence text
   - source/manual title
   - page context
   - `page_images`
   - no stale `page_image_notice`

7. In browser, open the upload panel and confirm "资料归属声明" is populated:
   - brand origin
   - brand
   - family
   - model
   - system
   - doc type

## If Manual Preview Breaks

Symptoms:

- `manual-viewer` opens but page preview does not render
- API returns missing `page_images`
- stale font/runtime warning reappears

Check ECS packages:

```bash
dpkg -l | grep -E 'poppler|fontconfig|fonts-noto-cjk'
```

If missing:

```bash
sudo apt-get update
sudo apt-get install -y poppler-utils fonts-noto-cjk fontconfig
```

Then re-check:

- one real PDF result on `repair.xinhangjia.cn`
- API evidence contains `page_images`
- no `page_image_notice`

## If Public Site Looks Old

Symptoms usually point to stale browser/service-worker cache rather than API
logic.

Check:

- `apps/web-repair/config.js` still uses `/kb/api`
- service-worker cache key changed if shell assets changed
- service worker excludes dynamic routes from cache
- the deployed `index.html` points at the newest `app.js` / `styles.css`
  version strings
- `/kb/api/catalog/upload-schema` is reachable from the public site

Then hard-refresh in browser and verify the visible placeholder text no longer
shows `127.0.0.1:8080`.

If query works but upload classification is empty, treat it as a frontend/API
linkage regression first, not as missing catalog data. Verify in this order:

1. `curl -fsS http://repair.xinhangjia.cn/kb/api/catalog/upload-schema`
2. deployed `config.js` still points to `/kb/api`
3. the current shell is using the newest `app.js` and `sw.js`
4. browser cache/service-worker has picked up the new shell version

## If Query API Is Healthy But Results Look Wrong

Check the live chunk dataset location noted in project handoff:

```text
/opt/repair-knowledge-assistant/data/cloud-search/combined_chunks.jsonl
```

Confirm:

- file exists
- file timestamp matches the latest expected sync
- API process is reading the intended chunk file

If the issue is retrieval quality, do not patch public behavior blindly. Reprove
the case locally first against the frozen MVP acceptance set.

## Change Boundary

This runbook is for operational continuity only.

Do not mix these into one patch unless necessary:

- public ECS/Nginx operations
- retrieval architecture changes
- mini-program/mobile entrance work
- other project's backend/runtime planning
