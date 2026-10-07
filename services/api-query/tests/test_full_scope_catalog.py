from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "packages" / "catalog"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query.app import (  # noqa: E402
    _match_vehicle_catalog,
    _upload_schema,
    _vehicle_catalog_summary,
)


class FullScopeCatalogApiTest(unittest.TestCase):
    """Plan-B scope expansion (user decision 2026-10-07): the query API serves
    the full-market catalog and the doc type controlled vocabulary."""

    @classmethod
    def setUpClass(cls) -> None:
        full_seed = ROOT / "config" / "catalog" / "vehicle_catalog.cn.full.seed.json"
        if not full_seed.exists():
            raise unittest.SkipTest("full vehicle catalog seed has not been built yet")

    def test_summary_reports_full_market_scope(self) -> None:
        summary = _vehicle_catalog_summary()

        self.assertEqual(summary["market"], "CN")
        self.assertEqual(summary["scope"], "all_fuel_types")
        counts = summary["counts"]
        self.assertGreaterEqual(counts["brands"], 120)
        self.assertGreaterEqual(counts["series"], 1000)
        energy_codes = {item["code"] for item in summary.get("energy_types", [])}
        self.assertIn("ICE_GAS", energy_codes)
        self.assertIn("ICE_DIESEL", energy_codes)
        self.assertIn("HEV", energy_codes)

    def test_match_finds_fuel_brand_series(self) -> None:
        result = _match_vehicle_catalog("宝马1系 电路图")

        self.assertTrue(result["vehicle_intent"]["matched"])
        self.assertEqual(result["vehicle_intent"]["best"]["brand_name_cn"], "宝马")
        self.assertEqual(result["vehicle_intent"]["best"]["series_name_cn"], "宝马1系")
        self.assertEqual(result["suggested_filters"]["brand"], "宝马")

    def test_match_still_finds_nev_series(self) -> None:
        result = _match_vehicle_catalog("2018年比亚迪秦防盗系统ECU端子图")

        self.assertTrue(result["vehicle_intent"]["matched"])
        self.assertEqual(result["vehicle_intent"]["best"]["brand_name_cn"], "比亚迪")
        self.assertEqual(result["vehicle_intent"]["best"]["series_name_cn"], "秦")

    def test_upload_schema_includes_doc_type_vocabulary_and_fuel_years(self) -> None:
        schema = _upload_schema()

        doc_values = {item["value"] for item in schema["doc_types"]}
        # controlled vocabulary quick-lookup entries
        self.assertIn("fluid_capacity", doc_values)
        self.assertIn("brake_pad", doc_values)
        self.assertIn("maintenance_light_reset", doc_values)
        # aligned with the repair tree material unit types
        self.assertIn("repair_manual", doc_values)
        self.assertIn("dtc_reference", doc_values)
        # fuel-era years stay selectable for ICE manuals
        self.assertIn("2010", schema["years"])

        labels = {item["label"] for item in schema["doc_types"]}
        self.assertIn("油液用量", labels)
        self.assertIn("制动片", labels)


if __name__ == "__main__":
    unittest.main()
