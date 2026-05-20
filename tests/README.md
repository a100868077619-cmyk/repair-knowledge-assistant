# Test Entry Map

Tests live beside the packages and services they cover:

- `../packages/catalog/tests/`
- `../packages/chunker/tests/`
- `../packages/eval/tests/`
- `../packages/observability/tests/`
- `../packages/retriever/tests/`
- `../packages/verification/tests/`
- `../services/api-query/tests/`
- `../services/fc-oss-ingest/tests/`
- `../services/worker-parser/tests/`
- `../scripts/tests/`

Run the current architecture regression from the WSL repository root:

```bash
.venv/bin/python -m unittest \
  packages/eval/tests/test_eval_cases.py \
  packages/observability/tests/test_retrieval_trace.py \
  packages/catalog/tests/test_vehicle_catalog.py \
  packages/catalog/tests/test_repair_catalog.py \
  packages/catalog/tests/test_query_intent.py \
  packages/catalog/tests/test_material_mapping_builder.py \
  packages/chunker/tests/test_repair_chunker.py \
  packages/retriever/tests/test_local_retriever.py \
  packages/verification/tests/test_evidence_verifier.py \
  infra/aliyun/tests/test_cloud_parse_worker.py \
  services/api-query/tests/test_api_query.py \
  services/fc-oss-ingest/tests/test_handler.py
```

