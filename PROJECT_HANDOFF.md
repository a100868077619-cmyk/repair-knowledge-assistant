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
- Aliyun CLI in WSL: `aliyun` or `~/.local/bin/aliyun`

Current public ECS deployment verified as of 2026-05-28:

- Aliyun ECS public IP: `8.140.213.174`
- ECS OS: `Ubuntu 22.04`
- Main public domain plan is active under `xinhangjia.cn`
- Public subdomains now in use:
  - `www.xinhangjia.cn`: simple landing page
  - `admin.xinhangjia.cn`: static admin frontend from the other project
  - `repair.xinhangjia.cn`: mechanic-facing repair knowledge web
  - `api.xinhangjia.cn`: query API health/public API entry
- Server-side key paths:
  - static repair web root: `/var/www/xhj-repair`
  - static admin web root: `/var/www/xhj-admin`
  - landing page root: `/var/www/xinhangjia`
  - deployed query API app root: `/opt/repair-knowledge-assistant`
  - nginx site config: `/etc/nginx/sites-available/xinhangjia.conf`
  - API log: `/var/log/repair-query-api.log`

Do not commit or paste secrets. The local Aliyun CLI is already configured on the
user's machine.

## Network Note

- General internet access may be available during development.
- GitHub remote connectivity is controlled separately and may be disabled even
  when other external network access works.
- Before running `git push`, `git pull`, or other GitHub remote operations,
  explicitly confirm that GitHub remote access has been enabled by the user.

## Important Local Paths

- Current Ubuntu project root:
  `/home/hj/projects/repair-knowledge-assistant`
- Preferred Python runtime:
  `/home/hj/projects/repair-knowledge-assistant/.venv/bin/python`
- Web app:
  `/home/hj/projects/repair-knowledge-assistant/apps/web-repair/index.html`
- Query API:
  `/home/hj/projects/repair-knowledge-assistant/services/api-query/src/api_query/app.py`
- FC ingest function:
  `/home/hj/projects/repair-knowledge-assistant/services/fc-oss-ingest`
- Parser worker:
  `/home/hj/projects/repair-knowledge-assistant/services/worker-parser`
- Cloud scripts:
  `/home/hj/projects/repair-knowledge-assistant/infra/aliyun`
- WSL PDF runtime check:
  `/home/hj/projects/repair-knowledge-assistant/scripts/check_pdf_runtime.py`

## Codex Access And Model Policy

When working from Codex on this machine, treat Ubuntu / WSL as the primary runtime
environment and run project commands there:

```bash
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

## Unified Deployment Handoff

Verified project-management decision as of 2026-05-29:

- Unified ECS deployment ownership is now intentionally delegated to
  `Claude Code` from the `repair-ai-middle-platform` side.
- The canonical unified deployment document for cross-project ECS/Nginx/systemd
  work is:
  `/home/hj/projects/repair-knowledge-assistant/DEPLOYMENT_MASTER.md`
- `CODEX` remains responsible for `repair-knowledge-assistant` code, retrieval,
  API behavior, web UI, and repair-manual route continuity, but is not the
  overall deployment orchestrator for both projects.

Cross-project deployment rule:

- If a future deployment session needs to touch both
  `repair-knowledge-assistant` and `repair-ai-middle-platform`, direct that
  session to read `DEPLOYMENT_MASTER.md` first.
- Protect current repair public routes during any unified deployment:
  - `repair.xinhangjia.cn`
  - `api.xinhangjia.cn`
  - `/kb/api/`
  - `/manual-viewer/`
  - `/manual-open/`
  - `/manuals/`
  - `/documents/`
  - `/page-images/`

## Current Web And Retrieval State

Public deployment state verified as of 2026-05-28:

- `repair.xinhangjia.cn` is now live behind Nginx and serves the `apps/web-repair`
  frontend from `/var/www/xhj-repair`.
- Public frontend API base is fixed to same-origin reverse proxy:
  `window.REPAIR_API_BASE = "/kb/api"`.
- Public query API health is reachable at:
  `http://repair.xinhangjia.cn/kb/api/health`
  and
  `http://api.xinhangjia.cn/health`
