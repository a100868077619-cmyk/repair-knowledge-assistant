# Query API

面向网页端和未来手机 App 的检索问答 API。

## Responsibility

- 接收用户问题和筛选条件
- 抽取结构化查询条件
- 调用 retriever 召回证据
- 调用 Bailian 生成答案
- 返回答案、引用、原文片段和置信度

## Production Rule

生产模式下，如果没有可靠来源 chunk，不返回编造答案。

## Local Environment

Project path:

```text
C:\Users\55036\Documents\Codex\2026-05-17\new-chat\repair-knowledge-assistant
```

Python runtime:

```text
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe
```

Default chunks file:

```text
C:\Users\55036\Documents\Codex\2026-05-17\new-chat\repair-knowledge-assistant\data\local-pipeline-demo\doc_b48_oil_service.chunks.jsonl
```

## Start Local API

From repository root:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe services\api-query\src\api_query\server.py --host 127.0.0.1 --port 8080
```

API base URL:

```text
http://127.0.0.1:8080
```

This command has been verified locally against the sample chunks file.

## Endpoints

### GET `/health`

Returns API status and loaded chunk count.

PowerShell:

```powershell
Invoke-RestMethod -Method GET -Uri http://127.0.0.1:8080/health
```

### POST `/query`

Returns answer-ready evidence from local chunks.

PowerShell:

```powershell
$body = @{
  question = "2020 BMW B48 oil capacity"
  filters = @{
    brand = "BMW"
    year = "2020"
    engine = "B48"
  }
  top_k = 2
} | ConvertTo-Json -Depth 5

Invoke-RestMethod -Method POST -Uri http://127.0.0.1:8080/query -Body $body -ContentType "application/json"
```

Expected first evidence item:

```text
chunk_type: spec_table
text: Capacity with filter: 5.25 L
source_file: b48-oil-service.txt
page_start: 1
```

### POST `/upload`

Small-step upload endpoint for local MVP. The browser sends `.txt` or `.pdf` to the local API, and the API uploads it to OSS with Aliyun CLI.

Default OSS target:

```text
oss://repair-knowledge-dev/raw/bmw/2020/b48/<filename>
```

Environment overrides:

```text
ALIYUN_CLI=C:\aliyun-cli\aliyun.exe
ALIYUN_REGION=cn-beijing
UPLOAD_PREFIX=raw/bmw/2020/b48
```

This is for small files only. Production should use browser direct upload with temporary STS credentials.

Verified upload smoke:

```text
source_uri: oss://repair-knowledge-dev/raw/bmw/2020/b48/upload-smoke-20260517.txt
ingest_report: reports/ingest-tasks/tsk_repair_knowledge_dev_raw_bmw_2020_b48_upload_smoke_20260517_txt_a6e6231204595a91d33e88e057b9824f.json
```

### POST `/sync`

Synchronizes OSS `chunks/` into the local chunks JSONL used by the running API, then reloads the retriever in memory.

PowerShell:

```powershell
Invoke-RestMethod -Method POST -Uri http://127.0.0.1:8080/sync
```

### POST `/parse-latest`

Finds the latest OSS ingest report and runs the local cloud parser worker.

PowerShell:

```powershell
Invoke-RestMethod -Method POST -Uri http://127.0.0.1:8080/parse-latest
```

### GET `/tasks`

Lists recent ingest reports and whether each task has a parse-status report.

PowerShell:

```powershell
Invoke-RestMethod -Method GET -Uri http://127.0.0.1:8080/tasks
```

## Run Tests

From repository root:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest services.api-query.tests.test_api_query
```
