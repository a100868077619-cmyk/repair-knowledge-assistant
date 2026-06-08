# Next Steps

## Session Startup Routine

1. Confirm the active project root: /home/hj/projects/repair-knowledge-assistant.
2. Read durable project memory first:
   - AGENTS.md
   - PROJECT_HANDOFF.md
   - NEXT_STEPS.md
   - docs/project-system/README.md
   - docs/codex-workflow.md
3. Run main project commands in Ubuntu / WSL.
4. Keep the implementation inside the current task boundary.
5. Run relevant tests or local checks.
6. Update durable memory only with verified facts.

## Current Priority

The project should stay file-memory-first. Chat context is not reliable enough to
carry architecture or acceptance state. Use committed files as the source of
truth.

Current public ECS deployment priority verified as of 2026-05-28:

- The public Aliyun ECS deployment is now usable for demo/testing on:
  - `http://repair.xinhangjia.cn`
  - `http://api.xinhangjia.cn/health`
- Recently fixed public blockers:
  - stale service-worker/frontend cache serving old API base
  - public frontend still showing `127.0.0.1:8080` placeholder text
  - `manual-viewer` opening but failing to render page preview
  - public query result cards incorrectly warning about missing Chinese PDF fonts
- Verified ECS runtime packages now required for public manual preview:
  - `poppler-utils`
  - `fonts-noto-cjk`
  - `fontconfig`
- Before changing public manual behavior again, first re-check:
  - `http://repair.xinhangjia.cn/kb/api/health`
  - one real PDF result on `repair.xinhangjia.cn`
  - whether API evidence returns `page_images` and no `page_image_notice`

Recommended next public-web order:

1. Keep the current `repair.xinhangjia.cn` public loop stable; do not regress
   cache busting, `/kb/api` proxying, or manual preview.
2. The short ECS/Nginx/static/API runbook now exists at
   `docs/operations/ecs-nginx-repair-web-runbook.md`; keep it aligned with
   real ECS behavior.
3. If the user wants the other project online beyond static admin pages, plan
   the backend/runtime needs through `DEPLOYMENT_MASTER.md`, which is now the
   canonical unified-deployment handoff for Claude Code as overall owner.
4. Move public site to HTTPS when the user is ready with备案/证书 workflow.

Unified deployment coordination note:

- `Claude Code` is now the intended overall owner for cross-project ECS
  deployment and Nginx orchestration.
- `CODEX` should keep `repair-knowledge-assistant` deployment facts, routes,
  runbooks, and API behavior documented clearly so Claude can execute the
  unified deployment without relying on chat reconstruction.
- Before any unified deployment cutover, Claude should first preserve the
  currently working repair routes and verify:
  - `http://repair.xinhangjia.cn/kb/api/health`
  - `http://api.xinhangjia.cn/health`
  - one real PDF/manual result on `repair.xinhangjia.cn`

Current Aliyun mobile-web test priority:

- Use the temporary single-file signed OSS URL for immediate WeChat/mobile
  testing.
- Before sharing a new test link, rebuild and upload:
  `node scripts/build_web_standalone.mjs`
  then upload `data/deploy/web-repair-standalone/index.html` to
  `oss://repair-knowledge-web-test/standalone/index.html` and sign it with
  `aliyun oss sign`.
- Do not use the FC default URL as the final page entrance because FC adds
  `Content-Disposition: attachment`.
- Do not make `repair-knowledge-dev` public.
- The chosen durable public-entry path is now:
  custom domain/CDN in front of the frontend-only bucket
  `repair-knowledge-web-test`; keep FC as the API backend and do not relax the
  private policy on `repair-knowledge-dev`.
- Use `docs/operations/wechat-public-entry.md` as the runbook for this formal
  WeChat/mobile entrance.
- The lightweight mechanic mini-program shell is now under
  `apps/wechat-mini-repair/`. Next mini-program work should stay query-only and
  focus on real-device validation, result-shape slimming, and mobile response
  speed before adding any new operator/admin behavior.
- The current mini-program-ready API path is `/mini/health` and `/mini/query`.
  Next mini-program proof should happen in WeChat DevTools plus one real-device
  smoke run after request-domain allowlist setup.
- Cloud query works but is slow on FC, about 23 seconds for each core smoke
  query. Optimize cloud query performance before calling this production-ready.