- Current public query API reported:
  - `status: ok`
  - `chunk_count: 21021`
  - chunks path:
    `/opt/repair-knowledge-assistant/data/cloud-search/combined_chunks.jsonl`
- Public/manual proxy routes verified through Nginx:
  - `/kb/api/`
  - `/manual-viewer/`
  - `/manual-open/`
  - `/manuals/`
  - `/documents/`
  - `/page-images/`
- Manual/PDF assets required for whole-manual access are present on ECS under:
  - `/opt/repair-knowledge-assistant/data/web-parse-latest`
  - `/opt/repair-knowledge-assistant/data/registry`
- Frontend cache-hardening changes were applied for the public site:
  - `apps/web-repair/config.js` uses `/kb/api`
  - `apps/web-repair/sw.js` excludes dynamic API/manual routes from cache
  - service-worker cache key was bumped to force stale shell replacement
  - `apps/web-repair/app.js` now triggers service-worker update on load
  - public placeholder text no longer defaults to `127.0.0.1:8080`
- Public result cards now show evidence text directly instead of hiding it in
  collapsed details.
- The manual reading page issue was traced to missing ECS PDF preview/runtime
  dependencies. The following were installed on ECS and verified:
  - `poppler-utils`
  - `fonts-noto-cjk`
  - `fontconfig`
- After installing those packages, public/manual viewer behavior was reverified:
  - `manual-viewer` can render PDF page previews as PNG
  - query API now returns `page_images` for PDF evidence
  - prior warning about missing Chinese PDF render fonts is cleared when the
    browser fetches fresh API results
- Example repaired document that now renders page preview correctly:
  `ssp489_q5混合动力_cn-20260521131604-2ccc1a81.pdf`

Verified as of 2026-05-18:

- The local web flow is now fully usable for iterative testing on:
  `http://127.0.0.1:8000`
- Additional verified local debug entry as of 2026-06-06:
  - repair web frontend: `http://127.0.0.1:8010`
  - local repair API: `http://127.0.0.1:8081`
  - use this alternate pair when `127.0.0.1:8000` is occupied by another local
    project on the user's machine
- Verified browser loop:
  1. upload source file
  2. parse latest task
  3. sync cloud chunks
  4. query evidence
  5. switch task context from the task list
- The web UI now includes:
  - upload / parse / sync / query busy states
  - auto-refreshing task list
  - task summary counts
  - clickable task cards
  - task-context panel showing whether metadata came from latest parse or historical backfill
  - query filters for `system`, `doc_type`, and `dtc`
- Task detail API now exists:
  - `GET /tasks`
  - `GET /tasks/{task_id}`
- Historical parsed tasks without embedded metadata are backfilled from local cached
  registry/manual metadata when possible.

Verified locally on 2026-06-08 for core-entity retrieval hardening:

- The repair-entity synonym registry now also covers `高压互锁` / `HVIL`
  in addition to the earlier `起动型铁电池`, `CAN通信`, `ECU端子图/端子表`,
  and `恒定减速度` query families.
- `services/api-query` regression coverage now proves the core-entity gate:
  - blocks broad-only `高压` overview matches for `高压互锁`
  - keeps exact `高压互锁回路` evidence pages
  - preserves prior `CAN通信` gate behavior and retrieval trace recording
- Local document deletion flow is now available in the query API:
  - `POST /documents/delete`
  - accepts `document_id`
  - removes registry record, local parse artifacts, local per-document search files,
     combined chunk/material indexes, and attempts OSS cleanup for raw/normalized/chunk/
     material-mapping/parse-status objects
- The local web task list now exposes a `删除资料` button for each task card:
  - frontend resolves parsed task detail first
  - delete request prefers `source_uri` to avoid the upload-registry-id vs parser-id mismatch
  - current cache-bust build id: `20260606-document-delete-v14`
- Important implementation note for deletion:
  - upload registry `document_id` and parser output `document_id` are not guaranteed to
     be identical
  - deletion therefore expands by `source_uri` and discovered parse artifacts instead of
     trusting only one id
  normalized documents when available.
