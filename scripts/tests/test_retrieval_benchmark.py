from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from run_retrieval_benchmark import run_benchmark


class RetrievalBenchmarkTest(unittest.TestCase):
    def test_local_benchmark_passes(self) -> None:
        outcomes = run_benchmark(
            chunks_path=ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl",
            cases_path=ROOT / "data" / "benchmark" / "retrieval_benchmark.jsonl",
        )

        self.assertGreaterEqual(len(outcomes), 2)
        self.assertTrue(all(outcome.passed for outcome in outcomes), outcomes)


if __name__ == "__main__":
    unittest.main()
