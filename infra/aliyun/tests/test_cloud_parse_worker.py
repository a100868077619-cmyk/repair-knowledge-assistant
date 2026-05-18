from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "infra" / "aliyun"))

from cloud_parse_worker import parse_report_task


class CloudParseWorkerImportTest(unittest.TestCase):
    def test_worker_entrypoint_is_importable(self) -> None:
        self.assertTrue(callable(parse_report_task))


if __name__ == "__main__":
    unittest.main()

