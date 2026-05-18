from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "infra" / "aliyun"))

from cloud_e2e_smoke import wait_for_report


class CloudE2ESmokeImportTest(unittest.TestCase):
    def test_wait_for_report_is_importable(self) -> None:
        self.assertTrue(callable(wait_for_report))


if __name__ == "__main__":
    unittest.main()

