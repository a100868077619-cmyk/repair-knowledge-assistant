# WSL Adaptation Archive - 2026-05-18

This file archives the WSL-first changes that are completed and locally verified.
It intentionally excludes work that is still blocked on cloud trigger reconfiguration.

## Scope

Archived here:

- executable script and config changes already updated to WSL-first defaults
- project-level handoff and startup docs already aligned with the WSL-first flow
- local verification facts completed during this round

Not archived here:

- unfinished cloud trigger replacement
- PDF ingest-task verification that still depends on the live OSS trigger being rebuilt
- dataset regeneration work not started yet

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

## Verified Local Results

Verified on 2026-05-18:

- WSL virtual environment Python exists at `/home/hj/projects/repair-knowledge-assistant/.venv/bin/python`
- Aliyun CLI exists in WSL at `/home/hj/.local/bin/aliyun`
- `./scripts/start_cloud_web.sh` successfully syncs cloud chunks and starts the local API in WSL
- the API successfully listened on `http://127.0.0.1:8090`
- `scripts/upload_via_api.py` successfully uploaded `data/pdf-smoke/b48-pdf-smoke.pdf` to:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-pdf-smoke.pdf`
- Python compile checks passed for the WSL-adapted Aliyun scripts

## Remaining Blocker

The live FC trigger `oss-raw-upload` is still configured in Aliyun as:

```text
prefix = raw/
suffix = .txt
```

This is why uploaded PDFs can reach OSS but still do not create ingest task reports.
The next required cloud action is to replace that trigger with a version that does not hardcode the `.txt` suffix.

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
```