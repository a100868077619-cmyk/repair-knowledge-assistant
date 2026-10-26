"""FLEET-S3-N11 contract tests — idempotency key/digest semantics (invariant N9).

Design: docs/design/fleet-s3-test-design-v0.1.md §2.11 (approved, R1/R2).
Covers legs (a) same key + same digest → first_result + deduplicated (even
with a stale expected_version, proving the idempotency lookup precedes the
version check), (b) same key + different digest → IDEMPOTENCY_CONFLICT with
zero writes, (c) different key + same digest → normal new operation, and
(d) keyless internal operation → no idempotency row, no operation_result.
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
    TASK_ID,
    T0,
    SQLiteEventStore,
    FleetStoreError,
    created_spec,
    task_snapshot,
)


class N11IdempotencyContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "fleet.db"
        self.store = SQLiteEventStore(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def _counts(self):
        with sqlite3.connect(self.db) as connection:
            events = connection.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            idem = connection.execute("SELECT COUNT(*) FROM idempotency").fetchone()[0]
        return events, idem

    def _first_operation(self):
        return self.store.commit_transition(
            "Task", TASK_ID, 1, [created_spec(task_snapshot("draft"))],
            idempotency_key="K1", request_digest="RQ1", created_at=T0,
        )

    def test_a_same_key_same_digest_returns_first_result_and_deduplicates(self):
        first = self._first_operation()
        self.assertEqual(first, {"new_version": 1, "event_ids": first["event_ids"]})
        # Stale expected_version must not matter: the idempotency lookup runs
        # before the version check (design §2.11 ③(a); RC7 L698).
        replayed = self.store.commit_transition(
            "Task", TASK_ID, 9, [created_spec(task_snapshot("draft"))],
            idempotency_key="K1", request_digest="RQ1", created_at=T0,
        )
        self.assertTrue(replayed["deduplicated"])
        self.assertEqual(replayed["result"], first)
        events, idem = self._counts()
        self.assertEqual((events, idem), (1, 1))
        with sqlite3.connect(self.db) as connection:
            row = connection.execute(
                "SELECT request_digest, first_result_json FROM idempotency WHERE idempotency_key='K1'"
            ).fetchone()
        self.assertEqual(row[0], "RQ1")
        self.assertEqual(json.loads(row[1]), first)
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_b_same_key_different_digest_conflicts_with_zero_writes(self):
        self._first_operation()
        before = self.store.dump_projections()
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Task", TASK_ID, 1, [created_spec(task_snapshot("draft"))],
                idempotency_key="K1", request_digest="RQ2", created_at=T0,
            )
        self.assertEqual(raised.exception.code, "IDEMPOTENCY_CONFLICT")
        self.assertEqual(self.store.dump_projections(), before)
        self.assertEqual(self._counts(), (1, 1))

    def test_c_different_key_same_digest_is_a_new_operation(self):
        self._first_operation()
        task_b = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c11"
        result = self.store.commit_transition(
            "Task", task_b, 1, [created_spec(task_snapshot("draft", task_id=task_b))],
            idempotency_key="K2", request_digest="RQ1", created_at="2026-10-24T00:00:01Z",
        )
        self.assertEqual(result["new_version"], 1)
        self.assertFalse(result.get("deduplicated", False))
        self.assertEqual(self._counts(), (2, 2))
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_d_keyless_operation_writes_no_idempotency_row_or_result(self):
        self._first_operation()
        result = self.store.commit_transition(
            "Task", TASK_ID, 1,
            [{
                "type": "state_transition", "object_type": "Task", "object_id": TASK_ID,
                "actor": "control_plane", "version_before": 1, "version_after": 2,
                "from_state": "draft", "to_state": "ready",
                "object_snapshot": task_snapshot("ready"),
            }],
            created_at="2026-10-24T00:00:01Z",
        )
        self.assertEqual(sorted(result), ["event_ids", "final_version"])
        self.assertEqual(result["final_version"], 2)
        events, idem = self._counts()
        self.assertEqual((events, idem), (2, 1))
        with sqlite3.connect(self.db) as connection:
            payloads = [
                json.loads(row[0])
                for row in connection.execute(
                    "SELECT payload_json FROM events WHERE seq=2"
                ).fetchall()
            ]
        self.assertNotIn("operation_result", payloads[0])
        self.assertNotIn("idempotency_key", payloads[0])
        self.assertNotIn("primary_object_type", payloads[0])
        self.assertTrue(self.store.verify_integrity()["valid"])


if __name__ == "__main__":
    unittest.main()
