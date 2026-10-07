from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "packages" / "catalog"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query.app import (  # noqa: E402
    _inject_base_href,
    _raw_doc_search,
    _validate_raw_doc_key,
)

FIXTURE_ROWS = [
    {
        "oss_key": "raw/brand/aion/series/aion-y/year/2021/system/whole-vehicle/doc_type/repair_manual/保养操作/维护保养/制动液.html",
        "brand": "aion", "series": "aion-y", "year": "2021",
        "doc_type": "repair_manual",
        "chapters": ["保养操作", "维护保养", "制动液.html"],
        "title": "制动液",
    },
    {
        "oss_key": "raw/brand/byd/series/tang/system/chassis_general/doc_type/repair_manual/比亚迪-唐电路识图手册.pdf",
        "brand": "byd", "series": "tang", "year": "",
        "doc_type": "repair_manual",
        "chapters": ["比亚迪-唐电路识图手册.pdf"],
        "title": "比亚迪-唐电路识图手册",
    },
]


class RawDocSearchTest(unittest.TestCase):
    """文档直查 criterion (2026-10-07): title/path direct lookup, no chunking."""

    def test_search_matches_title_and_ranks_title_hit_first(self) -> None:
        result = _raw_doc_search("制动液", rows=FIXTURE_ROWS)

        self.assertEqual(result["total"], 1)
        self.assertEqual(result["results"][0]["title"], "制动液")
        self.assertEqual(result["results"][0]["year"], "2021")
        self.assertEqual(result["results"][0]["score"], 4)

    def test_search_matches_chapter_path(self) -> None:
        result = _raw_doc_search("维护保养", rows=FIXTURE_ROWS)

        self.assertEqual(result["total"], 1)
        self.assertEqual(result["results"][0]["chapters"][0], "保养操作")

    def test_search_multi_token_requires_any_token(self) -> None:
        result = _raw_doc_search("唐 电路", rows=FIXTURE_ROWS)

        self.assertEqual(result["total"], 1)
        self.assertIn("电路", result["results"][0]["title"])

    def test_search_no_match_returns_empty(self) -> None:
        result = _raw_doc_search("不存在的关键词xyz", rows=FIXTURE_ROWS)

        self.assertEqual(result["total"], 0)
        self.assertEqual(result["results"], [])

    def test_search_empty_query_returns_empty(self) -> None:
        result = _raw_doc_search("  ", rows=FIXTURE_ROWS)

        self.assertEqual(result["total"], 0)


class RawDocKeyValidationTest(unittest.TestCase):
    def test_accepts_canonical_keys(self) -> None:
        key = "raw/brand/aion/series/aion-y/year/2021/system/whole-vehicle/doc_type/repair_manual/保养操作/制动液.html"
        self.assertEqual(_validate_raw_doc_key(key), key)
        pdf = "raw/brand/byd/doc.pdf"
        self.assertEqual(_validate_raw_doc_key(pdf), pdf)

    def test_rejects_traversal_and_injection(self) -> None:
        for bad in (
            "../etc/passwd",
            "raw/brand/../secret.html",
            "oss://other-bucket/raw/brand/x.html",
            "raw/brand//double.html",
            "raw/brand/Back\\slash.html",
            "config/catalog/vehicle_catalog.cn.full.seed.json",
            "raw/brand/note.txt",
        ):
            with self.assertRaises(ValueError, msg=bad):
                _validate_raw_doc_key(bad)

    def test_rejects_empty(self) -> None:
        with self.assertRaises(ValueError):
            _validate_raw_doc_key("")


class BaseHrefInjectionTest(unittest.TestCase):
    def test_injects_after_head_when_missing(self) -> None:
        body = b"<html><head><title>x</title></head></html>"
        out = _inject_base_href(body)
        self.assertIn(b'<base href="https://www.aimcbd.cn/" />', out)
        self.assertIn(b"<title>x</title>", out)

    def test_keeps_existing_base(self) -> None:
        body = b"<html><head><base href='https://x/' /></head></html>"
        self.assertEqual(_inject_base_href(body), body)

    def test_no_head_returns_unchanged(self) -> None:
        body = b"<html><body>plain</body></html>"
        self.assertEqual(_inject_base_href(body), body)


if __name__ == "__main__":
    unittest.main()
