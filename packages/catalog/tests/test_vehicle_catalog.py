from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "catalog"))

from catalog import (
    CatalogValidationError,
    load_catalog,
    load_doc_type_catalog,
    match_vehicle_intent,
    validate_catalog,
)


def _full_scope_catalog_fixture() -> dict:
    return {
        "version": "0.2.0",
        "market": "CN",
        "scope": "all_fuel_types",
        "energy_types": [
            {"code": "BEV", "name_cn": "纯电动"},
            {"code": "PHEV", "name_cn": "插电式混合动力"},
            {"code": "EREV", "name_cn": "增程式电动"},
            {"code": "FCEV", "name_cn": "燃料电池"},
            {"code": "ICE_GAS", "name_cn": "汽油"},
            {"code": "ICE_DIESEL", "name_cn": "柴油"},
        ],
        "groups": [
            {
                "group_id": "group.bmw",
                "name_cn": "宝马集团",
                "ownership": "joint_venture",
                "aliases": [],
                "brands": [
                    {
                        "brand_id": "brand.bmw",
                        "name_cn": "宝马",
                        "name_en": "BMW",
                        "initial": "B",
                        "drill_config": ["model_year", "engine_no", "model"],
                        "aliases": ["BMW"],
                        "brand_type": "joint_venture",
                        "series": [
                            {
                                "series_id": "series.bmw_1",
                                "name_cn": "宝马1系",
                                "aliases": [],
                                "vehicle_class": "passenger_car",
                                "variants": {
                                    "years": ["2025", "2024"],
                                    "engines": ["B38"],
                                    "chassis_codes": ["F70"],
                                    "fuel_types": ["汽油"],
                                    "factories": ["进口宝马"],
                                    "model_names": ["118", "120"],
                                    "driving_modes": ["前驱"],
                                    "variant_count": 3,
                                },
                                "models": [
                                    {
                                        "model_id": "model.bmw_118",
                                        "name_cn": "118",
                                        "aliases": [],
                                        "energy_type": "ICE_GAS",
                                        "vehicle_class": "passenger_car",
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }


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


class FullScopeCatalogTest(unittest.TestCase):
    def test_all_fuel_types_scope_with_ice_and_extensions_validates(self) -> None:
        catalog = _full_scope_catalog_fixture()

        validate_catalog(catalog)

    def test_unknown_scope_is_rejected(self) -> None:
        catalog = _full_scope_catalog_fixture()
        catalog["scope"] = "everything"

        with self.assertRaises(CatalogValidationError):
            validate_catalog(catalog)

    def test_ice_energy_type_outside_enum_is_rejected(self) -> None:
        catalog = _full_scope_catalog_fixture()
        model = catalog["groups"][0]["brands"][0]["series"][0]["models"][0]
        model["energy_type"] = "PETROL"

        with self.assertRaises(CatalogValidationError):
            validate_catalog(catalog)

    def test_invalid_drill_dimension_is_rejected(self) -> None:
        catalog = _full_scope_catalog_fixture()
        brand = catalog["groups"][0]["brands"][0]
        brand["drill_config"] = ["model_year", "horsepower"]

        with self.assertRaises(CatalogValidationError):
            validate_catalog(catalog)

    def test_invalid_brand_initial_is_rejected(self) -> None:
        catalog = _full_scope_catalog_fixture()
        brand = catalog["groups"][0]["brands"][0]
        brand["initial"] = "宝马"

        with self.assertRaises(CatalogValidationError):
            validate_catalog(catalog)

    def test_invalid_series_variants_are_rejected(self) -> None:
        catalog = _full_scope_catalog_fixture()
        series = catalog["groups"][0]["brands"][0]["series"][0]

        series["variants"] = {"years": [2025], "variant_count": 1}
        with self.assertRaises(CatalogValidationError):
            validate_catalog(catalog)

        series["variants"] = {"years": ["2025"], "variant_count": -1}
        with self.assertRaises(CatalogValidationError):
            validate_catalog(catalog)

    def test_match_works_for_full_scope_catalog(self) -> None:
        catalog = _full_scope_catalog_fixture()

        result = match_vehicle_intent("宝马1系 电路图", catalog)

        self.assertTrue(result["matched"])
        self.assertEqual(result["best"]["brand_name_cn"], "宝马")


class DocTypeCatalogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.path = ROOT / "config" / "catalog" / "doc_types.cn.json"

    def test_doc_type_seed_validates(self) -> None:
        catalog = load_doc_type_catalog(self.path)

        self.assertGreaterEqual(len(catalog.doc_types()), 25)
        self.assertEqual(catalog.code_for_name("维修手册"), "repair_manual")
        self.assertEqual(catalog.code_for_name("电路图"), "wiring_diagram")
        self.assertEqual(catalog.name_for_code("fluid_capacity"), "油液用量")

    def test_doc_type_alias_lookup(self) -> None:
        catalog = load_doc_type_catalog(self.path)

        self.assertEqual(catalog.code_for_name("刹车片"), "brake_pad")
        self.assertEqual(catalog.code_for_name("保养灯归零"), "maintenance_light_reset")

    def test_doc_type_name_conflict_is_rejected(self) -> None:
        import json

        from catalog import validate_doc_type_catalog

        data = json.loads(self.path.read_text(encoding="utf-8"))
        data["doc_types"].append(
            {"code": "duplicate.type", "name_cn": "维修手册", "aliases": []}
        )

        with self.assertRaises(CatalogValidationError):
            validate_doc_type_catalog(data)


if __name__ == "__main__":
    unittest.main()
