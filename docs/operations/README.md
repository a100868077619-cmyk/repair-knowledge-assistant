# Operations Docs

This folder is the entry point for runtime, WSL, Aliyun, and local operations.

## Runtime

- Primary project root: `/home/hj/projects/repair-knowledge-assistant`
- Preferred runtime: `.venv/bin/python`
- Local API/web launcher with existing data: `./scripts/start_local_web_loop.sh`
- Cloud sync followed by API startup: `./scripts/start_cloud_web.sh`
- Web UI: `http://127.0.0.1:8000`
- Query API: `http://127.0.0.1:8080`
- Current local WSL disk, migration, backup/recovery boundaries, Docker checks,
  and startup quality gates: [local-wsl-environment.md](local-wsl-environment.md)

## WSL Rules

- Work WSL-first.
- Ubuntu now runs from `D:\WSL\Ubuntu\ext4.vhdx`; direct D-drive cold startup
  is confirmed, and the Linux project root is unchanged.
- `D:\WSL\Backups` is the complete backup directory, not runtime or source.
  Retain WSL program components on C:.
- From Windows use `wsl -d Ubuntu --cd /home/hj/projects/repair-knowledge-assistant --exec bash -lc '...'`.
- Verify Docker installation and daemon connectivity separately when needed.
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
