# Real Aliyun Small Loop

This guide connects the first real cloud loop:

```text
Upload file to OSS raw/
  -> OSS object-created trigger for supported repair files
  -> Function Compute index.handler
  -> Parse event
  -> Create ingest task
  -> Write ingest report to OSS
  -> Run parser worker
  -> Sync chunks locally for retrieval
```

## Required Aliyun Resources

- OSS bucket, for example `repair-knowledge-dev`
- Function Compute function, for example `process-materials`
- OSS trigger on object created events
- RAM permissions for OSS to trigger FC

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
/home/hj/projects/repair-knowledge-assistant
```

Build script:

```text
infra/aliyun/build_fc_oss_ingest.sh
```

Deployment package:

```text
infra/aliyun/dist/fc-oss-ingest.zip
```

Function handler:

```text
index.handler
```

## Build FC Package

From repository root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
./infra/aliyun/build_fc_oss_ingest.sh
```

The zip contains:

```text
index.py
fc_oss_ingest/
repair_schema/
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
Bucket: repair-knowledge-dev
Events: ObjectCreated:PutObject
Prefix: raw/
Suffix: leave empty to accept supported raw/ uploads, or set a specific suffix only when intentionally narrowing the trigger
```

For first verification, use a small PDF or text-like PDF. Do not upload the 100GB corpus yet.

## Upload Test File

Using Aliyun CLI from WSL:

```bash
cd /home/hj/projects/repair-knowledge-assistant
aliyun oss cp samples/bmw-2020-demo/b48-oil-service.txt \
  oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service.txt \
  --region cn-beijing \
  --force
```

## Local Cloud Parser Worker

Parse a single ingest task report from OSS:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python infra/aliyun/cloud_parse_worker.py \
  oss://repair-knowledge-dev/reports/ingest-tasks/<task-id>.json
```

Outputs:

```text
oss://repair-knowledge-dev/normalized/<document-id>.json
oss://repair-knowledge-dev/chunks/<document-id>.jsonl
oss://repair-knowledge-dev/reports/parse-status/<task-id>.json
```

## Cloud Search Sync

Download cloud chunks into a local combined JSONL for query testing:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python infra/aliyun/cloud_search_sync.py
```

Search the synced cloud chunks:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python scripts/local_search.py \
  data/cloud-search/combined_chunks.jsonl \
  "2020 BMW B48 oil capacity" \
  --brand BMW \
  --year 2020 \
  --engine B48 \
  --top-k 2
```

Expected query result:

```text
Top chunk type: fluid_spec
Answer evidence: Capacity with filter: 5.25 L
Page: 1
```

Run local API against cloud-synced chunks:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python services/api-query/src/api_query/server.py \
  --host 127.0.0.1 \
  --port 8080 \
  --chunks data/cloud-search/combined_chunks.jsonl
```

One-command cloud-backed web run:

```bash
cd /home/hj/projects/repair-knowledge-assistant
./scripts/start_cloud_web.sh
```

## End-To-End Smoke Test

Run a full real-cloud smoke test:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python infra/aliyun/cloud_e2e_smoke.py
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

Production should later replace this with direct browser upload using temporary STS credentials.

## Next Step After Pass

Replace `/tmp` task storage with one durable component:

- Tablestore
- RDS / PolarDB
- MNS / EventBridge / RocketMQ
