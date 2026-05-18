from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import sys
from typing import Any
from urllib.parse import urlparse

from retriever import LocalRetriever

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "packages" / "verification"))
sys.path.insert(0, str(ROOT / "packages" / "observability"))

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
SUPPORTED_UPLOAD_SUFFIXES = {".txt", ".pdf"}
DEFAULT_UPLOAD_TIMEOUT_SECONDS = 180


def create_handler(chunks_path: Path):
    from observability import build_query_trace, write_query_trace
    from verification import verify_evidence

    retriever_holder = {"retriever": LocalRetriever.from_jsonl(chunks_path)}
    root = chunks_path.resolve().parents[2] if "data" in chunks_path.parts else Path.cwd()

    class QueryHandler(BaseHTTPRequestHandler):
        server_version = "RepairQueryAPI/0.1"

        def do_OPTIONS(self) -> None:
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors_headers()
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "chunks_path": str(chunks_path),
                        "chunk_count": len(retriever_holder["retriever"].chunks),
                    },
                )
                return

            if parsed.path == "/tasks":
                try:
                    self._send_json(HTTPStatus.OK, {"tasks": _list_tasks()})
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"List tasks failed: {exc}"},
                    )
                return

            if parsed.path.startswith("/tasks/"):
                task_id = parsed.path.rsplit("/", 1)[-1].strip()
                if not task_id:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Task id is required."})
                    return
                try:
                    detail = _load_task_detail(task_id)
                    self._send_json(HTTPStatus.OK, detail)
                except FileNotFoundError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Load task detail failed: {exc}"},
                    )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/sync":
                self._handle_sync()
                return

            if parsed.path == "/parse-latest":
                self._handle_parse_latest()
                return

            if parsed.path == "/upload":
                self._handle_upload()
                return

            if parsed.path != "/query":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return

            started_at = time.perf_counter()
            try:
                payload = self._read_json()
                question = str(payload.get("question", "")).strip()
                if not question:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Field 'question' is required."},
                    )
                    return

                filters = _clean_filters(payload.get("filters", {}))
                top_k = int(payload.get("top_k", 5))
                results = retriever_holder["retriever"].search(question, filters=filters, top_k=top_k)
                evidence = [result.to_dict() for result in results]
                verification = verify_evidence(
                    evidence,
                    filters=filters,
                    min_source_priority=_min_source_priority(payload),
                )
                verification_payload = verification.to_dict()
                trace = build_query_trace(
                    question=question,
                    filters=filters,
                    top_k=top_k,
                    evidence=evidence,
                    verification=verification_payload,
                    duration_ms=(time.perf_counter() - started_at) * 1000,
                )
                _write_query_trace(trace, write_query_trace)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "question": question,
                        "filters": filters,
                        "answer_mode": "evidence_only",
                        "trace_id": trace["trace_id"],
                        "verification": verification_payload,
                        "evidence": evidence,
                    },
                )
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Internal server error: {exc}"},
                )

        def _handle_upload(self) -> None:
            try:
                content_type = self.headers.get("Content-Type", "")
                if "multipart/form-data" not in content_type:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Content-Type must be multipart/form-data."},
                    )
                    return

                upload = _parse_multipart_upload(
                    self.rfile.read(int(self.headers.get("Content-Length", "0"))),
                    content_type,
                )
                object_key = _build_upload_object_key(upload["filename"])
                temp_dir = _upload_temp_dir()
                local_path = temp_dir / upload["filename"]
                try:
                    local_path.write_bytes(upload["content"])
                    destination = f"oss://repair-knowledge-dev/{object_key}"
                    _run_upload(local_path, destination)
                finally:
                    if local_path.exists():
                        local_path.unlink()

                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "uploaded",
                        "filename": upload["filename"],
                        "object_key": object_key,
                        "source_uri": f"oss://repair-knowledge-dev/{object_key}",
                        "next": "FC will create an ingest report under reports/ingest-tasks/.",
                    },
                )
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except RuntimeError as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Unexpected upload error: {exc}"},
                )

        def _handle_sync(self) -> None:
            try:
                _sync_cloud_chunks(chunks_path)
                retriever_holder["retriever"] = LocalRetriever.from_jsonl(chunks_path)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "synced",
                        "chunks_path": str(chunks_path),
                        "chunk_count": len(retriever_holder["retriever"].chunks),
                    },
                )
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Sync failed: {exc}"},
                )

        def _handle_parse_latest(self) -> None:
            try:
                report_uri = _latest_ingest_report_uri()
                result = _run_parse_worker(root, report_uri)
                self._send_json(HTTPStatus.OK, result)
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Parse latest failed: {exc}"},
                )

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _read_json(self) -> dict[str, Any]:
            content_length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(content_length)
            if not raw_body:
                return {}
            return json.loads(raw_body.decode("utf-8"))

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

    return QueryHandler


