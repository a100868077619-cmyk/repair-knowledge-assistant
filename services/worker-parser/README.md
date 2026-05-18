# Parser Worker

文档解析任务。

## Responsibility

- 从 OSS 下载源文件
- 根据文件类型选择 parser
- 抽取文本、页码、标题、表格、图片引用
- 输出 normalized JSON
- 更新任务状态

## Current MVP

The current worker parses a local source file and writes normalized JSON. It is intentionally storage-agnostic so the next step can add OSS download/upload without changing the parser contract.

Run tests from repository root:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest services.worker-parser.tests.test_worker_parser
```
