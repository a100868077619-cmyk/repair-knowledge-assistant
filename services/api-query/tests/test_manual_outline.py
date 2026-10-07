from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "packages" / "catalog"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query.app import _chunk_detail, _manual_outline  # noqa: E402


def _fake_retriever() -> SimpleNamespace:
    return SimpleNamespace(
        chunks=[
            {
                "chunk_id": "chk_b",
                "chunk_type": "procedure",
                "text": "第二步 拧紧力矩 30Nm",
                "source_file": "demo-manual.pdf",
                "source_uri": "oss://demo/raw/demo-manual.pdf",
                "page_start": 3,
                "page_end": 3,
                "section_title": "保养操作",
            },
            {
                "chunk_id": "chk_a",
                "chunk_type": "spec_table",
                "text": "机油容量 5.25 L",
                "source_file": "demo-manual.pdf",
                "source_uri": "oss://demo/raw/demo-manual.pdf",
                "page_start": 1,
                "page_end": 2,
                "section_title": "概述",
            },
            {
                "chunk_id": "chk_other",
                "chunk_type": "procedure",
                "text": "其他手册",
                "source_file": "other-manual.pdf",
                "source_uri": "oss://demo/raw/other-manual.pdf",
                "page_start": 1,
                "page_end": 1,
                "section_title": "概述",
            },
        ]
    )


class ManualOutlineTest(unittest.TestCase):
    def test_outline_groups_sections_in_page_order(self) -> None:
        outline = _manual_outline("demo-manual.pdf", _fake_retriever())

        self.assertEqual(outline["chunk_count"], 2)
        self.assertEqual([s["title"] for s in outline["sections"]], ["概述", "保养操作"])
        self.assertEqual(outline["sections"][0]["page_start"], 1)
        self.assertEqual(outline["sections"][0]["entries"][0]["chunk_id"], "chk_a")
        self.assertEqual(outline["sections"][1]["entries"][0]["page_start"], 3)

    def test_outline_requires_source_file(self) -> None:
        with self.assertRaises(ValueError):
            _manual_outline("", _fake_retriever())

    def test_outline_unknown_source_raises_lookup(self) -> None:
        with self.assertRaises(LookupError):
            _manual_outline("missing.pdf", _fake_retriever())

    def test_untitled_chunks_continue_previous_section(self) -> None:
        retriever = _fake_retriever()
        retriever.chunks.append(
            {
                "chunk_id": "chk_unnamed",
                "chunk_type": "paragraph",
                "text": "继续上一节的说明文字",
                "source_file": "demo-manual.pdf",
                "source_uri": "oss://demo/raw/demo-manual.pdf",
                "page_start": 4,
                "page_end": 4,
                "section_title": "",
            }
        )

        outline = _manual_outline("demo-manual.pdf", retriever)

        titles = [section["title"] for section in outline["sections"]]
        self.assertEqual(titles, ["概述", "保养操作"])
        self.assertEqual(outline["sections"][-1]["entries"][-1]["chunk_id"], "chk_unnamed")

    def test_leading_untitled_chunks_fall_into_main_text_section(self) -> None:
        retriever = _fake_retriever()
        retriever.chunks.insert(
            0,
            {
                "chunk_id": "chk_first_unnamed",
                "chunk_type": "paragraph",
                "text": "手册开篇无章节标题的内容",
                "source_file": "demo-manual.pdf",
                "source_uri": "oss://demo/raw/demo-manual.pdf",
                "page_start": 0,
                "page_end": 0,
            }
        )

        outline = _manual_outline("demo-manual.pdf", retriever)

        self.assertEqual(outline["sections"][0]["title"], "正文")
        self.assertEqual(outline["sections"][0]["entries"][0]["chunk_id"], "chk_first_unnamed")


class ChunkDetailTest(unittest.TestCase):
    def test_chunk_detail_returns_reader_evidence(self) -> None:
        detail = _chunk_detail(
            "chk_a",
            _fake_retriever(),
            document_registry={},
            material_index={"by_chunk_id": {}},
            root=ROOT,
        )

        self.assertEqual(detail["chunk_id"], "chk_a")
        self.assertIn("5.25 L", detail["text"])
        self.assertIn("source_file", detail)

    def test_chunk_detail_unknown_chunk_raises_lookup(self) -> None:
        with self.assertRaises(LookupError):
            _chunk_detail(
                "chk_missing",
                _fake_retriever(),
                document_registry={},
                material_index={"by_chunk_id": {}},
                root=ROOT,
            )


if __name__ == "__main__":
    unittest.main()