- Verified local pipeline change as of 2026-06-06:
  - visual PDF watermark removal is no longer handled online inside this project
  - the attempted in-system cleaned-PDF generation was reverted because it
    damaged page layout and made whole-manual reading unusable
  - current final rule:
    - upload / storage / parse / whole-manual reading all stay on the original PDF
      upload chain
    - retrieval still keeps text-level watermark cleanup during extraction only
    - if a visually cleaned PDF is required, process it offline first and then upload
  - local document/manual open fallback was also verified:
    - when `manual-viewer` or document-library `查看资料` cannot find the PDF in
      local cache, the API now resolves the matching registry record and
      downloads the canonical/manual/original OSS object back into
      `data/web-parse-latest/manual-cache/` before serving the viewer
    - this specifically fixes the local error:
      `{"error":"Manual PDF not found in local cache."}`
      when opening manuals from the deletion/document-library area
- Metadata inference has been strengthened in `infra/aliyun/cloud_parse_worker.py`
  to better detect NEV taxonomy fields, `brand`, `year`, `model`, `system`,
  `dtc`, and improved `doc_type` heuristics.
- The current retrieval layer now accepts structured filters for:
  - `brand`
  - `year`
  - `model`
- Verified local retrieval/API guardrail as of 2026-06-08:
  - the core-entity gate for `起动型铁电池` is now active in the query API
  - broad-only weak matches such as pages that mention generic battery terms but
     not the requested starter-LFP battery entity are filtered out before
     mechanic-facing evidence is returned
  - when this gate blocks all candidate evidence, the API now returns
     `insufficient_evidence`, emits verification issue
     `core_entity_not_found_in_evidence`, and includes a clarification message
     instead of showing unrelated pages
  - retrieval traces now also record:
    - matched `core_entities`
    - pre/post core-entity filter candidate counts
    - whether the core-entity gate blocked all candidates
  - the same guardrail pattern is now locally covered for:
    - `CAN通信`
    - `ECU端子图` / `ECU端子表`
  - `CAN线` was intentionally rejected as a core synonym because it was too broad
    and matched generic line-harness pages
  - `engine`
  - `system`
  - `doc_type`
  - `dtc`

Current vehicle taxonomy state verified as of 2026-05-19:

- The active taxonomy file is `config/taxonomy/nev.cn.json`.
- The taxonomy scope is China domestic new-energy vehicles only:
  `BEV`, `PHEV`, `EREV`, and `FCEV`.
- ICE, diesel, gasoline, and non-plugin HEV vehicles are intentionally out of
  the main taxonomy scope.
- Human-facing taxonomy fields use Chinese names while stable internal keys
  remain English, for example `brand_id`, `series_id`, and `energy_type`.
- Parser taxonomy inference is content-first. Upload path brand folders are
  used for conflict detection, not as the primary classification source.

Current WSL PDF runtime state verified as of 2026-05-19:

- `scripts/check_pdf_runtime.py` now passes in WSL.
- Python PDF modules available: `pypdf`, `reportlab`.
- Poppler commands available: `pdfinfo`, `pdftotext`, `pdftoppm`.
- Real PDF extraction quality still varies by source document:
  - `data/cloud-parse-worker/ea888第二代发动机详解-20260518195936-090e17da.pdf`
    has usable text extraction samples.
  - `data/web-parse-latest/2.0升汽油发动机-cvja-20260518200748-899e3221.pdf`
    currently extracts mostly garbled text and is not a good retrieval-quality
    acceptance sample.

Verified local web-debug issue and fix as of 2026-06-06:

- The upload classification panel ("资料归属声明") can appear empty even when
  `catalog/upload-schema` is healthy if the local frontend bundle is stale or
  the local page is pointing at the wrong API port.
- Real root cause verified on this machine:
  1. `apps/web-repair/app.js` local port inference was wrong for `8010`, so the
     page did not actually call the intended `8081` API.
  2. the local web shell/service-worker cache preserved older frontend bundles,
     which hid the fix until cache-busting asset versions were bumped.
  3. a prior frontend edit had also dropped `loadUploadSchema()` from the local
     page initialization path, which prevented upload schema loading even when
     the API was healthy.
