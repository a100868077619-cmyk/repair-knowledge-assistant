# Architecture

## Product Objective

本系统面向汽修门店和修理工，目标是把大量维修资料变成可检索、可引用、可核验的技术问答系统。系统回答必须尽量基于原始资料，避免泛泛生成。

核心输出包括：

- 精确答案
- 适用车型、年份、发动机、系统
- 来源文件和页码
- 原文片段
- 置信度
- 多版本资料冲突提示

## High-Level Flow

```text
User uploads document to OSS raw/
  -> OSS event triggers Function Compute
  -> FC validates event and creates an ingest task
  -> Parser worker reads source file from OSS
  -> Parser extracts text, tables, images, and page layout
  -> Normalizer creates clean document units
  -> Chunker creates repair-aware chunks
  -> Embedding worker creates vectors
  -> Vector store stores embeddings
  -> Metadata DB stores source, page, model, year, engine, doc type
  -> Web user asks a repair question
  -> Query API extracts structured filters
  -> Retriever performs metadata filtering + hybrid retrieval + rerank
  -> Bailian generates answer from retrieved evidence only
  -> API returns answer with citations
```

## Key Design Decisions

### OSS Is The Source Of Truth For Files

100GB 维修资料不进入 Git。OSS 保存原始资料、中间产物、切分结果和批处理报告。代码仓库只保存工程代码、配置模板、少量样例和测试数据。

### FC Handles Events, Not Heavy Parsing

OSS 上传触发 FC 后，FC 只做校验、登记和投递任务。PDF 解析、OCR、表格抽取、向量化等耗时任务交给 worker，避免上传高峰时函数超时。

### Retrieval Must Be Metadata-Aware

汽修问题天然带有品牌、年份、车型、发动机、系统部位和资料类型。检索必须先利用结构化过滤，再做向量召回。

### Bailian Is The Reasoning And Answer Layer

百炼用于查询理解、答案组织和必要的语言生成。资料解析、chunk 控制、元数据、向量库和评测体系由本工程掌控，便于追查错误。

## Runtime Components

### Web Repair App

修理工使用的查询界面。第一版包含搜索框、答案区、来源区、原文片段区和筛选条件区。

### Admin Console

资料管理后台。第一版包含上传记录、解析状态、失败任务、chunk 预览和评测结果。

### FC OSS Ingest

接收 OSS 上传事件，提取 bucket、object key、文件大小、etag、上传时间，写入任务表。

### Parser Worker

根据文件类型调用不同 parser：

- PDF: text, layout, tables, images
- Word: headings and paragraphs
- Excel: sheets and tables
- Image/scanned PDF: OCR
- HTML: DOM sections

### Chunker

把标准化内容切为可检索单元，并写入结构化元数据。它是本系统质量的核心。

### Retriever

检索流程：

1. 解析用户问题中的结构化条件
2. 元数据过滤
3. 向量召回
4. 关键词和数值召回补充
5. rerank
6. 上下文组装

### Bailian Client

统一封装百炼调用，包括 query rewrite、answer generation、citation checking 和 fallback 策略。

## Failure Handling

所有任务必须可重试、可追踪、可人工干预。失败文件进入 `quarantine/` 或标记为 `FAILED`，后台显示失败原因。

## Production Concerns

- 权限使用 RAM 最小授权
- OSS 原始资料加密存储
- API 鉴权和访问日志
- 答案保留引用链路
- 每次 chunker 规则升级需要重建索引版本
- 向量库和元数据数据库都需要备份