MVP scope is now locked as baseline `mvp-web-baseline-2026-05-24` around the
smallest launchable mechanic loop. Use `docs/acceptance/mvp-launch-checklist.md`
as the primary acceptance gate before taking on new feature work.

Current baseline rule:

- Do not expand scope or refactor architecture during MVP hardening.
- Only accept P0/P1 fixes against the frozen web loop.
- Before and after any baseline patch, run the narrow relevant test plus the
  affected acceptance script.
- Preserve the current verified checks unless a new failure case proves a change
  is needed:
  - `services/api-query` unit tests: `70 / 70`
  - web acceptance cases: `12 / 12`
  - manual link checks: `14 / 14`
  - duplicate panel action script: continue / reuse / cancel

Current architecture focus before API hookup:

1. Keep AGENTS.md, README.md, and docs/project-system/ as the project operating system.
2. Keep the left-sidebar project folders as navigation anchors; do not move source into src/ without a migration plan.
3. Benchmark/failure-case schema is now in place; keep adding real cases when web acceptance finds issues.
4. Material mappings now sync into the local search dataset and API/web query results include material-unit ids and summaries.
5. Web results should be page-first for mechanics: original page preview,
   source/manual title, page number, and whole-manual link first; internal
   material-unit ids and OSS page-image paths should remain hidden or folded
   away from normal users.
6. Query intent now suggests filters in API/web without silently changing user filters; next browser proof should cover vehicle suggestions plus material-unit evidence.
7. Troubleshooting quick-reference now exists at docs/operations/troubleshooting.md; keep adding real WSL/PDF/editor failures as they are verified.
8. Security and AI code-review guardrails now exist at docs/security/README.md; keep dependency, secret, injection, and fallback checks there.
9. Add a simple Mermaid data-flow diagram under docs/project-system/ that shows the current small loop from PDF upload to ingest, parse, chunk, sync/search, and evidence query.
10. Continue the exact-entity retrieval foundation. The first extractor now records automotive identifiers such as DTCs, terminal IDs, connector IDs, fuse IDs, relay IDs, ground points, wire colors, wire sizes, ECU IDs, and page codes in chunk metadata; next build a persisted entity index and add real failure cases from web testing.
11. Continue the precision material lookup loop, but do not reopen already-fixed
    exact-code vehicle-filter regressions unless a new failing benchmark proves
    it. `C113486` and `B1FCD17` are currently green in the local acceptance run.
12. Keep the Bailian/token policy explicit: ordinary lookup does not call
    Bailian; explanation mode calls Bailian only with selected evidence;
    complex diagnosis can use multi-step retrieval plus Bailian as a higher-cost
    mode.
13. Add the core-entity retrieval gate. The current failure case is
    `起动型铁电池`, where weak matches such as only `电池`, `秦`, or
    `混合动力` can return unrelated pages. Build a component/entity synonym
    registry for battery terms first (`起动型铁电池`, `启动型铁电池`,
    `磷酸铁锂起动电池`, `12V电池`, `低压蓄电池`, `辅助蓄电池`,
    `高压蓄电池`, `动力电池`) and require a core-entity hit before showing
    mechanic-facing evidence.
    Verified on 2026-06-08:
    local API regression now blocks broad-only weak matches for
    `起动型铁电池` and returns `insufficient_evidence` plus clarification when
    no core-entity evidence remains. Next expand this pattern to more component
    families and real browser benchmarks.
    Expanded locally on 2026-06-08:
    the same core-entity gate now has regression coverage for `CAN通信` and
    `ECU端子图/ECU端子表`; next focus should move to browser-visible benchmark
    proof and additional repair entities instead of widening weak synonyms.
    Expanded again locally on 2026-06-08:
    `高压互锁` / `HVIL` now has the same gate coverage, blocking broad-only
    high-voltage overview matches while keeping exact `高压互锁回路` evidence.
    Next priority remains browser-visible benchmark proof on the locked MVP
    loop, not broader synonym expansion.
14. Stop expanding non-MVP catalog breadth unless it directly improves a launch
    checklist item in `docs/acceptance/mvp-launch-checklist.md`.
