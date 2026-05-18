# Repair Knowledge Assistant - Project Handoff

This file is the durable memory for Codex sessions. When a new chat, new computer,
or compacted context starts, read this file first.

## Current Goal

Build a small real working loop before expanding to the full 100GB repair-material
system:

1. Upload repair files from a web page to Aliyun OSS.
2. OSS upload triggers Aliyun FC.
3. FC writes an ingest task report.
4. Parser worker parses the uploaded document.
5. Chunker creates searchable repair knowledge chunks.
6. Query API syncs/searches chunks.
7. Web page lets repair workers upload, parse, sync, and query.

Target example query:

```text
2020 BMW B48 oil capacity
```

Expected verified answer from the current smoke data:

```text
Capacity with filter: 5.25 L
```

## Cloud Settings

- Aliyun region: `cn-beijing`
- OSS endpoint: `oss-cn-beijing.aliyuncs.com`
- OSS bucket: `repair-knowledge-dev`
- FC service: `repair-knowledge`
- FC function: `process-materials`
- FC runtime: Python 3.10
- FC handler: `index.handler`
- Aliyun CLI path on Windows: `C:\aliyun-cli\aliyun.exe`

Do not commit or paste secrets. The local Aliyun CLI is already configured on the
user's machine.

## Important Local Paths

- Current Ubuntu project root:
  `/home/hj/projects/repair-knowledge-assistant`
- Legacy Windows snapshot root:
  `C:\Users\55036\Documents\Codex\2026-05-17\new-chat\repair-knowledge-assistant`
- Python runtime:
  `C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe`
- Web app:
  `apps\web-repair\index.html`
- Query API:
  `services\api-query\src\api_query\app.py`
- FC ingest function:
  `services\fc-oss-ingest`
- Parser worker:
  `services\worker-parser`
- Cloud scripts:
  `infra\aliyun`

## Codex Access And Model Policy

When working from Codex on this machine, Ubuntu commands may need to run through
WSL explicitly:

```powershell
wsl -d Ubuntu -- bash -lc 'cd /home/hj/projects/repair-knowledge-assistant && ...'
```

Use the smallest capable model for each task while preserving engineering quality.

- Strong model: architecture decisions, cross-module changes, Aliyun OSS/FC
  deployment work, difficult debugging, retrieval quality, chunking strategy,
  schema design, and final review before important milestones.
- Medium or coding model: bounded implementation tasks, adding API endpoints,
  fixing tests, small frontend changes, parser/chunker rule improvements, and
  normal day-to-day engineering.
- Small or cheap model: summarizing logs, drafting documentation, compressing
  context, extracting TODOs, and rewriting notes.

Token-saving rules:

- Start new sessions by reading only `PROJECT_HANDOFF.md`, `NEXT_STEPS.md`,
  `docs/codex-workflow.md`, and files directly related to the current task.
- Do not paste full chat history into prompts.
- Keep durable project state in `PROJECT_HANDOFF.md`.
- Keep immediate task order in `NEXT_STEPS.md`.
- After meaningful progress, update this file with verified facts only.

## Industrial Roadmap Reserve

Long-term direction: evolve this project into an industrial AI repair knowledge
infrastructure, but do not implement the full AI Engineering OS immediately.

The reserve roadmap is documented in:

```text
docs/industrial-ai-repair-os-roadmap.md
```

Current decision:

- Deterministic verification now exists in `packages/verification`; `/query` responses include verification status, confidence, risk level, evidence count, and rule issues.
- Benchmark and failure-case datasets now exist under `data/benchmark/` and `data/failure-cases/`; `scripts/run_retrieval_benchmark.py` runs the local retrieval regression benchmark.
- Repair-aware chunking now classifies fluid specs, torque specs, warnings, wiring, fault codes, procedures, maintenance schedules, parts catalog entries, and generic spec tables; chunk metadata records risk level and detected values.
- Metadata schema now supports year ranges, engine generation, transmission, market, language, source type/priority, and confidence fields for retrieval truth verification.
- `docs/retrieval-truth-policy.md` defines required evidence, source priority, vehicle applicability, high-risk answer behavior, verification checks, confidence guidance, and failure recording.
- Treat the industrial architecture as a north-star, not the current build plan.
- Near-term work follows minimum industrialization: retrieval truth policy,
  stronger metadata, repair-aware chunking, benchmark/failure datasets,
  deterministic verification, and retrieval observability.
- Delay complex Agent Mesh work until retrieval quality, metadata, benchmark,
  and verification loops are stable.
