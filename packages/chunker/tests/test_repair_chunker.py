from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "schema"))
sys.path.insert(0, str(ROOT / "packages" / "chunker"))

from chunker import chunk_document
from repair_schema import NormalizedDocument, NormalizedPage


def sample_document() -> NormalizedDocument:
    return NormalizedDocument(
        document_id="doc_bmw_b48_service",
        source_uri="oss://repair-knowledge/raw/bmw/b48.pdf",
        source_file="bmw-b48.pdf",
        content_type="application/pdf",
        parser_version="0.1.0",
        pages=[
            NormalizedPage(
                page_number=42,
                text=(
                    "Engine oil service\n"
                    "Capacity with filter: 5.25 L\n\n"
                    "Oil replacement procedure\n"
                    "1. Remove the oil drain plug.\n"
                    "2. Install a new filter.\n\n"
                    "Drain plug torque\n"
                    "Tighten oil drain plug to 25 Nm.\n\n"
                    "Warning\n"
                    "Warning: hot engine oil can cause burns.\n\n"
                    "Connector X60001\n"
                    "Pin 3 supplies 12 V to the oil level sensor.\n\n"
                    "Fault code P0171\n"
                    "Check intake leaks and fuel trim values."
                ),
                metadata={"extraction_method": "pypdf"},
            )
        ],
        metadata={
            "brand": "BMW",
            "year": "2020",
            "year_start": "2019",
            "year_end": "2021",
            "model": "X5",
            "engine": "B48",
            "engine_generation": "B48TU",
            "transmission": "ZF8HP",
            "market": "CN",
            "language": "en",
            "system": "engine",
            "doc_type": "repair_manual",
            "source_type": "OEM_MANUAL",
            "source_priority": 1,
            "document_confidence": 0.98,
            "parser_confidence": 0.95,
            "ocr_confidence": 0.91,
        },
    )


class RepairChunkerTest(unittest.TestCase):
    def test_chunks_keep_source_metadata(self) -> None:
        chunks = chunk_document(sample_document())

        self.assertGreaterEqual(len(chunks), 3)
        self.assertTrue(all(chunk.source_file == "bmw-b48.pdf" for chunk in chunks))
        self.assertTrue(all(chunk.page_start == 42 for chunk in chunks))
        self.assertTrue(all(chunk.brand == "BMW" for chunk in chunks))
        self.assertTrue(all(chunk.engine == "B48" for chunk in chunks))
        self.assertTrue(all(chunk.engine_generation == "B48TU" for chunk in chunks))
        self.assertTrue(all(chunk.source_type == "OEM_MANUAL" for chunk in chunks))
        self.assertTrue(all(chunk.source_priority == 1 for chunk in chunks))
        self.assertTrue(all(chunk.ocr_confidence == 0.91 for chunk in chunks))

    def test_classifies_repair_chunk_types(self) -> None:
        chunk_types = {chunk.chunk_type for chunk in chunk_document(sample_document())}

        self.assertIn("fluid_spec", chunk_types)
        self.assertIn("procedure", chunk_types)
        self.assertIn("torque_spec", chunk_types)
        self.assertIn("warning", chunk_types)
        self.assertIn("wiring", chunk_types)
        self.assertIn("fault_code", chunk_types)


    def test_chunks_record_risk_and_detected_values(self) -> None:
        chunks = chunk_document(sample_document())
        by_type = {chunk.chunk_type: chunk for chunk in chunks}

        self.assertEqual(by_type["torque_spec"].metadata["risk_level"], "high")
        self.assertIn("25 Nm", by_type["torque_spec"].metadata["detected_values"]["torque_values"])
        self.assertEqual(by_type["fluid_spec"].metadata["risk_level"], "medium")
        self.assertIn("5.25 L", by_type["fluid_spec"].metadata["detected_values"]["fluid_values"])
        self.assertIn("P0171", by_type["fault_code"].metadata["detected_values"]["fault_codes"])

    def test_chunk_ids_are_stable(self) -> None:
        first = chunk_document(sample_document())
        second = chunk_document(sample_document())

        self.assertEqual(
            [chunk.chunk_id for chunk in first],
            [chunk.chunk_id for chunk in second],
        )


if __name__ == "__main__":
    unittest.main()