- Verified fix:
  - restore `loadUploadSchema()` during frontend initialization
  - restore local initialization calls for health polling, catalog status, and
    task refresh
  - correct local port inference so `8000 -> 8080` and `8010 -> 8081`
  - bump `apps/web-repair/index.html`, `apps/web-repair/sw.js`, and
    `apps/web-repair/app.js` cache/build versions to force a fresh bundle
- When this symptom reappears, first verify:
  - `http://127.0.0.1:8010/`
  - `http://127.0.0.1:8081/catalog/upload-schema`
  - whether the browser fetched the latest `app.js` / `sw.js` asset versions

## MVP Baseline Locked

Baseline: `mvp-web-baseline-2026-05-24`

As of 2026-05-24, the local web MVP is frozen as the current baseline. Do not
expand scope unless a new issue is P0/P1 for the frozen mechanic loop.

Verified baseline checks:

- `services/api-query` unit tests: `70 / 70`
- web acceptance cases:
  `.venv/bin/python scripts/run_web_acceptance_cases.py --api-base http://127.0.0.1:8080`
  passes `12 / 12`
- manual link checks:
  `.venv/bin/python scripts/check_manual_links.py --api-base http://127.0.0.1:8080`
  passes `14 / 14`
- duplicate upload panel actions:
  `node scripts/check_duplicate_panel_actions.mjs` verifies continue / reuse /
  cancel behavior
- local web loop:
  `scripts/start_local_web_loop.sh` starts API on `127.0.0.1:8080` and web on
  `127.0.0.1:8000`

Locked MVP behaviors:

- Query acceptance set is fixed in
  `data/benchmark/web_repair_acceptance_cases.jsonl`.
- Whole-manual opening uses a stable `/manual-open/...` HTML wrapper before
  direct PDF navigation, with PDF preview, current-page PDF open, and download
  links.
- `/manuals/...` serves PDF as `inline`, supports HTTP `Range`, and keeps
  `?download=1` for attachment download.
- `file://` launches of the web UI redirect to `http://127.0.0.1:8000/` before
  form submission can fall back to local-file navigation.

Post-baseline change rule:

- Accept P0 fixes: upload/query/manual-open main loop broken, accepted evidence
  cannot be retrieved, or existing launch checks fail.
- Accept P1 fixes: result could materially mislead a mechanic.
- Defer UI polish, broad catalog expansion, OCR architecture work, ranking
  tuning beyond the fixed acceptance set, and new feature panels until after
  MVP launch review.

Current PDF/OCR parser state verified as of 2026-05-23:

- WSL OCR runtime is now available:
  - `tesseract 5.5.0`
  - Tesseract languages verified: `chi_sim`, `eng`
  - Python packages verified in `.venv`: `pytesseract`, `pdfplumber`,
    `cryptography`
- `packages/document-parser/document_parser/parser.py` now supports:
  - AES-encrypted PDF fallback without crashing `parse-latest`
  - OCR fallback for PDF pages whose extracted text is empty or extremely short
  - page-level OCR instead of whole-document OCR when possible
  - lower OCR render DPI and small parallelism for faster scanned-PDF parsing
  - page-level OCR cache for repeated parsing of the same PDF pages
- `infra/aliyun/cloud_parse_worker.py` now backfills NEV taxonomy metadata from
  canonical upload paths such as:
  `raw/brand/<brand>/series/<series>/system/<system>/doc_type/<doc_type>/...`
- Verified `AION Y` parse outcomes from the local loop:
  - `1.1.1-如何使用本手册`: `4` pages, `37` chunks
  - `1.1.2-识别信息`: `2` pages, `19` chunks
  - `1.1.3-维修说明`: `6` pages, `2` chunks
  - `1.1.4-警告和注意事项`: `11` pages, `215` chunks
  - `1.1.5-电路故障维修`: `6` pages, `85` chunks
- A previous zero-chunk bug in page-level OCR was caused by an incorrect
  assumption about `pdftoppm` output names (`-1.png` vs `-01.png`). This is now
  fixed and covered by regression tests.
