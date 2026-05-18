from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "infra" / "aliyun"))

from cloud_search_sync import sync_chunks


class CloudSearchSyncImportTest(unittest.TestCase):
    def test_sync_entrypoint_is_importable(self) -> None:
        self.assertTrue(callable(sync_chunks))


if __name__ == "__main__":
    unittest.main()

