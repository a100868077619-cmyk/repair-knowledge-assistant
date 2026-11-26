# MVP Launch Checklist

This file freezes the smallest launchable scope for the current mechanic-facing
web MVP. Use it to control scope, token cost, and acceptance. If a change does
not improve one of the checklist items below, it is not MVP work.

## MVP Goal

A mechanic can use the web page to:

1. upload a repair document
2. classify it with basic metadata
3. parse and sync it into searchable chunks
4. search with natural mechanic wording
5. open the original evidence page or the whole manual
6. get precise results or a clear "not found" outcome

The MVP is retrieval-first. Ordinary lookup must not depend on Bailian.

## Frozen Scope

Included in MVP:

- web upload to OSS
- upload classification fields needed for retrieval
- parse latest task
- sync cloud chunks into local search
- evidence-first query results
- whole-manual opening
- a fixed acceptance query set

Excluded from MVP:

- full-brand/full-model catalog completion
- production auth/permissions
- app client
- broad UI beautification
- full 100GB ingestion
- default Bailian explanation mode
- large-scale taxonomy redesign not required for launch

## Launch Gates

The MVP is launch-ready only when all sections below pass.

### Local Environment Preflight After WSL Migration

Before running these product gates on this machine, follow
[local WSL environment gates](../operations/local-wsl-environment.md):

- verify `pwd` and `git rev-parse --show-toplevel` both identify
  `/home/hj/projects/repair-knowledge-assistant`; record and preserve Git changes
- use the explicit Windows WSL `--cd` / `--exec bash -lc` entry point
- check `.venv/bin/python`, PDF readiness, listeners, and actual service connections
- check Docker CLI and daemon separately if using containers; migration alone is
  not proof of installation or startup
- validate HTTP status, API health/dataset, web assets, and query behavior after startup
- run applicable regression/build checks and `git diff --check`; record failures

Ubuntu's runtime disk is `D:\WSL\Ubuntu\ext4.vhdx`; Linux paths and existing
port choices remain unchanged. `D:\WSL\Backups` is backup-only. This preflight
does not replace the product acceptance gates below or authorize cloud changes.

### 1. Upload And Classification

Status: `partial`

Must pass:

- web upload succeeds for supported TXT/PDF files
- upload page shows stable metadata fields:
  - 品牌来源
  - 品牌
  - 车型家族
  - 车系
  - 年份
  - 系统
  - 文档类型
  - 版本
  - 手册标题
- upload destination preview matches backend object-key logic
- duplicate warning appears reliably for repeated uploads
- user can choose:
  - 继续上传新版本
  - 复用已有资料
  - 取消

Current state:

- implemented in current local web/API loop
- document type list was expanded
- local catalog precedence was fixed to avoid stale cached schema in local dev
- duplicate reminder API/script checks are passing
- duplicate panel action logic for `继续上传新版本 / 复用已有资料 / 取消` is covered by local regression checks

Remaining risk:

- browser refresh/cache can hide latest dropdown changes
- duplicate detection still needs repeated browser verification against real data before this gate is treated as fully closed

### 2. Parse And Chunk Stability

Status: `partial`

Must pass:

- latest ingest task can be parsed from the web flow
- parse produces chunk output without manual patching
- Chinese PDF page rendering is readable in WSL
- sync reloads current chunks into API search

Current state:

- local loop exists and has been verified before
- WSL Chinese font issue was fixed with `fonts-noto-cjk`
- `AION Y` scanned manuals now parse with non-zero chunk output through OCR fallback
- canonical upload-path taxonomy backfill is working for `raw/brand/.../series/.../system/.../doc_type/...`
- verified recent parse outputs:
  - `1.1.1-如何使用本手册`: `37` chunks
  - `1.1.2-识别信息`: `19` chunks
  - `1.1.4-警告和注意事项`: `215` chunks
  - `1.1.5-电路故障维修`: `85` chunks

Remaining risk:

- parser quality still varies by PDF source quality
- OCR-heavy PDFs are much slower than clean text PDFs
- OCR-heavy or garbled PDFs should not be treated as the primary launch acceptance sample set

### 3. Query Precision

Status: `pass`

Must pass:

- brand/year/system filters do not obviously cross-mix unrelated materials
- exact entities such as DTCs can hit source-backed results
- common mechanic fuzzy queries can hit the right material when evidence exists
- if precision is insufficient, the system prefers "未找到精准资料" over wrong pages

Priority query classes:

- 故障码
- 部件名
- 系统名
- 车型 + 年份 + 系统
- 缩写、少字母、模糊输入