- Query API acceptance is currently green again on the local MVP loop:
  - `scripts/run_web_acceptance_cases.py --api-base http://127.0.0.1:8080`
    now passes `12 / 12`
  - exact repair-code queries such as `C113486` and `B1FCD17` no longer auto-add
    incorrect vehicle-brand filters from accidental catalog alias matches
  - the fix is intentionally narrow in `services/api-query/src/api_query/app.py`:
    exact repair-code queries skip vehicle filter suggestion/override, while
    normal vehicle queries such as `埃安Y 识别信息` still keep vehicle suggestions

Important current limitation:

- Structured filters are now wired through the API and web UI.
- Retrieval quality on the local demo still depends on sample coverage and
  metadata inference quality, but no longer depends on a mixed old/new demo
  dataset state.
- The NEV taxonomy is a stable scaffold and seed catalog, not yet a complete
  MIIT catalog import.
- Automotive exact-entity extraction has started in the chunker. New chunks can
  record `metadata.extracted_entities` for DTCs, terminal IDs, pin IDs,
  connector IDs, fuse IDs, relay IDs, ground points, splice IDs, wire colors,
  wire sizes, ECU IDs, and page codes. The local retriever includes these entity
  values in searchable text and exact-match scoring. Existing cloud chunks must
  be re-parsed or re-synced before they contain this new metadata.
- A lightweight document registry foundation now exists for the precision
  material lookup loop. Uploads can include manual classification fields
  (`brand`, `model`, `year`, `system`, `doc_type`, `version`, `title`), the API
  writes `data/registry/document_registry.jsonl`, classified uploads use a
  canonical raw path when enough fields are present, and query evidence/material
  units can include a `document` summary with an entire-manual link.
- The product direction is retrieval-first and token-conscious. Ordinary
  mechanic lookup should return original source pages, page numbers, and
  whole-manual links without calling Bailian. Bailian should be used only for
  explanation or complex diagnosis after retrieval has selected a small set of
  high-quality evidence pages/chunks.
- WSL Chinese PDF page rendering has been fixed by installing `fonts-noto-cjk`.
  `scripts/check_pdf_runtime.py` now reports a usable CJK render font:
  `Noto Sans CJK SC`. Cached page images under `data/page-images/` were cleared
  so page previews can be regenerated with the correct font.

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
- Local sync from OSS `chunks/` into `data/cloud-search/combined_chunks.jsonl`.

Not finished yet:

- Real vector database integration.
- Bailian answer-generation integration.
- Production browser direct upload with STS.
- Full 100GB batch ingestion.
- OCR-heavy PDF/image/table extraction quality hardening.
- User login, permissions, audit logs, and mobile App.
- Production deployment of the web/API service.

Current known parser limitations after the OCR fix:

- Pure scanned large PDFs are still slower than text PDFs because OCR remains
  the dominant cost.
- The current speed optimization reduces unnecessary OCR, but does not yet show
  page-level progress in the web UI.
- OCR quality still depends on source clarity and may misread tables, warning
  icons, or dense schematic pages.

## Verified Pipeline

The real Aliyun small loop has been verified:

1. Local web/API uploads `.txt` and small `.pdf` files to OSS.
2. OSS trigger watches `raw/` uploads without a hardcoded `.txt` suffix.
3. FC writes ingest reports under:
   `oss://repair-knowledge-dev/reports/ingest-tasks/`
4. Local parser worker reads the latest ingest report, downloads the source file,
   then writes:
   - `normalized/*.json`
   - `chunks/*.jsonl`
   - `reports/parse-status/*.json`
5. Local sync downloads cloud chunks to:
   `data/cloud-search/combined_chunks.jsonl`
6. Local query returns evidence from synced chunks.

Current local API port:

```text
http://127.0.0.1:8080
```

Verified alternate test port:

```text
http://127.0.0.1:8090
```

Current launcher:

- Primary entrypoint: `./scripts/start_cloud_web.sh` from WSL

Current verified local regression state:

```text
python3 -m unittest infra/aliyun/tests/test_cloud_parse_worker.py services/api-query/tests/test_api_query.py services/fc-oss-ingest/tests/test_handler.py -> 25 tests passing
```

Latest verified local dataset state:

