from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "fleet_control"))
from fleet_control.event_store import FleetStoreError, SQLiteEventStore, hash_event_record


ALLOWED = {
    "Task": {
        ("draft", "awaiting_approval"),
        ("draft", "blocked"),
        ("awaiting_approval", "validating"),
    }
}


TASK_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c10"
BASE_COMMIT = "0" * 40


def task_snapshot(state="draft", *, title="Synthetic task", task_id=TASK_ID):
    return {
        "task_id": task_id,
        "title": title,
        "intent": "Synthetic event-store contract test",
        "risk_level": "low",
        "allowed_paths": ["docs/design"],
        "acceptance": {"criteria": ["transition committed"]},
        "budget": {
            "max_tokens": 1000,
            "max_cost": {"amount": 0, "currency": "USD"},
            "max_wall_ms": 1000,
            "max_attempts": 1,
        },
        "state": state,
        "base_commit": BASE_COMMIT,
    }


class SQLiteEventStoreTest(unittest.TestCase):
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

    def transition(self, to_state="awaiting_approval", *, expected_version=1, key=None, digest=None):
        return self.store.commit_transition(
            "Task", TASK_ID, expected_version, task_snapshot(to_state),
            actor="test-controller", from_state="draft", to_state=to_state,
            idempotency_key=key, request_digest=digest,
            created_at="2026-10-24T00:00:01Z",
        )

    def test_create_transition_and_event_derived_projection_verify(self):
        self.create_task()
        result = self.transition()
        self.assertEqual(result["result"]["new_version"], 2)
        report = self.store.verify_integrity()
        self.assertTrue(report["valid"])
        self.assertEqual(report["event_count"], 2)

    def test_same_idempotency_key_and_digest_returns_original_result(self):
        first = self.create_task(key="create-task-1", digest="sha256:request-a")
        second = self.create_task(key="create-task-1", digest="sha256:request-a")
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(second["result"], first["result"])
        self.assertEqual(self.store.verify_integrity()["event_count"], 1)

    def test_same_idempotency_key_with_different_digest_is_rejected(self):
        self.create_task(key="create-task-1", digest="sha256:request-a")
        with self.assertRaises(FleetStoreError) as raised:
            self.create_task(key="create-task-1", digest="sha256:request-b")
        self.assertEqual(raised.exception.code, "IDEMPOTENCY_CONFLICT")
        self.assertEqual(self.store.verify_integrity()["event_count"], 1)

    def test_stale_expected_version_is_rejected(self):
        self.create_task()
        self.transition()
        with self.assertRaises(FleetStoreError) as raised:
            self.transition(expected_version=1)
        self.assertEqual(raised.exception.code, "VERSION_CONFLICT")
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_state_transition_requires_explicit_allowlisted_policy(self):
        store_without_policy = SQLiteEventStore(Path(self.temp.name) / "no-policy.db")
        store_without_policy.create_object(
            "Task", "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c20", task_snapshot(task_id="3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c20"), actor="test-controller"
        )
        with self.assertRaises(FleetStoreError) as raised:
            store_without_policy.commit_transition(
                "Task", "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c20", 1, task_snapshot("awaiting_approval", task_id="3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c20"),
                actor="test-controller", from_state="draft", to_state="awaiting_approval",
            )
        self.assertEqual(raised.exception.code, "STATE_POLICY_UNCONFIGURED")
        self.assertEqual(store_without_policy.verify_integrity()["event_count"], 1)

    def test_invalid_task_snapshot_is_rejected_before_event_write(self):
        invalid = task_snapshot()
        invalid["unexpected"] = "not in fleet.objects.v1"
        with self.assertRaises(FleetStoreError) as raised:
            self.store.create_object("Task", TASK_ID, invalid, actor="test-controller")
        self.assertEqual(raised.exception.code, "OBJECT_SCHEMA_INVALID")
        self.assertEqual(self.store.verify_integrity()["event_count"], 0)

    def test_event_rows_are_append_only(self):
        self.create_task()
        with sqlite3.connect(self.db) as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE events SET type='object_changed' WHERE seq=1")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM events WHERE seq=1")
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_tampering_event_metadata_breaks_full_record_hash(self):
        self.create_task()
        with sqlite3.connect(self.db) as connection:
            connection.execute("DROP TRIGGER events_append_only_update")
            connection.execute("UPDATE events SET event_id=? WHERE seq=1", ("3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c04",))
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "TRACE_CHAIN_INVALID")

    def test_two_concurrent_transitions_on_same_version_have_one_winner(self):
        self.create_task()
        other_store = SQLiteEventStore(self.db, allowed_transitions=ALLOWED)
        barrier = threading.Barrier(2)
        outcomes = []
        outcomes_lock = threading.Lock()

        def attempt(target_state):
            barrier.wait(timeout=3)
            try:
                result = self.store.commit_transition(
                    "Task", TASK_ID, 1, task_snapshot(target_state),
                    actor="test-controller", from_state="draft", to_state=target_state,
                    created_at="2026-10-24T00:00:01Z",
                )
                outcome = ("ok", result)
            except FleetStoreError as exc:
                outcome = (exc.code, None)
            with outcomes_lock:
                outcomes.append(outcome)

        first = threading.Thread(target=attempt, args=("awaiting_approval",))
        second = threading.Thread(target=attempt, args=("blocked",))
        first.start(); second.start(); first.join(timeout=5); second.join(timeout=5)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(sum(1 for code, _ in outcomes if code == "ok"), 1)
        self.assertEqual(sum(1 for code, _ in outcomes if code == "VERSION_CONFLICT"), 1)
        self.assertTrue(other_store.verify_integrity()["valid"])

    def test_duplicate_trace_sequence_is_rejected(self):
        base_span = {
            "schema_version": "fleet.trace.v1", "trace_id": "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01", "span_id": "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c03",
            "parent_span_id": None, "seq": 1, "type": "gate_run",
            "started_at": "2026-10-24T00:00:00Z", "ended_at": "2026-10-24T00:00:01Z",
            "status": "ok", "refs": {"task_id": TASK_ID, "lease_generation": 1},
            "evidence_digest": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "prev_hash": "c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588",
        }
        bad_timestamp = {**base_span, "started_at": "not-a-timestamp"}
        with self.assertRaises(FleetStoreError) as raised:
            self.store.record_span(bad_timestamp, created_at="2026-10-24T00:00:01Z")
        self.assertEqual(raised.exception.code, "SPAN_INVALID")
        bad_digest = {**base_span, "evidence_digest": "not-a-digest"}
        with self.assertRaises(FleetStoreError) as raised:
            self.store.record_span(bad_digest, created_at="2026-10-24T00:00:01Z")
        self.assertEqual(raised.exception.code, "SPAN_INVALID")
        self.store.record_span(base_span, created_at="2026-10-24T00:00:01Z")
        duplicate = {**base_span, "span_id": "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c04"}
        with self.assertRaises(FleetStoreError) as raised:
            self.store.record_span(duplicate, created_at="2026-10-24T00:00:02Z")
        self.assertEqual(raised.exception.code, "TRACE_SEQ_CONFLICT")
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_event_hash_vector_matches_runtime(self):
        contract = (ROOT / "docs" / "design" / "dev-fleet-orchestration-contracts-v1.0.0.md").read_text(encoding="utf-8")
        lines = contract.splitlines()
        index = next(i for i, line in enumerate(lines) if "canonical(record − {hash}) =" in line)
        record = json.loads(lines[index + 1].strip())
        expected = lines[index + 2].split("=", 1)[1].strip()
        self.assertEqual(hash_event_record(record), expected)


if __name__ == "__main__":
    unittest.main()
