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
