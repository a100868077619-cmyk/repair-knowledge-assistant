# AGENTS.md

This file is the first operating manual for AI coding sessions in this repository.
Read it before changing code.

## Project Mission

Repair Knowledge Assistant turns repair manuals, wiring diagrams, diagnostic
trees, specifications, and service documents into traceable repair answers.

The product goal is not a fluent chatbot. The goal is a reliable evidence system
for mechanics:

- answer only from source-backed evidence
- preserve vehicle applicability
- return source file, page range, original text, and page images when available
- reject or downgrade answers when evidence is missing, damaged, or mismatched

## Parent Product And Repository Boundary

User-confirmed on 2026-10-09: `repair-ai-middle-platform` is the parent business
product. Its authoritative WSL repository is
`/home/hj/work/repair-ai-middle-platform`. This repository provides the repair
knowledge and evidence capability embedded in that product through its knowledge
gateway; the repositories and service runtimes remain separate.

- Implement middle-platform business pages, work orders, procurement, inventory,
  customers, vehicles, settlement, reminders, and knowledge-entry/asset integration
  in the middle-platform repository.
- Change this repository when the task concerns its catalogs, parsing, retrieval,
  evidence API, or source reader.
- Keep the business-facing knowledge entry inside the middle platform. Do not
  replace it with a standalone-site redirect unless the user explicitly requests
  that. Preserve existing local/demo clients and source-reading surfaces.
- Before middle-platform work, read its `AGENTS.md`, `docs/CURRENT_SPRINT.md`,
  relevant source/tests, and existing Git diff from that WSL root.
- Keep middle-platform state, configuration, deployment details, and priorities
  in its own authoritative documents. Record only this integration boundary and
  this knowledge service's own state here.

## Required Startup Reading

For a new session, read these files first and treat them as durable memory:

1. `PROJECT_HANDOFF.md`
2. `NEXT_STEPS.md`
3. `docs/project-system/PROJECT_CONSTITUTION.md`
4. `docs/project-system/README.md`
5. `docs/codex-workflow.md`
6. Source files directly related to the current task

Do not rely on chat history. If chat and files disagree, trust committed files
unless the user explicitly says the files are stale.

## Runtime Rules

- Work WSL-first in `/home/hj/projects/repair-knowledge-assistant`.
- Preferred Python runtime: `.venv/bin/python`.
- Ubuntu's running disk is `D:\WSL\Ubuntu\ext4.vhdx`; the Linux repository
  path is unchanged. `D:\WSL\Backups` is the complete backup directory, not
  a runtime or source checkout. Keep WSL program components on C:.
- D-drive cold startup is confirmed; do not restore the old C-drive disk link
  or relocate this repository to `/mnt/d/...`.
- Check Docker installation and daemon connectivity separately when needed;
  WSL migration does not prove Docker readiness. See
  `docs/operations/local-wsl-environment.md` for the environment and local gates.
- Do not commit or paste secrets.
- Do not start full 100GB ingestion unless explicitly requested.
- Do not perform unrelated refactors.
- Do not change cloud resources without explaining risk first.
- Before GitHub remote operations, confirm remote access is enabled.

