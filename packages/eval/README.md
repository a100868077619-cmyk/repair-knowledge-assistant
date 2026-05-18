# Evaluation

检索和答案质量评测。

## Responsibility

- 标准问题集
- 期望来源文件和页码
- 答案可用性评分
- 引用正确性评分
- 回归测试
- 失败案例沉淀

## Current Datasets

- `data/benchmark/retrieval_benchmark.jsonl`
  Verified retrieval cases that should pass before and after chunking,
  metadata, retriever, or verification changes.
- `data/failure-cases/retrieval_failures.jsonl`
  Retrieval failures such as wrong metadata, missing source, weak recall, or bad
  ranking.
- `data/failure-cases/hallucination_cases.jsonl`
  Unsupported answer, missing citation, unsafe extrapolation, or invented repair
  details.

## Run Local Benchmark

```bash
python3 scripts/run_retrieval_benchmark.py
```

The first benchmark cases are based on the verified BMW B48 smoke loop:

- `2020 BMW B48 oil capacity` should retrieve evidence containing `5.25 L`.
- `BMW B48 P0171 fuel trim fault code` should retrieve a fault-code chunk.

Benchmark cases should stay small, explicit, and traceable. Add new cases every
time a retrieval or answer failure is verified.

## Verification

`packages/verification` provides deterministic evidence checks for:

- missing citation fields
- metadata mismatch against query filters
- weak or missing source priority
- high-risk chunks without detected values
- confidence derived from evidence quality, not model intuition

The local query API includes a `verification` object in `/query` responses.


## Retrieval Observability

`packages/observability` writes JSONL query traces. The local query API writes
to `data/observability/retrieval_traces.jsonl` by default, or to
`RETRIEVAL_TRACE_PATH` when configured.

Each trace records:

- question and filters
- top-k and latency
- retrieved chunk IDs, scores, matched terms, source URI, page range, and key
  metadata
- verification status, confidence, risk, and issues
- query status and error field
