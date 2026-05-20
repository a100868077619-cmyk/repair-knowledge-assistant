from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "catalog"))
sys.path.insert(0, str(ROOT / "packages" / "schema"))

from catalog import (  # noqa: E402
    MaterialMappingBuildError,
    build_material_mappings,
    load_catalog,
    load_repair_catalog,
    parse_query_intent,
    validate_material_mapping,
)
from repair_schema import RetrievalChunk  # noqa: E402


class MaterialMappingBuilderTest(unittest.TestCase):
    def setUp(self) -> None:
        self.vehicle_catalog = load_catalog(
            ROOT / "config" / "catalog" / "vehicle_catalog.cn.nev.seed.json"
        ).data
        self.repair_catalog = load_repair_catalog(
            ROOT / "config" / "catalog" / "repair_system_tree.cn.json"
        ).data

    def test_builds_complete_cross_page_ecu_terminal_mapping(self) -> None:
        chunk = RetrievalChunk(
            chunk_id="chk_doc_byd_qin_0011_001_01",
            document_id="doc_byd_qin_2018_anti_theft",
            chunk_type="system_diagram",
            text=(
                "防盗系统 ECU端子图\n"
                "防盗控制器 电源 搭铁 CAN线\n\n"
                "端子号 线色 端子描述 正常值\n"
                "1 R 电源 12V"
            ),
            source_file="2018比亚迪秦防盗系统.pdf",
            source_uri="oss://repair-knowledge-dev/raw/byd/qin/anti_theft.pdf",
            page_start=11,
            page_end=12,
            section_title="防盗系统ECU端子图",
            brand="比亚迪",
            model="秦",
            source_type="pdf_ingest",
            document_confidence=0.86,
            parser_confidence=0.84,
            ocr_confidence=0.82,
            metadata={
                "chunker_version": "0.2.0",
                "content_unit": {
                    "unit_type": "ecu_terminal_reference",
                    "complete_pages": [11, 12],
                },
            },
        )
        intent = parse_query_intent(
            "2018年比亚迪秦防盗系统ECU端子图",
            vehicle_catalog=self.vehicle_catalog,
            repair_catalog=self.repair_catalog,
        ).to_dict()

        mappings = build_material_mappings(
            [chunk],
            repair_catalog=self.repair_catalog,
            vehicle_intent=intent["vehicle_intent"],
            repair_intent=intent["repair_intent"],
            page_image_base_uri="/page-images",
        )

        self.assertEqual(len(mappings), 1)
        mapping = mappings[0]
        validate_material_mapping(mapping)
        self.assertEqual(mapping["page_start"], 11)
        self.assertEqual(mapping["page_end"], 12)
        self.assertEqual(mapping["repair_refs"][0]["system_id"], "anti_theft")
        self.assertEqual(mapping["repair_refs"][0]["subsystem_id"], "anti_theft_ecu")
        self.assertEqual(mapping["repair_refs"][0]["material_unit_type"], "ecu_terminal_reference")
        self.assertEqual(mapping["vehicle_refs"][0]["brand_id"], "brand.byd")
        self.assertEqual(mapping["vehicle_refs"][0]["series_id"], "series.cn_aec241f9")
        self.assertEqual(mapping["completeness"]["page_grouping"], "cross_page_unit")
        self.assertTrue(mapping["completeness"]["is_complete_unit"])
        self.assertEqual(mapping["completeness"]["expected_page_count"], 2)
        self.assertEqual(len(mapping["content_refs"]), 2)
        self.assertEqual(
            mapping["content_refs"][0]["page_image_uri"],
            "/page-images/doc_byd_qin_2018_anti_theft/page-0011.png",
        )
        self.assertEqual(
            mapping["content_refs"][1]["page_image_uri"],
            "/page-images/doc_byd_qin_2018_anti_theft/page-0012.png",
        )

    def test_builds_single_page_trunk_adjustment_mapping(self) -> None:
        chunk = {
            "chunk_id": "chk_doc_byd_qin_body_0015_001_01",
            "document_id": "doc_byd_qin_body",
            "chunk_type": "procedure",
            "text": "行李箱盖调整。松开铰链固定螺栓，调整间隙后拧紧。",
            "source_file": "2018比亚迪秦车身门系统.pdf",
            "source_uri": "oss://repair-knowledge-dev/raw/byd/qin/body.pdf",
            "page_start": 15,
            "page_end": 15,
            "section_title": "行李箱盖调整",
            "brand": "比亚迪",
            "model": "秦",
            "metadata": {"chunker_version": "0.2.0"},
        }
        intent = parse_query_intent(
            "秦行李箱盖调整",
            vehicle_catalog=self.vehicle_catalog,
            repair_catalog=self.repair_catalog,
        ).to_dict()

        mapping = build_material_mappings(
            [chunk],
            vehicle_intent=intent["vehicle_intent"],
            repair_intent=intent["repair_intent"],
            page_image_base_uri="/page-images",
        )[0]

        validate_material_mapping(mapping)
        self.assertEqual(mapping["page_start"], 15)
        self.assertEqual(mapping["page_end"], 15)
        self.assertEqual(mapping["repair_refs"][0]["system_group_id"], "body_mechanical")
        self.assertEqual(mapping["repair_refs"][0]["system_id"], "trunk_lid")
        self.assertEqual(mapping["repair_refs"][0]["subsystem_id"], "trunk_lid_adjustment")
        self.assertEqual(mapping["repair_refs"][0]["material_unit_type"], "remove_install")
        self.assertEqual(mapping["completeness"]["page_grouping"], "single_page")
        self.assertEqual(len(mapping["content_refs"]), 1)
        self.assertEqual(
            mapping["content_refs"][0]["page_image_uri"],
            "/page-images/doc_byd_qin_body/page-0015.png",
        )

    def test_can_infer_catalog_refs_from_chunk_without_explicit_intent(self) -> None:
        chunk = {
            "chunk_id": "chk_doc_byd_qin_window_0007_001_01",
            "document_id": "doc_byd_qin_window",
            "chunk_type": "fault_code",
            "text": "比亚迪秦 窗控系统 故障症状表。检查主驾车窗开关和车窗升降电机。",
            "source_file": "比亚迪秦窗控系统.pdf",
            "page_start": 7,
            "page_end": 8,
            "section_title": "窗控系统故障症状表",
            "metadata": {"chunker_version": "0.2.0"},
        }

        mapping = build_material_mappings(
            [chunk],
            vehicle_catalog=self.vehicle_catalog,
            repair_catalog=self.repair_catalog,
        )[0]

        validate_material_mapping(mapping)
        self.assertEqual(mapping["vehicle_refs"][0]["brand_id"], "brand.byd")
        self.assertEqual(mapping["vehicle_refs"][0]["series_id"], "series.cn_aec241f9")
        self.assertEqual(mapping["repair_refs"][0]["system_id"], "window_control")
        self.assertEqual(mapping["repair_refs"][0]["subsystem_id"], "window_lifter")
        self.assertEqual(mapping["repair_refs"][0]["material_unit_type"], "diagnostic_procedure")
        self.assertEqual(mapping["completeness"]["page_grouping"], "page_range")

    def test_rejects_chunks_without_required_source_context(self) -> None:
        with self.assertRaises(MaterialMappingBuildError):
            build_material_mappings([{"chunk_id": "missing"}])


if __name__ == "__main__":
    unittest.main()
