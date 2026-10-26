"""FLEET-S3-N12 contract tests — commit_transition crash injection (invariant N7).

Design: docs/design/fleet-s3-test-design-v0.1.md §2.12. For each injection
point I1–I6 a child process executes OP-X (keyed transition v4→v5 plus a
1:1 effect_created) and dies by real SIGKILL at that point. The parent then
runs the three design reactions: (r1) four-projection state check, (r2)
replay() consistency against the no-injection baseline, (r3) resubmission of
(K_X, RQ_X) — fresh success for I1–I5, deduplicated recovery for I6.
"""
from __future__ import annotations

import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_fixture import (  # noqa: E402
    TASK_ID,
    SQLiteEventStore,
    build_task_chain,
    submit_operation_specs,
)

CHILD = Path(__file__).resolve().parent / "n12_crash_child.py"
INJECTION_POINTS = ("I1", "I2", "I3", "I4", "I5", "I6")


class N12CrashInjectionContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        baseline = Path(self.temp.name) / "baseline.db"
        store = SQLiteEventStore(baseline)
        build_task_chain(store, upto_version=4, created_at="2026-10-24T00:00:00Z")
        self.baseline = baseline
        self.baseline_dump = self._store_on_copy(baseline).dump_projections()
        self.baseline_report = self._store_on_copy(baseline).verify_integrity()

    def tearDown(self):
        self.temp.cleanup()

    def _store_on_copy(self, source: Path) -> SQLiteEventStore:
        work = Path(self.temp.name) / f"work-{uuid.uuid4().hex}.db"
        shutil.copy2(source, work)
        for suffix in ("-wal", "-shm"):
            extra = Path(str(source) + suffix)
            if extra.exists():
                shutil.copy2(extra, str(work) + suffix)
        return SQLiteEventStore(work)

    def _four_projection_state(self, db: Path) -> dict:
        with sqlite3.connect(db) as connection:
            connection.row_factory = sqlite3.Row
            return {
                "objects": [dict(row) for row in connection.execute("SELECT * FROM objects")],
                "events": [dict(row) for row in connection.execute("SELECT * FROM events")],
                "idempotency": [dict(row) for row in connection.execute("SELECT * FROM idempotency")],
                "outbox": [dict(row) for row in connection.execute("SELECT * FROM outbox")],
            }

    def _run_child(self, db: Path, point: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(CHILD), str(db), point],
            capture_output=True, text=True, timeout=60,
        )

    def _resubmit(self, store: SQLiteEventStore):
        specs, _effect, outbox = submit_operation_specs(task_version=4)
        return store.commit_transition(
            "Task", TASK_ID, 4, specs,
            idempotency_key="K_X", request_digest="RQ_X",
            outbox_effects=[outbox],
            created_at="2026-10-24T00:01:00Z",
        )

    def test_i1_to_i5_rollback_to_baseline_with_replay_and_fresh_resubmit(self):
        for point in INJECTION_POINTS[:5]:
            with self.subTest(point=point):
                store = self._store_on_copy(self.baseline)
                child = self._run_child(store.db_path, point)
                self.assertEqual(child.returncode, -signal.SIGKILL, child.stderr)
                self.assertNotIn("COMMITTED", child.stdout)
                # (r1) four projections identical to the pre-operation state.
                self.assertEqual(self._four_projection_state(Path(store.db_path))["events"],
                                 self._four_projection_state(self.baseline)["events"])
                self.assertEqual(store.dump_projections(), self.baseline_dump)
                # (r2) replay certifies and matches the no-injection baseline
                # digest byte-for-byte (same event lineage).
                report = store.replay()
                self.assertTrue(report["valid"])
                self.assertEqual(report["replay_digest"], self.baseline_report["replay_digest"])
                # (r3) resubmission succeeds as a fresh operation.
                result = self._resubmit(store)
                self.assertEqual(result["new_version"], 5)
                self.assertEqual(len(result["event_ids"]), 2)
                final = store.verify_integrity()
                self.assertTrue(final["valid"])
                self.assertEqual(final["event_count"], 6)

    def test_i6_commit_survives_and_resubmit_is_deduplicated(self):
        store = self._store_on_copy(self.baseline)
        child = self._run_child(store.db_path, "I6")
        self.assertEqual(child.returncode, -signal.SIGKILL, child.stderr)
        # The SIGKILL lands after COMMIT but before the child could print its
        # result — that is exactly the I6 window ("COMMIT 后、返回前").
        self.assertNotIn("COMMITTED", child.stdout)
        # (r1) committed effects are present: Task v5, one outbox row, K_X row.
        state = self._four_projection_state(Path(store.db_path))
        self.assertEqual(len(state["events"]), 6)
        self.assertEqual(len(state["outbox"]), 1)
        self.assertEqual([row["version"] for row in state["objects"] if row["object_id"] == TASK_ID], [5])
        self.assertEqual(sorted(row["idempotency_key"] for row in state["idempotency"]),
                         ["K_X", "chain-g1"])
        # (r2) replay closes on the committed history.
        report = store.replay()
        self.assertTrue(report["valid"])
        self.assertEqual(report["event_count"], 6)
        # (r3) resubmission is idempotent recovery, not a second effect.
        result = self._resubmit(store)
        self.assertTrue(result["deduplicated"])
        self.assertEqual(result["result"]["new_version"], 5)
        final = store.verify_integrity()
        self.assertTrue(final["valid"])
        self.assertEqual(final["event_count"], 6)
        self.assertEqual(len(self._four_projection_state(Path(store.db_path))["outbox"]), 1)

    def test_all_points_leave_no_orphan_events(self):
        for point in INJECTION_POINTS:
            with self.subTest(point=point):
                store = self._store_on_copy(self.baseline)
                self._run_child(store.db_path, point)
                report = store.verify_integrity()
                # Chain validity plus exact row-count parity: I1–I5 roll back
                # to the 4-event baseline, I6 keeps the committed 6 events.
                expected = 6 if point == "I6" else 4
                self.assertTrue(report["valid"])
                self.assertEqual(report["event_count"], expected)


if __name__ == "__main__":
    unittest.main()