def _query_trace_path() -> Path:
    configured = os.environ.get("RETRIEVAL_TRACE_PATH")
    if configured:
        return Path(configured)
    return ROOT / "data" / "observability" / "retrieval_traces.jsonl"


def _write_query_trace(trace: dict[str, Any], writer) -> None:
    try:
        writer(trace, _query_trace_path())
    except Exception:
        return


def _min_source_priority(payload: dict[str, Any]) -> int | None:
    value = payload.get("min_source_priority")
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError("Field 'min_source_priority' must be an integer.")


def _parse_multipart_upload(body: bytes, content_type: str) -> dict[str, Any]:
    boundary_marker = "boundary="
    if boundary_marker not in content_type:
        raise ValueError("Missing multipart boundary.")
    boundary = content_type.split(boundary_marker, 1)[1].strip().strip('"')
    delimiter = f"--{boundary}".encode("utf-8")

    for part in body.split(delimiter):
        if b'Content-Disposition:' not in part or b'name="file"' not in part:
            continue
        headers, content = part.split(b"\r\n\r\n", 1)
        content = content.rsplit(b"\r\n", 1)[0]
        disposition = headers.decode("utf-8", errors="ignore")
        filename = _extract_filename(disposition)
        if not filename:
            raise ValueError("Uploaded file must have a filename.")
        safe_name = Path(filename).name
        suffix = Path(safe_name).suffix.lower()
        if suffix not in SUPPORTED_UPLOAD_SUFFIXES:
            raise ValueError("Only .txt and .pdf files are supported in this small-step upload.")
        if not content:
            raise ValueError("Uploaded file is empty.")
        if suffix == ".pdf" and not content.startswith(b"%PDF"):
            raise ValueError("The selected .pdf file does not look like a valid PDF.")
        if len(content) > MAX_UPLOAD_BYTES:
            raise ValueError("File is too large for local upload MVP. Limit is 50MB.")
        return {"filename": safe_name, "content": content}

    raise ValueError("No file field found in multipart body.")


def _extract_filename(disposition: str) -> str | None:
    disposition_line = next(
        (line for line in disposition.splitlines() if line.lower().startswith("content-disposition:")),
        "",
    )
    for item in disposition_line.split(";"):
        item = item.strip()
        if item.startswith("filename="):
            return item.split("=", 1)[1].strip().strip('"')
    return None


def _python_executable() -> str:
    configured = os.environ.get("PYTHON_EXE")
    if configured:
        if configured in {"python", "python3"} or Path(configured).exists():
            return configured
        return configured

    candidates = [
        str(ROOT / ".venv" / "bin" / "python"),
        "python3",
        "/usr/bin/python3",
    ]
    for candidate in candidates:
        if candidate in {"python", "python3"}:
            return candidate
        if Path(candidate).exists():
            return candidate
    return "python3"


def _aliyun_cli_path() -> str:
    configured = os.environ.get("ALIYUN_CLI")
    if configured:
        if configured == "aliyun" or Path(configured).exists():
            return configured
        return configured

    candidates = [
        "aliyun",
        str(Path.home() / ".local" / "bin" / "aliyun"),
    ]
    for candidate in candidates:
        if candidate == "aliyun":
            return candidate
        if Path(candidate).exists():
            return candidate
    return "aliyun"


def _build_upload_object_key(filename: str) -> str:
    safe_name = "".join(char if char.isalnum() or char in ".-_" else "-" for char in filename)
    suffix = Path(safe_name).suffix.lower()
    stem = Path(safe_name).stem.lower()
    unique_suffix = f"{time.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8]}"
    prefix = os.environ.get("UPLOAD_PREFIX", "raw/inbox")
    return f"{prefix.strip('/')}/{stem}-{unique_suffix}{suffix}"


