# Small Loop Data Flow

This diagram shows the current smallest real repair-knowledge loop that the MVP
depends on.

It is intentionally operational, not aspirational.

```mermaid
flowchart LR
    A["Mechanic Web UI<br/>apps/web-repair"] --> B["Upload API / Web Loop"]
    B --> C["Aliyun OSS<br/>raw/ source documents"]
    C --> D["OSS ObjectCreated Trigger"]
    D --> E["Aliyun FC<br/>process-materials"]
    E --> F["Ingest Task Report<br/>reports/ingest-tasks/"]
    F --> G["Parser Worker<br/>cloud_parse_worker.py"]
    G --> H["Normalized Document<br/>normalized/*.json"]
    G --> I["Repair Chunks<br/>chunks/*.jsonl"]
    H --> J["Registry / Manual Metadata"]
    I --> K["Cloud Search Sync<br/>combined_chunks.jsonl"]
    J --> L["Query API<br/>services/api-query"]
    K --> L
    L --> M["Evidence Response<br/>text + page context + page images"]
    M --> A
    J --> N["Manual Viewer / Whole Manual Routes"]
    N --> A
```

## Reading Guide

- The MVP is closed-loop only when upload, parse, sync, query, and manual open
  all work together.
- Retrieval truth comes from chunk/manual evidence, not from free-form answer
  generation.
- Manual routes and page-image routes are part of the mechanic-facing proof, not
  optional extras.

## Current Operational Meaning

Use this diagram when deciding whether a bug is in:

- upload/object-key generation
- OSS trigger / FC ingest
- parser/chunker output
- sync into the local or ECS search dataset
- query API evidence assembly
- manual-viewer or page-image serving
