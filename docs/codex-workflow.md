# Codex Workflow

## Working Directory

Codex should work inside the formal project repository, not inside temporary chat folders. Two computers should clone the same Git repository and synchronize through commits.

Recommended flow:

```text
git pull
make a focused change with Codex
run tests or local checks
git status
git commit
git push
```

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
- Do not commit or paste secrets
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

