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
- For a durable public URL, next choose one:
  custom domain/CDN in front of FC/OSS, or adjust Aliyun public-access-control
  policy for the frontend-only bucket.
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
14. Stop expanding non-MVP catalog breadth unless it directly improves a launch
    checklist item in `docs/acceptance/mvp-launch-checklist.md`.
15. The next development cycles should prioritize only P0/P1 stabilization:
    - rerun browser smoke proof on the locked baseline
    - fix only reproducible launch-blocking whole-manual/open/query/upload issues
    - record any accepted failure as a benchmark or troubleshooting note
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
