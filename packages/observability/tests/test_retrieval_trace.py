from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "observability"))

from observability import build_query_trace, write_query_trace


class RetrievalTraceTest(unittest.TestCase):
    def test_write_query_trace_jsonl(self) -> None:
        trace = build_query_trace(
            question="2020 BMW B48 oil capacity",
            filters={"brand": "BMW"},
            top_k=1,
            query_intent={
                "vehicle_intent": {"matched": True},
                "repair_intent": {"matched": True},
            },
            candidate_counts={
                "metadata_filtered": 5,
                "sparse": 3,
                "vector": 2,
                "material_unit": 1,
                "reranked": 2,
            },
            evidence=[
                {
                    "chunk_id": "chk_1",
                    "document_id": "doc_1",
                    "score": 1.23,
                    "rerank_score": 2.34,
                    "rerank_reasons": ["metadata_match", "repair_intent_match"],
                    "material_unit_id": "material_1",
                    "chunk_type": "fluid_spec",
                    "source_uri": "oss://bucket/raw/file.txt",
                    "source_file": "file.txt",
                    "page_start": 1,
                    "page_end": 1,
                    "brand": "BMW",
                    "engine": "B48",
                    "matched_terms": ["bmw", "b48"],
                }
            ],
            material_units=[{"material_unit_id": "material_1"}],
            core_entities=[
                {
                    "entity_id": "component.low_voltage_starter_lfp_battery",
                    "entity_type": "component",
                    "canonical_name": "起动型铁电池",
                    "matched_terms": ["起动型铁电池"],
                    "system_id": "traction_battery",
                }
            ],
            core_entity_gate={
                "matched_query_entities": 1,
                "pre_filter_candidate_count": 2,
                "post_filter_candidate_count": 1,
                "blocked_all_candidates": False,
            },
            verification={"status": "verified", "confidence": 0.9},
            duration_ms=12.3456,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "traces.jsonl"
            write_query_trace(trace, path)
            payload = json.loads(path.read_text(encoding="utf-8").strip())

        self.assertEqual(payload["question"], "2020 BMW B48 oil capacity")
        self.assertEqual(payload["retrieval"]["retrieved_count"], 1)
        self.assertEqual(payload["retrieval"]["candidate_counts"]["sparse"], 3)
        self.assertEqual(payload["retrieval"]["core_entities"][0]["canonical_name"], "起动型铁电池")
        self.assertEqual(payload["retrieval"]["core_entity_gate"]["pre_filter_candidate_count"], 2)
        self.assertFalse(payload["retrieval"]["core_entity_gate"]["blocked_all_candidates"])
        self.assertEqual(payload["retrieval"]["top_chunks"][0]["chunk_id"], "chk_1")
        self.assertEqual(payload["retrieval"]["top_chunks"][0]["material_unit_id"], "material_1")
        self.assertIn("repair_intent_match", payload["retrieval"]["top_chunks"][0]["rerank_reasons"])
        self.assertEqual(payload["material_units"][0]["material_unit_id"], "material_1")
        self.assertEqual(payload["verification"]["status"], "verified")


if __name__ == "__main__":
    unittest.main()
