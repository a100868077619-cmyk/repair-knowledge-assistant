from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from run_retrieval_benchmark import DEFAULT_CASES_PATH, run_benchmark


class RetrievalBenchmarkAcceptanceTest(unittest.TestCase):
    """Acceptance gate requiring the local, ignored corpus and authoritative metadata."""

    def test_local_benchmark_passes(self) -> None:
        outcomes = run_benchmark(
            chunks_path=ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl",
            cases_path=DEFAULT_CASES_PATH,
        )
        self.assertEqual(len(outcomes), 6)
        self.assertTrue(all(outcome.passed for outcome in outcomes), outcomes)


if __name__ == "__main__":
    unittest.main()