Use commands from the WSL repository root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python -m unittest ...
```

From Windows, use the verified repository as the explicit WSL working directory:

```powershell
wsl -d Ubuntu --cd /home/hj/projects/repair-knowledge-assistant --exec bash -lc 'pwd; git rev-parse --show-toplevel; git status --short'
```

Run development, Git, tests, and builds in that Linux repository. Preserve
existing changes. Windows viewing copies and WSL program paths are not migration
targets; local disk migration does not change cloud deployment settings.

## AI Safety And Scope Rules

Treat AI-generated code as untrusted until it is read, scoped, and tested.

- Do not hardcode API keys, passwords, tokens, database URLs, cloud credentials,
  or other secrets. Use environment variables, local config templates, or
  sanitized sample values.
- Do not paste real secrets into prompts, logs, tests, fixtures, reports, or
  durable memory files.
- For database or query code, use parameterized APIs or structured query
  builders. Do not build SQL or command strings from user input with string
  concatenation.
- Do not introduce weak or obsolete cryptography for security-sensitive data.
  Passwords must not be stored with MD5, SHA1, plain SHA256, or reversible
  encoding.
- Do not add third-party dependencies casually. First check whether the
  repository already has an appropriate dependency or helper.
- Before adding a new dependency, verify the exact package name, official source,
  maintenance status, and typo-squatting risk. Do not install invented or
  unverified packages.
- Do not delete repository files, remove existing code, or remove working logic
  unless the user explicitly authorizes that deletion.
- Implement only the requested behavior. Do not add unrelated features,
  configuration panels, broad abstractions, formatting churn, or opportunistic
  refactors.
- Keep changes inside the task boundary. If a wider change appears necessary,
  explain the reason before expanding scope.
- Do not add fallback logic to hide uncertainty, missing context, failed parsing,
  unavailable services, or unresolved design questions. If the correct behavior
  is unclear, stop and ask the user instead of masking the problem.

## Current Architecture Direction

The project is moving from keyword-only retrieval toward a stable repair
knowledge architecture:

- vehicle catalog (primary, full market): `config/catalog/vehicle_catalog.cn.full.seed.json`
- vehicle catalog (NEV-only fallback seed): `config/catalog/vehicle_catalog.cn.nev.seed.json`
- doc type controlled vocabulary: `config/catalog/doc_types.cn.json`
- repair system tree: `config/catalog/repair_system_tree.cn.json`
- material unit mapping: `config/catalog/material_mapping.schema.json`
- query intent contract: `config/catalog/query_intent.schema.json`
- truth policy: `docs/retrieval-truth-policy.md`

Catalog scope decision (user, 2026-10-07): the vehicle catalog covers the
full China market - domestic, joint-venture, import, and all fuel types
(BEV/PHEV/EREV/FCEV plus gasoline/diesel/HEV). New-energy remains the
deepest-curated segment; fuel-brand coverage comes from the surveyed
skeleton in the full seed (brand/series/variant dimensions only, no
third-party assets).

Keep vehicle identity, repair intent, and concrete repair material units
separate. Domain keywords may remain a fallback, but they are not the main
architecture.

## Retrieval Quality Doctrine

Use mature RAG/retrieval practice:

- metadata filtering before semantic retrieval
- hybrid retrieval when possible: lexical/BM25 + vector + structured filters
- rerank with repair-specific signals
- preserve parent/child chunks and complete page groups
- maintain provenance and source priority
- record failures as benchmark assets
- never answer high-risk repair facts without citations

For complete repair material, prefer returning a complete `material_unit` over a
single isolated chunk. Cross-page ECU terminal references, wiring diagrams, and
procedure sections must not be split into misleading partial answers.

## Testing Expectations

Run the narrowest relevant tests first, then broader tests before committing.

Current catalog/retrieval regression set:

```bash
.venv/bin/python -m unittest \
  packages/catalog/tests/test_vehicle_catalog.py \
  packages/catalog/tests/test_repair_catalog.py \
  packages/catalog/tests/test_query_intent.py \
  packages/chunker/tests/test_repair_chunker.py \
  packages/retriever/tests/test_local_retriever.py \
  packages/verification/tests/test_evidence_verifier.py \
  infra/aliyun/tests/test_cloud_parse_worker.py \
  services/api-query/tests/test_api_query.py \
  services/api-query/tests/test_full_scope_catalog.py \
  services/api-query/tests/test_catalog_tree.py \
  services/api-query/tests/test_manual_outline.py \
  services/fc-oss-ingest/tests/test_handler.py
```

For WSL PDF readiness:

```bash
.venv/bin/python scripts/check_pdf_runtime.py
```

## Commit Rules

- Keep commits focused.
- Commit architecture contracts separately from API behavior changes.
- Commit retrieval quality fixes separately from catalog/data-model changes.
- Never mix temporary debug files or generated caches into commits.
- After meaningful verified progress, update `PROJECT_HANDOFF.md` and
  `NEXT_STEPS.md` when they would otherwise mislead the next session.

## Durable Memory Rules

Store stable facts in files, not chat:

- current verified state: `PROJECT_HANDOFF.md`
- next immediate work: `NEXT_STEPS.md`
- architecture rules: `docs/`
- acceptance proof and failures: `reports/` or `data/failure-cases/`
- operational scripts: `scripts/`
- source entry map: `src/README.md`
- test entry map: `tests/README.md`

Do not store guesses, long transcripts, or dead-end command attempts as durable
memory unless they affect future operation.
