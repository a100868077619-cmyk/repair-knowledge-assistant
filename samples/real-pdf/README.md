# Real PDF Samples

Put 1 to 3 real repair PDFs in this folder for cloud validation.

## Start With

- Text-based PDF repair manual pages
- Known factual answer, such as oil capacity or torque value
- BMW / 2020 / B48 documents if possible, because current smoke defaults use that metadata

## Avoid First

- Scanned-only PDF
- Wiring diagrams
- Huge manuals over hundreds of MB
- Mixed-model catalog files with unclear applicability

## Inspect PDFs

From repository root:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe scripts\inspect_real_pdfs.py
```

If `likely_scanned=true`, OCR is needed before expecting good results.

## Run Cloud Smoke

Example:

```powershell
C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe infra\aliyun\cloud_e2e_smoke.py --source samples\real-pdf\your-file.pdf --object-key raw/bmw/2020/b48/your-file-{marker}.pdf --query "2020 BMW B48 oil capacity" --expect-text "5.25 L" --brand BMW --year 2020 --engine B48 --timeout-seconds 90
```

