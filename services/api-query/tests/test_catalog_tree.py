from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "packages" / "catalog"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query.app import (  # noqa: E402
    OWNERSHIP_LABELS,
    _catalog_tree_brand,
    _catalog_tree_brands,
)


class CatalogTreeTest(unittest.TestCase):
    """P1 mechanic-client browse endpoints (Plan-B catalog, 2026-10-07)."""

    @classmethod
    def setUpClass(cls) -> None:
        full_seed = ROOT / "config" / "catalog" / "vehicle_catalog.cn.full.seed.json"
        if not full_seed.exists():
            raise unittest.SkipTest("full vehicle catalog seed has not been built yet")

    def test_brand_layer_lists_full_market_sorted_by_ownership(self) -> None:
        tree = _catalog_tree_brands()

        self.assertEqual(tree["scope"], "all_fuel_types")
        self.assertGreaterEqual(len(tree["brands"]), 120)
        self.assertEqual(set(tree["ownership_labels"].keys()), set(OWNERSHIP_LABELS.keys()))

        ownerships = [b["ownership"] for b in tree["brands"]]
        order = {k: i for i, k in enumerate(OWNERSHIP_LABELS.keys())}
        ranks = [order.get(o, 9) for o in ownerships]
        self.assertEqual(ranks, sorted(ranks), "brands must group by ownership order")

    def test_brand_layer_carries_surveyed_extensions(self) -> None:
        tree = _catalog_tree_brands()
        bmw = next(b for b in tree["brands"] if b["name_cn"] == "宝马")

        self.assertEqual(bmw["initial"], "B")
        self.assertEqual(bmw["name_en"], "BMW")
        self.assertIn("model_year", bmw["drill_config"])
        self.assertGreaterEqual(bmw["series_count"], 30)

    def test_brand_detail_returns_series_with_variants_and_models(self) -> None:
        tree = _catalog_tree_brands()
        bmw_id = next(b["brand_id"] for b in tree["brands"] if b["name_cn"] == "宝马")
        detail = _catalog_tree_brand(bmw_id)

        self.assertEqual(detail["brand"]["name_cn"], "宝马")
        self.assertGreaterEqual(len(detail["series"]), 30)
        series_1xi = next(s for s in detail["series"] if s["name_cn"] == "宝马1系")
        self.assertTrue(series_1xi["years"], "BMW 1系 should carry surveyed year variants")
        self.assertEqual(series_1xi["years"], sorted(series_1xi["years"]))
        self.assertGreaterEqual(series_1xi["variant_count"], 0)
        self.assertTrue(series_1xi["models"])
        valid_energy = {"BEV", "PHEV", "EREV", "FCEV", "ICE_GAS", "ICE_DIESEL", "HEV", "UNKNOWN"}
        for model in series_1xi["models"]:
            self.assertIn(model["energy_type"], valid_energy)

    def test_nev_series_still_carries_variants(self) -> None:
        tree = _catalog_tree_brands()
        aion_id = next(b["brand_id"] for b in tree["brands"] if b["name_cn"] == "埃安")
        detail = _catalog_tree_brand(aion_id)

        self.assertGreaterEqual(detail["brand"]["series_count"], 15)
        i60 = next(s for s in detail["series"] if s["name_cn"] == "AION i60")
        self.assertIn("2025", i60["years"])
        self.assertTrue(any("纯电" in f for f in i60["fuel_types"]))

    def test_unknown_brand_raises_lookup(self) -> None:
        with self.assertRaises(LookupError):
            _catalog_tree_brand("brand.does.not.exist")


if __name__ == "__main__":
    unittest.main()
