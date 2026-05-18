# Next Steps

## Session Startup Routine

1. Confirm the active project root:
   `/home/hj/projects/repair-knowledge-assistant`
2. Read only the durable context needed for the task:
   - `PROJECT_HANDOFF.md`
   - `NEXT_STEPS.md`
   - `docs/codex-workflow.md`
   - source files directly related to the current task
3. Choose model by task type:
   - strong: architecture, cloud, difficult debugging, schema/retrieval decisions
   - medium: normal coding, tests, API/frontend/parser/chunker changes
   - small: summaries, docs, TODO extraction, log compression
4. Keep the implementation inside the current task boundary.
5. Run relevant tests or local checks.
6. Update `PROJECT_HANDOFF.md` only when verified project state changes.

## Current Strategy Guardrail

The industrial AI Repair OS roadmap is saved for later use in
`docs/industrial-ai-repair-os-roadmap.md`. Do not start by building a large
Agent Mesh. Continue with the minimum industrialization path:

1. retrieval truth policy: completed in `docs/retrieval-truth-policy.md`
2. metadata schema upgrade: completed with applicability, source priority, and confidence fields
3. repair-aware chunk improvements: completed with finer chunk types and risk/value metadata
4. benchmark and failure-case datasets: completed with local retrieval benchmark and failure-case templates
5. deterministic verification: completed with citation, metadata, source-priority, risk, and confidence checks
6. retrieval observability: completed with JSONL query traces and API trace IDs

Revisit the industrial roadmap when benchmark coverage, retrieval/rerank, and
verification loops are stable enough to support more autonomy.

## Immediate Engineering Order

1. Initialize Git repository and push to Codeup or GitHub.
2. Create OSS bucket and directory layout.
3. Implement `services/fc-oss-ingest`.
4. Implement `packages/schema` with shared JSON schemas or Pydantic models.
5. Implement `services/worker-parser` for text PDF extraction.
6. Implement `packages/chunker` for procedure and spec table chunks.
7. Implement a local JSONL-based retrieval prototype.
8. Replace local retrieval with vector store integration.
9. Implement `services/api-query`.
10. Implement `apps/web-repair`.

## First Codex Task

Completed:

```text
FC OSS ingest service
Worker parser MVP
Repair-aware chunker MVP
Local parse-and-chunk pipeline
Local JSONL retriever MVP
```

Recommended next implementation task:

```text
Implement services/api-query as a local query API prototype.
It should accept a question and optional filters, call packages/retriever,
and return answer-ready evidence with source file, page number, and chunk text.
```

## First Data Task

Prepare a small sample set:

```text
samples/bmw-2020-demo/
  01-service-manual.pdf
  02-maintenance-schedule.pdf
  03-fault-codes.pdf
  expected-questions.jsonl
```

Do not put real 100GB production material into Git. Use OSS for real documents.

## First Evaluation Questions

Start with questions that have clear factual answers:

```jsonl
{"question":"2020 年宝马 B48 发动机机油加注量是多少？","expected_type":"spec","brand":"BMW","year":"2020","engine":"B48"}
{"question":"2020 年宝马 X5 更换机油需要哪些步骤？","expected_type":"procedure","brand":"BMW","year":"2020","model":"X5"}
{"question":"宝马 B48 常见混合气过稀故障码如何检查？","expected_type":"fault_code","brand":"BMW","engine":"B48"}
```

## Definition Of Done For MVP

- Upload event creates an ingest task.
- Parser extracts page-aware text from at least one PDF.
- Chunker emits chunks with source file and page number.
- Query API retrieves chunks using brand/year/engine filters.
- Web app shows answer and citations.
- Evaluation set records pass/fail for at least 30 questions.
