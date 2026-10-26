"""FLEET-S3-N15 contract tests — span tamper/delete/reorder/truncate/duplicate-seq
(invariant N10).

Design: docs/design/fleet-s3-test-design-v0.1.md §2.15. A legal trace
(four chained spans + one checkpoint + carrying events) is the positive
baseline; each mutation sub-example is applied to a fresh copy of that
store (the S3 mutator exemption allows direct mutation of the evidence
copy). The verification job must return TRACE_CHAIN_INVALID with exactly
the mapped subcode — never a blanket BROKEN:

  (a) tamper span3 payload            → BROKEN
  (b) delete span2 row (middle gap)   → BROKEN
  (c) swap seq values, content stays  → REORDERED
  (d) delete tail span4 + checkpoint  → TRUNCATED
  (e) duplicate seq                   → DDL UNIQUE rejects; event leg → DUP_SEQ

The dependency-invalidation linkage (GateRecords/Approvals citing a failed
trace must invalidate) is owned by the Gate Engine (P5); the collector's
contract here is the machine-usable ``invalidated_evidence`` list.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_fixture import SQLiteEventStore, canonical_json  # noqa: E402
from fleet_control.event_store import hash_event_record  # noqa: E402
from fleet_control.trace_collector import TraceCollector, verify  # noqa: E402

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


def _build_baseline(directory: Path) -> SQLiteEventStore:
    store = SQLiteEventStore(directory / "fleet.db")
    collector = TraceCollector(store)
    for index in range(1, 5):
        collector.record_span(TRACE_ID, dict(SPAN_FIELDS), created_at=f"2026-10-24T00:00:0{index}Z")
    collector.record_checkpoint(TRACE_ID, created_at="2026-10-24T00:00:09Z")
    return store


class N15ChainTamperContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.baseline_dir = Path(self.temp.name) / "baseline"
        self.baseline = _build_baseline(self.baseline_dir)
        self.baseline_dump = self.baseline.dump_projections()
        self.assertTrue(verify(self.baseline)["valid"])

    def tearDown(self):
        self.temp.cleanup()

    def _mutated_store(self) -> SQLiteEventStore:
        work = Path(self.temp.name) / f"work-{uuid.uuid4().hex}.db"
        shutil.copy2(self.baseline.db_path, work)
        for suffix in ("-wal", "-shm"):
            extra = Path(str(self.baseline.db_path) + suffix)
            if extra.exists():
                shutil.copy2(extra, str(work) + suffix)
        return SQLiteEventStore(work)

    def _assert_violation(self, store: SQLiteEventStore, subcode: str):
        report = verify(store)
        self.assertFalse(report["valid"])
        self.assertTrue(
            all(item["code"] == "TRACE_CHAIN_INVALID" for item in report["violations"]),
            report["violations"],
        )
        self.assertTrue(
            any(item["subcode"] == subcode for item in report["violations"]),
            f"expected subcode {subcode}, got {report['violations']}",
        )
        self.assertIn(TRACE_ID, report["invalidated_evidence"])
        return report

    # ── (a) tamper span3 payload: status ok → error ──────────────────────

    def test_a_payload_tamper_is_broken(self):
        store = self._mutated_store()
        with sqlite3.connect(store.db_path) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute("SELECT payload_json FROM trace_spans WHERE seq=3").fetchone()
            payload = json.loads(row["payload_json"])
            payload["status"] = "error"
            connection.execute(
                "UPDATE trace_spans SET payload_json=? WHERE seq=3", (json.dumps(payload),)
            )
        self._assert_violation(store, "BROKEN")

    # ── (b) delete span2 row: middle sequence gap ────────────────────────

    def test_b_middle_row_deletion_is_broken(self):
        store = self._mutated_store()
        with sqlite3.connect(store.db_path) as connection:
            connection.execute("DELETE FROM trace_spans WHERE seq=2")
        self._assert_violation(store, "BROKEN")

    # ── (c) swap the seq values of span2/span3, content follows the row ──

    def test_c_seq_value_swap_is_reordered(self):
        store = self._mutated_store()
        with sqlite3.connect(store.db_path) as connection:
            connection.execute("UPDATE trace_spans SET seq=99 WHERE seq=2")
            connection.execute("UPDATE trace_spans SET seq=2 WHERE seq=3")
            connection.execute("UPDATE trace_spans SET seq=3 WHERE seq=99")
        self._assert_violation(store, "REORDERED")

    # ── (d) delete the tail span and the checkpoint ──────────────────────

    def test_d_tail_truncation_is_truncated(self):
        store = self._mutated_store()
        with sqlite3.connect(store.db_path) as connection:
            connection.execute("DELETE FROM trace_spans WHERE seq=4")
            connection.execute("DELETE FROM checkpoints")
        report = self._assert_violation(store, "TRUNCATED")
        layers = {item["layer"] for item in report["violations"]}
        self.assertIn("spans", layers)
        self.assertIn("checkpoints", layers)

    # ── (e) duplicate sequence number ────────────────────────────────────

    def test_e_duplicate_seq_rejected_by_ddl_unique(self):
        store = self._mutated_store()
        with sqlite3.connect(store.db_path) as connection:
            row = connection.execute(
                "SELECT payload_json, prev_hash, span_hash FROM trace_spans WHERE seq=4"
            ).fetchone()
        payload_json, prev_hash, span_hash = row
        with sqlite3.connect(store.db_path) as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "INSERT INTO trace_spans(trace_id,span_id,parent_span_id,seq,payload_json,"
                    "prev_hash,span_hash,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (
                        TRACE_ID, "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c99", None, 4,
                        payload_json, prev_hash, span_hash, "2026-10-24T00:00:10Z",
                    ),
                )

    def test_e_duplicate_seq_in_event_stream_is_dup_seq(self):
        # Mutator exemption (registry §1.1): the event stream of a copied
        # store is re-chained so the ONLY violation is the duplicate span
        # sequence — proving DUP_SEQ detection, not a generic hash break.
        store = self._mutated_store()
        connection = sqlite3.connect(store.db_path, isolation_level=None)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys=OFF")
            connection.execute("DROP TRIGGER events_append_only_update")
            rows = [dict(r) for r in connection.execute("SELECT * FROM events ORDER BY seq")]
            changed = False
            for row in rows:
                payload = json.loads(row["payload_json"])
                if row["type"] == "span_recorded" and payload["span"]["seq"] == 3 and not changed:
                    payload["span"]["seq"] = 2  # duplicates span2's sequence
                    row["payload_json"] = canonical_json(payload)
                    changed = True
                row["hash"] = hash_event_record({
                        "seq": row["seq"], "event_id": row["event_id"], "trace_id": row["trace_id"],
                        "type": row["type"], "payload": payload, "created_at": row["created_at"],
                        "prev_hash": row["prev_hash"],
                    })
            # Re-chain every event after the mutation so hash errors cannot
            # mask the sequence violation under test.
            previous = rows[0]["hash"]
            for row in rows[1:]:
                row["prev_hash"] = previous
                payload = json.loads(row["payload_json"])
                row["hash"] = hash_event_record({
                    "seq": row["seq"], "event_id": row["event_id"], "trace_id": row["trace_id"],
                    "type": row["type"], "payload": payload, "created_at": row["created_at"],
                    "prev_hash": row["prev_hash"],
                })
                previous = row["hash"]
            for row in rows:
                connection.execute(
                    "UPDATE events SET payload_json=?, prev_hash=?, hash=? WHERE seq=?",
                    (row["payload_json"], row["prev_hash"], row["hash"], row["seq"]),
                )
        finally:
            connection.close()
        self._assert_violation(store, "DUP_SEQ")

    # ── evidence preservation: the job never repairs ─────────────────────

    def test_mutated_evidence_is_preserved_not_rebuilt(self):
        store = self._mutated_store()
        with sqlite3.connect(store.db_path) as connection:
            connection.execute("DELETE FROM trace_spans WHERE seq=2")
        verify(store)
        with sqlite3.connect(store.db_path) as connection:
            remaining = connection.execute("SELECT COUNT(*) FROM trace_spans").fetchone()[0]
        # The mutation is still there; no silent rebuild or chain extension.
        self.assertEqual(remaining, 3)
        with sqlite3.connect(self.baseline.db_path) as connection:
            baseline_rows = connection.execute("SELECT COUNT(*) FROM trace_spans").fetchone()[0]
        self.assertEqual(baseline_rows, 4)


if __name__ == "__main__":
    unittest.main()
