# Project Constitution

This document is the repository's single constitutional summary.
It turns the project's scattered operating rules into one stable reference.

If a future session is unsure which rule wins, use this order:

1. `AGENTS.md`
2. this constitution
3. `PROJECT_HANDOFF.md`
4. `NEXT_STEPS.md`
5. task-specific source and tests

## 1. Mission

Repair Knowledge Assistant is not a general chatbot.
It is a repair evidence system for mechanics.

The product must:

- answer only from source-backed evidence
- preserve vehicle applicability
- return source file, page range, original text, and page images when available
- reject or downgrade answers when evidence is missing, damaged, or mismatched

## 2. Source Of Truth

Chat history is not a source of truth.
Committed repository files are the source of truth unless the user explicitly
states that a file is stale.

Durable project memory is file-first:

- verified project state lives in `PROJECT_HANDOFF.md`
- immediate priorities live in `NEXT_STEPS.md`
- stable architecture and operating rules live in `docs/`

## 3. MVP Boundary

The current product boundary is the smallest real closed loop:

1. upload repair files
2. trigger OSS ingest
3. parse documents
4. chunk and sync searchable evidence
5. query evidence
6. open whole-manual context and page images

Vehicle catalog scope (user decision, 2026-10-07): the full China market -
domestic, joint-venture, import, and all fuel types. New-energy vehicles
remain the deepest-curated segment, but gasoline/diesel/HEV vehicles are no
longer out of catalog scope. Retrieval truth rules apply identically to
every fuel type.

Do not expand scope or perform unrelated refactors during MVP hardening.
Prefer P0/P1 fixes that improve the verified mechanic-facing loop.

## 4. Retrieval Truth Rules

Retrieval quality is more important than answer fluency.

- vehicle identity, repair intent, and material evidence must stay separate
- metadata filtering should happen before semantic retrieval when possible
- hybrid retrieval is preferred over single-mode retrieval
- complete material units are preferred over isolated chunks
- mechanic-facing answers must not hide citation gaps
- when a query contains a concrete repair entity, weak loose matches are not enough

When evidence is weak, the system should refuse or degrade gracefully rather
than return a confident but unsupported answer.

## 5. Safety And Scope

Treat generated code as untrusted until it is read, scoped, and tested.

- do not hardcode secrets
- do not delete repository files, remove existing code, or remove working logic unless the user explicitly authorizes that deletion
- do not introduce broad fallback logic to hide uncertainty
- do not add dependencies casually
- do not concatenate user input into SQL, shell commands, or unsafe paths
- do not change cloud resources without first explaining risk
- do not start large-scale ingestion unless explicitly requested

## 6. Runtime Rules

- work WSL-first in `/home/hj/projects/repair-knowledge-assistant`
- keep that Linux main repository after the local D-drive migration; the running
  disk is `D:\WSL\Ubuntu\ext4.vhdx`, and `D:\WSL\Backups` is backup-only
- retain WSL components on C:; Docker readiness requires a separate actual check
- from Windows use `wsl -d Ubuntu --cd /home/hj/projects/repair-knowledge-assistant --exec bash -lc '...'`
- prefer `.venv/bin/python`
- run the narrowest relevant tests first
- keep commits focused
- update durable memory only with verified facts

Local environment and startup gates live in
`docs/operations/local-wsl-environment.md`. Local disk migration does not authorize
changes to cloud resources or deployment settings.

## 7. Definition Of Done

A change is not done when it only "looks right" in chat.
It is done when:

1. the scope stays inside the task boundary
2. the relevant code and tests were actually read
3. the narrowest useful verification was run
4. the result preserves evidence-first behavior
5. durable memory is updated if verified project state changed

## 8. Startup Reading Order

For a fresh session, read in this order:

1. `AGENTS.md`
2. this file
3. `PROJECT_HANDOFF.md`
4. `NEXT_STEPS.md`
5. `docs/codex-workflow.md`
6. task-specific source files
