from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "schema"))
sys.path.insert(0, str(ROOT / "packages" / "document-parser"))
sys.path.insert(0, str(ROOT / "services" / "worker-parser" / "src"))

from document_parser import parse_document
from document_parser import parser as parser_module
from pypdf.errors import DependencyError
from worker_parser import parse_to_normalized_json


class WorkerParserTest(unittest.TestCase):
    def test_parses_text_file_as_single_page_document(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "bmw-b48-oil.txt"
            source.write_text(
                "BMW B48 engine oil service\n\nCapacity with filter: 5.25 L\n",
                encoding="utf-8",
            )

            document = parse_document(source, source_uri="oss://repair/raw/demo.txt")

            self.assertEqual(document.document_id, "doc_bmw_b48_oil")
            self.assertEqual(document.source_uri, "oss://repair/raw/demo.txt")
            self.assertEqual(document.metadata["page_count"], 1)
            self.assertIn("Capacity with filter", document.pages[0].text)

    def test_writes_normalized_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "maintenance.txt"
            output = Path(temp_dir) / "normalized" / "maintenance.json"
            source.write_text("Replace engine oil every 10,000 km.", encoding="utf-8")

            result = parse_to_normalized_json(source, output)
            saved = json.loads(output.read_text(encoding="utf-8"))

            self.assertEqual(result["source_file"], "maintenance.txt")
            self.assertEqual(saved["pages"][0]["page_number"], 1)
            self.assertEqual(saved["parser_version"], "0.1.0")

    def test_parses_csv_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "battery-spec.csv"
            source.write_text("项目,数值\n额定电压,12V\n类型,起动型铁电池\n", encoding="utf-8")

            document = parse_document(source, source_uri="oss://repair/raw/battery-spec.csv")

            self.assertEqual(document.content_type, "text/csv")
            self.assertIn("起动型铁电池", document.pages[0].text)

    def test_parses_image_file_as_placeholder_page(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            from PIL import Image

            source = Path(temp_dir) / "wiring-page.png"
            Image.new("RGB", (320, 200), color="white").save(source)

            document = parse_document(source, source_uri="oss://repair/raw/wiring-page.png")

            self.assertEqual(document.content_type, "image/png")
            self.assertEqual(document.pages[0].metadata["ocr_status"], "pending")
            self.assertIn("图片资料占位页", document.pages[0].text)

    def test_parses_encrypted_pdf_as_placeholder_page_when_pypdf_needs_aes_backend(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "encrypted.pdf"
            source.write_bytes(b"%PDF-1.4\nfake")

            with (
                patch("pypdf.PdfReader", side_effect=DependencyError("cryptography>=3.1 is required for AES algorithm")),
                patch("document_parser.parser._ocr_pdf_pages", return_value=[
                    type("P", (), {
                        "page_number": 1,
                        "text": "VIN 识别信息",
                        "metadata": {"extraction_method": "tesseract_ocr", "ocr_status": "complete"},
                    })()
                ]),
                patch("document_parser.parser._ocr_pdf_pages_subset", return_value={
                    1: type("P", (), {
                        "page_number": 1,
                        "text": "VIN 识别信息",
                        "metadata": {"extraction_method": "tesseract_ocr", "ocr_status": "complete"},
                    })()
                }),
            ):
                document = parse_document(source, source_uri="oss://repair/raw/encrypted.pdf")

            self.assertEqual(document.content_type, "application/pdf")
            self.assertEqual(document.pages[0].metadata["extraction_method"], "tesseract_ocr")
            self.assertEqual(document.pages[0].metadata["ocr_status"], "complete")
            self.assertIn("VIN", document.pages[0].text)

    def test_only_blank_pdf_pages_trigger_subset_ocr(self) -> None:
        pages = [
            type("P", (), {"page_number": 1, "text": "已有足够文本内容并且长度明显超过二十个字用于避免触发OCR", "metadata": {"extraction_method": "pypdf"}})(),
            type("P", (), {"page_number": 2, "text": "", "metadata": {"extraction_method": "pypdf"}})(),
        ]
        ocr_page = type("P", (), {
            "page_number": 2,
            "text": "OCR 补全文本内容超过二十字用于替换空白页",
            "metadata": {"extraction_method": "tesseract_ocr", "ocr_status": "complete"},
        })()

        with patch.object(parser_module, "_ocr_pdf_pages_subset", return_value={2: ocr_page}) as mocked:
            merged = parser_module._fill_pdf_pages_with_ocr(Path("demo.pdf"), None, pages)

        mocked.assert_called_once_with(Path("demo.pdf"), [2])
        self.assertEqual(merged[0].text, "已有足够文本内容并且长度明显超过二十个字用于避免触发OCR")
        self.assertEqual(merged[1].text, "OCR 补全文本内容超过二十字用于替换空白页")

    def test_subset_ocr_accepts_pdftoppm_zero_padded_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pdf_path = Path(temp_dir) / "demo.pdf"
            pdf_path.write_bytes(b"%PDF-1.4\nfake")

            def fake_run(cmd, check=False, capture_output=False, text=False):
                if cmd[0] == "pdftoppm":
                    prefix = Path(cmd[-1])
                    prefix.parent.mkdir(parents=True, exist_ok=True)
                    (prefix.parent / f"{prefix.name}-01.png").write_bytes(b"fake-png")
                    return SimpleNamespace(returncode=0, stdout="", stderr="")
                if cmd[0] == "tesseract":
                    return SimpleNamespace(returncode=0, stdout="警告和注意事项 OCR 文本超过二十个字", stderr="")
                raise AssertionError(cmd)

            with (
                patch("document_parser.parser.shutil.which", return_value="/usr/bin/fake"),
                patch("document_parser.parser.subprocess.run", side_effect=fake_run),
            ):
                rendered = parser_module._ocr_pdf_pages_subset(pdf_path, [1])

        self.assertIn(1, rendered)
        self.assertIn("警告和注意事项", rendered[1].text)

    def test_subset_ocr_reads_and_writes_cache(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pdf_path = Path(temp_dir) / "demo.pdf"
            cache_dir = Path(temp_dir) / "cache"
            pdf_path.write_bytes(b"%PDF-1.4\nfake-cache")

            with patch.dict("os.environ", {"PDF_OCR_CACHE_DIR": str(cache_dir)}):
                parser_module._write_ocr_cache(pdf_path, 2, "缓存识别文本")
                cached = parser_module._read_ocr_cache(pdf_path, 2)

            self.assertEqual(cached, "缓存识别文本")


if __name__ == "__main__":
    unittest.main()
