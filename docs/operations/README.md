# Operations Docs

This folder is the entry point for runtime, WSL, Aliyun, and local operations.

## Runtime

- Primary project root: `/home/hj/projects/repair-knowledge-assistant`
- Preferred runtime: `.venv/bin/python`
- Web loop launcher: `./scripts/start_cloud_web.sh`
- Web UI: `http://127.0.0.1:8000`
- Query API: `http://127.0.0.1:8080`

## WSL Rules

- Work WSL-first.
- Do not use Windows fallback paths for project runtime.
- Check PDF readiness with `.venv/bin/python scripts/check_pdf_runtime.py`.
- Poppler commands required for PDF page/text work: `pdfinfo`, `pdftotext`, `pdftoppm`.
- Use `docs/operations/troubleshooting.md` for common WSL, PDF, VS Code, and
  local loop failures.

## Aliyun

- Region: `cn-beijing`
- OSS bucket: `repair-knowledge-dev`
- FC service: `repair-knowledge`
- FC function: `process-materials`
- Public ECS/Nginx repair-web runbook:
  `docs/operations/ecs-nginx-repair-web-runbook.md`
- WeChat/mobile public-entry runbook:
  `docs/operations/wechat-public-entry.md`

Do not paste secrets into docs or commits. Confirm remote/GitHub network access
before running remote Git operations.
