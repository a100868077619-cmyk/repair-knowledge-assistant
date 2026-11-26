from __future__ import annotations

import sys
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))

from retriever import LocalRetriever


CHUNKS_PATH = ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl"


class LocalRetrieverTest(unittest.TestCase):
    def test_retrieves_oil_capacity_with_metadata_filters(self) -> None:
        retriever = LocalRetriever.from_jsonl(CHUNKS_PATH)

        results = retriever.search(
            "2020 BMW B48 oil capacity",
            filters={"brand": "BMW", "year": "2020", "engine": "B48"},
            top_k=2,
        )

        self.assertGreaterEqual(len(results), 1)
        top = results[0].to_dict()
        self.assertEqual(top["chunk_type"], "fluid_spec")
        self.assertIn("5.25 L", top["text"])
        self.assertEqual(top["page_start"], 1)

    def test_metadata_filter_excludes_other_engine(self) -> None:
        retriever = LocalRetriever.from_jsonl(CHUNKS_PATH)

        results = retriever.search(
            "oil capacity",
            filters={"brand": "BMW", "engine": "B58"},
        )

        self.assertEqual(results, [])

    def test_token_index_cache_keeps_results_identical(self) -> None:
        retriever = LocalRetriever.from_jsonl(CHUNKS_PATH)

        first = retriever.search("2020 BMW B48 oil capacity", top_k=5)
        second = retriever.search("2020 BMW B48 oil capacity", top_k=5)

        self.assertEqual(
            [(result.chunk["chunk_id"], result.score) for result in first],
            [(result.chunk["chunk_id"], result.score) for result in second],
        )

    def test_token_index_rebuilds_when_chunks_list_is_replaced(self) -> None:
        retriever = LocalRetriever.from_jsonl(CHUNKS_PATH)
        retriever.search("oil capacity", top_k=3)
        # registry enrichment in the query service reassigns the list
        retriever.chunks = [dict(chunk) for chunk in retriever.chunks]

        rebuilt = retriever.search("2020 BMW B48 oil capacity", top_k=3)

        self.assertGreaterEqual(len(rebuilt), 1)
        self.assertIn("5.25 L", rebuilt[0].chunk["text"])

    def test_year_range_filter_matches_applicable_chunk(self) -> None:
        chunks = [
            {
                "chunk_id": "chk_range",
                "document_id": "doc_range",
                "chunk_type": "spec_table",
                "text": "Capacity with filter: 5.25 L",
                "source_file": "bmw-b48.pdf",
                "source_uri": "oss://repair-knowledge/raw/bmw/b48.pdf",
                "page_start": 1,
                "page_end": 1,
                "brand": "BMW",
                "year_start": "2019",
                "year_end": "2021",
                "engine": "B48",
                "engine_generation": "B48TU",
                "source_type": "OEM_MANUAL",
                "source_priority": 1,
            }
        ]
        retriever = LocalRetriever(chunks)

        results = retriever.search(
            "2020 BMW B48 oil capacity",
            filters={"brand": "BMW", "year": "2020", "engine_generation": "B48TU"},
        )

        self.assertEqual(len(results), 1)
        payload = results[0].to_dict()
        self.assertEqual(payload["year_start"], "2019")
        self.assertEqual(payload["source_type"], "OEM_MANUAL")
        self.assertEqual(payload["source_priority"], 1)

    def test_filter_falls_back_to_text_when_metadata_is_missing(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_missing_model_metadata",
                "document_id": "doc_byd_qin_antitheft",
                "chunk_type": "system_diagram",
                "text": (
                    "\u6bd4\u4e9a\u8fea \u79e6 \u9632\u76d7\u7cfb\u7edf\n"
                    "ECU \u7aef\u5b50\n"
                    "\u7aef\u5b50\u53f7 \u7ebf\u8272 \u7aef\u5b50\u63cf\u8ff0 \u6761\u4ef6 \u6b63\u5e38\u503c\n"
                    "G2R-28 W/R \u53f3\u524d\u95e8\u95ed\u9501\u5668\u4f4d\u7f6e\u68c0\u6d4b"
                ),
                "source_file": "ha-16--\u9632\u76d7\u7cfb\u7edf.pdf",
                "source_uri": "oss://repair-knowledge/raw/byd/qin/antitheft.pdf",
                "page_start": 11,
                "page_end": 12,
                "brand": "\u6bd4\u4e9a\u8fea",
                "year": None,
                "model": None,
                "system": "electrical",
                "metadata": {
                    "detected_values": {},
                    "content_unit": {
                        "unit_type": "ecu_terminal_reference",
                        "complete_pages": [11, 12],
                    },
                },
            }
        ])

        results = retriever.search(
            "2018\u5e74\u6bd4\u4e9a\u8fea\u79e6\u9632\u76d7\u7cfb\u7edfECU\u7aef\u5b50\u56fe",
            filters={
                "brand": "\u6bd4\u4e9a\u8fea",
                "year": "2018",
                "model": "\u79e6",
                "system": "\u9632\u76d7\u7cfb\u7edf",
            },
            top_k=1,
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_id"], "chk_missing_model_metadata")

    def test_vehicle_name_and_window_system_query_prefers_content_page(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_window_header",
                "document_id": "doc_qin_window",
                "chunk_type": "text",
                "text": "\u79e6\u4e58\u7528\u8f66\u7ef4\u4fee\u624b\u518c 3",
                "source_file": "ha16-\u7a97\u63a7\u7cfb\u7edf.pdf",
                "source_uri": "oss://repair-knowledge/raw/inbox/ha16-window.pdf",
                "page_start": 3,
                "page_end": 3,
                "brand": "\u6bd4\u4e9a\u8fea",
                "metadata": {"detected_values": {}},
            },
            {
                "chunk_id": "chk_window_system_content",
                "document_id": "doc_qin_window",
                "chunk_type": "procedure",
                "text": (
                    "\u7a97\u63a7\u7cfb\u7edf\n"
                    "\u7535\u52a8\u8f66\u7a97\u73bb\u7483\u5347\u964d\u5668\u7684\u68c0\u67e5\u6d41\u7a0b\u4e0e\u7ef4\u4fee\u6b65\u9aa4"
                ),
                "source_file": "ha16-\u7a97\u63a7\u7cfb\u7edf.pdf",
                "source_uri": "oss://repair-knowledge/raw/inbox/ha16-window.pdf",
                "page_start": 8,
                "page_end": 8,
                "brand": "\u6bd4\u4e9a\u8fea",
                "metadata": {"detected_values": {}},
            },
        ])

        results = retriever.search("\u6bd4\u4e9a\u8fea\u79e6\u7a97\u63a7\u7cfb\u7edf", top_k=2)

        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_id"], "chk_window_system_content")

    def test_window_system_query_prefers_diagnostic_entry_over_late_procedure(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_window_late_procedure",
                "document_id": "doc_qin_window",
                "chunk_type": "procedure",
                "text": "正常 更换线束 异常 正常 跳转到对应玻璃升降器回路检查 B 检查窗控系统电源 A",
                "source_file": "ha16-窗控系统20170224.pdf",
                "source_uri": "oss://repair-knowledge/raw/byd/qin/window_control/repair_manual/ha16.pdf",
                "page_start": 26,
                "page_end": 26,
                "section_title": "正常",
                "brand": "比亚迪",
                "model": "秦",
                "system": "window_control",
                "metadata": {"detected_values": {}},
            },
            {
                "chunk_id": "chk_window_diagnostic_entry",
                "document_id": "doc_qin_window",
                "chunk_type": "wiring",
                "text": (
                    "秦乘用车维修手册 7 结束 故障症状表 故障描述 可能发生部位 "
                    "整个窗控系统不工作 左前玻璃升降器开关组配电 玻璃升降器电机电源电路 "
                    "左前车窗开关无法控制左前车窗升降 保险 左前车窗电机 左前车窗开关 线束"
                ),
                "source_file": "ha16-窗控系统20170224.pdf",
                "source_uri": "oss://repair-knowledge/raw/byd/qin/window_control/repair_manual/ha16.pdf",
                "page_start": 7,
                "page_end": 7,
                "section_title": "秦乘用车维修手册",
                "brand": "比亚迪",
                "model": "秦",
                "system": "window_control",
                "metadata": {"detected_values": {}},
            },
        ])

        results = retriever.search("比亚迪秦窗控系统", top_k=2)

        self.assertEqual(results[0].chunk["chunk_id"], "chk_window_diagnostic_entry")
        self.assertEqual(results[0].chunk["page_start"], 7)

    def test_vehicle_name_does_not_override_repair_phrase(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_qin_header",
                "document_id": "doc_qin_door",
                "chunk_type": "text",
                "text": "\u79e6\u4e58\u7528\u8f66\u7ef4\u4fee\u624b\u518c 1",
                "source_file": "ha-16a\u95e8\u7cfb\u7edf.pdf",
                "source_uri": "oss://repair-knowledge/raw/inbox/ha-16a.pdf",
                "page_start": 1,
                "page_end": 1,
                "brand": "\u6bd4\u4e9a\u8fea",
                "metadata": {"detected_values": {}},
            },
            {
                "chunk_id": "chk_trunk_lid_adjust",
                "document_id": "doc_qin_door",
                "chunk_type": "procedure",
                "text": (
                    "\u56fe 6-3 \u884c\u674e\u7bb1\u76d6\u8c03\u6574\u793a\u610f\u56fe\n"
                    "4\u3001\u53ef\u9760\u5730\u62e7\u7d27\u6bcf\u4e00\u4e2a\u87ba\u6813\uff1b\n"
                    "5\u3001\u786e\u8ba4\u884c\u674e\u7bb1\u76d6\u5f00\u542f\u6b63\u5e38\u5e76\u53ef\u9760\u9501\u6b62\uff1b"
                ),
                "source_file": "ha-16a\u95e8\u7cfb\u7edf.pdf",
                "source_uri": "oss://repair-knowledge/raw/inbox/ha-16a.pdf",
                "page_start": 15,
                "page_end": 15,
                "brand": "\u6bd4\u4e9a\u8fea",
                "metadata": {"detected_values": {}},
            },
        ])

        results = retriever.search("\u79e6\u884c\u674e\u7bb1\u76d6\u8c03\u6574", top_k=2)

        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_id"], "chk_trunk_lid_adjust")

    def test_retrieves_fault_code_exact_match(self) -> None:
        retriever = LocalRetriever.from_jsonl(CHUNKS_PATH)

        results = retriever.search("P0171 fuel trim fault code", filters={"engine": "B48"})

        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_type"], "fault_code")
        self.assertIn("P0171", results[0].chunk["text"])

    def test_retrieves_extended_dtc_from_extracted_entities(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_hac_epb_c113486",
                "document_id": "doc_hac_epb",
                "chunk_type": "fault_code",
                "text": "HAC-EPB 故障码 C113486 驻车制动开关信号异常。",
                "source_file": "hac-epb.pdf",
                "source_uri": "oss://repair-knowledge/raw/hac-epb.pdf",
                "page_start": 7,
                "page_end": 7,
                "system": "EPB",
                "doc_type": "repair_manual",
                "metadata": {
                    "detected_values": {"fault_codes": ["C113486"]},
                    "extracted_entities": [
                        {
                            "entity_type": "dtc_code",
                            "value": "C113486",
                            "normalized_value": "C113486",
                            "raw_text": "C113486",
                            "confidence": 0.98,
                            "source": "regex",
                        }
                    ],
                },
            }
        ])

        results = retriever.search("C113486", filters={"dtc": "C113486"})

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_id"], "chk_hac_epb_c113486")

    def test_retrieves_dtc_when_prefix_is_missing(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_byd_bms_b1fcd17",
                "document_id": "doc_byd_bms",
                "chunk_type": "fault_code",
                "text": "故障码列表（BMS） B1FCD17 单节电压严重过高（电源电压过高故障）。",
                "source_file": "hac-铁电池.pdf",
                "source_uri": "oss://repair-knowledge/raw/hac-iron-battery.pdf",
                "page_start": 5,
                "page_end": 5,
                "metadata": {
                    "detected_values": {"fault_codes": ["B1FCD17"]},
                    "extracted_entities": [
                        {
                            "entity_type": "dtc_code",
                            "value": "B1FCD17",
                            "normalized_value": "B1FCD17",
                            "raw_text": "B1FCD17",
                            "confidence": 0.98,
                            "source": "regex",
                        }
                    ],
                },
            }
        ])

        for query in ("B1FCD17", "1FCD17", "FCD17"):
            with self.subTest(query=query):
                results = retriever.search(query)
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0].chunk["chunk_id"], "chk_byd_bms_b1fcd17")

    def test_dtc_suffix_match_rejects_too_short_fragment(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_byd_bms_b1fcd17",
                "document_id": "doc_byd_bms",
                "chunk_type": "fault_code",
                "text": "故障码列表（BMS） B1FCD17 单节电压严重过高。",
                "source_file": "hac-铁电池.pdf",
                "source_uri": "oss://repair-knowledge/raw/hac-iron-battery.pdf",
                "page_start": 5,
                "page_end": 5,
                "metadata": {"detected_values": {"fault_codes": ["B1FCD17"]}},
            }
        ])

        results = retriever.search("D17")

        self.assertEqual(results, [])

    def test_short_dtc_fragment_does_not_match_single_pin_number(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_pin_one",
                "document_id": "doc_wiring",
                "chunk_type": "wiring",
                "text": "ECU 端子 1 此图片为线束端。",
                "source_file": "wiring.pdf",
                "source_uri": "oss://repair-knowledge/raw/wiring.pdf",
                "page_start": 11,
                "page_end": 11,
                "metadata": {
                    "detected_values": {"wiring_refs": ["1"]},
                    "extracted_entities": [
                        {
                            "entity_type": "pin_id",
                            "value": "1",
                            "normalized_value": "1",
                            "raw_text": "1",
                            "confidence": 0.9,
                            "source": "regex",
                        }
                    ],
                },
            }
        ])

        results = retriever.search("D17")

        self.assertEqual(results, [])

    def test_retrieves_wiring_entity_exact_match(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_epb_connector",
                "document_id": "doc_epb",
                "chunk_type": "wiring",
                "text": "连接器 EPB-C1 端子 A12 通过保险丝 F10 供电，继电器 R1 控制。",
                "source_file": "epb.pdf",
                "source_uri": "oss://repair-knowledge/raw/epb.pdf",
                "page_start": 4,
                "page_end": 4,
                "metadata": {
                    "detected_values": {"wiring_refs": ["EPB-C1", "A12", "F10", "R1"]},
                    "extracted_entities": [
                        {"entity_type": "connector_id", "value": "EPB-C1", "normalized_value": "EPB-C1", "raw_text": "EPB-C1", "confidence": 0.93, "source": "regex"},
                        {"entity_type": "terminal_id", "value": "A12", "normalized_value": "A12", "raw_text": "A12", "confidence": 0.92, "source": "regex"},
                        {"entity_type": "fuse_id", "value": "F10", "normalized_value": "F10", "raw_text": "F10", "confidence": 0.9, "source": "regex"},
                        {"entity_type": "relay_id", "value": "R1", "normalized_value": "R1", "raw_text": "R1", "confidence": 0.88, "source": "regex"},
                    ],
                },
            }
        ])

        results = retriever.search("EPB-C1 A12 F10")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_id"], "chk_epb_connector")

    def test_prefers_fuse_reference_page_over_generic_power_page(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_power_overview",
                "document_id": "doc_power_overview",
                "chunk_type": "system_overview",
                "text": "车身电源分配与供电概览，检查电源与电路状态。",
                "source_file": "power-overview.pdf",
                "source_uri": "oss://repair-knowledge/raw/power-overview.pdf",
                "page_start": 2,
                "page_end": 2,
                "metadata": {"detected_values": {}},
            },
            {
                "chunk_id": "chk_fuse_reference",
                "document_id": "doc_fuse_reference",
                "chunk_type": "wiring",
                "text": "保险丝 F10 为 EPB 控制器供电，保险丝盒位置与额定电流见下表。",
                "section_title": "保险丝盒",
                "source_file": "epb-fuse.pdf",
                "source_uri": "oss://repair-knowledge/raw/epb-fuse.pdf",
                "page_start": 4,
                "page_end": 4,
                "metadata": {
                    "detected_values": {"wiring_refs": ["F10"]},
                    "extracted_entities": [
                        {"entity_type": "fuse_id", "value": "F10", "normalized_value": "F10", "raw_text": "F10", "confidence": 0.9, "source": "regex"},
                    ],
                },
            },
        ])

        results = retriever.search("保险丝F10", top_k=2)

        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_id"], "chk_fuse_reference")

    def test_prefers_ground_point_reference_page_over_generic_ground_text(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_generic_ground",
                "document_id": "doc_generic_ground",
                "chunk_type": "procedure",
                "text": "检查接地线路是否松动，确认供电与搭铁正常。",
                "source_file": "generic-ground.pdf",
                "source_uri": "oss://repair-knowledge/raw/generic-ground.pdf",
                "page_start": 6,
                "page_end": 6,
                "metadata": {"detected_values": {}},
            },
            {
                "chunk_id": "chk_ground_point_reference",
                "document_id": "doc_ground_point_reference",
                "chunk_type": "wiring",
                "text": "搭铁点 G104 位于左前纵梁内侧，检查搭铁点 G104 电阻与紧固状态。",
                "section_title": "搭铁点位置图",
                "source_file": "ground-point.pdf",
                "source_uri": "oss://repair-knowledge/raw/ground-point.pdf",
                "page_start": 9,
                "page_end": 9,
                "metadata": {
                    "detected_values": {"wiring_refs": ["G104"]},
                    "extracted_entities": [
                        {"entity_type": "ground_point", "value": "G104", "normalized_value": "G104", "raw_text": "G104", "confidence": 0.9, "source": "regex"},
                    ],
                },
            },
        ])

        results = retriever.search("搭铁点G104", top_k=2)

        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_id"], "chk_ground_point_reference")

    def test_retrieves_system_diagram_by_diagram_metadata(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_ac_diagram",
                "document_id": "doc_ac",
                "chunk_type": "system_diagram",
                "text": "空调系统 AC-3 系统框图 A/C ECU 鼓风机 调速模块 电动压缩机",
                "source_file": "ac-system.pdf",
                "source_uri": "oss://repair-knowledge/raw/inbox/ac-system.pdf",
                "page_start": 3,
                "page_end": 3,
                "section_title": "系统框图",
                "brand": "比亚迪",
                "system": "air_conditioning",
                "doc_type": "wiring_diagram",
                "metadata": {
                    "diagram": {
                        "page_code": "AC-3",
                        "components": ["a/c ecu", "鼓风机", "调速模块", "电动压缩机"],
                        "signals": ["can线", "驱动信号", "反馈信号"],
                    },
                    "detected_values": {},
                },
            }
        ])

        results = retriever.search("A/C ECU 控制哪些部件", top_k=1)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_type"], "system_diagram")
        self.assertEqual(results[0].chunk["page_start"], 3)

    def test_retrieves_nev_hybrid_by_broad_chinese_keyword(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_audi_hybrid",
                "document_id": "doc_audi_hybrid",
                "chunk_type": "system_overview",
                "text": "Audi Q5 hybrid quattro 是奥迪公司第一款高级 SUV 级的完全混合动力车。",
                "source_file": "ssp489_q5混合动力_cn.pdf",
                "source_uri": "oss://repair-knowledge-dev/raw/brand-audi/series-e_tron_6cba1191/electric_drive/system_overview/ssp489_q5混合动力_cn.pdf",
                "page_start": 2,
                "page_end": 2,
                "brand": "brand-audi",
                "model": "series-e_tron_6cba1191",
                "system": "electric_drive",
                "doc_type": "system_overview",
                "metadata": {"detected_values": {}},
            }
        ])

        results = retriever.search("混合动力", top_k=1)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].chunk["chunk_id"], "chk_audi_hybrid")


    def test_retrieves_complete_ecu_terminal_reference_unit(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_byd_qin_terminal_unit",
                "document_id": "doc_byd_qin_antitheft",
                "chunk_type": "system_diagram",
                "text": (
                    "2018\u5e74 \u6bd4\u4e9a\u8fea \u79e6 \u9632\u76d7\u7cfb\u7edf\n"
                    "ECU \u7aef\u5b50\n"
                    "1. \u68c0\u67e5\u4eea\u8868\u677f\u914d\u7535\u76d2\n"
                    "G2R G2P G2I K2B\n\n"
                    "\u7aef\u5b50\u53f7 \u7ebf\u8272 \u7aef\u5b50\u63cf\u8ff0 \u6761\u4ef6 \u6b63\u5e38\u503c\n"
                    "G2R-28 W/R \u53f3\u524d\u95e8\u95ed\u9501\u5668\u4f4d\u7f6e\u68c0\u6d4b "
                    "\u53f3\u524d\u95e8\u9501\u95ed\u9501 \u5927\u4e8e 10K\u03a9\n"
                    "G2R-28 W/R \u53f3\u524d\u95e8\u9501\u89e3\u9501 \u5c0f\u4e8e 1V\n"
                    "G2R-9 V CAN_L \u59cb\u7ec8 \u7ea6 2.5V\n"
                    "G2R-8 P CAN_H \u59cb\u7ec8 \u7ea6 2.5V\n"
                    "T03-4 W/B \u5de6\u524d\u95e8\u95ed\u9501\u5668\u4f4d\u7f6e\u68c0\u6d4b "
                    "\u5de6\u524d\u95e8\u89e3\u9501 \u5c0f\u4e8e 1V"
                ),
                "source_file": "qin-antitheft.pdf",
                "source_uri": "oss://repair-knowledge/raw/byd/2018/qin/antitheft.pdf",
                "page_start": 11,
                "page_end": 12,
                "section_title": "ECU \u7aef\u5b50",
                "brand": "\u6bd4\u4e9a\u8fea",
                "year": "2018",
                "model": "\u79e6",
                "market": "CN",
                "language": "zh",
                "system": "\u9632\u76d7\u7cfb\u7edf",
                "doc_type": "repair_manual",
                "metadata": {
                    "diagram": {
                        "components": ["\u9632\u76d7\u7cfb\u7edf", "\u7ec4\u5408\u4eea\u8868"],
                        "signals": ["\u7aef\u5b50", "can"],
                    },
                    "detected_values": {},
                    "content_unit": {
                        "unit_type": "ecu_terminal_reference",
                        "complete_pages": [11, 12],
                    },
                },
            },
            {
                "chunk_id": "chk_byd_qin_overview",
                "document_id": "doc_byd_qin_antitheft",
                "chunk_type": "text",
                "text": "2018\u5e74 \u6bd4\u4e9a\u8fea \u79e6 \u9632\u76d7\u7cfb\u7edf \u6982\u8ff0 \u9632\u76d7\u63a7\u5236\u7b56\u7565\u548c\u94a5\u5319\u5339\u914d\u8bf4\u660e\u3002",
                "source_file": "qin-antitheft.pdf",
                "source_uri": "oss://repair-knowledge/raw/byd/2018/qin/antitheft.pdf",
                "page_start": 2,
                "page_end": 2,
                "brand": "\u6bd4\u4e9a\u8fea",
                "year": "2018",
                "model": "\u79e6",
                "system": "\u9632\u76d7\u7cfb\u7edf",
                "metadata": {"detected_values": {}},
            },
            {
                "chunk_id": "chk_byd_qin_toc",
                "document_id": "doc_byd_qin_antitheft",
                "chunk_type": "system_diagram",
                "text": (
                    "2018\u5e74 \u6bd4\u4e9a\u8fea \u79e6 \u9632\u76d7\u7cfb\u7edf "
                    "\u7ec4\u4ef6\u4f4d\u7f6e \u7cfb\u7edf\u6846\u56fe \u7cfb\u7edf\u6982\u8ff0 "
                    "ECU \u7aef\u5b50 \u6545\u969c\u75c7\u72b6\u8868"
                ),
                "source_file": "qin-antitheft.pdf",
                "source_uri": "oss://repair-knowledge/raw/byd/2018/qin/antitheft.pdf",
                "page_start": 1,
                "page_end": 1,
                "section_title": "\u9632\u76d7\u7cfb\u7edf \u76ee\u5f55",
                "brand": "\u6bd4\u4e9a\u8fea",
                "year": "2018",
                "model": "\u79e6",
                "system": "\u9632\u76d7\u7cfb\u7edf",
                "metadata": {
                    "detected_values": {},
                    "content_unit": {"unit_type": "page", "complete_pages": [1]},
                },
            },
        ])

        results = retriever.search("2018\u5e74\u6bd4\u4e9a\u8fea\u79e6\u9632\u76d7\u7cfb\u7edfECU\u7aef\u5b50\u56fe", top_k=2)

        self.assertGreaterEqual(len(results), 1)
        top = results[0].to_dict()
        self.assertEqual(top["chunk_id"], "chk_byd_qin_terminal_unit")
        self.assertEqual(top["page_start"], 11)
        self.assertEqual(top["page_end"], 12)
        self.assertIn("ECU \u7aef\u5b50", top["text"])
        self.assertIn("G2R-28", top["text"])
        self.assertIn("T03-4", top["text"])

    def test_local_phrase_similarity_prefers_symptom_table_for_can_communication(self) -> None:
        retriever = LocalRetriever([
            {
                "chunk_id": "chk_antitheft_terminal",
                "document_id": "doc_byd_qin_antitheft",
                "chunk_type": "system_diagram",
                "text": (
                    "秦乘用车维修手册 ECU 端子 "
                    "G2R-9 V CAN_L 始终 约 2.5V "
                    "G2R-8 P CAN_H 始终 约 2.5V"
                ),
                "source_file": "ha-16-防盗系统.pdf",
                "source_uri": "oss://repair-knowledge/raw/byd/qin/antitheft.pdf",
                "page_start": 11,
                "page_end": 12,
                "section_title": "ECU 端子",
                "brand": "比亚迪",
                "model": "秦",
                "system": "防盗系统",
                "metadata": {"detected_values": {}},
            },
            {
                "chunk_id": "chk_antitheft_symptom_table",
                "document_id": "doc_byd_qin_antitheft",
                "chunk_type": "text",
                "text": (
                    "故障症状表 症状 可疑部位 参考页 "
                    "无法进入防盗设定状态 BCM 电源 门锁信号 BCM CAN 通信线 "
                    "防盗系统报警时，报警器不响 报警器 BCM MCU CAN 通信线 线束或连接器"
                ),
                "source_file": "ha-16-防盗系统.pdf",
                "source_uri": "oss://repair-knowledge/raw/byd/qin/antitheft.pdf",
                "page_start": 10,
                "page_end": 10,
                "section_title": "故障症状表",
                "brand": "比亚迪",
                "model": "秦",
                "system": "防盗系统",
                "metadata": {"detected_values": {}},
            },
        ])

        results = retriever.search("秦防盗CAN通信", top_k=2)

        self.assertEqual(results[0].chunk["chunk_id"], "chk_antitheft_symptom_table")
        self.assertEqual(results[0].chunk["page_start"], 10)


    def test_fault_code_document_beats_fault_code_fragment_in_general_manual(self) -> None:
        chunks = [
            {
                "chunk_id": "chk_smoke_fault_code_fragment",
                "document_id": "doc_b48_pdf_smoke",
                "chunk_type": "fault_code",
                "text": (
                    "BMW B48 PDF smoke\nEngine oil service\nCapacity with filter: 5.25 L\n"
                    "Fault code P0171\nCheck intake leaks and fuel trim values."
                ),
                "source_file": "b48-pdf-smoke.pdf",
                "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-pdf-smoke.pdf",
                "page_start": 1,
                "page_end": 1,
                "section_title": "BMW B48 PDF smoke",
                "brand": "BMW",
                "year": "2020",
                "engine": "B48",
                "doc_type": "repair_manual",
                "metadata": {"detected_values": {"fault_codes": ["P0171"]}},
            },
            {
                "chunk_id": "chk_dedicated_fault_code",
                "document_id": "doc_b48_fault_codes",
                "chunk_type": "fault_code",
                "text": (
                    "Fault code P0171\nSystem too lean.\n"
                    "Check intake leaks, crankcase ventilation, fuel trim values, "
                    "and mass air flow sensor readings."
                ),
                "source_file": "b48-fault-codes.txt",
                "source_uri": "oss://repair-knowledge/raw/bmw/2020/b48-fault-codes.txt",
                "page_start": 1,
                "page_end": 1,
                "section_title": "Fault code P0171",
                "brand": "BMW",
                "year": "2020",
                "engine": "B48",
                "doc_type": "fault_code",
                "metadata": {"detected_values": {"fault_codes": ["P0171"]}},
            },
        ]
        results = LocalRetriever(chunks).search(
            "BMW B48 P0171 fuel trim fault code",
            filters={"brand": "BMW", "year": "2020", "engine": "B48"},
            top_k=2,
        )

        self.assertEqual([result.chunk["chunk_id"] for result in results], [
            "chk_dedicated_fault_code",
            "chk_smoke_fault_code_fragment",
        ])
    def test_hybrid_rerank_prefers_specific_torque_chunk_over_broader_procedure(self) -> None:
        chunks = [
            {
                "chunk_id": "chk_procedure",
                "document_id": "doc_1",
                "chunk_type": "procedure",
                "text": "Oil replacement procedure for BMW B48. Drain plug service steps and oil fill checks.",
                "source_file": "repair.txt",
                "source_uri": "oss://repair-knowledge/raw/bmw/2020/repair.txt",
                "page_start": 1,
                "page_end": 1,
                "section_title": "Oil replacement procedure",
                "brand": "BMW",
                "year": "2020",
                "engine": "B48",
                "system": "engine",
                "doc_type": "repair_manual",
                "metadata": {"detected_values": {}},
            },
            {
                "chunk_id": "chk_torque",
                "document_id": "doc_1",
                "chunk_type": "torque_spec",
                "text": "Oil drain plug torque\nTighten drain plug to 30 Nm.",
                "source_file": "repair.txt",
                "source_uri": "oss://repair-knowledge/raw/bmw/2020/repair.txt",
                "page_start": 2,
                "page_end": 2,
                "section_title": "Oil drain plug torque",
                "brand": "BMW",
                "year": "2020",
                "engine": "B48",
                "system": "engine",
                "doc_type": "repair_manual",
                "metadata": {"detected_values": {"torque_values": ["30 Nm"]}},
            },
        ]
        retriever = LocalRetriever(chunks)

        results = retriever.search(
            "BMW drain plug torque 30 Nm",
            filters={"brand": "BMW", "year": "2020", "engine": "B48"},
            top_k=2,
        )

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].chunk["chunk_id"], "chk_torque")
        self.assertGreater(results[0].score, results[1].score)


    def test_allowlist_filters_before_tokenizing_or_scoring(self) -> None:
        chunks = [
            {
                "chunk_id": "unauthorized-first",
                "document_id": "doc-unauthorized",
                "chunk_type": "repair_step",
                "text": "oil capacity service procedure",
            },
            {
                "chunk_id": "authorized-second",
                "document_id": "doc-authorized",
                "chunk_type": "repair_step",
                "text": "oil capacity service procedure",
            },
        ]
        retriever = LocalRetriever(chunks)
        visited: list[str] = []

        def tracked_searchable_text(chunk):
            visited.append(chunk["document_id"])
            return chunk["text"]

        with patch(
            "retriever.local_retriever._searchable_text",
            side_effect=tracked_searchable_text,
        ):
            results = retriever.search(
                "oil capacity service procedure",
                top_k=1,
                allowed_document_ids=frozenset({"doc-authorized"}),
            )

        self.assertEqual(visited, ["doc-authorized"])
        self.assertEqual([result.chunk["document_id"] for result in results], ["doc-authorized"])


if __name__ == "__main__":
    unittest.main()
