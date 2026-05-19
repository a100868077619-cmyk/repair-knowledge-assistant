from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "verification"))

from verification import verify_evidence


def sample_chunk() -> dict:
    return {
        "chunk_id": "chk_1",
        "chunk_type": "fluid_spec",
        "text": "Capacity with filter: 5.25 L",
        "source_file": "bmw-b48.pdf",
        "source_uri": "oss://repair-knowledge/raw/bmw/b48.pdf",
        "page_start": 1,
        "page_end": 1,
        "brand": "BMW",
        "year_start": "2019",
        "year_end": "2021",
        "engine": "B48",
        "source_priority": 1,
        "metadata": {
            "risk_level": "medium",
            "detected_values": {"fluid_values": ["5.25 L"]},
        },
    }


class EvidenceVerifierTest(unittest.TestCase):
    def test_verified_evidence_passes(self) -> None:
        report = verify_evidence(
            [sample_chunk()],
            filters={"brand": "BMW", "year": "2020", "engine": "B48"},
            min_source_priority=1,
        )

        self.assertEqual(report.status, "verified")
        self.assertEqual(report.evidence_count, 1)
        self.assertEqual(report.max_risk_level, "medium")
        self.assertEqual(report.issues, [])

    def test_missing_evidence_is_insufficient(self) -> None:
        report = verify_evidence([], filters={"brand": "BMW"})

        self.assertEqual(report.status, "insufficient_evidence")
        self.assertEqual(report.confidence, 0.0)
        self.assertEqual(report.issues[0].code, "no_evidence")

    def test_metadata_mismatch_needs_review(self) -> None:
        report = verify_evidence([sample_chunk()], filters={"engine": "B58"})

        self.assertEqual(report.status, "needs_review")
        self.assertTrue(any(issue.code == "metadata_mismatch_engine" for issue in report.issues))

    def test_missing_citation_field_needs_review(self) -> None:
        chunk = dict(sample_chunk())
        chunk["source_uri"] = ""

        report = verify_evidence([chunk], filters={"brand": "BMW"})

        self.assertEqual(report.status, "needs_review")
        self.assertTrue(any(issue.code == "missing_source_uri" for issue in report.issues))

    def test_high_risk_missing_detected_values_warns(self) -> None:
        chunk = dict(sample_chunk())
        chunk["chunk_type"] = "torque_spec"
        chunk["metadata"] = {"risk_level": "high", "detected_values": {}}

        report = verify_evidence([chunk], filters={"brand": "BMW"})

        self.assertEqual(report.status, "verified")
        self.assertEqual(report.max_risk_level, "high")
        self.assertTrue(any(issue.code == "high_risk_missing_detected_values" for issue in report.issues))


    def test_text_fallback_accepts_terminal_reference_with_incomplete_metadata(self) -> None:
        chunk = {
            "chunk_id": "chk_terminal",
            "chunk_type": "system_diagram",
            "text": (
                "\u79e6\u4e58\u7528\u8f66\u7ef4\u4fee\u624b\u518c\n"
                "ECU \u7aef\u5b50\n"
                "\u7aef\u5b50\u53f7 \u7ebf\u8272 \u7aef\u5b50\u63cf\u8ff0 \u6761\u4ef6 \u6b63\u5e38\u503c\n"
                "G2R-28 W/R \u53f3\u524d\u95e8\u95ed\u9501\u5668\u4f4d\u7f6e\u68c0\u6d4b"
            ),
            "source_file": "ha-16--\u9632\u76d7\u7cfb\u7edf.pdf",
            "source_uri": "oss://repair-knowledge/raw/byd/qin/ha-16--\u9632\u76d7\u7cfb\u7edf.pdf",
            "page_start": 11,
            "page_end": 12,
            "brand": "\u6bd4\u4e9a\u8fea",
            "year": None,
            "model": None,
            "system": "electrical",
            "metadata": {
                "risk_level": "high",
                "detected_values": {},
                "content_unit": {
                    "unit_type": "ecu_terminal_reference",
                    "complete_pages": [11, 12],
                },
            },
        }

        report = verify_evidence(
            [chunk],
            filters={
                "brand": "\u6bd4\u4e9a\u8fea",
                "year": "2018",
                "model": "\u79e6",
                "system": "\u9632\u76d7\u7cfb\u7edf",
            },
        )

        self.assertEqual(report.status, "verified")
        self.assertFalse(any(issue.severity == "error" for issue in report.issues))


    def test_dtc_filter_accepts_detected_fault_code_without_top_level_field(self) -> None:
        chunk = {
            "chunk_id": "chk_fault_1",
            "chunk_type": "fault_code",
            "text": "Fault code P0171 System too lean.",
            "section_title": "Fault code P0171",
            "source_file": "b48-oil-service.txt",
            "source_uri": "oss://repair-knowledge/raw/bmw/2020/b48-oil-service.txt",
            "page_start": 1,
            "page_end": 1,
            "brand": "BMW",
            "year": "2020",
            "engine": "B48",
            "system": "engine",
            "doc_type": "repair_manual",
            "metadata": {
                "risk_level": "high",
                "detected_values": {"fault_codes": ["P0171"]},
            },
        }

        report = verify_evidence(
            [chunk],
            filters={"brand": "BMW", "year": "2020", "engine": "B48", "dtc": "P0171"},
        )

        self.assertEqual(report.status, "verified")
        self.assertFalse(any(issue.code == "missing_metadata_dtc" for issue in report.issues))
        self.assertFalse(any(issue.code == "metadata_mismatch_dtc" for issue in report.issues))


if __name__ == "__main__":
    unittest.main()
