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
