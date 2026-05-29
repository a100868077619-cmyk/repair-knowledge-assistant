from __future__ import annotations

import unittest

from scripts.check_wechat_public_entry import build_report


class _FakeResponse:
    def __init__(self, status: int, headers: dict[str, str], body: bytes) -> None:
        self.status = status
        self.reason = "OK"
        self.headers = headers
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class CheckWechatPublicEntryTests(unittest.TestCase):
    def test_ready_report_with_api(self) -> None:
        def fake_request(url: str, *, method: str = "GET", headers=None, timeout: float = 12.0):
            if url == "https://repair-query-test.example.com/":
                return {
                    "ok": True,
                    "status": 200,
                    "headers": {
                        "Content-Type": "text/html; charset=utf-8",
                        "Content-Disposition": "inline",
                    },
                    "body_preview": "<!doctype html><html><head></head><body></body></html>",
                    "body_bytes": 128,
                }
            if url.endswith("/manifest.webmanifest"):
                return {
                    "ok": True,
                    "status": 200,
                    "headers": {"Content-Type": "application/manifest+json"},
                    "body_preview": '{"name":"汽修资料检索"}',
                    "body_bytes": 40,
                }
            if url.endswith("/sw.js") or url.endswith("/config.js"):
                return {
                    "ok": True,
                    "status": 200,
                    "headers": {"Content-Type": "application/javascript"},
                    "body_preview": "console.log('ok')",
                    "body_bytes": 20,
                }
            if url == "https://api.example.com/health":
                return {
                    "ok": True,
                    "status": 200,
                    "headers": {"Content-Type": "application/json"},
                    "body_preview": '{"status":"ok"}',
                    "body_bytes": 16,
                }
            if url == "https://api.example.com/query" and method == "OPTIONS":
                return {
                    "ok": True,
                    "status": 204,
                    "headers": {
                        "Access-Control-Allow-Origin": "*",
                        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                        "Access-Control-Allow-Headers": "Content-Type, Range",
                    },
                    "body_preview": "",
                    "body_bytes": 0,
                }
            raise AssertionError(f"Unexpected request: {method} {url}")

        from scripts import check_wechat_public_entry as module

        original = module._http_request
        module._http_request = fake_request
        try:
            report = build_report("https://repair-query-test.example.com/", "https://api.example.com")
        finally:
            module._http_request = original

        self.assertTrue(report["summary"]["ready_for_manual_wechat_test"])
        self.assertEqual(report["summary"]["failed_checks"], [])

    def test_detects_attachment_entry(self) -> None:
        def fake_request(url: str, *, method: str = "GET", headers=None, timeout: float = 12.0):
            if url == "https://repair-query-test.example.com/":
                return {
                    "ok": True,
                    "status": 200,
                    "headers": {
                        "Content-Type": "text/html; charset=utf-8",
                        "Content-Disposition": "attachment; filename=index.html",
                    },
                    "body_preview": "<!doctype html><html></html>",
                    "body_bytes": 64,
                }
            if url.endswith("/manifest.webmanifest") or url.endswith("/sw.js") or url.endswith("/config.js"):
                return {
                    "ok": True,
                    "status": 200,
                    "headers": {"Content-Type": "application/javascript"},
                    "body_preview": "",
                    "body_bytes": 0,
                }
            raise AssertionError(f"Unexpected request: {method} {url}")

        from scripts import check_wechat_public_entry as module

        original = module._http_request
        module._http_request = fake_request
        try:
            report = build_report("https://repair-query-test.example.com/")
        finally:
            module._http_request = original

        self.assertFalse(report["summary"]["ready_for_manual_wechat_test"])
        self.assertIn("page_not_attachment", report["summary"]["failed_checks"])


if __name__ == "__main__":
    unittest.main()
