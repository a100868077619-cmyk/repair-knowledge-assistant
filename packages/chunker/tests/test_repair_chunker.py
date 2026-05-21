from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "schema"))
sys.path.insert(0, str(ROOT / "packages" / "chunker"))

from chunker import chunk_document
from repair_schema import NormalizedDocument, NormalizedPage


def sample_document() -> NormalizedDocument:
    return NormalizedDocument(
        document_id="doc_bmw_b48_service",
        source_uri="oss://repair-knowledge/raw/bmw/b48.pdf",
        source_file="bmw-b48.pdf",
        content_type="application/pdf",
        parser_version="0.1.0",
        pages=[
            NormalizedPage(
                page_number=42,
                text=(
                    "Engine oil service\n"
                    "Capacity with filter: 5.25 L\n\n"
                    "Oil replacement procedure\n"
                    "1. Remove the oil drain plug.\n"
                    "2. Install a new filter.\n\n"
                    "Drain plug torque\n"
                    "Tighten oil drain plug to 25 Nm.\n\n"
                    "Warning\n"
                    "Warning: hot engine oil can cause burns.\n\n"
                    "Connector X60001\n"
                    "Pin 3 supplies 12 V to the oil level sensor.\n\n"
                    "Fault code P0171\n"
                    "Check intake leaks and fuel trim values."
                ),
                metadata={"extraction_method": "pypdf"},
            )
        ],
        metadata={
            "brand": "BMW",
            "year": "2020",
            "year_start": "2019",
            "year_end": "2021",
            "model": "X5",
            "engine": "B48",
            "engine_generation": "B48TU",
            "transmission": "ZF8HP",
            "market": "CN",
            "language": "en",
            "system": "engine",
            "doc_type": "repair_manual",
            "source_type": "OEM_MANUAL",
            "source_priority": 1,
            "document_confidence": 0.98,
            "parser_confidence": 0.95,
            "ocr_confidence": 0.91,
        },
    )