- Remind the team to revisit the roadmap when benchmark coverage reaches 100+
  verified questions, hybrid retrieval/rerank exists, or production/multi-user
  deployment becomes the next milestone.

## Current Implementation State

This project is not yet production complete. It is in an MVP/small-loop stage.

Working now:

- Local repair-aware parser/chunker for sample text and simple PDF inputs.
- Local JSONL retriever.
- Local query API on `127.0.0.1:8080`.
- Browser web page for repair workers.
- Upload from web/API to Aliyun OSS.
- OSS -> FC trigger that creates ingest task reports.
- Local parser worker that consumes latest OSS ingest report.
- Local sync from OSS `chunks/` into `data\cloud-search\combined_chunks.jsonl`.

Not finished yet:

- Real vector database integration.
- Bailian answer-generation integration.
- Production browser direct upload with STS.
- Full 100GB batch ingestion.
- OCR-heavy PDF/image/table extraction quality hardening.
- User login, permissions, audit logs, and mobile App.
- Production deployment of the web/API service.

## Verified Pipeline

The real Aliyun small loop has been verified:

1. Local web/API uploads `.txt` and small `.pdf` files to OSS.
2. OSS triggers FC.
3. FC writes ingest reports under:
   `oss://repair-knowledge-dev/reports/ingest-tasks/`
4. Local parser worker reads the latest ingest report, downloads the source file,
   then writes:
   - `normalized/*.json`
   - `chunks/*.jsonl`
   - `reports/parse-status/*.json`
5. Local sync downloads cloud chunks to:
   `data\cloud-search\combined_chunks.jsonl`
6. Local query returns evidence from synced chunks.

Current local API port:

```text
http://127.0.0.1:8080
```

Known verified objects:

- Full strict cloud smoke upload:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service-smoke-20260517190735.txt`
- Web upload smoke:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48/upload-smoke-20260517.txt`
- API upload smoke after fixing web upload:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48/api-upload-test.txt`

Known verified query result:

```text
Question: 2020 BMW B48 oil capacity
Answer/evidence text: Capacity with filter: 5.25 L
```

Latest verified real loop:

```text
2026-05-17 20:10 +0800
upload -> OSS -> FC ingest report -> parse latest -> sync chunks
source_uri: oss://repair-knowledge-dev/raw/bmw/2020/b48/api-upload-test.txt
task_id: tsk_repair_knowledge_dev_raw_bmw_2020_b48_api_upload_test_txt_ec9ecaa2374a92234d31e53ca0433aee
normalized_uri: oss://repair-knowledge-dev/normalized/doc_api_upload_test.json
chunks_uri: oss://repair-knowledge-dev/chunks/doc_api_upload_test.jsonl
chunk_count after sync: 14
status: PARSED
```

## OSS Layout Used By The MVP

Current MVP writes/reads these prefixes:

```text
raw/                         uploaded source files
reports/ingest-tasks/        FC-created ingest reports
normalized/                  normalized parsed document JSON
chunks/                      chunk JSONL files
reports/parse-status/        parser status reports by task id
```

Default upload prefix used by the local web/API:

```text
raw/bmw/2020/b48/
```

This is only an MVP default. Later the web app should let users choose brand,
year, model, engine, system, and document type.

## Useful Commands

Run API tests:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest services.api-query.tests.test_api_query
```

Start the local cloud-backed web API:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_cloud_web.ps1
```

Open the web page manually:

```text
apps\web-repair\index.html
```

Run a real cloud smoke test:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe infra\aliyun\cloud_e2e_smoke.py
```

Upload through the local API:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe scripts\upload_via_api.py
```

Check API health once the server is running:

```powershell
Invoke-RestMethod -Method GET -Uri http://127.0.0.1:8080/health
```

Check task list once the server is running:

```powershell
Invoke-RestMethod -Method GET -Uri http://127.0.0.1:8080/tasks
```

Run the full current test suite by area:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest services.api-query.tests.test_api_query
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest infra.aliyun.tests.test_cloud_search_sync
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest infra.aliyun.tests.test_cloud_parse_worker
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest packages.chunker.tests.test_repair_chunker
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest packages.retriever.tests.test_local_retriever
```

## API Endpoints

Current local API endpoints:

- `GET /health`
- `POST /query`
- `POST /upload`
- `POST /sync`
- `POST /parse-latest`
- `GET /tasks`

The newest endpoint, `GET /tasks`, should list recent ingest reports and parsed
status with fields like:

