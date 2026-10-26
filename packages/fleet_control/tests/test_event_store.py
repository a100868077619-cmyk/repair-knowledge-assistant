"""S2-P1 module unit tests for the frozen-contract SQLiteEventStore.

Covers: migration/DDL exactness, JCS + event-record hashing (C-12), the
commit_transition clause set (multi-event groups, version fencing,
state validation, Effect/outbox rules, span/checkpoint anchoring, keyless
groups, actor vocabulary, payload shape strictness), STORE_UNAVAILABLE
mapping, append-only triggers, and replay determinism/atomic replacement.
Contract-test counterparts: N11/N12/N19/N25 live in dedicated files.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_fixture import (  # noqa: E402
    EMPTY_SHA,
    SPAN_ID_1,
    SPAN_ID_2,
    SPAN_VECTOR_HASH,
    SPAN_VECTOR_PREV,
    TASK_ID,
    TRACE_ID,
    T0,
    SQLiteEventStore,
    FleetStoreError,
    changed_spec,
    checkpoint,
    created_spec,
    effect_bundle,
    effect_changed_spec,
    effect_created_spec,
    hash_checkpoint,
    hash_span,
    span,
    task_snapshot,
    transition_spec,
)

ROOT = Path(__file__).resolve().parents[3]
CONTRACT = ROOT / "docs" / "design" / "dev-fleet-orchestration-contracts-v1.0.0.md"

CONTRACT_TABLES = {
    "objects", "events", "idempotency", "outbox", "trace_spans", "checkpoints", "audit_log",
}


class MigrationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    def test_fresh_database_gets_exact_seven_table_ddl(self):
        db = Path(self.temp.name) / "fleet.db"
        store = SQLiteEventStore(db)
        with sqlite3.connect(db) as connection:
            tables = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            triggers = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger'"
                )
            }
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
            trace_spans_sql = connection.execute(
                "SELECT sql FROM sqlite_master WHERE name='trace_spans'"
            ).fetchone()[0]
        self.assertEqual(tables, CONTRACT_TABLES)
        self.assertEqual(version, 1)
        self.assertEqual(mode, "wal")
        self.assertIn("UNIQUE(trace_id, seq)", trace_spans_sql)
        self.assertTrue(triggers >= {
            "events_append_only_update", "events_append_only_delete",
            "audit_log_append_only_update", "audit_log_append_only_delete",
        })
        self.assertTrue(store.verify_integrity()["valid"])

    def test_migration_is_idempotent(self):
        db = Path(self.temp.name) / "fleet.db"
        self.assertFalse(SQLiteEventStore(db).verify_integrity()["replaced"])
        with sqlite3.connect(db) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)

    def test_unrecognized_schema_fails_closed(self):
        db = Path(self.temp.name) / "foreign.db"
        with sqlite3.connect(db) as connection:
            connection.execute("CREATE TABLE strangers(x TEXT)")
        with self.assertRaises(FleetStoreError) as raised:
            SQLiteEventStore(db)
        self.assertEqual(raised.exception.code, "STORE_SCHEMA_INVALID")

    def test_cli_migrate_and_verify(self):
        db = Path(self.temp.name) / "cli.db"
        package_root = str(ROOT / "packages" / "fleet_control")
        result = subprocess_run(
            [sys.executable, "-m", "fleet_control.event_store", "migrate", str(db)],
            cwd=package_root,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"applied":true', result.stdout.replace(" ", ""))
        result = subprocess_run(
            [sys.executable, "-m", "fleet_control.event_store", "verify", str(db)],
            cwd=package_root,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"valid":true', result.stdout.replace(" ", ""))


def subprocess_run(argv, cwd):
    import subprocess

    env_path = str(cwd)
    import os

    env = dict(os.environ)
    env["PYTHONPATH"] = env_path + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(argv, capture_output=True, text=True, timeout=60, env=env)


class HashAndCanonicalizationTest(unittest.TestCase):
    def test_event_hash_vector_matches_runtime(self):
        lines = CONTRACT.read_text(encoding="utf-8").splitlines()
        index = next(
            i for i, line in enumerate(lines) if "canonical(record − {hash}) =" in line
        )
        record = json.loads(lines[index + 1].strip())
        declared = lines[index + 2].split("=", 1)[1].strip()
        self.assertEqual(hash_event_record(record), declared)

    def test_span_vector_hash_matches_runtime(self):
        lines = CONTRACT.read_text(encoding="utf-8").splitlines()
        index = next(
            i for i, line in enumerate(lines) if "canonical(span − {span_hash}) =" in line
        )
        span_body = json.loads(lines[index + 1].strip())
        declared = lines[index + 2].split("=", 1)[1].strip()
        self.assertEqual(hash_span(span_body), declared)

    def test_checkpoint_vector_hash_matches_runtime(self):
        lines = CONTRACT.read_text(encoding="utf-8").splitlines()
        index = next(
            i for i, line in enumerate(lines) if "canonical(checkpoint − {checkpoint_hash}) =" in line
        )
        checkpoint_body = json.loads(lines[index + 1].strip())
        declared = lines[index + 2].split("=", 1)[1].strip()
        self.assertEqual(hash_checkpoint(checkpoint_body), declared)

    def test_canonical_json_sorts_keys_and_escapes(self):
        from fleet_control.event_store import canonical_json

        self.assertEqual(canonical_json({"b": 1, "a": {"ż": "x\ny"}}), '{"a":{"ż":"x\\ny"},"b":1}')
        self.assertEqual(canonical_json([]), "[]")
        self.assertEqual(canonical_json({"k": None}), '{"k":null}')


def hash_event_record(record):
    from fleet_control.event_store import hash_event_record as fn

    return fn(record)


class CommitTransitionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteEventStore(Path(self.temp.name) / "fleet.db")

    def tearDown(self):
        self.temp.cleanup()

    def test_multi_event_same_aggregate_advances_version_chain(self):
        result = self.store.commit_transition(
            "Task", TASK_ID, 1,
            [
                created_spec(task_snapshot("draft")),
                transition_spec(task_snapshot("ready"), from_state="draft",
                                to_state="ready", version_before=1),
                changed_spec(task_snapshot("ready", title="Synthetic task v2"),
                             version_before=2),
            ],
            created_at=T0,
        )
        self.assertEqual(result["final_version"], 3)
        self.assertEqual(len(result["event_ids"]), 3)
        with sqlite3.connect(self.store.db_path) as connection:
            rows = connection.execute(
                "SELECT seq, payload_json FROM events ORDER BY seq"
            ).fetchall()
            versions = [
                json.loads(row[1])["version_after"] for row in rows
            ]
        self.assertEqual(versions, [1, 2, 3])
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_operation_id_shared_and_events_contiguous(self):
        self.store.commit_transition(
            "Task", TASK_ID, 1,
            [
                created_spec(task_snapshot("draft")),
                transition_spec(task_snapshot("ready"), from_state="draft",
                                to_state="ready", version_before=1),
            ],
            created_at=T0,
        )
        with sqlite3.connect(self.store.db_path) as connection:
            rows = connection.execute(
                "SELECT seq, payload_json FROM events ORDER BY seq"
            ).fetchall()
        operation_ids = [json.loads(row[1])["operation_id"] for row in rows]
        self.assertEqual(operation_ids[0], operation_ids[1])
        self.assertEqual([row[0] for row in rows], [1, 2])

    def test_creation_with_wrong_version_pair_is_rejected(self):
        spec = created_spec(task_snapshot("draft"))
        spec["version_before"] = 0
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition("Task", TASK_ID, 1, [spec], created_at=T0)
        self.assertEqual(raised.exception.code, "EVENT_PAYLOAD_INVALID")
        self.assertEqual(self.store.verify_integrity()["event_count"], 0)

    def test_change_on_absent_object_is_rejected(self):
        # Pseudocode assert: the primary must exist at expected_version; an
        # absent primary may only be created (registered interpretation).
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Task", TASK_ID, 1,
                [transition_spec(task_snapshot("ready"), from_state="draft",
                                 to_state="ready", version_before=1)],
                created_at=T0,
            )
        self.assertEqual(raised.exception.code, "VERSION_CONFLICT")

    def test_stale_expected_version_is_rejected(self):
        self.store.commit_transition("Task", TASK_ID, 1, [created_spec(task_snapshot())], created_at=T0)
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Task", TASK_ID, 9,
                [transition_spec(task_snapshot("ready"), from_state="draft",
                                 to_state="ready", version_before=1)],
                created_at=T0,
            )
        self.assertEqual(raised.exception.code, "VERSION_CONFLICT")
        self.assertEqual(self.store.verify_integrity()["event_count"], 1)

    def test_from_state_mismatch_is_rejected(self):
        self.store.commit_transition("Task", TASK_ID, 1, [created_spec(task_snapshot("draft"))], created_at=T0)
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Task", TASK_ID, 1,
                [transition_spec(task_snapshot("ready"), from_state="running",
                                 to_state="ready", version_before=1)],
                created_at=T0,
            )
        self.assertEqual(raised.exception.code, "EVENT_PAYLOAD_INVALID")

    def test_object_changed_cannot_alter_state(self):
        self.store.commit_transition("Task", TASK_ID, 1, [created_spec(task_snapshot("draft"))], created_at=T0)
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Task", TASK_ID, 1,
                [changed_spec(task_snapshot("ready"), version_before=1)],
                created_at=T0,
            )
        self.assertEqual(raised.exception.code, "EVENT_PAYLOAD_INVALID")

    def test_state_transition_requires_state_bearing_object(self):
        branch = {"name": "task/%s" % TASK_ID, "base_commit": "1" * 40}
        self.store.commit_transition(
            "Branch", branch["name"], 1,
            [created_spec(branch, object_type="Branch", object_id=branch["name"])],
            created_at=T0,
        )
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Branch", branch["name"], 1,
                [transition_spec(branch, object_type="Branch", object_id=branch["name"],
                                 from_state="none", to_state="none", version_before=1)],
                created_at=T0,
            )
        self.assertEqual(raised.exception.code, "EVENT_PAYLOAD_INVALID")
        # A non-state field change on the same object is fine.
        self.store.commit_transition(
            "Branch", branch["name"], 1,
            [changed_spec({**branch, "head_sha": "2" * 40}, object_type="Branch",
                          object_id=branch["name"], version_before=1)],
            created_at=T0,
        )
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_actor_vocabulary_enforced(self):
        spec = created_spec(task_snapshot())
        spec["actor"] = "random_worker"
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition("Task", TASK_ID, 1, [spec], created_at=T0)
        self.assertEqual(raised.exception.code, "ACTOR_INVALID")

    def test_unknown_event_type_and_unknown_spec_field_fail_closed(self):
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Task", TASK_ID, 1,
                [{"type": "object_deleted", "object_type": "Task", "object_id": TASK_ID}],
                created_at=T0,
            )
        self.assertEqual(raised.exception.code, "UNKNOWN_EVENT_TYPE")
        spec = created_spec(task_snapshot())
        spec["operation_id"] = "caller-cannot-set-this"
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition("Task", TASK_ID, 1, [spec], created_at=T0)
        self.assertEqual(raised.exception.code, "EVENT_PAYLOAD_INVALID")

    def test_key_and_digest_must_be_supplied_together(self):
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Task", TASK_ID, 1, [created_spec(task_snapshot())],
                idempotency_key="K-only", created_at=T0,
            )
        self.assertEqual(raised.exception.code, "IDEMPOTENCY_INPUT_INVALID")


class EffectLifecycleTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteEventStore(Path(self.temp.name) / "fleet.db")
        self.store.commit_transition(
            "Task", TASK_ID, 1, [created_spec(task_snapshot())], created_at=T0
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_effect_created_inserts_full_outbox_row(self):
        effect, outbox = effect_bundle()
        result = self.store.commit_transition(
            "Task", TASK_ID, 1,
            [transition_spec(task_snapshot("ready"), from_state="draft",
                             to_state="ready", version_before=1),
             effect_created_spec(effect, outbox)],
            outbox_effects=[outbox],
            idempotency_key="K-E1", request_digest="RQ-E1",
            created_at="2026-10-24T00:00:01Z",
        )
        self.assertEqual(result["new_version"], 2)
        with sqlite3.connect(self.store.db_path) as connection:
            row = connection.execute("SELECT * FROM outbox WHERE effect_id=?", (effect["effect_id"],)).fetchone()
            columns = {description[0] for description in connection.execute("SELECT * FROM outbox LIMIT 0").description}
        self.assertIsNotNone(row)
        self.assertEqual(columns, set(outbox))
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_effect_created_without_outbox_pairing_fails(self):
        effect, outbox = effect_bundle()
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Task", TASK_ID, 1,
                [transition_spec(task_snapshot("ready"), from_state="draft",
                                 to_state="ready", version_before=1),
                 effect_created_spec(effect, outbox)],
                created_at=T0,
            )
        self.assertEqual(raised.exception.code, "EVENT_PAYLOAD_INVALID")

    def test_effect_via_object_created_is_rejected(self):
        effect, outbox = effect_bundle()
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Effect", effect["effect_id"], 1,
                [created_spec(effect, object_type="Effect", object_id=effect["effect_id"])],
                created_at=T0,
            )
        self.assertEqual(raised.exception.code, "EVENT_PAYLOAD_INVALID")

    def test_dispatch_marked_is_first_write_only(self):
        effect, outbox = effect_bundle()
        self.store.commit_transition(
            "Task", TASK_ID, 1,
            [transition_spec(task_snapshot("ready"), from_state="draft",
                             to_state="ready", version_before=1),
             effect_created_spec(effect, outbox)],
            outbox_effects=[outbox], created_at="2026-10-24T00:00:01Z",
        )
        marked_effect, marked_outbox = effect_bundle(
            dispatch_started_at="2026-10-24T00:00:02Z",
            updated_at="2026-10-24T00:00:02Z",
        )
        result = self.store.commit_transition(
            "Effect", effect["effect_id"], 1,
            [effect_changed_spec(marked_effect, marked_outbox, version_before=1,
                                 event_type="effect_dispatch_marked")],
            created_at="2026-10-24T00:00:02Z",
        )
        self.assertEqual(result["final_version"], 2)
        # Second dispatch mark on the same state must fail (dispatch_started_at
        # already written; updated_at must still match the new event time).
        second_effect, second_outbox = effect_bundle(
            dispatch_started_at="2026-10-24T00:00:02Z",
            updated_at="2026-10-24T00:00:03Z",
        )
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Effect", effect["effect_id"], 2,
                [effect_changed_spec(second_effect, second_outbox, version_before=2,
                                     event_type="effect_dispatch_marked")],
                created_at="2026-10-24T00:00:03Z",
            )
        self.assertEqual(raised.exception.code, "EVENT_PAYLOAD_INVALID")
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_effect_update_preserves_outbox_created_at(self):
        effect, outbox = effect_bundle()
        self.store.commit_transition(
            "Task", TASK_ID, 1,
            [transition_spec(task_snapshot("ready"), from_state="draft",
                             to_state="ready", version_before=1),
             effect_created_spec(effect, outbox)],
            outbox_effects=[outbox], created_at="2026-10-24T00:00:01Z",
        )
        executed_effect, executed_outbox = effect_bundle(
            state="executed", updated_at="2026-10-24T00:00:02Z",
        )
        # created_at kept from creation; only updated_at advances.
        result = self.store.commit_transition(
            "Effect", effect["effect_id"], 1,
            [effect_changed_spec(executed_effect, executed_outbox, version_before=1,
                                 from_state="intent", to_state="executed")],
            created_at="2026-10-24T00:00:02Z",
        )
        self.assertEqual(result["final_version"], 2)
        with sqlite3.connect(self.store.db_path) as connection:
            created = connection.execute(
                "SELECT created_at, updated_at, state FROM outbox WHERE effect_id=?",
                (effect["effect_id"],),
            ).fetchone()
        self.assertEqual(created[0], T0)
        self.assertEqual(created[2], "executed")
        self.assertTrue(self.store.verify_integrity()["valid"])


class SpanAndCheckpointTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteEventStore(Path(self.temp.name) / "fleet.db")

    def tearDown(self):
        self.temp.cleanup()

    def test_keyless_span_operation_records_projection(self):
        first = span(1)
        self.assertEqual(first["span_hash"], SPAN_VECTOR_HASH)
        result = self.store.commit_transition(
            None, None, None, [{"type": "span_recorded", "span": first}],
            trace_id=TRACE_ID, created_at="2026-10-24T00:00:01Z",
        )
        self.assertEqual(sorted(result), ["event_ids"])
        with sqlite3.connect(self.store.db_path) as connection:
            row = connection.execute("SELECT * FROM trace_spans").fetchone()
        self.assertIsNotNone(row)
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_span_sequence_must_be_continuous(self):
        self.store.commit_transition(
            None, None, None, [{"type": "span_recorded", "span": span(1)}],
            trace_id=TRACE_ID, created_at="2026-10-24T00:00:01Z",
        )
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                None, None, None,
                [{"type": "span_recorded",
                  "span": span(3, prev_hash=SPAN_VECTOR_HASH, span_id=SPAN_ID_2)}],
                trace_id=TRACE_ID, created_at="2026-10-24T00:00:02Z",
            )
        self.assertEqual(raised.exception.code, "TRACE_SEQ_CONFLICT")

    def test_span_prev_hash_must_extend_chain(self):
        self.store.commit_transition(
            None, None, None, [{"type": "span_recorded", "span": span(1)}],
            trace_id=TRACE_ID, created_at="2026-10-24T00:00:01Z",
        )
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                None, None, None,
                [{"type": "span_recorded",
                  "span": span(2, prev_hash=SPAN_VECTOR_PREV, span_id=SPAN_ID_1)}],
                trace_id=TRACE_ID, created_at="2026-10-24T00:00:02Z",
            )
        self.assertEqual(raised.exception.code, "TRACE_CHAIN_INVALID")

    def test_span_requires_operation_trace_id_match(self):
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                None, None, None, [{"type": "span_recorded", "span": span(1)}],
                trace_id="3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c99",
                created_at="2026-10-24T00:00:01Z",
            )
        self.assertEqual(raised.exception.code, "EVENT_PAYLOAD_INVALID")

    def test_checkpoint_requires_span_anchor(self):
        first = span(1)
        anchored = checkpoint(last_seq=1, chain_head=first["span_hash"], prev_checkpoint_hash=EMPTY_SHA)
        # Without any span the checkpoint must be rejected.
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                None, None, None, [{"type": "checkpoint_recorded", "checkpoint": anchored}],
                trace_id=TRACE_ID, created_at="2026-10-24T00:00:01Z",
            )
        self.assertEqual(raised.exception.code, "CHECKPOINT_INVALID")
        self.store.commit_transition(
            None, None, None, [{"type": "span_recorded", "span": first}],
            trace_id=TRACE_ID, created_at="2026-10-24T00:00:01Z",
        )
        result = self.store.commit_transition(
            None, None, None, [{"type": "checkpoint_recorded", "checkpoint": anchored}],
            trace_id=TRACE_ID, created_at="2026-10-24T00:00:02Z",
        )
        self.assertEqual(sorted(result), ["event_ids"])
        # A second checkpoint must link its prev_checkpoint_hash.
        second = checkpoint(last_seq=1, chain_head=first["span_hash"],
                            prev_checkpoint_hash=EMPTY_SHA,
                            checkpoint_id="3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c13")
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                None, None, None, [{"type": "checkpoint_recorded", "checkpoint": second}],
                trace_id=TRACE_ID, created_at="2026-10-24T00:00:03Z",
            )
        self.assertEqual(raised.exception.code, "TRACE_CHAIN_INVALID")
        self.assertTrue(self.store.verify_integrity()["valid"])


class UnavailabilityAndDurabilityTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "fleet.db"

    def tearDown(self):
        self.temp.cleanup()

    def test_locked_database_maps_to_store_unavailable(self):
        store = SQLiteEventStore(self.db, busy_timeout_ms=150)
        store.commit_transition("Task", TASK_ID, 1, [created_spec(task_snapshot())], created_at=T0)
        blocker = sqlite3.connect(self.db, isolation_level=None)
        blocker.execute("BEGIN EXCLUSIVE")
        try:
            with self.assertRaises(FleetStoreError) as raised:
                store.commit_transition(
                    "Task", TASK_ID, 1,
                    [transition_spec(task_snapshot("ready"), from_state="draft",
                                     to_state="ready", version_before=1)],
                    created_at=T0,
                )
            self.assertEqual(raised.exception.code, "STORE_UNAVAILABLE")
        finally:
            blocker.execute("ROLLBACK")
            blocker.close()
        self.assertTrue(store.verify_integrity()["valid"])

    def test_events_and_audit_log_are_append_only(self):
        store = SQLiteEventStore(self.db)
        store.commit_transition("Task", TASK_ID, 1, [created_spec(task_snapshot())], created_at=T0)
        with sqlite3.connect(self.db) as connection:
            connection.execute(
                "INSERT INTO audit_log(at,actor,action,detail_json,policy_version) "
                "VALUES('2026-10-24T00:00:00Z','human','decision','{}','v1')"
            )
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE events SET type='object_changed' WHERE seq=1")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM events WHERE seq=1")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE audit_log SET action='tampered'")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM audit_log")
        self.assertTrue(store.verify_integrity()["valid"])

    def test_memory_database_is_rejected(self):
        with self.assertRaises(ValueError):
            SQLiteEventStore(":memory:")


class ReplayTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "fleet.db"
        self.store = SQLiteEventStore(self.db)
        effect, outbox = effect_bundle()
        self.store.commit_transition(
            "Task", TASK_ID, 1,
            [created_spec(task_snapshot("draft")), effect_created_spec(effect, outbox)],
            outbox_effects=[outbox], idempotency_key="K-r", request_digest="RQ-r",
            trace_id=TRACE_ID, created_at=T0,
        )
        self.store.commit_transition(
            None, None, None, [{"type": "span_recorded", "span": span(1)}],
            trace_id=TRACE_ID, created_at="2026-10-24T00:00:01Z",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_replay_is_deterministic_and_replaces_atomically(self):
        first = self.store.replay()
        second = self.store.replay()
        third = self.store.verify_integrity()
        self.assertTrue(first["replaced"])
        self.assertTrue(second["replaced"])
        self.assertFalse(third["replaced"])
        self.assertEqual(first["replay_digest"], second["replay_digest"])
        self.assertEqual(second["replay_digest"], third["replay_digest"])
        self.assertEqual(first["event_count"], 3)
        self.assertNotEqual(first["chain_head"], EMPTY_SHA)

    def test_projection_tamper_detected_and_source_untouched(self):
        before_bytes = self.db.read_bytes()
        with sqlite3.connect(self.db) as connection:
            connection.execute(
                "UPDATE objects SET version=42 WHERE object_id=?", (TASK_ID,)
            )
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "REPLAY_PROJECTION_INVALID")
        self.assertEqual(self.db.read_bytes(), before_bytes)

    def test_non_canonical_payload_json_detected(self):
        with sqlite3.connect(self.db) as connection:
            connection.execute("DROP TRIGGER events_append_only_update")
            row = connection.execute(
                "SELECT payload_json FROM events WHERE seq=1"
            ).fetchone()
            payload = json.dumps(json.loads(row[0]), indent=2)
            connection.execute(
                "UPDATE events SET payload_json=? WHERE seq=1", (payload,)
            )
        with self.assertRaises(FleetStoreError) as raised:
            self.store.verify_integrity()
        self.assertEqual(raised.exception.code, "TRACE_CHAIN_INVALID")

    def test_empty_store_replays_from_genesis(self):
        empty = Path(self.temp.name) / "empty.db"
        store = SQLiteEventStore(empty)
        report = store.replay()
        self.assertTrue(report["valid"])
        from fleet_control.event_store import EVENTS_GENESIS

        self.assertEqual(report["chain_head"], EVENTS_GENESIS)
        self.assertEqual(report["event_count"], 0)


if __name__ == "__main__":
    unittest.main()
