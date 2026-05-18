# Query API

面向网页端和未来手机 App 的检索问答 API。

## Responsibility

- 接收用户问题和筛选条件
- 调用 retriever 召回证据
- 返回证据、引用、原文片段和置信度

## Local Environment

Project path:

```text
/home/hj/projects/repair-knowledge-assistant
```

Python runtime:

```text
/home/hj/projects/repair-knowledge-assistant/.venv/bin/python
```

Default chunks file:

```text
/home/hj/projects/repair-knowledge-assistant/data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl
```

## Start Local API

From repository root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python services/api-query/src/api_query/server.py --host 127.0.0.1 --port 8080
```

API base URL:

```text
http://127.0.0.1:8080
```

## Endpoints

### GET `/health`

Returns API status and loaded chunk count.

```bash
curl -s http://127.0.0.1:8080/health
```

### POST `/query`

Returns answer-ready evidence from local chunks.

```bash
curl -s http://127.0.0.1:8080/query \
  -H 'Content-Type: application/json' \
  -d '{
    "question": "2020 BMW B48 oil capacity",
    "filters": {
      "brand": "BMW",
      "year": "2020",
      "engine": "B48"
    },
    "top_k": 2
  }'
```

Expected first evidence item:

```text
chunk_type: fluid_spec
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
ALIYUN_CLI=aliyun
ALIYUN_REGION=cn-beijing
UPLOAD_PREFIX=raw/bmw/2020/b48
UPLOAD_TEMP_DIR=/home/hj/projects/repair-knowledge-assistant/data/tmp-upload
```

This is for small files only. Production should use browser direct upload with temporary STS credentials.

### POST `/sync`

Synchronizes OSS `chunks/` into the local chunks JSONL used by the running API, then reloads the retriever in memory.

```bash
curl -s -X POST http://127.0.0.1:8080/sync
```

### POST `/parse-latest`

Finds the latest OSS ingest report and runs the local cloud parser worker.

```bash
curl -s -X POST http://127.0.0.1:8080/parse-latest
```

### GET `/tasks`

Lists recent ingest reports and whether each task has a parse-status report.

```bash
curl -s http://127.0.0.1:8080/tasks
```

## Run Tests

From repository root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python -m unittest services/api-query/tests/test_api_query.py
```