- `task_id`
- `ingest_report_uri`
- `last_modified`
- `size`
- `parsed`

Useful environment/config defaults:

- API host: `127.0.0.1`
- API port: `8080`
- `ALIYUN_CLI`: `C:\aliyun-cli\aliyun.exe`
- `ALIYUN_REGION`: `cn-beijing`
- `UPLOAD_PREFIX`: `raw/bmw/2020/b48`
- Cloud chunks file:
  `data\cloud-search\combined_chunks.jsonl`

## Component Map

- `apps\web-repair`: static HTML/CSS/JS web page used by repair workers.
- `services\api-query`: local HTTP API for health, upload, parse, sync, tasks,
  and query.
- `services\fc-oss-ingest`: Aliyun FC function that receives OSS events and
  writes ingest task reports.
- `services\worker-parser`: parser worker logic.
- `packages\document-parser`: document text/table extraction utilities.
- `packages\chunker`: repair-aware chunking rules.
- `packages\retriever`: local JSONL retrieval.
- `packages\schema`: shared document, chunk, and ingest data models.
- `infra\aliyun`: cloud deployment, trigger, smoke-test, parse, and sync scripts.
- `scripts`: local developer helper commands.

## Current Next Step

Continue from the task panel work:

1. Run:
   `python -m unittest services.api-query.tests.test_api_query`
2. Start:
   `powershell -ExecutionPolicy Bypass -File scripts\start_cloud_web.ps1`
3. Verify:
   `GET http://127.0.0.1:8080/tasks`
4. Open:
   `apps\web-repair\index.html`
5. Test the workflow:
   upload -> parse latest -> sync chunks -> refresh tasks -> query.

If `/tasks` fails, inspect:

- `_oss_ls()` parsing in `services\api-query\src\api_query\app.py`
- parse-status matching against:
  `oss://repair-knowledge-dev/reports/parse-status/<task_id>.json`

Do not jump directly to the 100GB ingestion until this web small loop is clean.
The immediate engineering priority is real behavior over architecture notes.

## Known Risks And Watch Items

- If the local API is started inside the Codex sandbox, `aliyun.exe oss cp` can
  fail with Windows socket permission errors. Start `scripts\start_cloud_web.ps1`
  with external permission when real OSS upload/sync is required.
- Some Chinese text may display as mojibake in PowerShell `Get-Content`. This
  may be terminal encoding, not necessarily file corruption. Verify in browser
  before rewriting.
- The current upload endpoint is only for small MVP files. Production should use
  browser direct upload with temporary STS credentials instead of proxying large
  files through the API.
- The current retriever is JSONL/local keyword-style retrieval, not a production
  vector index.
- The current parser is not yet robust enough for all repair manuals, scanned
  PDFs, wiring diagrams, or complex tables.
- Do not store real 100GB repair documents in Git. Keep production data in OSS.
- This folder is not currently confirmed as a Git repository. If long-term
  collaboration matters, initialize Git and push to a private remote.

## How A New Codex Session Should Resume

1. Open this file.
2. Check the project root exists.
3. Run the API tests.
4. Start `scripts\start_cloud_web.ps1`.
5. Verify `/health` and `/tasks`.
6. Open `apps\web-repair\index.html`.
7. Complete the upload -> parse latest -> sync -> query loop.
8. Update this file with any new verified result.

## What To Ask The User Before Doing

Ask before:

- Uploading large files.
- Deleting OSS objects.
- Changing Aliyun cloud resources beyond the existing dev bucket/function.
- Adding paid services such as vector DB, OCR, or Bailian production calls.
- Moving secrets or credentials between machines.

No need to ask before:

- Reading local project files.
- Running local tests.
- Editing project code/docs.
- Using the already configured Aliyun CLI for non-destructive inspection or
  small smoke verification.

## Recommended Memory Strategy

Use project files as the source of truth, not chat history:

1. Keep this file updated at every milestone.
2. Keep `README.md` for user-facing overview.
3. Keep `NEXT_STEPS.md` for short task order.
4. Keep real cloud verification notes in `docs\real-pdf-validation.md` or a new
   dated runbook.
5. If moving computers, copy the entire `repair-knowledge-assistant` folder, not
   only the Codex chat folder.

## What Not To Store

Do not store these in the repo:

- Aliyun AccessKey ID or AccessKey Secret
- Bailian API keys
- Production repair manuals or the full 100GB material set
- Any customer or vehicle private data
