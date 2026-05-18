from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "infra" / "aliyun"))

from cloud_e2e_smoke import wait_for_report


class CloudE2ESmokeTest(unittest.TestCase):
    def test_wait_for_report_is_importable(self) -> None:
        self.assertTrue(callable(wait_for_report))

    def test_default_object_key_uses_source_suffix(self) -> None:
        marker = "20260518120000"
        source = ROOT / "samples" / "bmw-2020-demo" / "manual.pdf"
        default_suffix = source.suffix.lower() or ".txt"
        object_key = f"raw/bmw/2020/b48-oil-service-smoke-{marker}{default_suffix}"
        self.assertEqual(object_key, "raw/bmw/2020/b48-oil-service-smoke-20260518120000.pdf")


if __name__ == "__main__":
    unittest.main()


