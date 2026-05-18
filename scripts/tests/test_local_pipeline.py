from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from local_pipeline import run_pipeline


class LocalPipelineTest(unittest.TestCase):
    def test_pipeline_writes_normalized_and_chunks(self) -> None:
        source = ROOT / "samples" / "bmw-2020-demo" / "b48-oil-service.txt"

        with tempfile.TemporaryDirectory() as temp_dir:
            summary = run_pipeline(
                source=source,
                output_dir=Path(temp_dir),
                source_uri="oss://repair-knowledge/raw/bmw/2020/b48-oil-service.txt",
                metadata={
                    "brand": "BMW",
                    "year": "2020",
                    "engine": "B48",
                    "system": "engine",
                    "doc_type": "repair_manual",
                },
            )

            normalized_path = Path(summary["normalized_path"])
            chunks_path = Path(summary["chunks_path"])
            chunks = [
                json.loads(line)
                for line in chunks_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]

            self.assertTrue(normalized_path.exists())
            self.assertTrue(chunks_path.exists())
            self.assertEqual(summary["page_count"], 1)
            self.assertGreaterEqual(summary["chunk_count"], 3)
            self.assertTrue(any(chunk["chunk_type"] == "fluid_spec" for chunk in chunks))
            self.assertTrue(any(chunk["chunk_type"] in {"procedure", "torque_spec"} for chunk in chunks))
            self.assertTrue(all(chunk["brand"] == "BMW" for chunk in chunks))


if __name__ == "__main__":
    unittest.main()
