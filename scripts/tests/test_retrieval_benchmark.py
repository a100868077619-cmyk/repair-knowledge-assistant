from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from run_retrieval_benchmark import DEFAULT_CASES_PATH, _evaluate_case, load_jsonl


class RetrievalBenchmarkTest(unittest.TestCase):
    def test_max_source_priority_uses_lower_number_as_stronger(self) -> None:
        case = {"case_id": "priority-check", "max_source_priority": 1}
        missing = _evaluate_case(case, [{"chunk_id": "chunk-1", "score": 1.0, "text": ""}])
        self.assertFalse(missing.passed)
        self.assertEqual(missing.reason, "source_priority_missing_or_invalid")

        weak = _evaluate_case(case, [{"chunk_id": "chunk-2", "score": 1.0, "text": "", "source_priority": 2}])
        self.assertFalse(weak.passed)
        self.assertEqual(weak.reason, "source_priority_too_weak:2>1")

        strong = _evaluate_case(case, [{"chunk_id": "chunk-3", "score": 1.0, "text": "", "source_priority": 1}])
        self.assertTrue(strong.passed)

    def test_invalid_source_priority_threshold_is_rejected(self) -> None:
        for invalid in (0, 6, True, 1.0):
            with self.subTest(value=invalid):
                result = _evaluate_case(
                    {"case_id": "priority-check", "max_source_priority": invalid},
                    [{"chunk_id": "chunk-1", "score": 1.0, "text": "", "source_priority": 1}],
                )
                self.assertFalse(result.passed)
                self.assertEqual(result.reason, "invalid_max_source_priority")

    def test_legacy_priority_field_is_rejected_instead_of_ignored(self) -> None:
        result = _evaluate_case(
            {"case_id": "legacy-priority", "source_priority_min": 1},
            [{"chunk_id": "chunk-1", "score": 1.0, "text": "", "source_priority": 1}],
        )
        self.assertFalse(result.passed)
        self.assertEqual(result.reason, "deprecated_priority_field:use_max_source_priority")

    def test_tracked_benchmark_manifest_is_explicit(self) -> None:
        cases = load_jsonl(DEFAULT_CASES_PATH)
        self.assertEqual(len(cases), 6)
        self.assertEqual(len({case["case_id"] for case in cases}), 6)
        self.assertTrue(all("source_priority_min" not in case for case in cases))
        self.assertTrue(all(case["max_source_priority"] == 1 for case in cases))
        dtc = next(case for case in cases if case["case_id"] == "bmw_b48_fault_code_p0171")
        self.assertEqual(dtc["expected_source_uri_contains"], "b48-fault-codes")


if __name__ == "__main__":
    unittest.main()
