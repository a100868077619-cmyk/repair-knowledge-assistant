"""FLEET-S3 negative-test subset for C-10/C-12: N15, N24, N27, N28.

N11 and N12 graduated from this slice-level subset into full contract tests
(test_contract_n11_idempotency.py, test_contract_n12_crash_injection.py).
What remains here, re-based onto the frozen-contract API:
  - N15 span tamper/deletion detection via event-derived replay;
  - N24 the three fixed C-12 vectors recomputed independently;
  - N27 event metadata tampering must break the full-record chain;
  - N28 duplicate span sequence rejected by API and by DDL UNIQUE.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_fixture import (  # noqa: E402
    SPAN_ID_2,
    SPAN_VECTOR_HASH,
    TRACE_ID,
    SQLiteEventStore,
    FleetStoreError,
    canonical_json,
    hash_checkpoint,
    hash_span,
    span,
)

ROOT = Path(__file__).resolve().parents[3]
CONTRACT = ROOT / "docs" / "design" / "dev-fleet-orchestration-contracts-v1.0.0.md"


class NegativeSubsetTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "fleet.db"
        self.store = SQLiteEventStore(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def raw(self):
        connection = sqlite3.connect(self.db)
        connection.row_factory = sqlite3.Row
        return connection

    def _record_two_spans(self):
        first = self.store.commit_transition(
            None, None, None, [{"type": "span_recorded", "span": span(1)}],
            trace_id=TRACE_ID, created_at="2026-10-24T00:00:01Z",
        )
        second = self.store.commit_transition(
            None, None, None,
            [{"type": "span_recorded",
              "span": span(2, prev_hash=SPAN_VECTOR_HASH, span_id=SPAN_ID_2)}],
            trace_id=TRACE_ID, created_at="2026-10-24T00:00:02Z",
        )
        return first, second

    def _vector_block(self, marker: str, prev_field: str):
        lines = CONTRACT.read_text(encoding="utf-8").splitlines()
        index = next(i for i, line in enumerate(lines) if marker in line)
        obj = json.loads(lines[index + 1].strip())
        declared = lines[index + 2].split("=", 1)[1].strip()
        return obj, declared

    # ── N15: span tamper / delete detection ───────────────────────────────

    def test_n15_span_row_tamper_detected(self):
        self._record_two_spans()
        with self.raw() as connection:
            row = connection.execute("SELECT payload_json FROM trace_spans ORDER BY seq").fetchone()
            tampered = json.loads(row["payload_json"])
            tampered["status"] = "error"
            connection.execute("UPDATE trace_spans SET payload_json=?", (json.dumps(tampered),))
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "REPLAY_PROJECTION_INVALID")

    def test_n15_span_row_deletion_detected(self):
        self._record_two_spans()
        with self.raw() as connection:
            connection.execute("DELETE FROM trace_spans WHERE seq=1")
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "REPLAY_PROJECTION_INVALID")

    def test_n15_span_event_payload_tamper_breaks_chain(self):
        self._record_two_spans()
        with self.raw() as connection:
            connection.execute("DROP TRIGGER events_append_only_update")
            row = connection.execute(
                "SELECT payload_json FROM events WHERE type='span_recorded' AND seq=1"
            ).fetchone()
            tampered = json.loads(row["payload_json"])
            tampered["span"]["status"] = "error"
            connection.execute(
                "UPDATE events SET payload_json=? WHERE seq=1", (canonical_json(tampered),)
            )
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "TRACE_CHAIN_INVALID")

    def test_n15_span_hash_mismatch_rejected_on_write(self):
        forged = span(1)
        forged["span_hash"] = "0" * 64
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                None, None, None, [{"type": "span_recorded", "span": forged}],
                trace_id=TRACE_ID, created_at="2026-10-24T00:00:01Z",
            )
        self.assertEqual(raised.exception.code, "TRACE_CHAIN_INVALID")
        self.assertEqual(self.store.verify_integrity()["event_count"], 0)

    # ── N24: three fixed vectors, independent recomputation ──────────────

    def test_n24_span_vector_matches_runtime(self):
        body, declared = self._vector_block("canonical(span − {span_hash}) =", "prev_hash")
        self.assertEqual(hash_span(body), declared)

    def test_n24_event_vector_matches_runtime(self):
        body, declared = self._vector_block("canonical(record − {hash}) =", "prev_hash")
        from fleet_control.event_store import hash_event_record

        self.assertEqual(hash_event_record(body), declared)

    def test_n24_checkpoint_vector_matches_runtime(self):
        body, declared = self._vector_block(
            "canonical(checkpoint − {checkpoint_hash}) =", "prev_checkpoint_hash"
        )
        self.assertEqual(hash_checkpoint(body), declared)

    def test_n24_vectors_interlock(self):
        # Vector 3's chain_head anchors vector 1's recomputed span_hash, and
        # both share the trace — the three vectors are one coherent story.
        span_body, _ = self._vector_block("canonical(span − {span_hash}) =", "prev_hash")
        checkpoint_body, _ = self._vector_block(
            "canonical(checkpoint − {checkpoint_hash}) =", "prev_checkpoint_hash"
        )
        self.assertEqual(hash_span(span_body), checkpoint_body["chain_head"])
        self.assertEqual(span_body["trace_id"], checkpoint_body["trace_id"])

    # ── N27: event metadata tamper must break the chain ──────────────────

    def _tamper_metadata(self, column: str, value):
        self.store.commit_transition(
            None, None, None, [{"type": "span_recorded", "span": span(1)}],
            trace_id=TRACE_ID, created_at="2026-10-24T00:00:01Z",
        )
        with self.raw() as connection:
            connection.execute("DROP TRIGGER events_append_only_update")
            connection.execute(f"UPDATE events SET {column}=? WHERE seq=1", (value,))
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "TRACE_CHAIN_INVALID")
        self.assertEqual(raised.exception.subcode, "BROKEN")

    def test_n27_created_at_tamper_detected(self):
        self._tamper_metadata("created_at", "2026-10-24T09:09:09Z")

    def test_n27_type_tamper_detected(self):
        self._tamper_metadata("type", "object_changed")

    def test_n27_trace_id_tamper_detected(self):
        self._tamper_metadata("trace_id", "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c99")

    def test_n27_event_id_tamper_detected(self):
        self._tamper_metadata("event_id", "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c04")

    def test_n27_hash_column_tamper_detected(self):
        self._tamper_metadata("hash", "f" * 64)

    # ── N28: duplicate span sequence rejected ────────────────────────────

    def test_n28_duplicate_span_seq_rejected_via_api(self):
        self.store.commit_transition(
            None, None, None, [{"type": "span_recorded", "span": span(1)}],
            trace_id=TRACE_ID, created_at="2026-10-24T00:00:01Z",
        )
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                None, None, None,
                [{"type": "span_recorded",
                  "span": span(1, span_id=SPAN_ID_2)}],
                trace_id=TRACE_ID, created_at="2026-10-24T00:00:02Z",
            )
        self.assertEqual(raised.exception.code, "TRACE_SEQ_CONFLICT")
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_n28_ddl_enforces_unique_trace_seq(self):
        with self.raw() as connection:
            sql = connection.execute(
                "SELECT sql FROM sqlite_master WHERE name='trace_spans'"
            ).fetchone()["sql"]
        self.assertIn("UNIQUE(trace_id, seq)", sql)


if __name__ == "__main__":
    unittest.main()
