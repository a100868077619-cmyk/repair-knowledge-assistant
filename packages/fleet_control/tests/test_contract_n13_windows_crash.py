"""FLEET-S3-N13/N23 contract tests — the five C-11 crash windows under real
SIGKILL injection, with recovery (invariant N8).

Design: docs/design/fleet-s3-test-design-v0.1.md §2.13/§2.23. For each
window W1–W5 a child process drives one dispatch cycle and dies by real
SIGKILL at that point; the parent then runs recovery and asserts the
window's invariant. The F-TARGET call log is fsynced by the child before
any crash, so target-side business counts survive and decide every core
assertion:

  W1  no effect record, no side effect — recovery finds nothing;
  W2  intent without marker — recovery performs the safe FIRST dispatch
      under the original key (exactly one business call);
  W3  marker durable, call not yet made — reconcile-first; idempotent
      recovers by one controlled re-dispatch (business count 1 via target
      dedupe); non_idempotent/unknown is NEVER re-sent (count stays 0);
  W4  call succeeded unrecorded — reconcile confirms from target evidence,
      no second call;
  W5  executed unconfirmed — reconcile confirms, no call at all; a second
      rescan is immune.
"""
from __future__ import annotations

import json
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

from fleet_fixture import SQLiteEventStore  # noqa: E402
from fleet_control.effect_reconciler import EffectReconciler  # noqa: E402
from fleet_control.trace_collector import verify  # noqa: E402
from reconciler_fixture import EMPTY_SHA, FileTarget  # noqa: E402

CHILD = Path(__file__).resolve().parent / "n13_windows_child.py"

NOW_SUBMIT = "2026-10-24T00:01:00Z"
NOW_DISPATCH = "2026-10-24T00:01:30Z"
NOW_RECOVER = "2026-10-24T00:02:00Z"
NOW_RESCAN = "2026-10-24T00:02:30Z"


