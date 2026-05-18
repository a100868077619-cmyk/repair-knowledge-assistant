# FC OSS Ingest

OSS 上传事件触发函数。

## Responsibility

- 接收 OSS object created 事件
- 校验 bucket、object key、etag、文件类型
- 创建 ingest task
- 保证同一文件事件幂等
- 把重任务交给 worker

## Non-Goals

- 不在函数里做完整 PDF 解析
- 不在函数里做 OCR
- 不在函数里生成 embedding

## Local Test

From repository root:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest services.fc-oss-ingest.tests.test_handler
```

## Current Storage

The MVP implementation writes ingest tasks to a local JSONL file through `JsonlTaskRepository`.
Production should replace this repository with a database or queue-backed implementation while keeping the same handler contract.
