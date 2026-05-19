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
        self.assertEqual(top["chunk_type"], "fluid_spec")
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

    def test_retrieves_system_diagram_by_diagram_metadata(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_ac_diagram",
                "document_id": "doc_ac",
                "chunk_type": "system_diagram",
                "text": "空调系统 AC-3 系统框图 A/C ECU 鼓风机 调速模块 电动压缩机",
                "source_file": "ac-system.pdf",
                "source_uri": "oss://repair-knowledge/raw/inbox/ac-system.pdf",
                "page_start": 3,
                "page_end": 3,
                "section_title": "系统框图",
                "brand": "比亚迪",
                "system": "air_conditioning",
                "doc_type": "wiring_diagram",
                "metadata": {
                    "diagram": {
                        "page_code": "AC-3",
                        "components": ["a/c ecu", "鼓风机", "调速模块", "电动压缩机"],
                        "signals": ["can线", "驱动信号", "反馈信号"],
                    },
                    "detected_values": {},
                },
            }
        ])

        results = retriever.search("A/C ECU 控制哪些部件", top_k=1)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_type"], "system_diagram")
        self.assertEqual(results[0].chunk["page_start"], 3)


    def test_hybrid_rerank_prefers_specific_torque_chunk_over_broader_procedure(self) -> None:
        chunks = [
            {
                "chunk_id": "chk_procedure",
                "document_id": "doc_1",
                "chunk_type": "procedure",
                "text": "Oil replacement procedure for BMW B48. Drain plug service steps and oil fill checks.",
                "source_file": "repair.txt",
                "source_uri": "oss://repair-knowledge/raw/bmw/2020/repair.txt",
                "page_start": 1,
                "page_end": 1,
                "section_title": "Oil replacement procedure",
                "brand": "BMW",
                "year": "2020",
                "engine": "B48",
                "system": "engine",
                "doc_type": "repair_manual",
                "metadata": {"detected_values": {}},
            },
            {
                "chunk_id": "chk_torque",
                "document_id": "doc_1",
                "chunk_type": "torque_spec",
                "text": "Oil drain plug torque\nTighten drain plug to 30 Nm.",
                "source_file": "repair.txt",
                "source_uri": "oss://repair-knowledge/raw/bmw/2020/repair.txt",
                "page_start": 2,
                "page_end": 2,
                "section_title": "Oil drain plug torque",
                "brand": "BMW",
                "year": "2020",
                "engine": "B48",
                "system": "engine",
                "doc_type": "repair_manual",
                "metadata": {"detected_values": {"torque_values": ["30 Nm"]}},
            },
        ]
        retriever = LocalRetriever(chunks)

        results = retriever.search(
            "BMW drain plug torque 30 Nm",
            filters={"brand": "BMW", "year": "2020", "engine": "B48"},
            top_k=2,
        )

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].chunk["chunk_id"], "chk_torque")
        self.assertGreater(results[0].score, results[1].score)


if __name__ == "__main__":
    unittest.main()
