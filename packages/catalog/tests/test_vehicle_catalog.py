from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "catalog"))

from catalog import CatalogValidationError, load_catalog, match_vehicle_intent, validate_catalog


class VehicleCatalogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog_path = ROOT / "config" / "catalog" / "vehicle_catalog.cn.nev.seed.json"

    def test_seed_catalog_validates(self) -> None:
        catalog = load_catalog(self.catalog_path)

        self.assertEqual(catalog.data["market"], "CN")
        self.assertEqual(catalog.data["scope"], "new_energy_only")
        self.assertGreaterEqual(len(catalog.data["groups"]), 1)

    def test_query_matches_vehicle_identity_separately_from_repair_intent(self) -> None:
        catalog = load_catalog(self.catalog_path)

        result = catalog.match("2018年比亚迪秦防盗系统ECU端子图")

        self.assertTrue(result["matched"])
        self.assertIn(result["best_level"], {"series", "model"})
        self.assertEqual(result["best"]["brand_name_cn"], "比亚迪")
        self.assertEqual(result["best"]["series_name_cn"], "秦")

    def test_query_matches_generic_tang_dm_model(self) -> None:
        catalog = load_catalog(self.catalog_path)

        result = catalog.match("比亚迪唐DM 制动系统")

        self.assertTrue(result["matched"])
        self.assertEqual(result["best_level"], "model")
        self.assertEqual(result["best"]["brand_name_cn"], "比亚迪")
        self.assertEqual(result["best"]["series_name_cn"], "唐")
        self.assertEqual(result["best"]["model_name_cn"], "唐 DM")

    def test_brand_alias_conflicts_are_rejected(self) -> None:
        bad_catalog = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        bad_catalog["groups"][0]["brands"].append(
            {
                "brand_id": "conflict.brand",
                "name_cn": "冲突品牌",
                "aliases": ["比亚迪"],
                "series": [],
            }
        )

        with self.assertRaises(CatalogValidationError):
            validate_catalog(bad_catalog)

    def test_repair_system_tree_contains_key_acceptance_intents(self) -> None:
        tree_path = ROOT / "config" / "catalog" / "repair_system_tree.cn.json"
        tree = json.loads(tree_path.read_text(encoding="utf-8"))
        text = json.dumps(tree, ensure_ascii=False)

        for term in ("防盗系统", "ECU端子图", "窗控系统", "行李箱盖调整"):
            self.assertIn(term, text)

    def test_match_vehicle_intent_returns_no_match_for_repair_only_query(self) -> None:
        catalog = load_catalog(self.catalog_path)

        result = match_vehicle_intent("窗控系统故障症状表", catalog.data)

        self.assertFalse(result["matched"])


if __name__ == "__main__":
    unittest.main()
