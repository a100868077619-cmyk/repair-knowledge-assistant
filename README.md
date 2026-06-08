# Repair Knowledge Assistant

汽修资料智能检索系统，用于把维修手册、保养数据、故障码、电路图、零件资料等文档沉淀为可追溯的问答能力。

## Goal

修理工在网页端输入问题，例如“2020 年宝马 B48 发动机机油加注量是多少”，系统返回准确答案，并附带来源文件、页码、适用车型、原文片段和置信度。

## Architecture

```text
OSS raw upload
  -> FC OSS trigger
  -> ingest task
  -> parser worker
  -> normalization
  -> repair-aware chunker
  -> local/cloud chunk sync
  -> query API
  -> web app
```

## Repository Layout

```text
AGENTS.md             # AI/Codex session operating manual
PROJECT_HANDOFF.md    # durable verified project memory
NEXT_STEPS.md         # immediate task queue

apps/
  web-repair/        # 修理工查询网页端
  admin-console/     # 资料管理、任务状态、错误处理后台

services/
  fc-oss-ingest/     # OSS 上传触发函数
  api-query/         # 检索问答 API
  worker-parser/     # 文档解析任务
  worker-embedding/  # 向量化任务

packages/
  bailian-client/    # 阿里云百炼调用封装
  chunker/           # 汽修资料切分规则
  document-parser/   # PDF/Word/Excel/图片解析
  retriever/         # 检索、过滤、重排
  schema/            # 数据结构与元数据定义
  eval/              # 检索质量评测

infra/
  aliyun/            # OSS、FC、部署脚本和云端 smoke

docs/
  project-system/    # file-first project navigation
  architecture/      # architecture index and system docs
  catalog/           # vehicle/repair/material/query intent docs
  retrieval/         # retrieval, rerank, trace, truth-policy docs
  acceptance/        # real web-loop acceptance records and benchmark links
  operations/        # WSL, Aliyun, runtime and deployment notes
  architecture.md
  chunking-rules.md
  data-schema.md
  mvp-roadmap.md
  codex-workflow.md

src/
  README.md          # source-code entry map; actual code lives in apps/services/packages

tests/
  README.md          # test entry map; actual tests live beside packages/services

reports/
  README.md          # durable run reports; large/raw outputs stay in OSS or data/
```

For new AI sessions, start with `AGENTS.md`, `PROJECT_HANDOFF.md`,
`NEXT_STEPS.md`, `docs/project-system/PROJECT_CONSTITUTION.md`, and
`docs/project-system/README.md`. Treat those files as the project memory
instead of relying on chat history.

## WSL Run

Current working repository root:

```text
/home/hj/projects/repair-knowledge-assistant
```

Recommended startup flow:

```bash
cd /home/hj/projects/repair-knowledge-assistant
./scripts/start_cloud_web.sh
```

## Current Closed Loop

1. Upload `.txt` or small `.pdf` files from the web page to OSS `raw/`
2. OSS trigger creates an ingest task report
3. Run `解析最新任务` or `infra/aliyun/cloud_parse_worker.py` to parse the latest task
4. Sync cloud chunks into the local API dataset
5. Query evidence from the web UI with structured filters

## Local Pipeline Demo

Run a local parse-and-chunk demo from the WSL repository root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
python3 scripts/local_pipeline.py \
  samples/bmw-2020-demo/b48-oil-service.txt \
  --output-dir data/local-pipeline-demo \
  --source-uri oss://repair-knowledge/raw/bmw/2020/b48-oil-service.txt \
  --brand BMW \
  --year 2020 \
  --engine B48 \
  --system engine \
  --doc-type repair_manual
```

Expected output:

```json
{
  "document_id": "doc_b48_oil_service",
  "page_count": 1,
  "chunk_count": 3
}
```
