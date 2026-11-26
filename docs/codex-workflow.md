# Codex Workflow

## Working Directory

Codex should work inside the formal project repository, not inside temporary chat folders. Two computers should clone the same Git repository and synchronize through commits.

On this machine, the verified main repository remains
`/home/hj/projects/repair-knowledge-assistant`. Ubuntu's running disk is now
`D:\WSL\Ubuntu\ext4.vhdx`, and direct D-drive cold startup is confirmed. Linux
paths are unchanged. `D:\WSL\Backups` is the complete backup directory, not a
runtime or source checkout; retain WSL program components on C:.

Use this Windows entry point for development, Git, tests, and builds:

```powershell
wsl -d Ubuntu --cd /home/hj/projects/repair-knowledge-assistant --exec bash -lc 'pwd; git rev-parse --show-toplevel; git status --short'
```

Record existing changes before editing and preserve them. Do not relocate the
main repository to `/mnt/d/...` or rewrite Windows viewing/program paths. Local
WSL migration does not change server settings, credentials, ports, or deployment
paths. Check Docker CLI and daemon connectivity separately when containers are
needed. See [local WSL environment and quality gates](operations/local-wsl-environment.md).

Recommended flow:

```text
git pull
make a focused change with Codex
run tests or local checks
git status
git commit
git push
```

Confirm GitHub remote access is enabled before the remote steps. Before closing
a local migration check, confirm the working directory and Git baseline, inspect
listeners and service connections, verify API/web startup, run applicable tests
and builds, then run `git diff --check`. Record failures explicitly; a successful
WSL start alone does not pass these gates.

## Model Selection And Token Budget

Use the smallest model that can safely complete the work. Upgrade the model when
the task has long-term architectural impact, cloud risk, ambiguous failures, or
cross-module behavior changes.

- Strong model: architecture, Aliyun OSS/FC deployment, hard debugging, schema
  and retrieval design, chunking strategy, final milestone review.
- Medium or coding model: focused code changes, unit tests, API endpoints,
  frontend controls, parser/chunker rule updates.
- Small or cheap model: summaries, documentation drafts, TODO extraction, log
  compression, prompt cleanup.

Do not save tokens by skipping source reading, tests, citations, or verification
for engineering-critical work. Save tokens by narrowing scope and reading only
the files needed for the current task.

## Efficient Codex Task Prompt Template

```text
Project root:
/home/hj/projects/repair-knowledge-assistant

Read first:
- PROJECT_HANDOFF.md
- NEXT_STEPS.md
- docs/codex-workflow.md
- source files related to this task

Task:
...

Boundaries:
- Follow existing structure and style
- Do not do unrelated refactors
- Implement only the requested behavior
- Do not add dependencies unless necessary; verify package source first
- Do not commit or paste secrets
- Use parameterized APIs for database/query code
- If context is missing or the problem is unresolved, stop and ask; do not add fallback logic to mask it
- Run relevant tests or local checks after changes
- For cloud work, explain risk before executing real resource changes

Output:
- Files changed
- Tests/checks run
- Remaining risk or next step
```

## Memory Update Rules

Write only durable, verified facts into `PROJECT_HANDOFF.md`. Keep temporary
reasoning, failed command attempts, and chat-only discussion out of project
memory unless they affect future operation.

## Task Boundaries And Dependency Safety

Codex should inspect the repository before changing code. Prefer existing
helpers, local patterns, and current dependencies over inventing new structure.

For every implementation task:

1. identify the smallest file set needed for the requested behavior
2. avoid unrelated renames, formatting churn, broad abstractions, or opportunistic
   refactors
3. add only the logic required by the task and its tests
4. run the narrowest relevant checks first, then broaden only when risk requires it
5. report changed files, checks run, and remaining risk

When the task touches local manual opening, deletion, or document-library
preview paths:

1. verify whether the page is using raw filename lookup or the canonical cleaned
   document chain
2. check `source_uri`, `canonical_source_uri`, `manual_link`, and
   `original_source_uri` together instead of assuming they are identical
3. if the viewer says the manual is not in local cache, confirm whether the API
   should rehydrate it from OSS into local cache before treating it as a broken
   record
4. run the narrow API tests that cover manual-viewer/document lookup behavior
   before closing the task

When the task touches PDF watermark handling:

