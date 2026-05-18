from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query import create_handler
from api_query.app import _build_upload_object_key, _parse_multipart_upload


CHUNKS_PATH = ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl"


class ApiQueryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.trace_dir = tempfile.TemporaryDirectory()
        cls.trace_path = Path(cls.trace_dir.name) / "retrieval_traces.jsonl"
        os.environ["RETRIEVAL_TRACE_PATH"] = str(cls.trace_path)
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
        os.environ.pop("RETRIEVAL_TRACE_PATH", None)
        cls.trace_dir.cleanup()

    def test_health(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/health")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["chunk_count"], 3)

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
        self.assertTrue(payload["trace_id"].startswith("qry_"))
        self.assertIn(payload["verification"]["status"], {"verified", "needs_review"})
        self.assertEqual(payload["verification"]["evidence_count"], 1)
        self.assertEqual(payload["evidence"][0]["chunk_type"], "spec_table")
        self.assertIn("5.25 L", payload["evidence"][0]["text"])



    def test_query_writes_retrieval_trace(self) -> None:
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
        lines = self.trace_path.read_text(encoding="utf-8").strip().splitlines()
        traces = [json.loads(line) for line in lines]
        trace = next(item for item in traces if item["trace_id"] == payload["trace_id"])
        self.assertEqual(trace["question"], "2020 BMW B48 oil capacity")
        self.assertEqual(trace["retrieved_count"], 1)
        self.assertEqual(trace["verification"]["evidence_count"], 1)
        self.assertEqual(trace["top_chunks"][0]["engine"], "B48")

    def test_query_verification_reports_insufficient_evidence(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        body = json.dumps(
            {
                "question": "oil capacity",
                "filters": {"brand": "BMW", "engine": "B58"},
                "top_k": 1,
            }
        )
        conn.request("POST", "/query", body=body, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["verification"]["status"], "insufficient_evidence")
        self.assertEqual(payload["evidence"], [])

    def test_options_returns_cors_headers(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("OPTIONS", "/query")
        response = conn.getresponse()
        response.read()

        self.assertEqual(response.status, 204)
        self.assertEqual(response.getheader("Access-Control-Allow-Origin"), "*")
        self.assertIn("POST", response.getheader("Access-Control-Allow-Methods"))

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
        self.assertEqual(
            _build_upload_object_key("B48 Oil Service.txt"),
            "raw/bmw/2020/b48/b48-oil-service.txt",
        )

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


if __name__ == "__main__":
    unittest.main()