```text
2026-05-18 data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl rebuilt from current pipeline
rebuilt_documents: 14
combined_chunks: 34
skipped_sources: 0
```

Latest verified retrieval/filter regression state:

```text
python3 scripts/check_filter_regression.py -> PASS
python3 -m unittest packages/retriever/tests/test_local_retriever.py services/api-query/tests/test_api_query.py -> 15 tests passing
```

Known verified objects:

- Full strict cloud smoke upload:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service-smoke-20260517190735.txt`
- Web upload smoke:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48/upload-smoke-20260517.txt`
- API upload smoke after fixing web upload:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48/api-upload-test.txt`
- PDF upload smoke:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-pdf-smoke.pdf`

Known verified query result:

```text
Question: 2020 BMW B48 oil capacity
Answer/evidence text: Capacity with filter: 5.25 L
verification.status: verified
confidence: 0.9
```

## Latest Verified PDF Small-Loop

```text
2026-05-18 17:08 +0800
upload pdf -> OSS -> FC ingest report -> parse latest -> sync chunks -> query
source_uri: oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-pdf-smoke.pdf
task_id: tsk_repair_knowledge_dev_raw_bmw_2020_b48_b48_pdf_smoke_pdf_e72d48eb6d89e2cd840ba7f39e26e96e
normalized_uri: oss://repair-knowledge-dev/normalized/doc_b48_pdf_smoke.json
chunks_uri: oss://repair-knowledge-dev/chunks/doc_b48_pdf_smoke.jsonl
chunk_count after parse: 1
chunk_count after sync: 17
query trace verification: verified (0.9)
```

## Latest Catalog Architecture State

Verified as of 2026-05-20:

- AGENTS.md is now the first AI-session operating manual.
- docs/project-system/README.md is the durable project navigation layer.
- docs/project-system/rag-architecture-principles.md records mature RAG and
  vector retrieval principles for repair knowledge.
- The catalog architecture was added as a stable foundation:
  - config/catalog/vehicle_catalog.cn.nev.seed.json
  - config/catalog/repair_system_tree.cn.json
  - config/catalog/material_mapping.schema.json
  - config/catalog/query_intent.schema.json
  - packages/catalog/catalog/vehicle_catalog.py
  - packages/catalog/catalog/repair_catalog.py
  - packages/catalog/catalog/material_mapping.py
  - packages/catalog/catalog/query_intent.py
- The CN NEV seed catalog currently contains 48 groups, 67 brands, 179 series,
  and 261 models.
- Current catalog design separates vehicle identity, repair intent, complete
  material-unit mapping, and unified query intent.
- The vehicle catalog layer is now lightly wired into services/api-query and the
  web UI for catalog status and question-to-vehicle matching.
- Repair intent, material mapping persistence, and query_intent are not yet fully
  wired into live query behavior.

Latest verified regression state:

    .venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/chunker/tests/test_repair_chunker.py packages/retriever/tests/test_local_retriever.py packages/verification/tests/test_evidence_verifier.py infra/aliyun/tests/test_cloud_parse_worker.py services/api-query/tests/test_api_query.py services/fc-oss-ingest/tests/test_handler.py

    66 tests OK

Latest relevant commits:

    65d3224 feat(catalog): add unified query intent contract
    3b0cb4b feat(catalog): add repair intent and material mapping contracts
    8224b2e feat(catalog): add cn nev vehicle directory foundation
    0961ed8 fix(retrieval): prefer window system content over vehicle headers
    cce27fe feat(retrieval): improve evidence completeness for repair queries

## Latest Vehicle Catalog API And Web Hookup State

Verified as of 2026-05-20:

- `services/api-query` now exposes:
  - `GET /catalog/vehicles`
  - `POST /catalog/vehicles/match`
- `GET /catalog/vehicles` returns CN NEV catalog scope and counts:
  48 groups, 67 brands, 179 series, and 261 models.
- `POST /catalog/vehicles/match` matches query text against the vehicle catalog
  and returns `vehicle_intent` plus `suggested_filters`.
- `apps/web-repair` now shows a "新能源车型目录" panel and a "识别车型"
  button that can call the match endpoint and backfill brand/model fields.