Known risk themes:

- mixed-brand leakage
- weak term hits outranking true core entities
- fuzzy code queries returning unrelated pages

Verified current state:

- exact repair-code regressions `C113486` and `B1FCD17` are passing again
- partial short-code query `D17` returns clarification instead of wrong evidence
- `起动型铁电池`, `秦防盗CAN通信`, `2018年比亚迪秦防盗系统ECU端子图`,
  `比亚迪秦窗控系统`, and `AION Y` query cases are passing in the local acceptance run
- current acceptance command:
  - `.venv/bin/python scripts/run_web_acceptance_cases.py --api-base http://127.0.0.1:8080`
  - result: `12 / 12`

Residual risk:

- `比亚迪秦窗控系统` still returns required evidence pages but ranking is not yet ideal
- fuzzy mechanic wording beyond the fixed acceptance set should still be treated as a monitored launch risk

### 4. Result Presentation

Status: `partial`

Must pass:

- result section title uses mechanic-facing wording: `查询结果`
- if there are no materials, do not render noisy placeholder evidence blocks
- page results show source title and page context clearly
- whole-manual link is visible when backing manual exists
- left-click whole-manual opening works reliably

Current state:

- result area has been renamed to `查询结果`
- whole-manual support exists in API/web flow
- result cards render page preview images, source/manual metadata, and evidence text summary
- local HTTP checks confirm:
  - `/manual-viewer/...` returns `200 text/html`
  - `/manuals/...` returns `200 application/pdf`
- verified on current local loop for:
  - `C113486`
  - `B1FCD17`
  - `埃安Y 识别信息`

Remaining risk:

- browser click proof is still missing in this session because the in-app browser automation environment was unavailable
- local manual cache/source resolution is passing by API/HTTP proof, but not yet by repeatable browser-click proof

### 5. Acceptance Dataset

Status: `pass`

Must pass:

- maintain a fixed set of real mechanic queries for regression
- every retrieval fix should be checked against this set
- new failure cases should be added before broad retrieval changes

Minimum acceptance set should cover:

- `C113486`
- `B1FCD17`
- `D17`
- `起动型铁电池`
- `秦防盗CAN通信`
- `混合动力 11年奥迪`
- `2018年比亚迪秦防盗系统ECU端子图`
- `比亚迪秦窗控系统`
- `埃安Y 识别信息`
- `埃安Y 警告和注意事项`
- `埃安Y 电路故障维修`

Current state:

- acceptance dataset is now fixed in `data/benchmark/web_repair_acceptance_cases.jsonl`
- current local regression run is green: `12 / 12`
- latest result summary is recorded in:
  - `reports/web-mvp-acceptance-2026-05-22.md`

## Current MVP Gap Summary

Close to usable:

- web upload/query loop
- upload classification scaffold
- document registry/manual link foundation
- local source-of-truth catalog fix
- expanded document types
- fixed acceptance query set with pass/fail tracking
- exact-code retrieval regression coverage
- AION Y scanned-manual parse/query coverage

Not yet stable enough to call launched:

- repeated browser proof for duplicate reminder
- repeated browser proof for whole-manual left-click opening
- parse-time operator feedback for slow OCR-heavy PDFs
- broader fuzzy mechanic wording hardening beyond the frozen acceptance set

## Recommended Final Development Order

1. run one full browser closed loop against the frozen acceptance set
2. harden duplicate reminder/upload behavior with repeated browser proof
3. harden whole-manual left-click opening with repeated browser proof
4. improve operator feedback for slow OCR-heavy parse jobs
5. only then decide whether the current MVP is launchable

## Decision Rule

If a proposed task does not directly improve:

- upload stability
- parse/sync stability
- retrieval precision
- result presentation
- acceptance proof

then defer it until after MVP launch.

## Current Verdict

As of `2026-05-24`, the local MVP is locked as baseline
`mvp-web-baseline-2026-05-24`.

Baseline proof:

- retrieval/API acceptance: `pass` (`12 / 12`)
- API unit tests: `pass` (`70 / 70`)
- manual link checks: `pass` (`14 / 14`)
- duplicate panel action script: `pass`
- parse capability for current MVP samples: `pass with OCR-speed risk`

Decision:

- do not expand scope
- do not reopen already-green acceptance regressions without a new failing case
- only accept P0/P1 stabilization fixes against the frozen web loop
- treat UI polish, ranking improvements outside the fixed acceptance set, and
  broader OCR/catalog work as post-baseline work