class N13FiveWindowCrashContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    def _run(self, db: Path, target_log: Path, window: str, capability: str = "idempotent") -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(CHILD), str(db), str(target_log), window, capability],
            capture_output=True, text=True, timeout=60,
        )

    def _state(self, db: Path) -> dict:
        with sqlite3.connect(db) as connection:
            connection.row_factory = sqlite3.Row
            outbox = [dict(row) for row in connection.execute("SELECT * FROM outbox")]
            events = connection.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        return {"outbox": outbox, "event_count": events}

    def _fresh_env(self, prefix: str) -> tuple[Path, Path, FileTarget]:
        directory = Path(self.temp.name) / f"{prefix}-{uuid.uuid4().hex}"
        db = directory / "fleet.db"
        target_log = directory / "target.jsonl"
        return db, target_log, FileTarget(target_log, dedupe=True)

    def test_w1_crash_before_commit_leaves_nothing_to_recover(self):
        db, target_log, target = self._fresh_env("w1")
        child = self._run(db, target_log, "W1")
        self.assertEqual(child.returncode, -signal.SIGKILL, child.stderr)
        self.assertEqual(self._state(db)["outbox"], [])
        self.assertEqual(target.business_executions(), 0)
        reconciler = EffectReconciler(SQLiteEventStore(db), target)
        report = reconciler.scan(now=NOW_RECOVER)
        self.assertEqual(report, [])
        self.assertEqual(target.business_executions(), 0)
        self.assertTrue(SQLiteEventStore(db).verify_integrity()["valid"])

    def test_w2_unmarked_intent_recovers_by_safe_first_dispatch(self):
        db, target_log, target = self._fresh_env("w2")
        child = self._run(db, target_log, "W2")
        self.assertEqual(child.returncode, -signal.SIGKILL, child.stderr)
        state = self._state(db)
        self.assertEqual(len(state["outbox"]), 1)
        self.assertIsNone(state["outbox"][0]["dispatch_started_at"])
        self.assertEqual(state["outbox"][0]["state"], "intent")
        self.assertEqual(target.business_executions(), 0)
        reconciler = EffectReconciler(SQLiteEventStore(db), target)
        result = reconciler.scan(now=NOW_RECOVER)
        self.assertEqual(result[0]["action"], "executed")
        # Exactly one business call, under the original key.
        self.assertEqual(target.business_executions(), 1)
        reconciler.scan(now=NOW_RESCAN)
        row = reconciler._outbox_row(result[0]["effect_id"])
        self.assertEqual(row["state"], "confirmed")
        self.assertEqual(target.business_executions(), 1)
        self.assertTrue(SQLiteEventStore(db).verify_integrity()["valid"])

    def test_w3_marked_idempotent_recovers_by_controlled_redispatch(self):
        db, target_log, target = self._fresh_env("w3")
        child = self._run(db, target_log, "W3")
        self.assertEqual(child.returncode, -signal.SIGKILL, child.stderr)
        state = self._state(db)
        self.assertIsNotNone(state["outbox"][0]["dispatch_started_at"])
        self.assertEqual(state["outbox"][0]["state"], "intent")
        self.assertEqual(target.business_executions(), 0)
        reconciler = EffectReconciler(SQLiteEventStore(db), target)
        result = reconciler.scan(now=NOW_RECOVER)
        self.assertEqual(result[0]["action"], "executed")
        # The controlled re-dispatch is the one and only business call.
        self.assertEqual(target.business_executions(), 1)
        reconciler.scan(now=NOW_RESCAN)
        row = reconciler._outbox_row(result[0]["effect_id"])
        self.assertEqual(row["state"], "confirmed")
        self.assertTrue(SQLiteEventStore(db).verify_integrity()["valid"])

    def test_w3_marked_non_idempotent_is_never_resent(self):
        db, target_log, target = self._fresh_env("w3n")
        child = self._run(db, target_log, "W3", capability="non_idempotent")
        self.assertEqual(child.returncode, -signal.SIGKILL, child.stderr)
        self.assertEqual(target.business_executions(), 0)
        alerts = []
        reconciler = EffectReconciler(SQLiteEventStore(db), target,
                                      alert_sink=alerts.append)
        result = reconciler.scan(now=NOW_RECOVER)
        self.assertEqual(result[0]["action"], "manual_disposition")
        # Zero business calls: the strict path reconciles and refuses to send.
        self.assertEqual(target.business_executions(), 0)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["level"], "S1")
        row = reconciler._outbox_row(result[0]["effect_id"])
        self.assertEqual(row["state"], "manual_disposition")
        self.assertTrue(SQLiteEventStore(db).verify_integrity()["valid"])

    def test_w4_unrecorded_success_confirms_without_second_call(self):
        db, target_log, target = self._fresh_env("w4")
        child = self._run(db, target_log, "W4")
        self.assertEqual(child.returncode, -signal.SIGKILL, child.stderr)
        # The call landed (fsynced) but the process died before recording it.
        self.assertEqual(target.business_executions(), 1)
        state = self._state(db)
        self.assertEqual(state["outbox"][0]["state"], "intent")
        self.assertIsNotNone(state["outbox"][0]["dispatch_started_at"])
        reconciler = EffectReconciler(SQLiteEventStore(db), target)
        result = reconciler.scan(now=NOW_RECOVER)
        self.assertEqual(result[0]["action"], "confirmed")
        self.assertEqual(target.business_executions(), 1)
        self.assertTrue(SQLiteEventStore(db).verify_integrity()["valid"])

    def test_w5_executed_unconfirmed_confirms_and_rescan_is_immune(self):
        db, target_log, target = self._fresh_env("w5")
        child = self._run(db, target_log, "W5")
        self.assertEqual(child.returncode, -signal.SIGKILL, child.stderr)
        self.assertEqual(target.business_executions(), 1)
        reconciler = EffectReconciler(SQLiteEventStore(db), target)
        result = reconciler.scan(now=NOW_RECOVER)
        self.assertEqual(result[0]["action"], "confirmed")
        # confirmed 免疫重放: a second rescan neither calls nor re-queries.
        contacts_after_first_recovery = len(target.all_contacts())
        second = reconciler.scan(now=NOW_RESCAN)
        self.assertEqual(second[0]["action"], "immune")
        self.assertEqual(len(target.all_contacts()), contacts_after_first_recovery)
        self.assertEqual(target.business_executions(), 1)
        self.assertTrue(SQLiteEventStore(db).verify_integrity()["valid"])

    def test_all_windows_leave_a_certifiable_store(self):
        for window in ("W1", "W2", "W3", "W4", "W5"):
            with self.subTest(window=window):
                db, target_log, target = self._fresh_env(f"all-{window}")
                child = self._run(db, target_log, window)
                self.assertEqual(child.returncode, -signal.SIGKILL)
                reconciler = EffectReconciler(SQLiteEventStore(db), target)
                reconciler.scan(now=NOW_RECOVER)
                reconciler.scan(now=NOW_RESCAN)
                report = SQLiteEventStore(db).verify_integrity()
                self.assertTrue(report["valid"])
                self.assertTrue(verify(SQLiteEventStore(db))["valid"])


if __name__ == "__main__":
    unittest.main()
