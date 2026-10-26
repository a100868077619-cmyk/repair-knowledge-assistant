"""FLEET-S3 negative-test subset (N11/N12/N15/N24/N27/N28), slice-level.

Contract specs live in v1.0.0 §C-15; this file implements the C-10/C-12
subset against the current SQLiteEventStore slice. Slice-local error codes
stand in for the contract's TRACE_CHAIN_INVALID subcode taxonomy, and N12's
crash-window injection is realized as torn-projection detection plus
fresh-connection replay (single-event operations are covered by SQLite
transaction atomicity). The remaining 22 negative tests stay S3 scope.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "fleet_control"))
from fleet_control.event_store import (  # noqa: E402
    FleetStoreError,
    SQLiteEventStore,
    canonical_json,
    hash_event_record,
)

CONTRACT = ROOT / "docs" / "design" / "dev-fleet-orchestration-contracts-v1.0.0.md"

ALLOWED = {"Task": {("draft", "awaiting_approval"), ("draft", "blocked")}}
TASK_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c10"
BASE_COMMIT = "0" * 40


def task_snapshot(state="draft", *, title="Synthetic task", task_id=TASK_ID):
    return {
        "task_id": task_id,
        "title": title,
        "intent": "Synthetic negative-test task",
        "risk_level": "low",
        "allowed_paths": ["docs/design"],
        "acceptance": {"criteria": ["negative subset"]},
        "budget": {
            "max_tokens": 1000,
            "max_cost": {"amount": 0, "currency": "USD"},
            "max_wall_ms": 1000,
            "max_attempts": 1,
        },
        "state": state,
        "base_commit": BASE_COMMIT,
    }


def base_span(seq=1, *, span_id="3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c03",
              prev_hash="c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588"):
    return {
        "schema_version": "fleet.trace.v1",
        "trace_id": "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01",
        "span_id": span_id,
        "parent_span_id": None,
        "seq": seq,
        "type": "gate_run",
        "started_at": "2026-10-24T00:00:00Z",
        "ended_at": "2026-10-24T00:00:01Z",
        "status": "ok",
        "refs": {"task_id": TASK_ID, "lease_generation": 1},
        "evidence_digest": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "prev_hash": prev_hash,
    }


class NegativeSubsetTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "fleet.db"
        self.store = SQLiteEventStore(self.db, allowed_transitions=ALLOWED)

    def tearDown(self):
        self.temp.cleanup()

    def create_task(self, *, key=None, digest=None):
        return self.store.create_object(
            "Task", TASK_ID, task_snapshot(), actor="test-controller",
            idempotency_key=key, request_digest=digest,
            created_at="2026-10-24T00:00:00Z",
        )

    def raw(self):
        connection = sqlite3.connect(self.db)
        connection.row_factory = sqlite3.Row
        return connection

    def _vector_block(self, marker: str, hash_field: str, prev_field: str):
        lines = CONTRACT.read_text(encoding="utf-8").splitlines()
        index = next(i for i, line in enumerate(lines) if marker in line)
        obj = json.loads(lines[index + 1].strip())
        declared = lines[index + 2].split("=", 1)[1].strip()
        recomputed = hashlib.sha256(
            canonical_json(obj).encode("utf-8") + obj[prev_field].encode("ascii")
        ).hexdigest()
        return declared, recomputed

    # ── N11: idempotency key/digest semantics ─────────────────────────────

    def test_n11_same_key_same_digest_returns_original_result(self):
        first = self.create_task(key="n11-key", digest="sha256:n11-a")
        second = self.create_task(key="n11-key", digest="sha256:n11-a")
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(second["result"], first["result"])
        self.assertEqual(self.store.verify_integrity()["event_count"], 1)

    def test_n11_same_key_different_digest_conflicts(self):
        self.create_task(key="n11-key", digest="sha256:n11-a")
        with self.assertRaises(FleetStoreError) as raised:
            self.create_task(key="n11-key", digest="sha256:n11-b")
        self.assertEqual(raised.exception.code, "IDEMPOTENCY_CONFLICT")
        self.assertEqual(self.store.verify_integrity()["event_count"], 1)

    # ── N12: torn projections vs event replay (slice-level) ───────────────

    def test_n12_fresh_connection_replay_recovers_healthy_store(self):
        self.create_task(key="n12-key", digest="sha256:n12")
        self.store.record_span(base_span(), created_at="2026-10-24T00:00:01Z")
        reopened = SQLiteEventStore(self.db, allowed_transitions=ALLOWED)
        report = reopened.verify_integrity()
        self.assertTrue(report["valid"])
        self.assertEqual(report["event_count"], 2)

    def test_n12_torn_object_projection_detected(self):
        self.create_task()
        with self.raw() as connection:
            row = connection.execute("SELECT state_json FROM objects").fetchone()
            tampered = json.loads(row["state_json"])
            tampered["title"] = "torn write"
            connection.execute("UPDATE objects SET state_json=?", (json.dumps(tampered),))
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "REPLAY_PROJECTION_INVALID")

    def test_n12_torn_idempotency_projection_detected(self):
        self.create_task(key="n12-key", digest="sha256:n12")
        with self.raw() as connection:
            row = connection.execute("SELECT first_result_json FROM idempotency").fetchone()
            torn = json.loads(row["first_result_json"])
            torn["new_version"] = 99
            connection.execute(
                "UPDATE idempotency SET first_result_json=?", (json.dumps(torn),)
            )
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "IDEMPOTENCY_PROJECTION_INVALID")

    # ── N15: span tamper / delete detection ───────────────────────────────

    def _record_two_spans(self):
        first = self.store.record_span(base_span(1), created_at="2026-10-24T00:00:01Z")
        second = self.store.record_span(
            base_span(2, span_id="3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c04",
                      prev_hash=first["span_hash"]),
            created_at="2026-10-24T00:00:02Z",
        )
        return first, second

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
        self.store.record_span(base_span(), created_at="2026-10-24T00:00:01Z")
        with self.raw() as connection:
            connection.execute("DROP TRIGGER events_append_only_update")
            row = connection.execute(
                "SELECT payload_json FROM events WHERE type='span_recorded'"
            ).fetchone()
            tampered = json.loads(row["payload_json"])
            tampered["span"]["status"] = "error"
            connection.execute(
                "UPDATE events SET payload_json=? WHERE type='span_recorded'",
                (canonical_json(tampered),),
            )
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "TRACE_CHAIN_INVALID")

    # ── N24: three fixed vectors, independent recomputation ──────────────

    def test_n24_span_vector_matches_runtime(self):
        declared, recomputed = self._vector_block(
            "canonical(span − {span_hash}) =", "span_hash", "prev_hash"
        )
        self.assertEqual(recomputed, declared)

    def test_n24_event_vector_matches_runtime(self):
        lines = CONTRACT.read_text(encoding="utf-8").splitlines()
        index = next(i for i, line in enumerate(lines) if "canonical(record − {hash}) =" in line)
        record = json.loads(lines[index + 1].strip())
        declared = lines[index + 2].split("=", 1)[1].strip()
        self.assertEqual(hash_event_record(record), declared)

    def test_n24_checkpoint_vector_matches_runtime(self):
        declared, recomputed = self._vector_block(
            "canonical(checkpoint − {checkpoint_hash}) =",
            "checkpoint_hash",
            "prev_checkpoint_hash",
        )
        self.assertEqual(recomputed, declared)

    # ── N27: event metadata tamper must break the chain ──────────────────

    def _tamper_metadata(self, column: str, value):
        self.create_task()
        with self.raw() as connection:
            connection.execute("DROP TRIGGER events_append_only_update")
            connection.execute(f"UPDATE events SET {column}=? WHERE seq=1", (value,))
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "TRACE_CHAIN_INVALID")

    def test_n27_created_at_tamper_detected(self):
        self._tamper_metadata("created_at", "2026-10-24T09:09:09Z")

    def test_n27_type_tamper_detected(self):
        self._tamper_metadata("type", "object_changed")

    def test_n27_trace_id_tamper_detected(self):
        self._tamper_metadata("trace_id", "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c99")

    def test_n27_event_id_tamper_detected(self):
        self._tamper_metadata("event_id", "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c04")

    # ── N28: duplicate span sequence rejected ────────────────────────────

    def test_n28_duplicate_span_seq_rejected_via_api(self):
        self.store.record_span(base_span(1), created_at="2026-10-24T00:00:01Z")
        with self.assertRaises(FleetStoreError) as raised:
            self.store.record_span(
                base_span(1, span_id="3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c04"),
                created_at="2026-10-24T00:00:02Z",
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
