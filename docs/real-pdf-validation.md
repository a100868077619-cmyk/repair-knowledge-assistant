# Real PDF Validation

This checklist moves the system from text samples to real repair PDFs.

## Input Folder

Put 1 to 3 real PDF files here:

```text
samples/real-pdf/
```

Recommended first files:

```text
BMW 2020 B48 oil capacity / maintenance PDF
BMW 2020 B48 fault code PDF
BMW 2020 torque specification PDF
```

Do not start with wiring diagrams or scanned manuals. Use text-based PDFs first.

## Run A Real PDF Smoke Test

First inspect whether the PDFs are text-based:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe scripts\inspect_real_pdfs.py
```

If `likely_scanned=true`, the current MVP parser will not be enough and OCR should be added before expecting good answers.

Example:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe infra\aliyun\cloud_e2e_smoke.py --source samples\real-pdf\your-file.pdf --object-key raw/bmw/2020/your-file-{marker}.pdf --query "2020 BMW B48 oil capacity" --expect-text "5.25 L" --brand BMW --year 2020 --engine B48 --timeout-seconds 90
```

Replace `--query` and `--expect-text` with a fact that should exist in the PDF.

## What We Are Testing

- OSS upload accepts the real PDF.
- FC trigger creates `reports/ingest-tasks/*.json`.
- Parser worker downloads and parses the PDF.
- `normalized/*.json` keeps page-aware text.
- `chunks/*.jsonl` includes source URI and page number.
- Search can retrieve the expected fact from the uploaded PDF.

## Pass Criteria

- `parse_status.status` is `PARSED`.
- `page_count` is greater than 0.
- `chunk_count` is greater than 0.
- Matching result `source_uri` equals the uploaded PDF.
- Matching result text contains the expected known answer.

## Common Failures

- `chunk_count=0`: PDF may be scanned or text extraction failed.
- Wrong page text: PDF layout extraction needs PyMuPDF or OCR.
- Missing table header: table-specific parser is needed.
- Metadata missing: object key path needs brand/year/engine convention.
- No matching result: chunking or query filters are too strict.

## Naming Convention

Use OSS paths like:

```text
raw/bmw/2020/<engine-or-model>/<document-name>.pdf
```

Example:

```text
raw/bmw/2020/b48/oil-capacity-{marker}.pdf
```
