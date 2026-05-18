# Web Repair App

修理工查询网页端。

## MVP Scope

- 输入自然语言汽修问题
- 上传小型 `.txt` / `.pdf` 资料到 OSS
- 可选筛选品牌、年份、车型、发动机
- 展示答案
- 展示来源文件、页码、原文片段
- 展示置信度和多版本提示

## User Interface Principles

- 第一屏就是查询工作台，不做营销页
- 答案必须和引用并列展示
- 来源比模型表达更重要
- 移动端优先考虑单手查询和快速复制结果

## Local Run

Recommended cloud-backed run from repository root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_cloud_web.ps1
```

This command syncs OSS `chunks/` into:

```text
data\cloud-search\combined_chunks.jsonl
```

Then it starts the local API with that cloud-synced chunks file.

Upload behavior:

```text
Browser -> local api-query /upload -> Aliyun CLI -> OSS raw/bmw/2020/b48/
```

After uploading, FC creates an ingest report. Run the parser worker or smoke script to produce searchable chunks.

Use `解析最新任务` after FC creates an ingest report. Then use `同步云端 chunks` to refresh the running API without restarting it.

Verified small-step upload:

```text
POST /upload -> oss://repair-knowledge-dev/raw/bmw/2020/b48/upload-smoke-20260517.txt
FC report -> reports/ingest-tasks/tsk_repair_knowledge_dev_raw_bmw_2020_b48_upload_smoke_20260517_txt_a6e6231204595a91d33e88e057b9824f.json
```

Open:

```text
C:\Users\55036\Documents\Codex\2026-05-17\new-chat\repair-knowledge-assistant\apps\web-repair\index.html
```

Alternative local demo API from repository root:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe services\api-query\src\api_query\server.py --host 127.0.0.1 --port 8080
```

Default query:

```text
2020 BMW B48 oil capacity
```

Expected first evidence:

```text
Capacity with filter: 5.25 L
source: b48-oil-service.txt
page: 1
```
