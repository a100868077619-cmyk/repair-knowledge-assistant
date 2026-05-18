# Embedding Worker

向量化任务。

## Responsibility

- 读取 chunk JSONL
- 调用 embedding 模型
- 写入向量库
- 写入或更新 chunk 元数据
- 记录 index version

