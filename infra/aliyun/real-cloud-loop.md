# Real Aliyun Small Loop

This guide connects the first real cloud loop:

```text
Upload file to OSS raw/
  -> OSS object-created trigger for supported repair files
  -> Function Compute index.handler
  -> Parse event
  -> Create ingest task
  -> Print task JSON in FC logs
```

Phase 1 intentionally stores the task file in `/tmp` and logs the result. This proves the real trigger path works before adding a durable database or queue.

## Required Aliyun Resources

- OSS bucket, for example `repair-knowledge-dev`
- Function Compute function, for example `repair-fc-oss-ingest`
- OSS trigger on object created events
- RAM permissions for OSS to trigger FC
- Function logs enabled

Current target values:

```text
Region: cn-beijing
OSS endpoint: oss-cn-beijing.aliyuncs.com
Bucket: repair-knowledge-dev
FC function: process-materials
```

## Local Paths

Project root:

```text
C:\Users\55036\Documents\Codex\2026-05-17\new-chat\repair-knowledge-assistant
```

Build script:

```text
infra\aliyun\build_fc_oss_ingest.ps1
```

Deployment package:

```text
infra\aliyun\dist\fc-oss-ingest.zip
```

Function handler:

```text
index.handler
```

## Build FC Package

From repository root:

```powershell
powershell -ExecutionPolicy Bypass -File infra\aliyun\build_fc_oss_ingest.ps1
```

The zip contains:

```text
index.py
fc_oss_ingest/
repair_schema/
```

## Local Handler Simulation

On Windows, set `INGEST_TASK_STORE` to a local writable path because `/tmp` is a Linux path used by FC:

```powershell
$env:INGEST_TASK_STORE="C:\Users\55036\Documents\Codex\2026-05-17\new-chat\repair-knowledge-assistant\data\fc-local-sim\tasks.jsonl"
```

Then run the built handler from the build directory with `infra\aliyun\sample-oss-event.json`.

Expected result:

```json
{
  "created": true,
  "task": {
    "bucket": "repair-knowledge-dev",
    "object_key": "raw/bmw/2020/b48-oil-service.pdf",
    "status": "PENDING"
  }
}
```

## Function Configuration

Use these values in Function Compute:

```text
Runtime: Python 3.10
Handler: index.handler
Memory: 512 MB
Timeout: 60 seconds
Environment:
  INGEST_TASK_STORE=/tmp/repair-ingest/tasks.jsonl
```

## OSS Trigger

Configure an OSS trigger:

```text
Bucket: your bucket
Events: ObjectCreated:PutObject
Prefix: raw/
Suffix: leave empty to accept supported raw/ uploads, or set a specific suffix only when intentionally narrowing the trigger
```

For first verification, use a small PDF or text-like PDF. Do not upload the 100GB corpus yet.

## Upload Test File

Using ossutil:

```powershell
ossutil cp samples\bmw-2020-demo\b48-oil-service.txt oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service.txt
```

`ossutil cp` supports local-to-OSS uploads and is suitable for this smoke test.

## Expected FC Log

After uploading a supported file, FC logs should contain JSON similar to:

```json
{
  "created": true,
  "task": {
    "bucket": "repair-knowledge-dev",
    "object_key": "raw/bmw/2020/b48-oil-service.pdf",
    "status": "PENDING"
  }
}
```

If uploading the same object with the same `etag` triggers again, the result should be:

```json
{
  "created": false
}
```

## Pass Criteria

- Uploading a file under `raw/` invokes the function.
- FC logs show parsed bucket and object key.
- Supported file suffix creates a `PENDING` ingest task.
- Unsupported suffix returns an error in logs.
- No production source files are deleted or modified.

## Current Status On 2026-05-17

Completed:

```text
Created FC service repair-knowledge in cn-beijing.
Created FC function process-materials with Python 3.10 and handler index.handler.
Created OSS trigger oss-raw-upload for repair-knowledge-dev/raw/ uploads; update the trigger filter if it still only matches .txt.
Uploaded samples/bmw-2020-demo/b48-oil-service.txt to OSS raw path.
Directly invoked process-materials with sample OSS event and received created=true.
Added OSS report sink at reports/ingest-tasks/.
Verified automatic OSS upload trigger created a report JSON object.
```

