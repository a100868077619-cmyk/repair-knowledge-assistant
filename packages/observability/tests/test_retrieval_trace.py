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
            evidence=[
                {
                    "chunk_id": "chk_1",
                    "score": 1.23,
                    "chunk_type": "fluid_spec",
                    "source_uri": "oss://bucket/raw/file.txt",
                    "page_start": 1,
                    "page_end": 1,
                    "brand": "BMW",
                    "engine": "B48",
                    "matched_terms": ["bmw", "b48"],
                }
            ],
            verification={"status": "verified", "confidence": 0.9},
            duration_ms=12.3456,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "traces.jsonl"
            write_query_trace(trace, path)
            payload = json.loads(path.read_text(encoding="utf-8").strip())

        self.assertEqual(payload["question"], "2020 BMW B48 oil capacity")
        self.assertEqual(payload["retrieved_count"], 1)
        self.assertEqual(payload["top_chunks"][0]["chunk_id"], "chk_1")
        self.assertEqual(payload["verification"]["status"], "verified")


if __name__ == "__main__":
    unittest.main()
