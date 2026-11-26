# Troubleshooting

This quick reference is for WSL, PDF parsing, VS Code, and local loop failures.
Keep entries short and command-first.

## Confirm The Right Runtime

Expected project root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
pwd
```

Expected Python:

```bash
.venv/bin/python --version
```

If commands are being run from Windows paths, switch to Ubuntu / WSL first.

From Windows:

```powershell
wsl -d Ubuntu --cd /home/hj/projects/repair-knowledge-assistant --exec bash -lc 'pwd; git rev-parse --show-toplevel; git status --short; .venv/bin/python --version'
```

After the local migration, Ubuntu runs from `D:\WSL\Ubuntu\ext4.vhdx` with
unchanged Linux paths. Do not use `D:\WSL\Backups` or `/mnt/d/...` as the main
repository, or recreate the old C-drive compatibility disk link. Keep the C-drive
WSL program components. Use [local environment gates](local-wsl-environment.md)
to check service connections and startup; check Docker separately if required.

## VS Code Opens An Empty File

Common cause: VS Code opened a single wrong-path file instead of the WSL project
folder.

Open the project folder from Ubuntu:

```bash
cd /home/hj/projects/repair-knowledge-assistant
code .
```

Or open this folder in VS Code:

```text
\\wsl.localhost\Ubuntu\home\hj\projects\repair-knowledge-assistant
```

Then open files from the VS Code Explorer.

## PDF Runtime Missing

Check readiness:

```bash
.venv/bin/python scripts/check_pdf_runtime.py
```

Install expected WSL tools and Python packages:

```bash
sudo apt-get update
sudo apt-get install -y poppler-utils fonts-noto-cjk
.venv/bin/python -m pip install pypdf reportlab
fc-cache -fv
```

Expected Poppler commands:

```bash
pdfinfo -v
pdftotext -v
pdftoppm -v
```

## PDF Text Is Garbled

Some PDFs do not contain clean embedded text. Do not use garbled extraction as
retrieval-quality acceptance proof.

Use a clean PDF sample first, then record damaged or garbled examples as failure
cases when they matter.

## Chinese Text Or Fonts Look Wrong

Check whether the issue is extraction, rendering, or editor display:

```bash
.venv/bin/python scripts/check_pdf_runtime.py
```

If PDF page snapshots show square boxes while normal web text is readable, WSL
is usually missing a CJK render font. Install and refresh font cache:

```bash
sudo apt-get update
sudo apt-get install -y fonts-noto-cjk
fc-cache -fv
```

Then remove the affected cached page images and re-query so Poppler renders the
PDF pages again:

```bash
rm -rf data/page-images/<affected-cache-folder>
```

If page rendering works but extracted text is broken, treat the PDF as an
extraction-quality issue. If rendering itself fails, check Poppler installation
and system fonts before accepting the result.

## API Or Web Loop Is Not Responding

Start the current local loop from WSL:

```bash
./scripts/start_cloud_web.sh
```

Check the API:

```bash
curl http://127.0.0.1:8080/health
curl http://127.0.0.1:8080/tasks
```

Web UI:

```text
http://127.0.0.1:8000
```

If the browser says connection refused after startup, use the stricter local
launcher. It now waits for `/health` and prints recent logs on failure:

```bash
./scripts/start_local_web_loop.sh
```

## Upload Classification Panel Is Empty

Symptoms:

- "资料归属声明" expands but brand/family/model/system/doc-type selects are empty
- query area may also show `API 未连接` or `Failed to fetch`

Check the local page/API pair first. On this machine there are two common local
entry pairs:

```text
http://127.0.0.1:8000  ->  http://127.0.0.1:8080
http://127.0.0.1:8010  ->  http://127.0.0.1:8081
```

Verify the intended API responds:

```bash
curl -fsS http://127.0.0.1:8080/catalog/upload-schema | head
curl -fsS http://127.0.0.1:8081/catalog/upload-schema | head
```

If `8000` is occupied by another local project, start the repair web on the
alternate pair:

```bash
WEB_PORT=8010 API_PORT=8081 ./scripts/start_local_web_loop.sh
```

If the API is healthy but the panel is still empty, treat it as a frontend
bundle/cache issue before changing catalog data:

1. verify the page fetched the newest `app.js` and `sw.js` asset versions
2. reload using a fresh query parameter such as:

   ```text
   http://127.0.0.1:8010/?reload=20260606v7
   ```

3. if needed, bump the static asset version strings in:
   - `apps/web-repair/index.html`
   - `apps/web-repair/sw.js`
   - `apps/web-repair/app.js`

Known local root causes already seen:

- `loadUploadSchema()` missing from frontend initialization
- wrong local port inference, especially `8010` not mapping to `8081`
- stale service-worker cache preserving an older frontend shell

## Upstream API Returns 503

When an external proxy or model gateway reports errors like
`503 Service Unavailable` or `Upstream error 503`, split the problem into
DNS, TCP, TLS, and HTTP attempts first:

```bash
.venv/bin/python scripts/diagnose_upstream_api.py \
  --url https://api.meding.site/v1/responses \
  --attempts 5
```

Interpretation:

- `dns.ok=true`, `tcp.ok=true`, `tls.ok=true`, but some `http_attempts` return
  `503`: the gateway is reachable and the upstream service is unstable.
- DNS/TCP/TLS fails before HTTP: treat it as local network, DNS, firewall, or
  certificate trouble first.
- Mixed HTTP results across attempts, such as `404` then `503`: the edge is up,
  but the routed backend is intermittent.

## Cloud Work Looks Stuck

Before changing Aliyun resources, explain the risk and confirm the intended
operation.

Check local task reports and parse status first. Do not start full 100GB
ingestion while debugging the small loop.

## When The Correct Fix Is Unclear

Stop and ask. Do not add fallback logic to hide missing context, damaged input,
unavailable services, or unresolved design choices.
