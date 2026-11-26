# Local WSL Migration Validation — 2026-10-05

## Scope And Environment

Only local migration documentation and workflow instructions were changed.
`pwd` and `git rev-parse --show-toplevel` both returned
`/home/hj/projects/repair-knowledge-assistant`. Development, Git, tests, and build
commands ran there using the Windows entry point:

```powershell
wsl -d Ubuntu --cd /home/hj/projects/repair-knowledge-assistant --exec bash -lc '...'
```

Read-only Windows checks found Ubuntu registered with `BasePath=D:\WSL\Ubuntu`,
`VhdFileName=ext4.vhdx`, WSL version 2, the running disk at
`D:\WSL\Ubuntu\ext4.vhdx`, and the backup directory at `D:\WSL\Backups`.
The user confirmed whole-distribution migration, direct D-drive cold startup
without the old C-drive compatibility disk link, and complete backups. This
session did not shut down WSL or repeat a cold-boot test.

WSL program components remain on C:; command lookup returned
`C:\WINDOWS\system32\wsl.exe`. Neither Ubuntu nor Windows command lookup found
a Docker CLI. Ubuntu's Docker and containerd units had `LoadState=not-found`,
`ActiveState=inactive`. Docker readiness is not claimed, and no installation or
service changes were performed.

## Updated Files

| File | Migration-related update |
| --- | --- |
| `AGENTS.md` | Storage roles, unchanged main repository, Windows execution entry, Docker checks |
| `CONTINUE_PROMPT.txt` | Fixed session context and local versus intentional OSS startup |
| `PROJECT_HANDOFF.md` | Confirmed environment, actual Docker state, entry point, validation reference |
| `NEXT_STEPS.md` | Startup directory/Git baseline and environment gates |
| `README.md` | Migration facts, Windows entry, existing-data local startup |
| `docs/codex-workflow.md` | WSL execution rules, existing changes, final validation gates |
| `docs/project-system/PROJECT_CONSTITUTION.md` | Local runtime/storage rules and scope |
| `docs/project-system/README.md` | Link to current environment authority |
| `docs/operations/README.md` | Current migration facts and launcher roles |
| `docs/operations/troubleshooting.md` | Correct post-migration runtime entry and environment reference |
| `docs/operations/local-wsl-environment.md` | Current storage, backup/recovery boundaries, service/startup/test gates |
| `docs/acceptance/mvp-launch-checklist.md` | Local migration preflight before existing product gates |
| This report | Acceptance evidence and limits of validation |

Both startup scripts already resolve the Linux repository from their own
location and use its `.venv/bin/python`; they needed no migration edits.
The tracked-file audit found no old virtual-disk path in local deployment or
backup/recovery instructions. Existing ECS deployment records were retained.
The normal `/mnt/c/aliyun-cli/aliyun.exe` candidate in application code and its
test was retained; it is a program path, not the migrated virtual disk.

## Verification Results

| Check | Result |
| --- | --- |
| Main repository identity and baseline Git status | Passed; both Linux paths match |
| Python | `.venv/bin/python`, Python 3.14.4 |
| PDF readiness | Passed: pypdf, reportlab, all three Poppler commands, Noto Sans CJK SC |
| `bash -n scripts/start_local_web_loop.sh scripts/start_cloud_web.sh` | Passed |
| `./scripts/start_local_web_loop.sh` | Passed; API 8080 and web 8000 listening on 127.0.0.1 |
| `GET /health` | HTTP 200, `status=ok`, expected main-repository chunks path, 23565 chunks |
| `GET /catalog/upload-schema`, web `/`, web `/app.js` | HTTP 200 each |
| `GET /tasks` | HTTP 200, 20 tasks; actual task-list connection worked |
| API unit tests | 103 passed |
| Remaining architecture regression | 73 passed |
| Web acceptance cases | 12 / 12 passed |
| Manual viewer/PDF links | 14 / 14 passed |
| Duplicate panel actions | continue / reuse / cancel passed |
| `node --check apps/web-repair/app.js` | Passed |
| `node scripts/build_web_standalone.mjs` | Passed; local generated HTML only |
| `git diff --check` | Passed |

The API test command was:

```bash
.venv/bin/python -m unittest services/api-query/tests/test_api_query.py
```

The remaining architecture command covered the other modules in `tests/README.md`
without repeating the API suite:

```bash
.venv/bin/python -m unittest \
  packages/eval/tests/test_eval_cases.py \
  packages/observability/tests/test_retrieval_trace.py \
  packages/catalog/tests/test_vehicle_catalog.py \
  packages/catalog/tests/test_repair_catalog.py \
  packages/catalog/tests/test_query_intent.py \
  packages/catalog/tests/test_material_mapping_builder.py \
  packages/chunker/tests/test_repair_chunker.py \
  packages/retriever/tests/test_local_retriever.py \
  packages/verification/tests/test_evidence_verifier.py \
  infra/aliyun/tests/test_cloud_parse_worker.py \
  services/fc-oss-ingest/tests/test_handler.py
```

The existing API suite includes `/sync` and `/parse-latest` endpoint checks that
can invoke the cloud CLI and accept either HTTP 200 or 500. The suite's pass
does not establish successful cloud parsing or synchronization. This session's
explicit cloud connection proof is limited to the read-only task-list check;
no new upload or end-to-end cloud acceptance is claimed.

An existing PostgreSQL listener responded to `pg_isready` on `127.0.0.1:5432`.
That checks readiness, not authenticated database access. The Python/JSONL query
loop does not require that database, and no database rebuild or migration ran.

## Preservation And Final State

These four pre-existing modified files were untouched; their SHA-256 hashes
matched before and after validation:

- `config/catalog/repair_entity_synonyms.cn.json`
- `packages/retriever/retriever/local_retriever.py`
- `packages/retriever/tests/test_local_retriever.py`
- `services/api-query/tests/test_api_query.py`

No running-disk operation, backup deletion, Windows viewing-copy rewrite, online
configuration change, port change, credential change, deployment-path change,
Docker setup, or full ingestion was performed. No commit or remote Git operation
was performed. Generated data/build caches remain outside the documentation
change set; a newly generated OSS CLI report was moved to
`/tmp/repair-wsl-migration-ossutil-output-20261005`.

The local API/web loop remains running at `http://127.0.0.1:8080` and
`http://127.0.0.1:8000`. Final Git status contains the preserved four-file baseline
plus the migration documentation listed above.