def _upload_timeout_seconds() -> int:
    raw_value = os.environ.get("UPLOAD_TIMEOUT_SECONDS", str(DEFAULT_UPLOAD_TIMEOUT_SECONDS))
    try:
        timeout = int(raw_value)
    except ValueError:
        return DEFAULT_UPLOAD_TIMEOUT_SECONDS
    if timeout <= 0:
        return DEFAULT_UPLOAD_TIMEOUT_SECONDS
    return timeout


def _truncate_cli_output(value: str | bytes | None, limit: int = 1200) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    cleaned = value.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit] + "...<truncated>"


def _run_upload(local_path: Path, destination: str) -> None:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    timeout_seconds = _upload_timeout_seconds()
    source_path = Path(local_path)
    if not source_path.is_absolute():
        source_path = source_path.resolve()
    command = [
        aliyun,
        "oss",
        "cp",
        str(source_path),
        destination,
        "--region",
        region,
        "--force",
    ]
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        partial_stdout = _truncate_cli_output(exc.stdout)
        partial_stderr = _truncate_cli_output(exc.stderr)
        file_size_bytes = source_path.stat().st_size if source_path.exists() else None
        details = [
            f"Aliyun OSS upload timed out after {timeout_seconds}s for {destination}.",
            f"local_path={source_path}",
            f"file_size_bytes={file_size_bytes}",
            f"command={' '.join(command)}",
        ]
        if partial_stdout:
            details.append(f"partial_stdout={partial_stdout}")
        if partial_stderr:
            details.append(f"partial_stderr={partial_stderr}")
        details.append(
            "If no new ingest task appears, treat this as a real upload failure instead of a false timeout."
        )
        raise RuntimeError(" ".join(details)) from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        if not detail:
            detail = f"aliyun oss cp exited with code {completed.returncode} and no output."
        raise RuntimeError(f"Aliyun OSS upload failed: {detail}")


def _upload_temp_dir() -> Path:
    configured = os.environ.get("UPLOAD_TEMP_DIR")
    if configured:
        path = Path(configured)
        path.mkdir(parents=True, exist_ok=True)
        return path

    fallback = ROOT / "data" / "tmp-upload"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def _sync_cloud_chunks(chunks_path: Path) -> None:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    bucket = os.environ.get("OSS_BUCKET", "repair-knowledge-dev")
    chunks_dir = chunks_path.parent / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    command = [
        aliyun,
        "oss",
        "cp",
        f"oss://{bucket}/chunks/",
        str(chunks_dir),
        "--region",
        region,
        "--recursive",
        "--force",
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)

    merged_by_id: dict[str, str] = {}
    if chunks_path.exists():
        for line in chunks_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            chunk_id = record.get("chunk_id")
            if chunk_id:
                merged_by_id[str(chunk_id)] = json.dumps(record, ensure_ascii=False)

    files = sorted(chunks_dir.glob("*.jsonl"))
    chunks_path.parent.mkdir(parents=True, exist_ok=True)
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            chunk_id = record.get("chunk_id")
            if chunk_id and str(chunk_id) not in merged_by_id:
                merged_by_id[str(chunk_id)] = json.dumps(record, ensure_ascii=False)

    with chunks_path.open("w", encoding="utf-8") as handle:
        for line in merged_by_id.values():
            handle.write(line + "\n")


def _latest_ingest_report_uri() -> str:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    bucket = os.environ.get("OSS_BUCKET", "repair-knowledge-dev")
    command = [
        aliyun,
        "oss",
        "ls",
        f"oss://{bucket}/reports/ingest-tasks/",
        "--region",
        region,
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)
    candidates: list[tuple[str, str]] = []
    for line in completed.stdout.splitlines():
        if not line.strip().endswith(".json"):
            continue
        parts = line.split()
        if len(parts) >= 7:
            timestamp = f"{parts[0]} {parts[1]} {parts[2]}"
            candidates.append((timestamp, parts[-1]))
    if not candidates:
        raise RuntimeError("No ingest reports found.")
    return sorted(candidates, key=lambda item: item[0])[-1][1]


