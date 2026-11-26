# Local WSL Environment And Migration Gates

This is the current local environment reference for this project. The migration
was confirmed on 2026-10-05; historical WSL adaptation and ECS deployment records
retain their original scope and dates.

## Confirmed Storage And Repository

| Item | Current location or state |
| --- | --- |
| Distribution | Ubuntu on the same computer, migrated in full |
| Running virtual disk | `D:\WSL\Ubuntu\ext4.vhdx` |
| Cold startup | Direct from D: confirmed by the user; no old C-drive compatibility disk link required |
| Main repository | `/home/hj/projects/repair-knowledge-assistant` |
| Python | `/home/hj/projects/repair-knowledge-assistant/.venv/bin/python` |
| Windows view of main repository | `\\wsl.localhost\Ubuntu\home\hj\projects\repair-knowledge-assistant` |
| Complete backup directory | `D:\WSL\Backups`; backup-only, not a runtime or source root |
| WSL program components | Remain on C: and must be retained |

The disk moved; Linux paths did not. Run development, Git, tests, and builds in
the Linux main repository above. Do not move it to `/mnt/d/...`, perform a global
`C:` replacement, or change normal Windows viewing copies or WSL program paths.

Use this entry point from Windows, replacing the shell body with the task command:

```powershell
wsl -d Ubuntu --cd /home/hj/projects/repair-knowledge-assistant --exec bash -lc 'pwd; git rev-parse --show-toplevel; git status --short'
```

Local migration does not change online servers, ports, credentials, database
state, or deployment paths. Keep `DEPLOYMENT_MASTER.md` and ECS runbooks scoped
to their existing server deployments.

## Backup And Recovery Boundaries

`D:\WSL\Backups` is the confirmed complete backup directory. Its existence
does not make it an active Ubuntu installation or a development checkout.
Do not execute the project from backups, manipulate the running virtual disk,
delete backup files, rebuild databases, or recreate the old compatibility link
as part of ordinary development or migration validation.

A separately requested recovery must first identify the intended backup and
recovery target. After recovery, confirm the actual WSL registration and Linux
main repository and rerun the gates below before resuming work. Do not assume a
backup filename or infer Docker/database readiness from a successful WSL start.

## Local Quality Gates

Run the following Linux commands in the main repository, using the Windows entry
point above when starting from PowerShell.

### 1. Working Directory And Existing Changes

```bash
pwd
git rev-parse --show-toplevel
git status --short
.venv/bin/python --version
```

Both paths must be `/home/hj/projects/repair-knowledge-assistant`. Record existing
Git changes and preserve them; a dirty tree is not permission to reset files.

### 2. Runtime And Actual Service Connections

```bash
.venv/bin/python scripts/check_pdf_runtime.py
ss -ltnp
command -v docker
```

If Docker CLI exists and containers are needed, check both client and daemon:

```bash
docker --version
timeout 10 docker info --format '{{.ServerVersion}}'
systemctl show docker.service containerd.service --property=Id,LoadState,ActiveState,SubState
```

A missing CLI, missing unit, or failed daemon connection must be reported
explicitly. On 2026-10-05 no Docker CLI was found in Ubuntu or Windows command
lookup, and both Ubuntu units were `not-found`. The current Python/JSONL local
loop does not require Docker. If another workflow needs containers, check its
actual installation and connection before using it; do not install or start
Docker just because WSL moved.

Check connections required by the selected workflow. A listening port alone does
not prove application or authenticated database health. This project's local
query loop uses JSONL, so an unrelated PostgreSQL listener does not require any
database reset, migration, or rebuild. Cloud-backed operations still need their
existing Aliyun configuration; inspect status without printing credentials.

### 3. Launch And HTTP Verification

Inspect occupied ports and existing project processes before launching. The local
launcher stops previous matching loop processes. With existing synced data:

```bash
test -s data/cloud-search/combined_chunks.jsonl
bash -n scripts/start_local_web_loop.sh scripts/start_cloud_web.sh
./scripts/start_local_web_loop.sh
curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8080/health
curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8080/catalog/upload-schema > /dev/null
curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8000/ > /dev/null
curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8000/app.js > /dev/null
```

Require successful HTTP status and inspect health JSON for `status: ok`, the
expected chunks path, and a nonzero chunk count. Run query checks below against
this same API. Do not rely only on the launcher's success message.

Existing alternate ports remain `WEB_PORT=8010 API_PORT=8081` when the default
pair is occupied; change check URLs to match that chosen pair. Migration itself
does not change these defaults. For an intentional cloud-backed session,
`./scripts/start_cloud_web.sh` first syncs OSS data and then starts the API;
serve the web separately or use the local launcher after sync. Do not resync
datasets just to prove the disk migration. When verifying the cloud task flow,
check `GET /tasks` on the selected API and record connection errors explicitly.

### 4. Tests, Build, And Final Diff

Run narrow relevant tests first, then the architecture regression command in
`tests/README.md`. Inspect the existing API suite's `/sync` and `/parse-latest`
endpoint checks before running it: they can invoke Aliyun, and their existence
assertions accept HTTP 500. A passing suite therefore does not prove cloud
sync/parse success. Keep cloud-side verification within the authorized scope.
For the local MVP with its acceptance data available:

```bash
.venv/bin/python scripts/run_web_acceptance_cases.py --api-base http://127.0.0.1:8080
.venv/bin/python scripts/check_manual_links.py --api-base http://127.0.0.1:8080
node scripts/check_duplicate_panel_actions.mjs
node --check apps/web-repair/app.js
node scripts/build_web_standalone.mjs
git diff --check
git status --short
```

The standalone build writes to `data/deploy/`; it does not upload or deploy.
Do not commit generated caches/build output. Check failures against the preserved
working tree and current data, and report them without unrelated retrieval fixes
or cloud changes. Retain a concise verified report in `reports/` when recording
post-migration validation; distinguish user-confirmed cold startup from checks
performed in the current session.
