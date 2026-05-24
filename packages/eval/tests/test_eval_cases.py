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

        self.assertGreaterEqual(len(cases), 12)
        case_ids = {case["case_id"] for case in cases}
        required_case_ids = {
            "byd_qin_2018_anti_theft_ecu_terminal",
            "byd_qin_trunk_lid_adjustment",
            "byd_qin_window_control_system",
            "hac_epb_dtc_c113486",
            "body_security_code_b1fcd17",
            "body_security_code_d17_partial",
            "byd_qin_starting_lfp_battery",
            "byd_qin_anti_theft_can",
            "audi_hybrid_2011_broad_query",
            "aion_y_identification_info",
            "aion_y_warning_notes",
            "aion_y_electrical_repair",
        }
        self.assertTrue(required_case_ids <= case_ids)

        cases_by_id = {case["case_id"]: case for case in cases}
        self.assertEqual(cases_by_id["body_security_code_d17_partial"]["expected_behavior"], "clarify_or_precise_fuzzy_match")
        self.assertEqual(cases_by_id["audi_hybrid_2011_broad_query"]["expected_behavior"], "verified_answer_or_clarification")
        self.assertEqual(cases_by_id["byd_qin_starting_lfp_battery"]["expected_intent"]["repair"]["entity_value"], "起动型铁电池")
        self.assertIn("识别信息", cases_by_id["aion_y_identification_info"]["evidence_requirements"]["required_source_file_contains"][0])


if __name__ == "__main__":
    unittest.main()