Blocked for full trigger verification:

```text
SLS logConfig is configured, but no logs are visible yet from GetLogs.
Direct InvokeFunction succeeds.
OSS trigger exists and test objects are uploaded.
This is no longer blocking because OSS report sink verifies the automatic trigger path.
```

Next action:

```text
Promote the OSS report sink into a real task queue/table, then connect parser worker to reports/ingest-tasks/.
```

## Local Cloud Parser Worker

Parse a single ingest task report from OSS:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe infra\aliyun\cloud_parse_worker.py oss://repair-knowledge-dev/reports/ingest-tasks/<task-id>.json
```

Outputs:

```text
oss://repair-knowledge-dev/normalized/<document-id>.json
oss://repair-knowledge-dev/chunks/<document-id>.jsonl
oss://repair-knowledge-dev/reports/parse-status/<task-id>.json
```

Verified output:

```text
oss://repair-knowledge-dev/normalized/doc_b48_oil_service_autotrigger_20260517_1848.json
oss://repair-knowledge-dev/chunks/doc_b48_oil_service_autotrigger_20260517_1848.jsonl
oss://repair-knowledge-dev/reports/parse-status/tsk_repair_knowledge_dev_raw_bmw_2020_b48_oil_service_autotrigger_20260517_1848_txt_8cdba06fb9f0a73b38867b4192ca243f.json
```

The verified chunks include:

```text
brand=BMW
year=2020
engine=B48
chunk types: spec_table, procedure, fault_code
```

## Cloud Search Sync

Download cloud chunks into a local combined JSONL for query testing:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe infra\aliyun\cloud_search_sync.py
```

Search the synced cloud chunks:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe scripts\local_search.py data\cloud-search\combined_chunks.jsonl "2020 BMW B48 oil capacity" --brand BMW --year 2020 --engine B48 --top-k 2
```

Verified query result:

```text
Top chunk type: spec_table
Answer evidence: Capacity with filter: 5.25 L
Source: oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service-autotrigger-20260517-1848.txt
Page: 1
```

Run local API against cloud-synced chunks:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe services\api-query\src\api_query\server.py --host 127.0.0.1 --port 8080 --chunks data\cloud-search\combined_chunks.jsonl
```

One-command cloud-backed web run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_cloud_web.ps1
```

## End-To-End Smoke Test

Run a full real-cloud smoke test:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe infra\aliyun\cloud_e2e_smoke.py
```

The smoke test does this:

```text
Upload unique sample to OSS raw/
Wait for FC ingest report in reports/ingest-tasks/
Run parser worker
Upload normalized/chunks/parse-status
Sync chunks back locally
Search for "2020 BMW B48 oil capacity"
Assert top evidence contains "5.25 L"
```

## Web Upload MVP

The local web app can upload small `.txt` or `.pdf` files through the local API:

```text
Browser -> POST /upload -> Aliyun CLI -> OSS raw/bmw/2020/b48/
```

Verified:

```text
Uploaded: oss://repair-knowledge-dev/raw/bmw/2020/b48/upload-smoke-20260517.txt
FC report: reports/ingest-tasks/tsk_repair_knowledge_dev_raw_bmw_2020_b48_upload_smoke_20260517_txt_a6e6231204595a91d33e88e057b9824f.json
```

Current verified smoke result:

```text
status=PASS
uploaded=oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service-smoke-20260517190509.txt
parse_status=PARSED
chunk_count=3
matching_result source_uri matches the uploaded smoke file
matching_result contains "Capacity with filter: 5.25 L"
```

For real PDFs, see:

```text
docs/real-pdf-validation.md
```

## Next Step After Pass

Replace `/tmp` task storage with one durable component:

- Tablestore
- RDS / PolarDB
- MNS / EventBridge / RocketMQ

For this project, a task table is the easiest next step because the admin console needs status visibility.


