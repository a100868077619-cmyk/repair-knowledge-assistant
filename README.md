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
  -> OCR/table extraction/normalization
  -> repair-aware chunker
  -> embedding worker
  -> vector store + metadata database
  -> query API
  -> web app
  -> Bailian answer generation with citations
```

## Repository Layout

```text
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
  retriever/         # 混合检索、过滤、重排
  schema/            # 数据结构与元数据定义
  eval/              # 检索质量评测

infra/
  aliyun/            # OSS、FC、数据库、向量库部署说明和脚本

docs/
  architecture.md
  chunking-rules.md
  data-schema.md
  mvp-roadmap.md
  codex-workflow.md
```

## First Milestone

先用 10 到 30 份宝马维修资料跑通闭环：

1. 上传文件到 OSS `raw/`
2. FC 接收上传事件并登记任务
3. 解析 PDF 文本和基础表格
4. 按汽修语义切分 chunk
5. 生成 embedding 并入库
6. 网页端查询并返回带出处的答案
7. 用标准问题集评估召回准确率

## Local Pipeline Demo

Run a local parse-and-chunk demo from repository root:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe scripts\local_pipeline.py samples\bmw-2020-demo\b48-oil-service.txt --output-dir data\local-pipeline-demo --source-uri oss://repair-knowledge/raw/bmw/2020/b48-oil-service.txt --brand BMW --year 2020 --engine B48 --system engine --doc-type repair_manual
```

Expected output:

```json
{
  "document_id": "doc_b48_oil_service",
  "page_count": 1,
  "chunk_count": 3
}
```
