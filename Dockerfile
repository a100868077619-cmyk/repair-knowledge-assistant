# 汽修资料助手 - Dockerfile
FROM python:3.14-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-chi-sim \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    pypdfium2 pypdf pdfplumber pytesseract reportlab \
    pillow cryptography cffi charset_normalizer packaging

# 复制代码
COPY packages/ /app/packages/
COPY services/api-query/ /app/services/api-query/
COPY config/ /app/config/
COPY infra/ /app/infra/

# data 目录通过 volume 挂载，不拷入镜像
RUN mkdir -p /app/data

EXPOSE 8080

CMD ["python", "services/api-query/src/api_query/server.py", \
     "--host", "0.0.0.0", "--port", "8080", \
     "--chunks", "/app/data/cloud-search/combined_chunks.jsonl"]
