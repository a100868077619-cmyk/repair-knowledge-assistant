from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "packages" / "catalog"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query.app import (  # noqa: E402
    _resolve_asset_path,
    _rewrite_raw_doc_html,
    _validate_asset_base,
    _validate_raw_doc_key,
    _raw_doc_search,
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
    DOC_KEY = (
        "raw/brand/aion/series/aion-y/year/2021/system/whole-vehicle/"
        "doc_type/repair_manual/保养操作/维护保养/制动液.html"
    )

    def test_strips_base_and_vendor_resources(self) -> None:
        """A vendor <base> poisons root-relative asset URLs (images get
        requested from the vendor origin) and lets vendor viewer scripts
        load (watermark + image hijack) - both must go at serve time."""
        body = (
            b"<html><head>"
            b'<base href="https://www.aimcbd.cn/CarHtml/AION/html/" />'
            b'<script src="https://cos.aimcbd.cn/assets/script/jquery-3.0.0.min.js" type="text/javascript"></script>'
            b'<script src="../assets/js/imp-aimcbd.js" type="text/javascript"></script>'
            b'<link rel="stylesheet" href="../assets/css/viewer.css">'
            b'<script src="/our/own.js"></script>'
            b'</head><body><img alt="Graphic" src="../graphics/img00064030.jpg"></body></html>'
        )
        out = _rewrite_raw_doc_html(body, self.DOC_KEY, base="/api")
        text = out.decode("utf-8")
        self.assertNotIn("<base", text.lower())
        self.assertNotIn("imp-aimcbd", text)
        self.assertNotIn("cos.aimcbd.cn", text)
        self.assertNotIn("../assets/", text)
        # non-vendor scripts survive; images route through our endpoint
        self.assertIn("/our/own.js", text)
        self.assertIn("/api/raw-docs/asset?key=", text)

    def test_rewrites_relative_images_to_asset_endpoint(self) -> None:
        body = (
            b'<html><head></head><body>'
            b'<img src="../graphics/gentext/G_note.png">'
            b'<img src="https://cos.aimcbd.cn/assets/logo.png">'
            b"</body></html>"
        )
        out = _rewrite_raw_doc_html(body, self.DOC_KEY, base="/api")
        text = out.decode("utf-8")
        self.assertIn("/api/raw-docs/asset?key=", text)
        self.assertIn("src=..%2Fgraphics%2Fgentext%2FG_note.png", text)
        # absolute urls stay untouched
        self.assertIn('src="https://cos.aimcbd.cn/assets/logo.png"', text)

    def test_removes_existing_base(self) -> None:
        body = b"<html><head><base href='https://x/' /></head></html>"
        out = _rewrite_raw_doc_html(body, self.DOC_KEY, base="")
        self.assertNotIn("<base", out.decode("utf-8").lower())


class AssetPathTest(unittest.TestCase):
    def test_resolves_relative_segments_against_vendor_doc_dir(self) -> None:
        self.assertEqual(_resolve_asset_path("../graphics/a.jpg", "aion"), "graphics/a.jpg")
        self.assertEqual(_resolve_asset_path("graphics/a.jpg", "aion"), "html/graphics/a.jpg")
        self.assertEqual(_resolve_asset_path("./a/./b.png", "aion"), "html/a/b.png")
        self.assertEqual(_resolve_asset_path("a/../b.png", "aion"), "html/b.png")

    def test_rejects_escape_and_absolute(self) -> None:
        for bad in ("../../../../../etc/passwd", "/abs.png", "http://x/y.png", "", "..."):
            with self.assertRaises(ValueError, msg=bad):
                _resolve_asset_path(bad, "aion")

    def test_validate_asset_base(self) -> None:
        self.assertEqual(_validate_asset_base("/api"), "/api")
        self.assertEqual(_validate_asset_base(""), "")
        self.assertEqual(_validate_asset_base("/kb/api/"), "/kb/api")
        for bad in ("http://evil", "//x", "javascript:1", "/a?b"):
            with self.assertRaises(ValueError, msg=bad):
                _validate_asset_base(bad)


if __name__ == "__main__":
    unittest.main()
