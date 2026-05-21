from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "schema"))
sys.path.insert(0, str(ROOT / "packages" / "chunker"))

from chunker.automotive_entities import extract_entities, values_by_type


class AutomotiveEntitiesTest(unittest.TestCase):
    def test_extracts_extended_and_standard_dtc_codes(self) -> None:
        entities = extract_entities("故障码 C113486。DTC P0171 仍然要识别。")
        values = values_by_type(entities)

        self.assertIn("C113486", values["dtc_code"])
        self.assertIn("P0171", values["dtc_code"])

    def test_extracts_core_wiring_entities(self) -> None:
        text = (
            "连接器 EPB-C1 端子 A12，T16/4 接 EPB 开关。"
            "保险丝 F10，继电器 R1，搭铁 G101，线色 W/R，导线 0.5mm2。"
        )
        values = values_by_type(extract_entities(text))

        self.assertIn("EPB-C1", values["connector_id"])
        self.assertIn("A12", values["terminal_id"])
        self.assertIn("T16/4", values["terminal_id"])
        self.assertIn("F10", values["fuse_id"])
        self.assertIn("R1", values["relay_id"])
        self.assertIn("G101", values["ground_point"])
        self.assertIn("W/R", values["wire_color"])
        self.assertIn("0.5MM2", values["wire_size"])


if __name__ == "__main__":
    unittest.main()
