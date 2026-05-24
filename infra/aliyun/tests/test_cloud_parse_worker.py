from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def test_canonical_raw_path_keeps_series_and_doc_type_metadata(self) -> None:
        document = NormalizedDocument(
            document_id="doc_aion_y_identification",
            source_uri="oss://repair-knowledge-dev/raw/brand/aion/series/y/system/other_system/doc_type/repair_manual/aion-y-identification.pdf",
            source_file="aion-y-identification.pdf",
            content_type="application/pdf",
            parser_version="test",
            pages=[NormalizedPage(page_number=1, text="车辆识别信息 VIN", metadata={})],
            metadata={},
        )

        metadata = _infer_metadata(
            "raw/brand/aion/series/y/system/other_system/doc_type/repair_manual/aion-y-identification.pdf",
            document,
        )

        self.assertEqual(metadata["brand"], "广汽埃安")
        self.assertEqual(metadata["brand_id"], "gac_aion")
        self.assertEqual(metadata["model"], "y")
        self.assertEqual(metadata["system"], "other_system")
        self.assertEqual(metadata["doc_type"], "repair_manual")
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

    def test_parse_report_persists_material_mappings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_dir = Path(temp_dir) / "worker"
            upload_source = Path(temp_dir) / "source.txt"
            upload_source.write_text(
                "比亚迪 秦 防盗系统 ECU端子图\n"
                "防盗控制器 电源 搭铁 CAN线\n\n"
                "端子号 线色 端子描述 正常值\n"
                "1 R 电源 12V\n",
                encoding="utf-8",
            )
            report_source = Path(temp_dir) / "report.json"
            report_source.write_text(
                json.dumps(
                    {
                        "task": {
                            "task_id": "tsk_material_mapping",
                            "bucket": "repair-knowledge-dev",
                            "object_key": "raw/inbox/byd-qin-anti-theft.txt",
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            copied_to_oss: dict[str, str] = {}

            def fake_oss_cp(_aliyun: Path, _region: str, source: str | Path, destination: str | Path) -> None:
                source_text = str(source)
                destination_text = str(destination)
                destination_path = Path(destination)
                if source_text.endswith("/reports/ingest-tasks/task.json"):
                    destination_path.parent.mkdir(parents=True, exist_ok=True)
                    destination_path.write_text(report_source.read_text(encoding="utf-8"), encoding="utf-8")
                    return
                if source_text.endswith("/raw/inbox/byd-qin-anti-theft.txt"):
                    destination_path.parent.mkdir(parents=True, exist_ok=True)
                    destination_path.write_text(upload_source.read_text(encoding="utf-8"), encoding="utf-8")
                    return
                if destination_text.startswith("oss://"):
                    copied_to_oss[destination_text] = Path(source).read_text(encoding="utf-8")
                    return
                raise AssertionError(f"unexpected oss_cp call: {source} -> {destination}")

            with patch("cloud_parse_worker.oss_cp", side_effect=fake_oss_cp):
                status = parse_report_task(
                    aliyun=Path("aliyun"),
                    region="cn-beijing",
                    report_uri="oss://repair-knowledge-dev/reports/ingest-tasks/task.json",
                    work_dir=work_dir,
                )

            self.assertEqual(status["status"], "PARSED")
            self.assertGreaterEqual(status["material_mapping_count"], 1)
            self.assertEqual(
                status["material_mappings_uri"],
                "oss://repair-knowledge-dev/material-mappings/doc_byd_qin_anti_theft.jsonl",
            )
            self.assertIn(status["material_mappings_uri"], copied_to_oss)
            mappings = [
                json.loads(line)
                for line in copied_to_oss[status["material_mappings_uri"]].splitlines()
                if line.strip()
            ]
            self.assertEqual(len(mappings), status["material_mapping_count"])
            self.assertEqual(mappings[0]["source_document_id"], "doc_byd_qin_anti_theft")
            self.assertEqual(mappings[0]["repair_refs"][0]["system_id"], "anti_theft")
            self.assertEqual(
                mappings[0]["content_refs"][0]["page_image_uri"],
                "oss://repair-knowledge-dev/page-images/doc_byd_qin_anti_theft/page-0001.png",
            )
            self.assertIn(
                "material_mappings_uri",
                json.loads(copied_to_oss["oss://repair-knowledge-dev/reports/parse-status/tsk_material_mapping.json"]),
            )


if __name__ == "__main__":
    unittest.main()
