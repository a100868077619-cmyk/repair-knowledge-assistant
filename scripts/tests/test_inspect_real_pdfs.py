from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from inspect_real_pdfs import inspect_pdf


class InspectRealPdfsImportTest(unittest.TestCase):
    def test_inspect_pdf_is_importable(self) -> None:
        self.assertTrue(callable(inspect_pdf))


if __name__ == "__main__":
    unittest.main()

