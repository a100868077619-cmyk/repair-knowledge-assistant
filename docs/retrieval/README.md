# Retrieval Docs

This folder is the entry point for retrieval, rerank, verification, and trace
behavior.

## Source Docs

- `../retrieval-truth-policy.md`: when the system may answer and when it must reject.
- `../project-system/rag-architecture-principles.md`: mature RAG patterns applied to repair knowledge.
- `../real-pdf-validation.md`: real PDF validation observations.

## Code

- `../../packages/retriever/`: local retrieval and rerank.
- `../../packages/verification/`: evidence verification.
- `../../packages/observability/`: retrieval trace contracts/helpers.
- `../../packages/eval/`: benchmark case loading and validation.

## Data

- `../../data/benchmark/web_repair_acceptance_cases.jsonl`
- `../../data/benchmark/retrieval_benchmark.jsonl`
- `../../data/failure-cases/retrieval_failures.jsonl`
- `../../data/failure-cases/hallucination_cases.jsonl`

## Retrieval Doctrine

- Use structured metadata and catalog intent before relying on full-text matching.
- Use hybrid retrieval where exact IDs, DTCs, terminals, torque values, and page labels matter.
- Prefer complete material units over isolated chunks.
- Return source-backed evidence only; `insufficient_evidence` is a correct result when proof is missing.

