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

- vehicle catalog: `config/catalog/vehicle_catalog.cn.nev.seed.json`
- repair system tree: `config/catalog/repair_system_tree.cn.json`
- material unit mapping: `config/catalog/material_mapping.schema.json`
- query intent contract: `config/catalog/query_intent.schema.json`
- truth policy: `docs/retrieval-truth-policy.md`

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
