from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))

from retriever import LocalRetriever


CHUNKS_PATH = ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl"


class LocalRetrieverTest(unittest.TestCase):
    def test_retrieves_oil_capacity_with_metadata_filters(self) -> None:
        retriever = LocalRetriever.from_jsonl(CHUNKS_PATH)

        results = retriever.search(
            "2020 BMW B48 oil capacity",
            filters={"brand": "BMW", "year": "2020", "engine": "B48"},
            top_k=2,
        )

        self.assertGreaterEqual(len(results), 1)
        top = results[0].to_dict()
        self.assertEqual(top["chunk_type"], "spec_table")
        self.assertIn("5.25 L", top["text"])
        self.assertEqual(top["page_start"], 1)

    def test_metadata_filter_excludes_other_engine(self) -> None:
        retriever = LocalRetriever.from_jsonl(CHUNKS_PATH)

        results = retriever.search(
            "oil capacity",
            filters={"brand": "BMW", "engine": "B58"},
        )

        self.assertEqual(results, [])

    def test_year_range_filter_matches_applicable_chunk(self) -> None:
        chunks = [
            {
                "chunk_id": "chk_range",
                "document_id": "doc_range",
                "chunk_type": "spec_table",
                "text": "Capacity with filter: 5.25 L",
                "source_file": "bmw-b48.pdf",
                "source_uri": "oss://repair-knowledge/raw/bmw/b48.pdf",
                "page_start": 1,
                "page_end": 1,
                "brand": "BMW",
                "year_start": "2019",
                "year_end": "2021",
                "engine": "B48",
                "engine_generation": "B48TU",
                "source_type": "OEM_MANUAL",
                "source_priority": 1,
            }
        ]
        retriever = LocalRetriever(chunks)

        results = retriever.search(
            "2020 BMW B48 oil capacity",
            filters={"brand": "BMW", "year": "2020", "engine_generation": "B48TU"},
        )

        self.assertEqual(len(results), 1)
        payload = results[0].to_dict()
        self.assertEqual(payload["year_start"], "2019")
        self.assertEqual(payload["source_type"], "OEM_MANUAL")
        self.assertEqual(payload["source_priority"], 1)

    def test_retrieves_fault_code_exact_match(self) -> None:
        retriever = LocalRetriever.from_jsonl(CHUNKS_PATH)

        results = retriever.search("P0171 fuel trim fault code", filters={"engine": "B48"})

        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_type"], "fault_code")
        self.assertIn("P0171", results[0].chunk["text"])


if __name__ == "__main__":
    unittest.main()

