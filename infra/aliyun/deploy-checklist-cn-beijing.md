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

Windows PowerShell check:

```text
aliyun: C:\aliyun-cli\aliyun.exe
ossutil: not found
wsl: no usable distro found from current shell
```

Before automatic deployment, install and configure either:

- Aliyun CLI and ossutil on Windows
- Aliyun CLI and ossutil inside Ubuntu/WSL

## Safe Credential Rule

Do not write AccessKeyId or AccessKeySecret into repository files.

Use one of these instead:

- `aliyun configure` on your own machine
- RAM user with minimum permissions
- temporary STS credentials configured locally

## Build Package In Ubuntu/WSL

If the project is mounted under WSL:

```bash
cd /mnt/c/Users/55036/Documents/Codex/2026-05-17/new-chat/repair-knowledge-assistant
bash infra/aliyun/build_fc_oss_ingest.sh
```

Expected output:

```text
infra/aliyun/dist/fc-oss-ingest.zip
```

## Build Package In Windows PowerShell

```powershell
powershell -ExecutionPolicy Bypass -File infra\aliyun\build_fc_oss_ingest.ps1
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
Suffix: .pdf first, then add .txt for smoke tests if needed
```

## Smoke Test

Upload a small test file to:

```text
oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service.txt
```

Expected FC log:

```json
{
  "created": true,
  "task": {
    "bucket": "repair-knowledge-dev",
    "object_key": "raw/bmw/2020/b48-oil-service.txt",
    "status": "PENDING"
  }
}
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

Reason:

```text
SLS logConfig is now present, but GetLogs still returns [] and logstore used storage is 0.
Direct InvokeFunction and OSS-triggered report writing work, so SLS log delivery is not blocking the ingest loop.
```

Created observability resources:

```text
SLS project: repair-knowledge-logs-1381476739914857-cn-beijing
SLS logstore: fc-process-materials
RAM role bound to FC service: acs:ram::1381476739914857:role/fc-oss-role
Attached policy for logging: AliyunLogFullAccess
```

Successful automatic trigger report:

```text
oss://repair-knowledge-dev/reports/ingest-tasks/tsk_repair_knowledge_dev_raw_bmw_2020_b48_oil_service_autotrigger_20260517_1848_txt_8cdba06fb9f0a73b38867b4192ca243f.json
```

## Next Input Needed

Please confirm where you installed the tools:

```text
aliyun CLI installed on: Windows or Ubuntu
ossutil installed on: Windows or Ubuntu
```
