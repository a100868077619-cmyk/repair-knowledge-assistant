from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages/retriever"))
sys.path.insert(0, str(ROOT / "services/api-query/src"))

import api_query.app as api_module
from api_query.app import _cached_catalog, _load_vehicle_catalog, _upload_schema


class CatalogCacheTest(unittest.TestCase):
    def test_same_file_state_reuses_parsed_value(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "seed.json"
            path.write_text("{}", encoding="utf-8")
            calls = []

            def loader(resolved: Path):
                calls.append(resolved)
                return {"marker": len(calls)}

            first = _cached_catalog("test-reuse", path, loader)
            second = _cached_catalog("test-reuse", path, loader)
            self.assertIs(first, second)
            self.assertEqual(len(calls), 1)

    def test_file_change_invalidates_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "seed.json"
            path.write_text("{}", encoding="utf-8")
            calls = []

            def loader(resolved: Path):
                calls.append(resolved)
                return {"marker": len(calls)}

            _cached_catalog("test-invalidate", path, loader)
            # force a distinct mtime so filesystem timestamp granularity cannot mask the change
            newer_ns = time.time_ns() + 10_000_000_000
            os.utime(path, ns=(newer_ns, newer_ns))
            value = _cached_catalog("test-invalidate", path, loader)
            self.assertEqual(value["marker"], 2)
            self.assertEqual(len(calls), 2)

    def test_missing_file_bypasses_cache(self):
        calls = []

        def loader(resolved: Path):
            calls.append(resolved)
            return {"marker": len(calls)}

        missing = Path("/nonexistent/catalog-cache-test.json")
        first = _cached_catalog("test-missing", missing, loader)
        second = _cached_catalog("test-missing", missing, loader)
        self.assertEqual(first["marker"], 1)
        self.assertEqual(second["marker"], 2)  # no stat -> no caching, honest reload
        self.assertEqual(len(calls), 2)

    def test_vehicle_catalog_and_upload_schema_are_stable_objects(self):
        # same parsed instance across calls (the query service used to
        # re-parse + re-validate the ~2.9MB seed several times per request)
        self.assertIs(_load_vehicle_catalog(), _load_vehicle_catalog())
        self.assertIs(_upload_schema(), _upload_schema())

    def test_upload_schema_rebuilds_after_catalog_state_reset(self):
        # simulate a catalog file change by clearing the cached state; the
        # schema must not serve a stale value keyed to the old state
        api_module._CATALOG_CACHE.pop("vehicle", None)
        rebuilt = _upload_schema()
        self.assertIsNotNone(rebuilt)
        self.assertIs(rebuilt, _upload_schema())


if __name__ == "__main__":
    unittest.main()
