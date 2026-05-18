# Retriever

检索模块。

## Responsibility

- Structured filter handling
- Vector retrieval
- Keyword retrieval
- Reranking
- Evidence packaging

## Current MVP

The first implementation is a local JSONL retriever. It supports:

- Loading chunk JSONL files
- Metadata filters such as brand, year, model, engine, system, and doc type
- Keyword overlap scoring
- Intent bonus for spec, procedure, and fault-code queries
- Source file and page-aware result output

Run tests from repository root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python -m unittest packages/retriever/tests/test_local_retriever.py
```

Run a demo search:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python scripts/local_search.py \
  data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl \
  "2020 BMW B48 oil capacity" \
  --brand BMW \
  --year 2020 \
  --engine B48 \
  --top-k 2
```
