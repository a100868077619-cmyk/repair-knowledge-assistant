from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "infra" / "aliyun"))
sys.path.insert(0, str(ROOT / "packages" / "schema"))

from cloud_parse_worker import _infer_metadata, parse_report_task
from repair_schema import NormalizedDocument, NormalizedPage


class CloudParseWorkerImportTest(unittest.TestCase):
    def test_worker_entrypoint_is_importable(self) -> None:
        self.assertTrue(callable(parse_report_task))

    def test_legacy_fuel_document_is_out_of_scope_but_still_parses_doc_type(self) -> None:
        document = NormalizedDocument(
            document_id="doc_b48_oil_service",
            source_uri="oss://repair-knowledge/raw/bmw/2020/b48-oil-service.txt",
            source_file="b48-oil-service.txt",
            content_type="text/plain",
            parser_version="test",
            pages=[
                NormalizedPage(
                    page_number=1,
                    text=(
                        "Engine oil service\n"
                        "Capacity with filter: 5.25 L\n"
                        "Oil replacement procedure\n"
                        "Fault code P0171\n"
                        "System too lean. Check intake leaks and fuel trim values."
                    ),
                    metadata={},
                )
            ],
            metadata={},
        )

        metadata = _infer_metadata("raw/bmw/2020/b48-oil-service.txt", document)

        self.assertEqual(metadata["classification_status"], "out_of_scope")
        self.assertEqual(metadata["year"], "2020")
        self.assertEqual(metadata["system"], "engine")
        self.assertEqual(metadata["doc_type"], "repair_manual")
        self.assertEqual(metadata["dtc"], "P0171")

    def test_wiring_document_maps_to_electrical_diagram(self) -> None:
        document = NormalizedDocument(
            document_id="doc_byd_wiring",
            source_uri="oss://repair-knowledge/raw/byd/2024/wiring.txt",
            source_file="wiring.txt",
            content_type="text/plain",
            parser_version="test",
            pages=[
                NormalizedPage(
                    page_number=1,
                    text="BYD 2024 wiring diagram\nCAN bus circuit voltage relay connector pin A12",
                    metadata={},
                )
            ],
            metadata={},
        )

        metadata = _infer_metadata("raw/byd/2024/wiring-diagram.txt", document)

        self.assertEqual(metadata["brand"], "比亚迪")
        self.assertEqual(metadata["brand_id"], "byd")
        self.assertEqual(metadata["year"], "2024")
        self.assertEqual(metadata["system"], "electrical")
        self.assertEqual(metadata["doc_type"], "wiring_diagram")

    def test_nev_taxonomy_detects_byd_phev(self) -> None:
        document = NormalizedDocument(
            document_id="doc_byd_qin",
            source_uri="oss://repair-knowledge/raw/inbox/qin.pdf",
            source_file="qin.pdf",
            content_type="application/pdf",
            parser_version="test",
            pages=[
                NormalizedPage(
                    page_number=1,
                    text="比亚迪 秦 PLUS DM-i 高压系统维修资料 插电式混合动力",
                    metadata={},
                )
            ],
            metadata={},
        )

        metadata = _infer_metadata("raw/inbox/qin-plus-dmi.pdf", document)

        self.assertEqual(metadata["brand"], "比亚迪")
        self.assertEqual(metadata["brand_id"], "byd")
        self.assertEqual(metadata["series_id"], "qin")
        self.assertEqual(metadata["energy_type"], "PHEV")
        self.assertEqual(metadata["classification_status"], "classified")

    def test_brand_powertrain_overrides_generic_electric_alias(self) -> None:
        document = NormalizedDocument(
            document_id="doc_byd_qin_english",
            source_uri="oss://repair-knowledge/raw/inbox/byd-qin.txt",
            source_file="byd-qin.txt",
            content_type="text/plain",
            parser_version="test",
            pages=[
                NormalizedPage(
                    page_number=1,
                    text=(
                        "BYD Qin PLUS DM-i PHEV High Voltage System Wiring Diagram\n"
                        "Energy type: PHEV plug-in hybrid electric vehicle"
                    ),
                    metadata={},
                )
            ],
            metadata={},
        )

        metadata = _infer_metadata("raw/inbox/byd-qin-plus-dmi-nev-acceptance.txt", document)

        self.assertEqual(metadata["brand_id"], "byd")
        self.assertEqual(metadata["powertrain_family"], "dm_i")
        self.assertEqual(metadata["energy_type"], "PHEV")
        self.assertEqual(metadata["energy_type_name_cn"], "插电式混合动力")
        self.assertEqual(metadata["classification_status"], "classified")

    def test_short_ascii_alias_does_not_match_inside_words(self) -> None:
        document = NormalizedDocument(
            document_id="doc_general_service",
            source_uri="oss://repair-knowledge/raw/inbox/service.txt",
            source_file="service.txt",
            content_type="text/plain",
            parser_version="test",
            pages=[
                NormalizedPage(
                    page_number=1,
                    text="General service overview. Preventive maintenance procedure.",
                    metadata={},
                )
            ],
            metadata={},
        )

        metadata = _infer_metadata("raw/inbox/service-overview.txt", document)

        self.assertNotIn("energy_type", metadata)
        self.assertEqual(metadata["classification_status"], "out_of_scope")

    def test_electric_component_does_not_classify_document_as_bev(self) -> None:
        document = NormalizedDocument(
            document_id="doc_ac_diagram",
            source_uri="oss://repair-knowledge/raw/inbox/ac-system.pdf",
            source_file="ac-system.pdf",
            content_type="application/pdf",
            parser_version="test",
            pages=[
                NormalizedPage(
                    page_number=1,
                    text="Air Conditioning System AC-3 System Diagram A/C ECU Electric compressor control signal",
                    metadata={},
                )
            ],
            metadata={},
        )

        metadata = _infer_metadata("raw/inbox/ac-system-diagram.pdf", document)

        self.assertNotIn("energy_type", metadata)
        self.assertEqual(metadata["classification_status"], "out_of_scope")

    def test_nev_series_match_backfills_brand_metadata(self) -> None:
        document = NormalizedDocument(
            document_id="doc_model_y",
            source_uri="oss://repair-knowledge/raw/inbox/model-y.pdf",
            source_file="model-y.pdf",
            content_type="application/pdf",
            parser_version="test",
            pages=[NormalizedPage(page_number=1, text="Model Y 纯电动 高压系统", metadata={})],
            metadata={},
        )

        metadata = _infer_metadata("raw/inbox/model-y.pdf", document)

        self.assertEqual(metadata["brand_id"], "tesla_china")
        self.assertEqual(metadata["brand"], "特斯拉中国")
        self.assertEqual(metadata["series_id"], "model_y")
        self.assertEqual(metadata["energy_type"], "BEV")
        self.assertEqual(metadata["classification_status"], "classified")

    def test_nev_taxonomy_marks_path_conflict(self) -> None:
        document = NormalizedDocument(
            document_id="doc_tesla",
            source_uri="oss://repair-knowledge/raw/inbox/model-y.pdf",
            source_file="model-y.pdf",
            content_type="application/pdf",
            parser_version="test",
            pages=[NormalizedPage(page_number=1, text="特斯拉 Model Y 纯电动 高压系统", metadata={})],
            metadata={},
        )

        metadata = _infer_metadata("raw/byd/2024/model-y.pdf", document)

        self.assertEqual(metadata["brand_id"], "tesla_china")
        self.assertEqual(metadata["energy_type"], "BEV")
        self.assertEqual(metadata["classification_status"], "metadata_conflict")
        self.assertIn("path_brand_id=byd", metadata["classification_note"])


if __name__ == "__main__":
    unittest.main()