1. distinguish visual watermark removal from retrieval-text cleanup; they are not
   the same problem
2. do not assume that rebuilding a PDF from extracted text is an acceptable
   reading artifact; verify whole-manual readability first
3. unless the user explicitly reopens this architecture, keep visual watermark
   removal out of system scope and treat it as offline preprocessing before upload

For dependency changes:

- first check existing dependency files and local helper modules
- verify the exact package name against an official source before installation
- avoid lookalike or typo-squatted package names
- explain why the dependency is necessary and what trusted source was checked
- keep dependency changes separate from unrelated feature work when possible

For security-sensitive code:

- never hardcode secrets or credentials
- use parameterized database/query APIs instead of string concatenation
- avoid weak cryptography such as MD5 or SHA1 for passwords or secrets
- treat uploads, paths, cloud calls, and generated shell commands as
  input-validation boundaries
- keep tests or checks focused on the security-relevant behavior when feasible

## Retrieval Entity Development Rule

Do not fix repeated retrieval misses by only adding one-off keyword boosts. When
a mechanic query contains a concrete repair entity, the retrieval workflow must
make that entity explicit before returning evidence.

For new retrieval behavior:

1. identify the core entity in the failed query, such as a DTC, connector,
   terminal, fuse, relay, ground point, ECU, component, battery type, fluid,
   procedure name, or subsystem
2. add or update the entity/synonym registry for the domain term instead of
   relying only on loose full-text matching
3. expand equivalent mechanic terms, for example `起动型铁电池`,
   `启动型铁电池`, `磷酸铁锂起动电池`, `12V电池`, `低压蓄电池`,
   and `辅助蓄电池`
4. require a core-entity hit for queries that contain a specific entity; weak
   matches such as only `电池`, `秦`, or `混合动力` must not be enough
5. return an insufficient-evidence or clarification response when the core
   entity is missing, rather than showing high-scoring but unrelated pages
6. add the failed query as a regression case before or with the fix

This rule protects mechanic-facing precision. The system should be willing to
say "未找到精准资料" instead of confidently returning unrelated evidence.

## Context Recovery When Chat Is Full

If the chat context becomes crowded, slow, or unreliable, do not keep working
from memory. Recover from repository files instead.

Use this reset flow:

1. stop relying on earlier chat turns
2. confirm the active project root is `/home/hj/projects/repair-knowledge-assistant`
3. reread `AGENTS.md`, `PROJECT_HANDOFF.md`, `NEXT_STEPS.md`,
   `docs/project-system/README.md`, and this file
4. read only the source files directly related to the active task
5. continue with the smallest safe task scope
6. write verified state back into durable files before the next context reset

Practical rules:

- treat committed files as source of truth when chat and files disagree
- prefer file summaries over long chat summaries
- keep `PROJECT_HANDOFF.md` for verified state, `NEXT_STEPS.md` for immediate
  task order, and `docs/` for stable operating rules
- after a meaningful milestone, update durable memory so the next session can
  resume without reconstructing context from chat
- if needed, start a fresh session with only the standard startup files plus the
  task-specific source files

Good memory entries:

- Verified cloud loop timestamps and object URIs.
- API endpoints that now exist and how they are tested.
- Known sample answers and evaluation fixtures.
- Environment facts needed in future sessions.

Avoid memory entries like:

- Long transcripts of command attempts.
- Unverified guesses.
- One-off debugging notes that no future session needs.

## What Goes Into Git

- Source code
- Infrastructure templates
- Documentation
- Configuration examples
- Small sample documents
- Evaluation question sets

## What Stays In OSS

- Original repair documents
- OCR output
- Normalized document JSON
- Chunk JSONL files
- Embedding input batches
- Large logs and reports

## Codex Task Style

Good Codex tasks:

- "Implement FC OSS ingest according to docs/data-schema.md"
- "Add BMW oil capacity fixture and chunker test"
- "Build web query MVP that calls api-query"
- "Add parser support for PDF page text extraction"

Avoid vague tasks:

- "Make the whole system"
- "Optimize everything"
- "Use AI to read all manuals"

## Safety Rules

- Never delete raw OSS documents automatically
- Never answer without source chunks in production mode
- Never hide citation gaps from the user
- Keep parser, chunker, and index versions in metadata
