# WSL Adaptation Archive - 2026-05-18

This file archives the WSL-first changes that are completed and locally verified.

## Scope

Archived here:

- executable script and config changes updated to WSL-first defaults
- project-level handoff and startup docs aligned with the WSL-first flow
- local and cloud verification facts completed during this round

Not archived here:

- dataset regeneration work not started yet
- broader retrieval-quality cleanup outside the WSL and PDF-ingest path

## Completed Files

Project docs updated:

- `PROJECT_HANDOFF.md`
- `README.md`
- `NEXT_STEPS.md`

Executable or config files updated to WSL-first behavior:

- `infra/aliyun/create_oss_trigger.py`
- `infra/aliyun/cloud_e2e_smoke.py`
- `infra/aliyun/cloud_search_sync.py`
- `infra/aliyun/invoke_fc_oss_ingest.py`
- `infra/aliyun/deploy_fc_oss_ingest.py`
- `scripts/start_cloud_web.ps1`
- `scripts/start_cloud_web.sh`
- `scripts/make_pdf_smoke.py`

## Verified Results

Verified on 2026-05-18:

- WSL virtual environment Python exists at `/home/hj/projects/repair-knowledge-assistant/.venv/bin/python`
- Aliyun CLI exists in WSL at `/home/hj/.local/bin/aliyun`
- `./scripts/start_cloud_web.sh` successfully syncs cloud chunks and starts the local API in WSL
- the API successfully listened on `http://127.0.0.1:8090`
- `scripts/upload_via_api.py` successfully uploaded `data/pdf-smoke/b48-pdf-smoke.pdf` to:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-pdf-smoke.pdf`
- the live FC trigger `oss-raw-upload` was rebuilt and now matches `raw/` uploads without a `.txt`-only suffix
- the uploaded PDF created a new ingest task report:
  `oss://repair-knowledge-dev/reports/ingest-tasks/tsk_repair_knowledge_dev_raw_bmw_2020_b48_b48_pdf_smoke_pdf_e72d48eb6d89e2cd840ba7f39e26e96e.json`
- `parse-latest` produced:
  - `oss://repair-knowledge-dev/normalized/doc_b48_pdf_smoke.json`
  - `oss://repair-knowledge-dev/chunks/doc_b48_pdf_smoke.jsonl`
  - `status=PARSED`
  - `chunk_count=1`
- `sync` refreshed `data/cloud-search/combined_chunks.jsonl` and loaded `17` chunks
- querying `2020 BMW B48 oil capacity` returned verified evidence with confidence `0.9`
- Python compile checks passed for the WSL-adapted Aliyun scripts

## Current Meaning

The WSL-first runnable path is now verified for the PDF small-loop:

1. upload PDF to OSS through the local API
2. OSS trigger creates ingest task report
3. parse latest task
4. sync cloud chunks
5. query evidence from the running local API

## Verification Commands Used

```bash
python3 -m py_compile \
  infra/aliyun/create_oss_trigger.py \
  infra/aliyun/cloud_search_sync.py \
  infra/aliyun/cloud_e2e_smoke.py \
  infra/aliyun/invoke_fc_oss_ingest.py \
  infra/aliyun/deploy_fc_oss_ingest.py

PORT=8090 ./scripts/start_cloud_web.sh
.venv/bin/python scripts/upload_via_api.py data/pdf-smoke/b48-pdf-smoke.pdf --api-url http://127.0.0.1:8090
aliyun fc-open GetTrigger --region cn-beijing --serviceName repair-knowledge --functionName process-materials --triggerName oss-raw-upload
curl -s -X POST http://127.0.0.1:8090/parse-latest
curl -s -X POST http://127.0.0.1:8090/sync
```