- This is a low-risk web-test hook only. It does not yet change retrieval ranking,
  material mapping persistence, or query_intent behavior.

Latest verified regression state:

    .venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py services/api-query/tests/test_api_query.py

    23 tests OK

    .venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/catalog/tests/test_material_mapping_builder.py packages/retriever/tests/test_local_retriever.py services/api-query/tests/test_api_query.py

    46 tests OK

## Latest Query Intent API Trace State

Verified as of 2026-05-20:

- `services/api-query` now parses `query_intent` during `POST /query`.
- Query responses include `query_intent` with vehicle intent, repair intent,
  residual query, and confidence.
- Retrieval traces now receive the same parsed `query_intent` instead of an
  empty object.
- Query responses now include `suggested_filters` derived from parsed intent.
- The web UI shows intent suggestions after query and lets the user apply them
  manually to brand/model/system fields.
- This is intentionally user-controlled. Parsed intent suggestions do not
  silently rewrite filters or change retrieval ranking.

Latest verified regression state:

    .venv/bin/python -m unittest packages/catalog/tests/test_query_intent.py packages/observability/tests/test_retrieval_trace.py services/api-query/tests/test_api_query.py

    25 tests OK

    .venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/catalog/tests/test_material_mapping_builder.py packages/observability/tests/test_retrieval_trace.py packages/retriever/tests/test_local_retriever.py services/api-query/tests/test_api_query.py

    50 tests OK

## Latest Evaluation And Trace Contract State

Verified as of 2026-05-20:

- Added benchmark/failure-case schema: config/eval/benchmark_case.schema.json.
- Added web repair acceptance benchmark cases: data/benchmark/web_repair_acceptance_cases.jsonl.
- Added benchmark case loader/validator: packages/eval/eval_case.py.
- Added richer retrieval trace schema: config/observability/retrieval_trace.schema.json.
- Updated retrieval traces to include query_intent, retrieval.candidate_counts, rerank reasons, material_unit_id, and material_units.
- Current real-query regression cases include:
  - 2018年比亚迪秦防盗系统ECU端子图
  - 秦行李箱盖调整
  - 比亚迪秦窗控系统

Latest verified regression state:

    .venv/bin/python -m unittest packages/eval/tests/test_eval_cases.py packages/observability/tests/test_retrieval_trace.py packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/chunker/tests/test_repair_chunker.py packages/retriever/tests/test_local_retriever.py packages/verification/tests/test_evidence_verifier.py infra/aliyun/tests/test_cloud_parse_worker.py services/api-query/tests/test_api_query.py services/fc-oss-ingest/tests/test_handler.py

    68 tests OK

## Latest Material Mapping Generation State

Verified as of 2026-05-20:

- Added conservative material mapping generator:
  `packages/catalog/catalog/material_mapping_builder.py`.
- The generator builds complete material-unit mappings from parser/chunker
  chunks and validates each output against `material_mapping.py`.
- It supports explicit query intent plus catalog-assisted chunk text inference:
  vehicle refs come from the vehicle catalog, repair refs come from the repair
  system tree, and chunk body text can fill a more specific subsystem.
- Cross-page chunks with `metadata.content_unit.unit_type` are marked as
  `completeness.page_grouping = cross_page_unit`.
- `page_image_base_uri` creates one `page_image_uri` per source page so web
  output can include complete text plus page images.
- Covered regression examples:
  - 2018年比亚迪秦防盗系统ECU端子图 -> pages 11-12 as one cross-page unit.
  - 秦行李箱盖调整 -> page 15 as a single-page unit.
  - 比亚迪秦窗控系统 -> catalog refs can be inferred from chunk text.
- Parser worker persistence is now wired:
  - local file: `{document_id}.material-mappings.jsonl`
  - OSS URI: `oss://<bucket>/material-mappings/{document_id}.jsonl`
  - parse status field: `material_mappings_uri`
  - parse status count: `material_mapping_count`
- Cloud search sync now downloads `oss://<bucket>/material-mappings/` into
  `data/cloud-search/material-mappings/` and writes
  `data/cloud-search/combined_material_mappings.jsonl`.
