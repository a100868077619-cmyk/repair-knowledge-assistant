from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "catalog"))

from catalog import load_catalog, load_repair_catalog, parse_query_intent


class QueryIntentTest(unittest.TestCase):
    def setUp(self) -> None:
        self.vehicle_catalog = load_catalog(
            ROOT / "config" / "catalog" / "vehicle_catalog.cn.nev.seed.json"
        ).data
        self.repair_catalog = load_repair_catalog(
            ROOT / "config" / "catalog" / "repair_system_tree.cn.json"
        ).data

    def test_combines_vehicle_and_repair_intent(self) -> None:
        intent = parse_query_intent(
            "2018年比亚迪秦防盗系统ECU端子图",
            vehicle_catalog=self.vehicle_catalog,
            repair_catalog=self.repair_catalog,
        ).to_dict()

        self.assertEqual(intent["vehicle_intent"]["best"]["brand_name_cn"], "比亚迪")
        self.assertEqual(intent["vehicle_intent"]["best"]["series_name_cn"], "秦")
        self.assertEqual(intent["repair_intent"]["system"]["system_id"], "anti_theft")
        self.assertEqual(intent["repair_intent"]["material_unit_type"], "ecu_terminal_reference")
        self.assertIn("2018", intent["residual_query"])
        self.assertGreaterEqual(intent["confidence"], 0.8)

    def test_repair_only_query_does_not_fabricate_vehicle_intent(self) -> None:
        intent = parse_query_intent(
            "窗控系统故障症状表",
            vehicle_catalog=self.vehicle_catalog,
            repair_catalog=self.repair_catalog,
        ).to_dict()

        self.assertFalse(intent["vehicle_intent"]["matched"])
        self.assertEqual(intent["repair_intent"]["system"]["system_id"], "window_control")
        self.assertEqual(intent["repair_intent"]["material_unit_type"], "diagnostic_procedure")

    def test_example_shape_is_serializable_contract(self) -> None:
        example_path = ROOT / "config" / "catalog" / "query_intent.example.json"
        example = json.loads(example_path.read_text(encoding="utf-8"))

        self.assertIn("vehicle_intent", example)
        self.assertIn("repair_intent", example)
        self.assertIn("residual_query", example)
        self.assertIn("confidence", example)


if __name__ == "__main__":
    unittest.main()
