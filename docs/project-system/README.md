# Project System

This folder is the navigation layer for the Repair Knowledge Assistant project.
It exists because chat context is unreliable. New sessions should recover project
state from files, not from memory.

## Canonical Startup Path

Read in this order:

1. `AGENTS.md`
2. `docs/project-system/PROJECT_CONSTITUTION.md`
3. `PROJECT_HANDOFF.md`
4. `NEXT_STEPS.md`
5. `docs/codex-workflow.md`
6. This file
7. Task-specific source files

## Repository Map

```text
apps/
  web-repair/        mechanic-facing web loop
  admin-console/     future operations console

services/
  api-query/         query and evidence API
  fc-oss-ingest/     Aliyun OSS trigger handler
  worker-parser/     parser worker shell
  worker-embedding/  future embedding worker

packages/
  catalog/           vehicle catalog, repair intent, query intent contracts
  chunker/           repair-aware chunking
  document-parser/   PDF/document extraction
  retriever/         local retrieval and rerank
  verification/      evidence verification
  schema/            core document/chunk/task dataclasses
  observability/     retrieval trace helpers
  eval/              future evaluation harness
  bailian-client/    future answer-generation client

config/
  catalog/           vehicle, repair, material, and query intent contracts
  taxonomy/          current metadata inference taxonomy

docs/
  project-system/    project operating system and navigation
  architecture/      architecture entry points and system maps
  catalog/           vehicle catalog, repair tree, material mapping, query intent
  design/            UI/UX and product-surface design decisions
  retrieval/         retrieval, rerank, verification, traces, truth policy
  acceptance/        real web-loop acceptance records and benchmark links
  operations/        WSL, Aliyun, local runtime and deployment notes
  security/          AI-generated code safety, dependency, and secret checks
  architecture.md    high-level product architecture
  vehicle-catalog-architecture.md
  retrieval-truth-policy.md
  chunking-rules.md
  data-schema.md
  real-pdf-validation.md
  codex-workflow.md

scripts/
  repeatable local/cloud workflow commands

infra/aliyun/
  Aliyun OSS/FC deployment and cloud loop tooling

src/
  README.md          source-code entry map; real code remains in apps/services/packages

tests/
  README.md          test entry map; real tests remain beside packages/services

reports/
  README.md          durable run reports and acceptance summaries
```

## Current Architectural Spine

The constitutional summary for this repository is:

- `docs/project-system/PROJECT_CONSTITUTION.md`

Use it as the short rulebook when session context is thin or when multiple docs
seem to overlap.

The system should evolve around these contracts:

- `query_intent`: what the user is asking
- `vehicle_catalog`: which vehicle identity applies
- `repair_system_tree`: which repair system/material type applies
- `material_mapping`: which complete source pages/chunks answer the query
- `retrieval_truth_policy`: whether evidence is strong enough to answer

This spine is intentionally separate from the web UI and API implementation so
that retrieval quality can improve without changing user-facing behavior first.

## Fast System Maps

- Small closed-loop data flow:
  `docs/project-system/small-loop-data-flow.md`
- Retrieval/RAG guidance:
  `docs/project-system/rag-architecture-principles.md`

## Mature RAG Lessons Applied Here

Automotive repair retrieval is not generic document chat. The project should
follow these industry-proven retrieval patterns:

- Use deterministic metadata filters for brand, series, model, year, engine,
  system, document type, and source priority before semantic ranking.
- Use hybrid retrieval: exact terms for model codes, DTCs, connector IDs, torque
  values, and page labels; vector retrieval for natural-language symptom and
  procedure queries.
- Use parent/child and material-unit grouping so complete procedures, tables,
  wiring pages, and cross-page terminal references return together.
- Store provenance at every stage: source URI, parser version, page range,
  OCR/parser confidence, catalog confidence, and review status.
- Treat failures as data. Every bad query should become a benchmark or failure
  case with expected behavior.
- Keep answer generation evidence-only. The answer layer should summarize
  evidence, not invent repair facts.

## Bailian And Token Cost Policy

The product is retrieval-first, not chat-first. Normal mechanic lookup should
return original source pages, page numbers, and whole-manual links without
calling Bailian or any other large language model.

Use three cost tiers:

1. Ordinary lookup: do not call Bailian. Use catalogs, rules, lexical/entity
   search, metadata filters, and rerank to return original pages quickly.
2. Explanation: call Bailian only after retrieval has found a small set of
   high-quality evidence pages. Bailian receives the selected evidence, not the
   whole PDF.
3. Complex diagnosis: allow multi-step retrieval plus Bailian reasoning only as
   an explicit higher-cost mode.

Bailian is an explanation layer, not the source of truth and not the primary
retriever. It must not answer repair facts without retrieved evidence.

## What To Build Next

Near-term architecture work should prioritize:

1. decide where parser/worker should persist generated `material_mapping` records
2. connect `query_intent` to API query parsing behind a low-risk internal field
3. add benchmark cases for known real web queries
4. add retrieval trace fields for intent, filters, candidate chunks, rerank, and
   verifier outcome
5. update `PROJECT_HANDOFF.md` after each verified milestone

Do not jump to agent mesh or large-scale ingestion until these foundations are
stable.

## Operational Guardrails

- Runtime and WSL recovery notes live in `docs/operations/`.
- Current local D-drive migration facts, unchanged Linux main repository,
  backup boundaries, and startup gates:
  [local-wsl-environment.md](../operations/local-wsl-environment.md).
- Common WSL, PDF, VS Code, and local loop failures live in
  `docs/operations/troubleshooting.md`.
- AI code safety, dependency review, secret handling, and fallback rules live in
  `docs/security/README.md`.
