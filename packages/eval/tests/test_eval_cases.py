from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "eval"))

from eval_case import load_benchmark_cases


class EvalCaseTest(unittest.TestCase):
    def test_web_repair_acceptance_cases_validate(self) -> None:
        cases = load_benchmark_cases(ROOT / "data" / "benchmark" / "web_repair_acceptance_cases.jsonl")

        self.assertGreaterEqual(len(cases), 3)
        case_ids = {case["case_id"] for case in cases}
        self.assertIn("byd_qin_2018_anti_theft_ecu_terminal", case_ids)
        self.assertIn("byd_qin_trunk_lid_adjustment", case_ids)
        self.assertIn("byd_qin_window_control_system", case_ids)


if __name__ == "__main__":
    unittest.main()
