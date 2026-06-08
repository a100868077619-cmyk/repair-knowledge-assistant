from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "catalog"))

from catalog import (
    MaterialMappingValidationError,
    load_catalog,
    load_repair_catalog,
    match_repair_intent,
    validate_material_mapping,
)


class RepairCatalogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tree_path = ROOT / "config" / "catalog" / "repair_system_tree.cn.json"
        self.mapping_path = ROOT / "config" / "catalog" / "material_mapping.example.json"
        self.vehicle_catalog_path = ROOT / "config" / "catalog" / "vehicle_catalog.cn.nev.seed.json"

    def test_repair_tree_validates_and_matches_ecu_terminal_query(self) -> None:
        catalog = load_repair_catalog(self.tree_path)

        result = catalog.match("2018年比亚迪秦防盗系统ECU端子图")

        self.assertTrue(result["matched"])
        self.assertEqual(result["system"]["system_id"], "anti_theft")
        self.assertEqual(result["material_unit_type"], "ecu_terminal_reference")

    def test_repair_tree_matches_window_system_without_vehicle_identity(self) -> None:
        catalog = load_repair_catalog(self.tree_path)

        result = match_repair_intent("窗控系统故障症状表", catalog.data)

        self.assertTrue(result["matched"])
        self.assertEqual(result["system"]["system_id"], "window_control")
        self.assertEqual(result["material_unit_type"], "diagnostic_procedure")

    def test_repair_tree_contains_upload_document_types(self) -> None:
        catalog = load_repair_catalog(self.tree_path)
        labels = {item["name_cn"] for item in catalog.data["material_unit_types"]}

        for label in ("维修手册", "诊断手册", "故障码表", "保养手册", "配件目录", "技术通报"):
            self.assertIn(label, labels)

        self.assertEqual(
            match_repair_intent("HAC-EPB维修手册", catalog.data)["material_unit_type"],
            "repair_manual",
        )

    def test_repair_tree_contains_general_chassis_system_option(self) -> None:
        catalog = load_repair_catalog(self.tree_path)
        systems = {
            system["system_id"]: system["name_cn"]
            for group in catalog.data["system_groups"]
            for system in group["systems"]
        }

        self.assertIn("chassis_general", systems)
        self.assertEqual(systems["chassis_general"], "底盘")

    def test_material_mapping_example_validates(self) -> None:
        mapping = json.loads(self.mapping_path.read_text(encoding="utf-8"))

        validate_material_mapping(mapping)

    def test_material_mapping_vehicle_ref_exists_in_seed_catalog(self) -> None:
        mapping = json.loads(self.mapping_path.read_text(encoding="utf-8"))
        vehicle_catalog = load_catalog(self.vehicle_catalog_path).data
        all_ids = set()
        for group in vehicle_catalog["groups"]:
            all_ids.add(group["group_id"])
            for brand in group["brands"]:
                all_ids.add(brand["brand_id"])
                for series in brand["series"]:
                    all_ids.add(series["series_id"])
                    for model in series["models"]:
                        all_ids.add(model["model_id"])

        for vehicle_ref in mapping["vehicle_refs"]:
            for field in ("group_id", "brand_id", "series_id", "model_id"):
                if field in vehicle_ref:
                    self.assertIn(vehicle_ref[field], all_ids)

    def test_material_mapping_rejects_partial_page_ranges(self) -> None:
        mapping = json.loads(self.mapping_path.read_text(encoding="utf-8"))
        mapping["page_start"] = 12
        mapping["page_end"] = 11

        with self.assertRaises(MaterialMappingValidationError):
            validate_material_mapping(mapping)

    def test_material_mapping_requires_repair_intent_ref(self) -> None:
        mapping = json.loads(self.mapping_path.read_text(encoding="utf-8"))
        del mapping["repair_refs"][0]["material_unit_type"]

        with self.assertRaises(MaterialMappingValidationError):
            validate_material_mapping(mapping)


if __name__ == "__main__":
    unittest.main()
