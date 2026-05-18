from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "schema"))
sys.path.insert(0, str(ROOT / "packages" / "document-parser"))
sys.path.insert(0, str(ROOT / "services" / "worker-parser" / "src"))

from document_parser import parse_document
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


if __name__ == "__main__":
    unittest.main()