def _list_tasks(limit: int = 20) -> list[dict[str, Any]]:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    bucket = os.environ.get("OSS_BUCKET", "repair-knowledge-dev")
    ingest_listing = _oss_ls(aliyun, region, f"oss://{bucket}/reports/ingest-tasks/")
    parse_listing = _oss_ls(aliyun, region, f"oss://{bucket}/reports/parse-status/")

    parsed_task_ids = {
        Path(item["uri"]).stem
        for item in parse_listing
        if item["uri"].endswith(".json")
    }
    tasks: list[dict[str, Any]] = []
    for item in ingest_listing:
        if not item["uri"].endswith(".json"):
            continue
        task_id = Path(item["uri"]).stem
        tasks.append(
            {
                "task_id": task_id,
                "ingest_report_uri": item["uri"],
                "last_modified": item["last_modified"],
                "size": item["size"],
                "parsed": task_id in parsed_task_ids,
            }
        )
    return sorted(tasks, key=lambda task: task["last_modified"], reverse=True)[:limit]


def _load_task_detail(task_id: str) -> dict[str, Any]:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    bucket = os.environ.get("OSS_BUCKET", "repair-knowledge-dev")
    parse_status_uri = f"oss://{bucket}/reports/parse-status/{task_id}.json"

    with tempfile.TemporaryDirectory() as temp_dir:
        local_path = Path(temp_dir) / f"{task_id}.json"
        command = [
            aliyun,
            "oss",
            "cp",
            parse_status_uri,
            str(local_path),
            "--region",
            region,
            "--force",
        ]
        completed = subprocess.run(command, check=False, capture_output=True, text=True)
        if completed.returncode != 0:
            raise FileNotFoundError(f"Task detail not found for {task_id}.")
        detail = json.loads(local_path.read_text(encoding="utf-8"))
    return _enrich_task_detail(detail)


def _enrich_task_detail(detail: dict[str, Any]) -> dict[str, Any]:
    if detail.get("metadata") and detail.get("source_file"):
        return detail

    normalized_uri = detail.get("normalized_uri")
    if not normalized_uri:
        return detail

    normalized_name = Path(str(normalized_uri)).name
    normalized_candidates = {
        normalized_name,
        normalized_name.replace(".json", ".normalized.json"),
    }
    local_candidates = [
        ROOT / parent / candidate
        for parent in (
            Path("data/web-parse-latest"),
            Path("data/cloud-parse-worker"),
            Path("data/local-pipeline-demo"),
            Path("data/pdf-smoke-output"),
        )
        for candidate in normalized_candidates
    ]
    for candidate in local_candidates:
        if not candidate.exists():
            continue
        normalized = json.loads(candidate.read_text(encoding="utf-8"))
        enriched = dict(detail)
        enriched["metadata"] = normalized.get("metadata") or {}
        enriched["source_file"] = normalized.get("source_file")
        enriched["source_uri"] = normalized.get("source_uri", detail.get("source_uri"))
        return enriched
    return detail


def _oss_ls(aliyun: str, region: str, uri: str) -> list[dict[str, Any]]:
    command = [aliyun, "oss", "ls", uri, "--region", region]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)

    items: list[dict[str, Any]] = []
    for line in completed.stdout.splitlines():
        parts = line.split()
        if len(parts) < 7 or not parts[-1].startswith("oss://"):
            continue
        items.append(
            {
                "last_modified": f"{parts[0]} {parts[1]} {parts[2]}",
                "size": int(parts[4]),
                "uri": parts[-1],
            }
        )
    return items


def _run_parse_worker(root: Path, report_uri: str) -> dict[str, Any]:
    python = _python_executable()
    command = [
        python,
        str(root / "infra" / "aliyun" / "cloud_parse_worker.py"),
        report_uri,
        "--work-dir",
        str(root / "data" / "web-parse-latest"),
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)
    return json.loads(completed.stdout)


def _clean_filters(filters: Any) -> dict[str, str]:
    if filters is None:
        return {}
    if not isinstance(filters, dict):
        raise ValueError("Field 'filters' must be an object.")

    allowed = {"brand", "year", "model", "engine", "system", "doc_type", "dtc"}
    return {
        key: str(value)
        for key, value in filters.items()
        if key in allowed and value is not None and str(value).strip()
    }
