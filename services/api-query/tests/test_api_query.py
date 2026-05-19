from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query import create_handler
from api_query.app import (
    DEFAULT_UPLOAD_TIMEOUT_SECONDS,
    _build_upload_object_key,
    _page_image_cache_key,
    _page_images_for_evidence,
    _enrich_task_detail,
    _parse_multipart_upload,
    _run_upload,
    _upload_timeout_seconds,
)
from retriever import LocalRetriever


CHUNKS_PATH = ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl"
EXPECTED_CHUNK_COUNT = len(LocalRetriever.from_jsonl(CHUNKS_PATH).chunks)


class ApiQueryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        handler = create_handler(CHUNKS_PATH)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.host, cls.port = cls.server.server_address
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def test_health(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/health")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["chunk_count"], EXPECTED_CHUNK_COUNT)

    def test_query_returns_evidence(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        body = json.dumps(
            {
                "question": "2020 BMW B48 oil capacity",
                "filters": {"brand": "BMW", "year": "2020", "engine": "B48"},
                "top_k": 1,
            }
        )
        conn.request("POST", "/query", body=body, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["answer_mode"], "evidence_only")
        self.assertEqual(payload["evidence"][0]["chunk_type"], "fluid_spec")
        self.assertIn("5.25 L", payload["evidence"][0]["text"])

    def test_options_returns_cors_headers(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("OPTIONS", "/query")
        response = conn.getresponse()
        response.read()

        self.assertEqual(response.status, 204)
        self.assertEqual(response.getheader("Access-Control-Allow-Origin"), "*")
        self.assertIn("POST", response.getheader("Access-Control-Allow-Methods"))

    def test_page_image_endpoint_serves_cached_png(self) -> None:
        image_dir = ROOT / "data" / "page-images" / "test-cache"
        image_dir.mkdir(parents=True, exist_ok=True)
        image_path = image_dir / "page-0001.png"
        image_path.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.addCleanup(lambda: image_path.unlink(missing_ok=True))

        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/page-images/test-cache/page-0001.png")
        response = conn.getresponse()
        body = response.read()

        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Type"), "image/png")
        self.assertTrue(body.startswith(b"\x89PNG"))

    def test_pdf_evidence_includes_page_image_urls_when_cached(self) -> None:
        evidence = {
            "source_file": "manual.pdf",
            "source_uri": "oss://repair-knowledge/raw/manual.pdf",
            "page_start": 11,
            "page_end": 12,
        }
        cache_key = _page_image_cache_key(evidence["source_file"], evidence["source_uri"])
        image_dir = ROOT / "data" / "page-images" / cache_key
        image_dir.mkdir(parents=True, exist_ok=True)
        (image_dir / "page-0011.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (image_dir / "page-0012.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        source_path = ROOT / "data" / "web-parse-latest" / "manual.pdf"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(b"%PDF-1.4\n")
        self.addCleanup(lambda: (image_dir / "page-0011.png").unlink(missing_ok=True))
        self.addCleanup(lambda: (image_dir / "page-0012.png").unlink(missing_ok=True))
        self.addCleanup(lambda: source_path.unlink(missing_ok=True))

        images = _page_images_for_evidence(evidence, ROOT)

        self.assertEqual(
            images,
            [
                {
                    "page": 11,
                    "url": f"/page-images/{cache_key}/page-0011.png",
                    "label": "Page 11",
                },
                {
                    "page": 12,
                    "url": f"/page-images/{cache_key}/page-0012.png",
                    "label": "Page 12",
                },
            ],
        )

    def test_parse_multipart_upload(self) -> None:
        boundary = "----repair-boundary"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="sample.txt"\r\n'
            "Content-Type: text/plain\r\n\r\n"
            "hello repair data\r\n"
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        upload = _parse_multipart_upload(
            body,
            f"multipart/form-data; boundary={boundary}",
        )

        self.assertEqual(upload["filename"], "sample.txt")
        self.assertEqual(upload["content"], b"hello repair data")

    def test_parse_multipart_upload_accepts_pdf(self) -> None:
        boundary = "----repair-boundary"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="manual.pdf"\r\n'
            "Content-Type: application/pdf\r\n\r\n"
        ).encode("utf-8") + b"%PDF-1.4\nrepair manual pdf bytes\r\n" + (
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        upload = _parse_multipart_upload(
            body,
            f"multipart/form-data; boundary={boundary}",
        )

        self.assertEqual(upload["filename"], "manual.pdf")
        self.assertTrue(upload["content"].startswith(b"%PDF"))

    def test_parse_multipart_upload_rejects_invalid_pdf(self) -> None:
        boundary = "----repair-boundary"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="manual.pdf"\r\n'
            "Content-Type: application/pdf\r\n\r\n"
            "not a pdf\r\n"
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        with self.assertRaisesRegex(ValueError, "valid PDF"):
            _parse_multipart_upload(
                body,
                f"multipart/form-data; boundary={boundary}",
            )

    def test_build_upload_object_key(self) -> None:
        key = _build_upload_object_key("B48 Oil Service.txt")
        self.assertTrue(key.startswith("raw/inbox/b48-oil-service-"))
        self.assertTrue(key.endswith(".txt"))

    def test_upload_timeout_seconds_defaults_on_invalid_value(self) -> None:
        with patch.dict(os.environ, {"UPLOAD_TIMEOUT_SECONDS": "oops"}):
            self.assertEqual(_upload_timeout_seconds(), DEFAULT_UPLOAD_TIMEOUT_SECONDS)

    def test_run_upload_timeout_error_includes_diagnostics(self) -> None:
        local_path = ROOT / "data" / "tmp-upload-test.pdf"
        local_path.write_bytes(b"%PDF-1.4\nsmall test pdf")
        self.addCleanup(lambda: local_path.unlink(missing_ok=True))

        timeout_exc = subprocess.TimeoutExpired(
            cmd=["aliyun", "oss", "cp"],
            timeout=75,
            output="partial progress",
            stderr="network still pending",
        )
        with (
            patch.dict(os.environ, {"UPLOAD_TIMEOUT_SECONDS": "75"}, clear=False),
            patch("api_query.app.subprocess.run", side_effect=timeout_exc),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                _run_upload(local_path, "oss://repair-knowledge-dev/raw/test.pdf")

        message = str(ctx.exception)
        self.assertIn("timed out after 75s", message)
        self.assertIn("file_size_bytes=", message)
        self.assertIn("partial_stdout=partial progress", message)
        self.assertIn("partial_stderr=network still pending", message)

    def test_sync_endpoint_exists(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("POST", "/sync")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertIn(response.status, {200, 500})
        self.assertTrue("status" in payload or "error" in payload)

    def test_parse_latest_endpoint_exists(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("POST", "/parse-latest")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertIn(response.status, {200, 500})
        self.assertTrue("status" in payload or "error" in payload)

    def test_tasks_endpoint_exists(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/tasks")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertIn(response.status, {200, 500})
        self.assertTrue("tasks" in payload or "error" in payload)

    def test_enrich_task_detail_reads_local_normalized_suffix_variant(self) -> None:
        detail = {
            "task_id": "tsk_pdf",
            "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-pdf-smoke.pdf",
            "normalized_uri": "oss://repair-knowledge-dev/normalized/doc_b48_pdf_smoke.json",
            "status": "PARSED",
        }

        enriched = _enrich_task_detail(detail)

        self.assertEqual(enriched["source_file"], "b48-pdf-smoke.pdf")
        self.assertEqual(enriched["metadata"]["brand"], "BMW")
        self.assertEqual(enriched["metadata"]["year"], "2020")
        self.assertEqual(enriched["metadata"]["engine"], "B48")
        self.assertEqual(enriched["metadata"]["system"], "engine")
        self.assertEqual(enriched["metadata"]["doc_type"], "repair_manual")
        self.assertEqual(enriched["metadata"]["dtc"], "P0171")


if __name__ == "__main__":
    unittest.main()
