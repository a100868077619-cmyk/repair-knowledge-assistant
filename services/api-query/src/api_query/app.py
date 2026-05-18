from __future__ import annotations

import json
import os
import shutil
import sys
import subprocess
import tempfile
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from retriever import LocalRetriever

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "packages" / "verification"))
sys.path.insert(0, str(ROOT / "packages" / "observability"))

from verification import verify_evidence
from observability import build_query_trace, write_query_trace

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
SUPPORTED_UPLOAD_SUFFIXES = {".txt", ".pdf"}
UPLOAD_TIMEOUT_SECONDS = 60


def create_handler(chunks_path: Path):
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
                _write_query_trace(trace)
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
                with tempfile.TemporaryDirectory() as temp_dir:
                    local_path = Path(temp_dir) / upload["filename"]
                    local_path.write_bytes(upload["content"])
                    destination = f"oss://repair-knowledge-dev/{object_key}"
                    _run_upload(local_path, destination)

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


def _write_query_trace(trace: dict[str, Any]) -> None:
    try:
        write_query_trace(trace, _query_trace_path())
    except Exception:
        # Observability must not break user-facing query flow.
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


def _build_upload_object_key(filename: str) -> str:
    safe_name = "".join(char if char.isalnum() or char in ".-_" else "-" for char in filename)
    lower = safe_name.lower()
    prefix = os.environ.get("UPLOAD_PREFIX", "raw/bmw/2020/b48")
    return f"{prefix.strip('/')}/{lower}"


def _run_upload(local_path: Path, destination: str) -> None:
    aliyun = os.environ.get("ALIYUN_CLI", r"C:\aliyun-cli\aliyun.exe")
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    command = [
        aliyun,
        "oss",
        "cp",
        str(local_path),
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
            timeout=UPLOAD_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            "Aliyun OSS upload timed out after "
            f"{UPLOAD_TIMEOUT_SECONDS}s. This usually means the local API process "
            "cannot reach OSS from the current sandbox/network environment."
        ) from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        if not detail:
            detail = f"aliyun oss cp exited with code {completed.returncode} and no output."
        raise RuntimeError(f"Aliyun OSS upload failed: {detail}")


def _sync_cloud_chunks(chunks_path: Path) -> None:
    aliyun = os.environ.get("ALIYUN_CLI", r"C:\aliyun-cli\aliyun.exe")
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

    files = sorted(chunks_dir.glob("*.jsonl"))
    chunks_path.parent.mkdir(parents=True, exist_ok=True)
    with chunks_path.open("w", encoding="utf-8") as handle:
        for path in files:
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    handle.write(line + "\n")


def _latest_ingest_report_uri() -> str:
    aliyun = os.environ.get("ALIYUN_CLI", r"C:\aliyun-cli\aliyun.exe")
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
    aliyun = os.environ.get("ALIYUN_CLI", r"C:\aliyun-cli\aliyun.exe")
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
    python = os.environ.get(
        "PYTHON_EXE",
        r"C:\Users\55036\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe",
    )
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

    allowed = {"brand", "year", "model", "engine", "system", "doc_type"}
    return {
        key: str(value)
        for key, value in filters.items()
        if key in allowed and value is not None and str(value).strip()
    }
