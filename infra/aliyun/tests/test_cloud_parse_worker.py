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

    def test_mixed_service_document_stays_repair_manual(self) -> None:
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

        self.assertEqual(metadata["brand"], "BMW")
        self.assertEqual(metadata["year"], "2020")
        self.assertEqual(metadata["engine"], "B48")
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

        self.assertEqual(metadata["brand"], "BYD")
        self.assertEqual(metadata["year"], "2024")
        self.assertEqual(metadata["system"], "electrical")
        self.assertEqual(metadata["doc_type"], "wiring_diagram")

    def test_taxonomy_detects_ea888_despite_wrong_upload_path(self) -> None:
        document = NormalizedDocument(
            document_id="doc_ea888",
            source_uri="oss://repair-knowledge/raw/inbox/ea888.pdf",
            source_file="ea888.pdf",
            content_type="application/pdf",
            parser_version="test",
            pages=[
                NormalizedPage(
                    page_number=1,
                    text=(
                        "链条传动四缸-TFSI-发动机的改进\n"
                        "这种新型4缸发动机(EA888)正在逐渐取代齿型皮带式的4缸发动机。"
                    ),
                    metadata={},
                )
            ],
            metadata={},
        )

        metadata = _infer_metadata("raw/bmw/2020/b48/ea888第二代发动机详解.pdf", document)

        self.assertEqual(metadata["brand"], "Volkswagen")
        self.assertEqual(metadata["engine"], "EA888")
        self.assertEqual(metadata["classification_status"], "metadata_conflict")
        self.assertIn("path_brand=BMW", metadata["classification_note"])


if __name__ == "__main__":
    unittest.main()
