from __future__ import annotations

import json
import mimetypes
import os
import sys
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qs

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "packages" / "verification"))
sys.path.insert(0, str(ROOT / "packages" / "observability"))
sys.path.insert(0, str(ROOT / "packages" / "catalog"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query import create_handler

CHUNKS_PATH = ROOT / "data" / "cloud-search" / "combined_chunks.jsonl"
WEB_ROOT = ROOT / "apps" / "web-repair"

_Handler = create_handler(CHUNKS_PATH)


class _StartResponse:
    def __init__(self) -> None:
        self.status = "500 Internal Server Error"
        self.headers: list[tuple[str, str]] = []

    def __call__(self, status: str, headers: list[tuple[str, str]], exc_info=None) -> None:
        self.status = status
        self.headers = headers


def handler(environ, start_response):
    path = environ.get("PATH_INFO") or "/"
    method = environ.get("REQUEST_METHOD") or "GET"
    if method == "GET" and _is_static_path(path):
        return _serve_static(path, start_response)
    return _serve_api(environ, start_response)


def _is_static_path(path: str) -> bool:
    if path == "/" or path == "/index.html":
        return True
    return path.lstrip("/") in {
        "app.js",
        "config.js",
        "duplicate-upload.js",
        "icon.svg",
        "manifest.webmanifest",
        "styles.css",
        "sw.js",
    }


def _serve_static(path: str, start_response):
    relative = "index.html" if path in {"", "/", "/index.html"} else path.lstrip("/")
    file_path = (WEB_ROOT / relative).resolve()
    try:
        file_path.relative_to(WEB_ROOT.resolve())
    except ValueError:
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8")])
        return [b"Not found"]
    if not file_path.is_file():
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8")])
        return [b"Not found"]
    body = file_path.read_bytes()
    content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    if file_path.suffix == ".webmanifest":
        content_type = "application/manifest+json"
    start_response(
        "200 OK",
        [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            ("Content-Disposition", "inline"),
            ("Cache-Control", "no-store" if file_path.name in {"index.html", "config.js"} else "public, max-age=300"),
        ],
    )
    return [body]


def _serve_api(environ, start_response):
    method = environ.get("REQUEST_METHOD") or "GET"
    path = environ.get("PATH_INFO") or "/"
    query = environ.get("QUERY_STRING") or ""
    body = _read_body(environ)

    request = _FakeRequest(method, path, query, body, environ)
    response = _FakeResponse()
    handler_obj = _Handler.__new__(_Handler)
    handler_obj.command = method
    handler_obj.path = path + (f"?{query}" if query else "")
    handler_obj.headers = request.headers
    handler_obj.rfile = request
    handler_obj.wfile = response
    handler_obj.requestline = f"{method} {handler_obj.path} HTTP/1.1"
    handler_obj.request_version = "HTTP/1.1"
    handler_obj.server_version = "RepairQueryFC/0.1"
    handler_obj.sys_version = ""
    handler_obj.client_address = ("fc-http-trigger", 0)
    handler_obj.close_connection = True
    handler_obj.send_response = response.send_response
    handler_obj.send_header = response.send_header
    handler_obj.end_headers = response.end_headers

    if method == "GET":
        handler_obj.do_GET()
    elif method == "POST":
        handler_obj.do_POST()
    elif method == "OPTIONS":
        handler_obj.do_OPTIONS()
    else:
        response.set_status(405, "Method Not Allowed")
        response.write(b"Method not allowed")

    status = f"{response.status_code} {response.reason}"
    start_response(status, response.headers)
    return [bytes(response.body)]


def _read_body(environ) -> bytes:
    length = int(environ.get("CONTENT_LENGTH") or "0")
    if length <= 0:
        return b""
    return environ["wsgi.input"].read(length)


class _FakeRequest:
    def __init__(self, method: str, path: str, query: str, body: bytes, environ) -> None:
        self._body = body
        self._offset = 0
        self.headers = {
            "Content-Length": str(len(body)),
            "Content-Type": environ.get("CONTENT_TYPE") or "",
        }
        range_header = environ.get("HTTP_RANGE")
        if range_header:
            self.headers["Range"] = range_header

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = len(self._body) - self._offset
        data = self._body[self._offset : self._offset + size]
        self._offset += len(data)
        return data


class _FakeResponse:
    def __init__(self) -> None:
        self.status_code = 200
        self.reason = "OK"
        self.headers: list[tuple[str, str]] = []
        self.body = bytearray()

    def set_status(self, code: int, reason: str) -> None:
        self.status_code = code
        self.reason = reason

    def send_response(self, code: int, message: str | None = None) -> None:
        reason = message or HTTPStatus(code).phrase
        self.set_status(code, reason)

    def send_header(self, keyword: str, value: str) -> None:
        self.headers.append((keyword, value))

    def end_headers(self) -> None:
        return None

    def write(self, data: bytes) -> None:
        self.body.extend(data)

    def flush(self) -> None:
        return None
