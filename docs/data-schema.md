# Data Schema

## Trust Policy

Schema design must support `docs/retrieval-truth-policy.md`. Metadata fields are
not decorative; they are required for applicability filtering, source priority,
verification, and confidence scoring.

## Ingest Task

```json
{
  "task_id": "tsk_20260517_000001",
  "bucket": "repair-knowledge",
  "object_key": "raw/bmw/2020/x5/BMW_X5_2020_Service_Manual.pdf",
  "etag": "example-etag",
  "file_size": 10485760,
  "status": "PENDING",
  "created_at": "2026-05-17T10:00:00Z",
  "updated_at": "2026-05-17T10:00:00Z",
  "error_message": null
}
```

## Document

```json
{
  "document_id": "doc_bmw_x5_2020_service_manual",
  "source_uri": "oss://repair-knowledge/raw/bmw/2020/x5/BMW_X5_2020_Service_Manual.pdf",
  "brand": "BMW",
  "year": "2020",
  "year_start": "2019",
  "year_end": "2021",
  "model": "X5",
  "engine": "B48",
  "engine_generation": "B48TU",
  "transmission": "ZF8HP",
  "market": "CN",
  "system": "engine",
  "subsystem": "lubrication",
  "doc_type": "repair_manual",
  "source_type": "OEM_MANUAL",
  "source_priority": 1,
  "language": "zh-CN",
  "document_confidence": 0.98,
  "parser_confidence": 0.95,
  "ocr_confidence": null,
  "parser_version": "0.1.0",
  "index_version": "0.1.0"
}
```

## Chunk

```json
{
  "chunk_id": "chk_doc_bmw_x5_2020_000042",
  "document_id": "doc_bmw_x5_2020_service_manual",
  "chunk_type": "spec_table",
  "text": "Engine oil capacity with filter: 5.25 L ...",
  "brand": "BMW",
  "year": "2020",
  "year_start": "2019",
  "year_end": "2021",
  "model": "X5",
  "engine": "B48",
  "engine_generation": "B48TU",
  "transmission": "ZF8HP",
  "market": "CN",
  "language": "zh-CN",
  "system": "engine",
  "subsystem": "lubrication",
  "doc_type": "repair_manual",
  "source_type": "OEM_MANUAL",
  "source_priority": 1,
  "document_confidence": 0.98,
  "parser_confidence": 0.95,
  "ocr_confidence": null,
  "section_title": "Engine oil service",
  "page_start": 42,
  "page_end": 42,
  "source_file": "BMW_X5_2020_Service_Manual.pdf",
  "source_uri": "oss://repair-knowledge/raw/bmw/2020/x5/BMW_X5_2020_Service_Manual.pdf",
  "metadata": {
    "unit": "L",
    "confidence": 0.92,
    "ocr_confidence": null
  }
}
```

## Query Log

```json
{
  "query_id": "qry_20260517_000001",
  "user_id": "mechanic_001",
  "query": "20 年宝马 B48 机油加注量是多少",
  "filters": {
    "brand": "BMW",
    "year": "2020",
    "engine": "B48",
    "intent": "spec_lookup"
  },
  "retrieved_chunk_ids": [
    "chk_doc_bmw_x5_2020_000042"
  ],
  "answer_confidence": 0.86,
  "created_at": "2026-05-17T10:05:00Z"
}
```

