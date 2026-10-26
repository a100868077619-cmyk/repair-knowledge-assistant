"""Unit tests for the S2-P6 Trace Collector (§C-12 recording + verification job)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_fixture import SQLiteEventStore, canonical_json  # noqa: E402
from fleet_control.trace_collector import TraceCollector, origin_hash, verify  # noqa: E402

TRACE_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01"
EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

SPAN_FIELDS = {
    "type": "gate_run",
    "started_at": "2026-10-24T00:00:00Z",
    "ended_at": "2026-10-24T00:00:01Z",
    "status": "ok",
    "refs": {"task_id": "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02", "lease_generation": 1},
    "evidence_digest": EMPTY_SHA,
}


class TraceCollectorRecordingTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteEventStore(Path(self.temp.name) / "fleet.db")
        self.collector = TraceCollector(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def test_spans_chain_across_records(self):
        hashes = []
        for index in range(1, 4):
            span = self.collector.record_span(
                TRACE_ID, dict(SPAN_FIELDS), created_at=f"2026-10-24T00:00:0{index}Z"
            )
            self.assertEqual(span["seq"], index)
            hashes.append(span["span_hash"])
            if index > 1:
                self.assertEqual(span["prev_hash"], hashes[-2])
        report = verify(self.store)
        self.assertTrue(report["valid"], report["violations"])
        self.assertEqual(report["checked"]["spans"], 3)

    def test_first_span_prev_hash_is_deterministic_origin(self):
        span = self.collector.record_span(TRACE_ID, dict(SPAN_FIELDS), created_at="2026-10-24T00:00:01Z")
        self.assertEqual(span["prev_hash"], origin_hash("span", TRACE_ID))
        again = TraceCollector(SQLiteEventStore(Path(self.temp.name) / "other.db")).record_span(
            TRACE_ID, dict(SPAN_FIELDS), created_at="2026-10-24T00:00:01Z"
        )
        self.assertEqual(span["prev_hash"], again["prev_hash"])

    def test_checkpoint_anchors_span_head_and_chains(self):
        for index in range(1, 3):
            self.collector.record_span(TRACE_ID, dict(SPAN_FIELDS), created_at=f"2026-10-24T00:00:0{index}Z")
        first = self.collector.record_checkpoint(TRACE_ID, created_at="2026-10-24T00:00:05Z")
        self.assertEqual(first["last_seq"], 2)
        self.assertEqual(first["store"], "anchor")
        self.collector.record_span(TRACE_ID, dict(SPAN_FIELDS), created_at="2026-10-24T00:00:06Z")
        second = self.collector.record_checkpoint(TRACE_ID, created_at="2026-10-24T00:00:07Z")
        self.assertEqual(second["last_seq"], 3)
        self.assertEqual(second["prev_checkpoint_hash"], first["checkpoint_hash"])
        report = verify(self.store)
        self.assertTrue(report["valid"], report["violations"])

    def test_checkpoint_requires_at_least_one_span(self):
        with self.assertRaises(Exception) as raised:
            self.collector.record_checkpoint(TRACE_ID, created_at="2026-10-24T00:00:01Z")
        self.assertEqual(raised.exception.code, "TRACE_INPUT_INVALID")

    def test_span_operations_are_keyless_with_null_primary(self):
        self.collector.record_span(TRACE_ID, dict(SPAN_FIELDS), created_at="2026-10-24T00:00:01Z")
        import json as _json

        with self.store._connect() as connection:
            payload = _json.loads(
                connection.execute("SELECT payload_json FROM events WHERE type='span_recorded'").fetchone()[0]
            )
        # v1.1.0 clarification 3: no idempotency fields, no operation_result.
        self.assertNotIn("idempotency_key", payload)
        self.assertNotIn("operation_result", payload)

    def test_d3_payload_class_is_refused(self):
        with self.assertRaises(Exception) as raised:
            self.collector.record_span(
                TRACE_ID, dict(SPAN_FIELDS, payload_class="D3"), created_at="2026-10-24T00:00:01Z"
            )
        self.assertEqual(raised.exception.code, "TRACE_D3_FORBIDDEN")
        self.assertEqual(self.store.verify_integrity()["event_count"], 0)

    def test_credential_shaped_artifact_is_refused(self):
        with self.assertRaises(Exception) as raised:
            self.collector.record_span(
                TRACE_ID,
                dict(SPAN_FIELDS, artifact_refs=["api_key = sk-live-9f8e7d6c"]),
                created_at="2026-10-24T00:00:01Z",
            )
        self.assertEqual(raised.exception.code, "TRACE_D3_FORBIDDEN")

    def test_private_key_block_in_error_text_is_refused(self):
        with self.assertRaises(Exception) as raised:
            self.collector.record_span(
                TRACE_ID,
                dict(SPAN_FIELDS, status="error", error="failed: -----BEGIN RSA PRIVATE KEY-----"),
                created_at="2026-10-24T00:00:01Z",
            )
        self.assertEqual(raised.exception.code, "TRACE_D3_FORBIDDEN")

    def test_missing_required_business_fields_are_refused(self):
        with self.assertRaises(Exception) as raised:
            self.collector.record_span(TRACE_ID, {"type": "gate_run"}, created_at="2026-10-24T00:00:01Z")
        self.assertEqual(raised.exception.code, "TRACE_INPUT_INVALID")


class TraceVerificationJobTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteEventStore(Path(self.temp.name) / "fleet.db")
        self.collector = TraceCollector(self.store)
        for index in range(1, 5):
            self.collector.record_span(TRACE_ID, dict(SPAN_FIELDS), created_at=f"2026-10-24T00:00:0{index}Z")
        self.collector.record_checkpoint(TRACE_ID, created_at="2026-10-24T00:00:09Z")

    def tearDown(self):
        self.temp.cleanup()

    def test_clean_store_passes_with_positive_baseline(self):
        report = verify(self.store)
        self.assertTrue(report["valid"])
        self.assertEqual(report["violations"], [])
        self.assertEqual(report["checked"],
                         {"events": 5, "spans": 4, "checkpoints": 1, "traces": 1})
        self.assertEqual(report["invalidated_evidence"], [])

    def test_verification_is_read_only(self):
        before = self.store.dump_projections()
        verify(self.store)
        self.assertEqual(self.store.dump_projections(), before)

    def test_partial_prefix_survival_is_reported_as_truncated(self):
        import sqlite3

        with sqlite3.connect(self.store.db_path) as connection:
            connection.execute("DELETE FROM trace_spans WHERE seq=4")
        report = verify(self.store)
        self.assertFalse(report["valid"])
        self.assertTrue(any(v["subcode"] == "TRUNCATED" for v in report["violations"]))
        self.assertEqual(report["invalidated_evidence"], [TRACE_ID])


if __name__ == "__main__":
    unittest.main()
