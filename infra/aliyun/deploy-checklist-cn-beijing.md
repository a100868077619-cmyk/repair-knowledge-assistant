# Deploy Checklist: cn-beijing

Use this checklist for the first real Aliyun loop.

## Provided Values

```text
Region: cn-beijing
OSS endpoint: oss-cn-beijing.aliyuncs.com
Bucket: repair-knowledge-dev
FC function name: process-materials
Function runtime: Python 3.10
Function handler: index.handler
```

## Current Local Status

Expected local tooling in WSL:

```text
aliyun: ~/.local/bin/aliyun or aliyun on PATH
python: /home/hj/projects/repair-knowledge-assistant/.venv/bin/python
project root: /home/hj/projects/repair-knowledge-assistant
```

Before automatic deployment, ensure Aliyun CLI is installed and configured inside Ubuntu / WSL.

## Safe Credential Rule

Do not write AccessKeyId or AccessKeySecret into repository files.

Use one of these instead:

- `aliyun configure` on your own machine
- RAM user with minimum permissions
- temporary STS credentials configured locally

## Build Package

From repository root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
./infra/aliyun/build_fc_oss_ingest.sh
```

Expected output:

```text
infra/aliyun/dist/fc-oss-ingest.zip
```

## Function Compute Settings

```text
Function name: process-materials
Runtime: Python 3.10
Handler: index.handler
Memory: 512 MB
Timeout: 60 seconds
Environment:
  INGEST_TASK_STORE=/tmp/repair-ingest/tasks.jsonl
```

## OSS Trigger Settings

```text
Bucket: repair-knowledge-dev
Endpoint/region: oss-cn-beijing.aliyuncs.com / cn-beijing
Event: ObjectCreated:PutObject
Prefix: raw/
Suffix: leave empty to accept supported raw/ uploads
```

## Smoke Test

Upload a small test file to:

```text
oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service.txt
```

Example upload from WSL:

```bash
cd /home/hj/projects/repair-knowledge-assistant
aliyun oss cp samples/bmw-2020-demo/b48-oil-service.txt \
  oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service.txt \
  --region cn-beijing \
  --force
```

Expected result:

```text
FC writes an ingest report under reports/ingest-tasks/
```

## Current Cloud Status

Created:

```text
FC service: repair-knowledge
FC function: process-materials
OSS trigger: oss-raw-upload
OSS bucket: repair-knowledge-dev
Uploaded object: oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service.txt
```

Verified:

```text
Direct InvokeFunction with sample OSS event: OK
Function returned created=true and status=PENDING
OSS object upload: OK
Trigger binding exists: OK
SLS project/logstore created: OK
FC service logConfig and role bound: OK
FC writes ingest reports to OSS reports/ingest-tasks/: OK
OSS upload automatically triggers FC and creates report object: OK
Local cloud parser worker reads ingest report and uploads normalized/chunks/parse-status: OK
Cloud chunks include BMW/2020/B48 metadata: OK
Cloud chunks sync to local search cache: OK
Local API can query cloud-synced chunks: OK
Full cloud E2E smoke test upload -> trigger -> report -> parse -> chunks -> search: OK
```

Not yet verified:

```text
SLS logs written by FC
```
