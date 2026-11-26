# Original-index integrity verification — 2026-10-18

## Scope and baseline

Authoritative checkout: `/home/hj/projects/repair-knowledge-assistant`.
Startup HEAD: `8bb95e6`. Startup documents, architecture/truth policy, recent
local Git history, relevant source/tests and the existing diff were inspected.
Existing uncommitted work was preserved. No remote Git, deployment/resource
changes, third-party login or collection were performed. The first broader
test run unexpectedly exercised live cloud helpers; the incident and correction
are recorded below.

The latest explicit knowledge-side follow-up in NEXT_STEPS was to keep
technical-card states honest when an index or service fails. This patch changes
only the raw-document index loader and its regression coverage, plus session
memory. It does not change ranking, vehicle scope or the card response schema.

## Reproduced failure

- Trigger: query originals or build a scoped technical card with the raw index
  absent. Before the patch, `_load_raw_docs_index()` returned `[]`; the card
  reported `missing` even though the search could not run.
- Damaged JSON raised `ValueError`, which the direct-search endpoint classified
  as bad user input (400), obscuring a server-side data fault.
- Cache keyed only by floating-point mtime could return rows from another index
  path with the same timestamp. A malformed object such as `{}` could also pass
  loading and produce a false no-match.
- Expected behavior: report index faults explicitly, keep valid no-match
  behavior, retain independent cited evidence, and recover after index repair.

## Implemented behavior

`RawDocsIndexError` distinguishes unavailable/unreadable/non-UTF-8 indexes and
invalid records from query validation errors. Records are checked for required
source identity/title, valid original keys, string metadata and chapter lists.
No damaged rows are skipped; no partly parsed or previously cached data is
returned on reload failure. A real empty JSONL remains valid.

The cache key includes resolved path, nanosecond mtime/ctime and file size.
Direct search returns 500 for index faults; invalid scope remains 400.
Technical-card assembly reuses its existing section error handling: originals
become `error`; independently available cited evidence remains visible and the
card becomes `partial`. When neither section is usable and the index failed,
the card becomes `error`.

## Automated checks

The pre-change relevant baseline passed 36 tests. New regressions reproduced
the missing-index, malformed-record and cache-identity defects before the fix.
Focused coverage after the fix includes cold/warm index loss, read permission,
encoding, invalid JSON/record/key, cache reuse/invalidation, empty indexes,
repair recovery, HTTP 500 versus 400, vehicle scope and preserved citations.

Focused command (44 tests passed):

```bash
.venv/bin/python -m unittest \
  services/api-query/tests/test_raw_docs.py \
  services/api-query/tests/test_technical_card.py \
  services/api-query/tests/test_selected_vehicle_scope.py \
  services/api-query/tests/test_catalog_cache.py
```

Frontend node tests: 5/5 passed. `npm --prefix apps/client-web run build` passed.
No frontend source changes were required for the existing error display.

Broader regression suite (the verification run additionally guarded real
Aliyun/OSS and parser-worker subprocesses):

Final result: **248/248 passed**, 54.265 seconds, zero unexpected real cloud
commands. `git diff --check` passed. The protected file hashes were checked
again after regression and remained unchanged.

```bash
.venv/bin/python -m unittest \
  packages/catalog/tests/test_vehicle_catalog.py \
  packages/catalog/tests/test_repair_catalog.py \
  packages/catalog/tests/test_query_intent.py \
  packages/catalog/tests/test_material_mapping_builder.py \
  packages/chunker/tests/test_repair_chunker.py \
  packages/retriever/tests/test_local_retriever.py \
  packages/verification/tests/test_evidence_verifier.py \
  packages/eval/tests/test_eval_cases.py \
  packages/observability/tests/test_retrieval_trace.py \
  infra/aliyun/tests/test_cloud_parse_worker.py \
  services/api-query/tests/test_api_query.py \
  services/api-query/tests/test_full_scope_catalog.py \
  services/api-query/tests/test_catalog_tree.py \
  services/api-query/tests/test_manual_outline.py \
  services/api-query/tests/test_raw_docs.py \
  services/api-query/tests/test_selected_vehicle_scope.py \
  services/api-query/tests/test_catalog_cache.py \
  services/api-query/tests/test_technical_card.py \
  services/fc-oss-ingest/tests/test_handler.py
```

