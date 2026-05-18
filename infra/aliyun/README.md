# Aliyun Infrastructure

阿里云基础设施说明。

## Components

- OSS bucket
- Function Compute
- Metadata database
- Queue or task table
- Vector store
- Bailian API access
- RAM policies

## OSS Layout

```text
raw/
ocr/
normalized/
chunks/
index-input/
reports/
quarantine/
```

## Real Cloud Loop

Start with the smallest real cloud loop:

[real-cloud-loop.md](real-cloud-loop.md)

Build package from WSL:

```bash
cd /home/hj/projects/repair-knowledge-assistant
./infra/aliyun/build_fc_oss_ingest.sh
```