class RepairChunkerTest(unittest.TestCase):
    def test_chunks_keep_source_metadata(self) -> None:
        chunks = chunk_document(sample_document())

        self.assertGreaterEqual(len(chunks), 3)
        self.assertTrue(all(chunk.source_file == "bmw-b48.pdf" for chunk in chunks))
        self.assertTrue(all(chunk.page_start == 42 for chunk in chunks))
        self.assertTrue(all(chunk.brand == "BMW" for chunk in chunks))
        self.assertTrue(all(chunk.engine == "B48" for chunk in chunks))
        self.assertTrue(all(chunk.engine_generation == "B48TU" for chunk in chunks))
        self.assertTrue(all(chunk.source_type == "OEM_MANUAL" for chunk in chunks))
        self.assertTrue(all(chunk.source_priority == 1 for chunk in chunks))
        self.assertTrue(all(chunk.ocr_confidence == 0.91 for chunk in chunks))

    def test_classifies_repair_chunk_types(self) -> None:
        chunk_types = {chunk.chunk_type for chunk in chunk_document(sample_document())}

        self.assertIn("fluid_spec", chunk_types)
        self.assertIn("procedure", chunk_types)
        self.assertIn("torque_spec", chunk_types)
        self.assertIn("warning", chunk_types)
        self.assertIn("wiring", chunk_types)
        self.assertIn("fault_code", chunk_types)


    def test_chunks_record_risk_and_detected_values(self) -> None:
        chunks = chunk_document(sample_document())
        by_type = {chunk.chunk_type: chunk for chunk in chunks}

        self.assertEqual(by_type["torque_spec"].metadata["risk_level"], "high")
        self.assertIn("25 Nm", by_type["torque_spec"].metadata["detected_values"]["torque_values"])
        self.assertEqual(by_type["fluid_spec"].metadata["risk_level"], "medium")
        self.assertIn("5.25 L", by_type["fluid_spec"].metadata["detected_values"]["fluid_values"])
        self.assertIn("P0171", by_type["fault_code"].metadata["detected_values"]["fault_codes"])

    def test_system_diagram_page_stays_as_whole_chunk(self) -> None:
        document = NormalizedDocument(
            document_id="doc_ac_system",
            source_uri="oss://repair-knowledge/raw/inbox/ac-system.pdf",
            source_file="ac-system.pdf",
            content_type="application/pdf",
            parser_version="0.1.0",
            pages=[
                NormalizedPage(
                    page_number=3,
                    text=(
                        "空调系统 AC-3\n"
                        "系统框图\n"
                        "A/C ECU\n"
                        "日光照射传感器 光照强度信号\n"
                        "蒸发器温度传感器 温度信号\n"
                        "空调压力传感器 高低压状态信号\n"
                        "鼓风机继电器 调速模块 鼓风机\n"
                        "内外循环电机 冷暖混合电机 模式电机 电动压缩机\n"
                        "网关控制器 CAN线传输 硬线传输 驱动信号 反馈信号"
                    ),
                    metadata={"extraction_method": "pypdf"},
                )
            ],
            metadata={"brand": "比亚迪", "system": "air_conditioning", "doc_type": "wiring_diagram"},
        )

        chunks = chunk_document(document)

        self.assertEqual(len(chunks), 1)
        chunk = chunks[0]
        self.assertEqual(chunk.chunk_type, "system_diagram")
        self.assertEqual(chunk.page_start, 3)
        self.assertEqual(chunk.page_end, 3)
        self.assertEqual(chunk.metadata["risk_level"], "high")
        self.assertEqual(chunk.metadata["diagram"]["page_code"], "AC-3")
        self.assertIn("鼓风机", chunk.metadata["diagram"]["components"])
        self.assertIn("can线", chunk.metadata["diagram"]["signals"])


    def test_ecu_terminal_reference_pages_stay_together(self) -> None:
        document = NormalizedDocument(
            document_id="doc_byd_qin_antitheft",
            source_uri="oss://repair-knowledge/raw/byd/2018/qin/antitheft.pdf",
            source_file="qin-antitheft.pdf",
            content_type="application/pdf",
            parser_version="0.1.0",
            pages=[
                NormalizedPage(
                    page_number=11,
                    text=(
                        "2018\u5e74 \u6bd4\u4e9a\u8fea \u79e6 \u9632\u76d7\u7cfb\u7edf\n"
                        "ECU \u7aef\u5b50\n"
                        "1. \u68c0\u67e5\u4eea\u8868\u677f\u914d\u7535\u76d2\n"
                        "\u65ad\u5f00\u4eea\u8868\u677f\u914d\u7535\u76d2\u63a5\u63d2\u4ef6 G2Q\u3001G2P\u3001G2R "
                        "\u4eea\u8868\u677f\u548c\u5de6\u5730\u677f\u5bf9\u63a5\u63a5\u63d2\u4ef6 K2E\u3001K2H\u3002\n"
                        "\u6d4b\u7ebf\u675f\u7aef\u4fe1\u53f7\u3002\n"
                        "G2R G2P G2I K2B"
                    ),
                    metadata={"extraction_method": "pdftotext"},
                ),
                NormalizedPage(
                    page_number=12,
                    text=(
                        "\u7aef\u5b50\u53f7 \u7ebf\u8272 \u7aef\u5b50\u63cf\u8ff0 \u6761\u4ef6 \u6b63\u5e38\u503c\n"
                        "G2R-28 W/R \u53f3\u524d\u95e8\u95ed\u9501\u5668\u4f4d\u7f6e\u68c0\u6d4b "
                        "\u53f3\u524d\u95e8\u9501\u95ed\u9501 \u5927\u4e8e 10K\u03a9\n"
                        "G2R-28 W/R \u53f3\u524d\u95e8\u9501\u89e3\u9501 \u5c0f\u4e8e 1V\n"
                        "G2R-9 V CAN_L \u59cb\u7ec8 \u7ea6 2.5V\n"
                        "G2R-8 P CAN_H \u59cb\u7ec8 \u7ea6 2.5V\n"
                        "T03-4 W/B \u5de6\u524d\u95e8\u95ed\u9501\u5668\u4f4d\u7f6e\u68c0\u6d4b "
                        "\u5de6\u524d\u95e8\u89e3\u9501 \u5c0f\u4e8e 1V"
                    ),
                    metadata={"extraction_method": "pdftotext"},
                ),
            ],
            metadata={
                "brand": "\u6bd4\u4e9a\u8fea",
                "year": "2018",
                "model": "\u79e6",
                "market": "CN",
                "language": "zh",
                "system": "\u9632\u76d7\u7cfb\u7edf",
                "doc_type": "repair_manual",
            },
        )

        chunks = chunk_document(document)

        self.assertEqual(len(chunks), 1)
        chunk = chunks[0]
        self.assertEqual(chunk.chunk_type, "system_diagram")
        self.assertEqual(chunk.page_start, 11)
        self.assertEqual(chunk.page_end, 12)
        self.assertIn("ECU \u7aef\u5b50", chunk.text)
        self.assertIn("G2R-28", chunk.text)
        self.assertIn("CAN_L", chunk.text)
        self.assertIn("T03-4", chunk.text)
        self.assertEqual(
            chunk.metadata["content_unit"]["unit_type"],
            "ecu_terminal_reference",
        )
        self.assertEqual(chunk.metadata["content_unit"]["complete_pages"], [11, 12])
        entity_values = {
            entity["normalized_value"]
            for entity in chunk.metadata["extracted_entities"]
        }
        self.assertIn("G2R-28", entity_values)
        self.assertIn("T03-4", entity_values)
        self.assertIn("W/R", entity_values)
        self.assertIn("W/B", entity_values)


    def test_extended_dtc_code_is_detected(self) -> None:
        document = NormalizedDocument(
            document_id="doc_hac_epb",
            source_uri="oss://repair-knowledge/raw/hac-epb.pdf",
            source_file="hac-epb.pdf",
            content_type="application/pdf",
            parser_version="0.1.0",
            pages=[
                NormalizedPage(
                    page_number=7,
                    text="HAC-EPB 故障码 C113486 驻车制动开关信号异常。",
                    metadata={"extraction_method": "pdftotext"},
                )
            ],
            metadata={"system": "EPB", "doc_type": "repair_manual"},
        )

        chunks = chunk_document(document)

        self.assertEqual(len(chunks), 1)
        chunk = chunks[0]
        self.assertEqual(chunk.chunk_type, "fault_code")
        self.assertIn("C113486", chunk.metadata["detected_values"]["fault_codes"])
        entities = chunk.metadata["extracted_entities"]
        self.assertIn(
            {"entity_type": "dtc_code", "value": "C113486", "normalized_value": "C113486", "raw_text": "C113486", "confidence": 0.98, "source": "regex"},
            entities,
        )


    def test_chunk_ids_are_stable(self) -> None:
        first = chunk_document(sample_document())
        second = chunk_document(sample_document())

        self.assertEqual(
            [chunk.chunk_id for chunk in first],
            [chunk.chunk_id for chunk in second],
        )


if __name__ == "__main__":
    unittest.main()