## Existing test isolation defect and correction

The initial broader run was interrupted and is not acceptance proof. Existing
`test_sync_endpoint_exists`, `test_parse_latest_endpoint_exists` and
`test_tasks_endpoint_exists` sent real operations to the API and accepted either
200 or 500. They had no mocks for OSS or the parsing worker.

Observed local effects: chunk/mapping cache downloads under
`data/local-pipeline-demo/`, plus `task-report.json` and an HTML under
`data/web-parse-latest/`. The parser rejects HTML before generating or uploading
normalized/chunk/status outputs; no such new local outputs were present. The
demo's combined chunk/material files retained their October 9 mtimes, and the
four protected files below still had the same hashes after the interruption.
Downloaded cache files were retained; the generated OSS CLI report directory
was moved to a temporary location outside the checkout.

The three endpoint tests now mock their cloud/worker boundaries, assert exact
200/500 behavior and successful payloads, and verify the helper calls. Their
targeted run passed 3/3. This is necessary test isolation, not a change to
production operations. Subsequent broad verification uses an additional
subprocess guard against unexpected real Aliyun/OSS or parser-worker commands.
The first guarded run identified five more existing attempts to download
fictional PDFs (two deletion tests and three entity-query tests). Those tests
now explicitly model unavailable source downloads; their targeted run passed
5/5. These were test-isolation failures, not failures in the index patch.

## Real local HTTP verification

Started an isolated `ThreadingHTTPServer` on an ephemeral loopback port using
the current combined index; shut it down after the requests. Traces went to a
temporary directory. The test did not reuse or change existing service processes.

| Check | Result |
|---|---|
| Health | 23,565 loaded chunks |
| Complete original index | 307 records pass validation |
| AION Y / repair_manual / 识别信息 | ready; strict 埃安 + AION Y + repair_manual filters |
| Y evidence | two items from `1.1.2-识别信息--20260522205616-f48b2856.pdf`, pages 1 and 2, original source URIs retained |
| Y page-image requests | both HTTP 200, PNG signatures valid; 1,014,208 and 785,070 bytes |
| Y matching originals | five historical PDFs under the valid 埃安/y source path |
| AION V / repair_manual | evidence missing; originals ready, 197 indexed; partial card |

The index includes both `aion/aion-y` (75 originals) and historical `埃安/y`
paths. Both refer to AION Y; assertions account for these existing aliases.
No evidence was substituted from another vehicle.

SHA-256 checks before/after the successful HTTP run were identical:

| Protected file | SHA-256 |
|---|---|
| `data/raw-docs/index.jsonl` | `302f4d9c3ecb598962be14d8cab1e2f4021be4d9cfbcaa99684efd03e9a2cba0` |
| `data/cloud-search/combined_chunks.jsonl` | `b1002df20baaf4513bfa5c6979de857bdade940cc340b28a2f39b895b15c88fe` |
| `config/catalog/vehicle_catalog.cn.full.seed.json` | `d9497475125367374559c1a638815bb7c5049a48316d526ad295eba3ba2b5cbe` |
| `config/catalog/vehicle_catalog.cn.nev.seed.json` | `245d687fafe188d1380dc2ccf96c86f99a9f48277f7af15dd7d8010ee26ab92c` |

## Limits and next step

- This proves local loader/HTTP behavior and real cached PDF page retrieval;
  it is not a new browser acceptance run or a public deployment health check.
- Originals were indexed/listed, not downloaded or parsed. `oss_fetch` still
  indicates tool availability, not verified remote authorization; OSS permission
  failures at actual open time are outside this patch.
- Next bounded check: browser failure/recovery display alongside reader and
  whole-manual entry, keeping source provenance and vehicle scope visible.
- AION V parsing, full ingestion, tenant/auth/workorder changes and parent
  product deployment were not started.