15. The next development cycles should prioritize only P0/P1 stabilization:
    - rerun browser smoke proof on the locked baseline
    - fix only reproducible launch-blocking whole-manual/open/query/upload issues
    - record any accepted failure as a benchmark or troubleshooting note
    - for local browser debugging, remember that this machine may need
      `8010/8081` instead of `8000/8080`; if "资料归属声明" is empty, verify
      `catalog/upload-schema`, local API port inference, and frontend cache
      versions before debugging catalog data itself
    - if document deletion is extended to the frontend, keep the backend contract on
      `POST /documents/delete` and do not regress the current full-chain local cleanup
      behavior: registry + parse artifacts + per-document search files + combined indexes
    - current local web already has task-card delete entry; if deletion UX is refined
      later, preserve the `source_uri`-first delete request path because task id and
      upload registry id are not a safe 1:1 mapping
    - visual PDF watermark removal has been explicitly moved out of system scope:
      handle it offline before upload, do not rebuild a cleaned reading PDF inside
      this project unless a new verified pipeline can preserve page fidelity
    - current PDF rule:
      - upload / parse / viewer / manual-open use the original uploaded PDF
      - retrieval-only text extraction may still apply watermark text cleanup
    - if `查看资料` from the document deletion/library area reports
      `Manual PDF not found in local cache`, first verify the local fallback path:
      registry lookup by `source_file` -> canonical/manual/original OSS URI ->
      download into `data/web-parse-latest/manual-cache/` -> reopen viewer
      before assuming the document record itself is broken
16. The `AION Y` upload/parse loop is now producing chunks for multiple scanned
   manuals after canonical-path taxonomy backfill plus OCR fallback, and the
    local acceptance run is green after sync. If parse work continues inside MVP,
    prefer progress/status UX and operator feedback before broader OCR
    architecture work.

## Catalog Architecture Follow-Up

Recent architecture work added:

- CN NEV vehicle catalog seed
- repair system tree
- material mapping contract
- unified query intent contract
- project-system navigation docs

Real query cases that should become benchmarks/failure cases:

- 2018年比亚迪秦防盗系统ECU端子图
- 秦行李箱盖调整
- 比亚迪秦窗控系统
- 窗控系统故障症状表
- HAC-EPB 故障码 C113486
- 起动型铁电池

## WSL PDF Runtime Command

Before accepting the next real PDF, run:

    .venv/bin/python scripts/check_pdf_runtime.py

If it reports missing dependencies, install the WSL PDF runtime with:

    sudo apt-get update
    sudo apt-get install -y poppler-utils fonts-noto-cjk
    .venv/bin/python -m pip install pypdf reportlab
    fc-cache -fv

Near-term documentation follow-up:

- keep docs/operations/troubleshooting.md current for common WSL/PDF failures:
  missing poppler tools, missing Python PDF packages, garbled extraction, path
  confusion between Windows and WSL, editor opening the wrong file, and
  encoding/font issues
- keep fixes short and command-first so a new operator can recover quickly

Optional but useful onboarding improvement:

- add a Mermaid architecture/data-flow diagram showing:
  web upload -> OSS ingest task -> parser worker -> normalized output ->
  chunk JSONL -> local/cloud search sync -> query/evidence response

## Closed-Loop Target

Do not start 100GB ingestion yet. The next concrete web proof point remains:

- upload a real PDF from the web UI
- see a new ingest task appear
- parse the latest task successfully
- sync cloud chunks into data/cloud-search/combined_chunks.jsonl
- query synced evidence from the same running web loop
- verify complete text plus page-image evidence when the material spans pages

Choose PDFs with clean extractable text for retrieval-quality acceptance. Avoid
using garbled extraction samples as acceptance proof.

Verified exception as of 2026-05-23:

- A subset of scanned `AION Y` manuals can now be used in the local MVP loop
  because OCR fallback is wired in and has produced non-zero chunk outputs.
- Continue to treat OCR-heavy documents as higher-risk than clean text PDFs when
  judging launch readiness.

## Regression Command

Use this before committing catalog/retrieval architecture changes:

    .venv/bin/python -m unittest packages/eval/tests/test_eval_cases.py packages/observability/tests/test_retrieval_trace.py packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/catalog/tests/test_material_mapping_builder.py packages/chunker/tests/test_repair_chunker.py packages/retriever/tests/test_local_retriever.py packages/verification/tests/test_evidence_verifier.py infra/aliyun/tests/test_cloud_parse_worker.py services/api-query/tests/test_api_query.py services/fc-oss-ingest/tests/test_handler.py