- `services/api-query` loads `combined_material_mappings.jsonl`, attaches
  `material_unit_id` and `material_unit` summaries to matching evidence by
  `chunk_id`, and includes `material_units` in query responses and traces.
- The web UI now renders `material_units` as complete material-unit cards above
  individual evidence chunks, including page range, repair refs, vehicle refs,
  completeness, and content refs.

Latest verified regression state:

    .venv/bin/python -m unittest packages/eval/tests/test_eval_cases.py packages/observability/tests/test_retrieval_trace.py packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/catalog/tests/test_material_mapping_builder.py packages/chunker/tests/test_repair_chunker.py packages/retriever/tests/test_local_retriever.py packages/verification/tests/test_evidence_verifier.py infra/aliyun/tests/test_cloud_parse_worker.py services/api-query/tests/test_api_query.py services/fc-oss-ingest/tests/test_handler.py

    83 tests OK

Latest web check:

    node --check apps/web-repair/app.js

    OK

## Latest File-First Project Structure State

Verified as of 2026-05-20:

- The repository now has a clearer left-sidebar/project-file navigation layer.
- Root entry files:
  - `AGENTS.md`: first AI/Codex session operating manual.
  - `PROJECT_HANDOFF.md`: durable verified project memory.
  - `NEXT_STEPS.md`: immediate task queue.
  - `README.md`: human-facing project overview and repository map.
- Documentation entry folders now exist:
  - `docs/architecture/README.md`
  - `docs/catalog/README.md`
  - `docs/retrieval/README.md`
  - `docs/acceptance/README.md`
  - `docs/operations/README.md`
- Navigation anchor folders now exist:
  - `src/README.md`: explains that real source remains in `apps/`,
    `services/`, `packages/`, and `infra/`.
  - `tests/README.md`: points to package/service test locations and the
    current regression command.
  - `reports/README.md`: defines what durable reports belong in Git.
- No source files were moved. This was intentionally an index/navigation
  architecture change to avoid breaking imports or historical paths.

## Aliyun Mobile Web Test State

Verified as of 2026-05-24:

- Fast launch direction remains phone-adapted web/PWA first; WeChat mini-program
  and native app are deferred.
- Test FC function:
  `web-query-test` under service `repair-knowledge` in `cn-beijing`.
- FC public trigger URL:
  `https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run`
- FC `/health` returns 200 with `chunk_count = 21021`.
- Core cloud query smoke is functional but slow on FC:
  - `C113486`: verified evidence, about 23 seconds
  - `B1FCD17`: verified evidence, about 23 seconds
  - `AION Y`: verified evidence, about 24 seconds
- Default FC trigger URLs add `Content-Disposition: attachment`; this makes
  them unsuitable as the final WeChat page entrance without a custom domain.
- A separate OSS test bucket exists for frontend-only files:
  `repair-knowledge-web-test`.
- Account policy currently blocks public object ACL changes, so unsigned OSS
  object URLs can return 403 even for frontend test files.
- The repo now includes a formal public-entry runbook at:
  `docs/operations/wechat-public-entry.md`
  and `scripts/deploy_web_static_oss.sh` no longer attempts to switch bucket ACL
  to `public-read`; the intended path is custom domain/CDN in front of the
  frontend-only bucket.
- Temporary WeChat/mobile testing uses a single-file standalone HTML uploaded to:
  `oss://repair-knowledge-web-test/standalone/index.html`
  and opened through a time-limited OSS signed URL.
- Do not make `repair-knowledge-dev` public. It remains the private raw-data and
  deployment bucket.
- A lightweight WeChat mini-program shell now exists at:
  `apps/wechat-mini-repair/`
  It is query-only for mechanics: question input, result list, page-image
  preview, and share-back entry. It intentionally does not include upload,
  parse, sync, task management, or duplicate-handling flows.
- The API now exposes lightweight mini-program endpoints:
  `GET /mini/health` and `POST /mini/query`.
- `apps/wechat-mini-repair/project.config.json.example` and
  `apps/wechat-mini-repair/README.md` now document WeChat DevTools import and
  first real-device validation steps.
