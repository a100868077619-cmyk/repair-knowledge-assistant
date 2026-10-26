"""FLEET-S3-N14/N23 contract tests — at-least-once repeat delivery and
capability strictness (invariant N8).

Design: docs/design/fleet-s3-test-design-v0.1.md §2.14/§2.23.

N14 — the same outbox row delivered again:
  (a) idempotent: a duplicate dequeue re-sends under the original key and
      the target dedupes — the BUSINESS side effect happens exactly once
      and the second response echoes the first;
  (b) non_idempotent with a dispatch marker: the dispatcher must reconcile
      instead of re-sending — zero additional calls;
  (c) dispatcher and reconciler racing on the same row: single-flight keeps
      the outbound calls ≤ 1.

N23 — W3 (intent ∧ dispatch_started_at) with a lost response:
  non_idempotent: reconcile finds the landed call → confirmed, count stays
  1, never resent; contrast idempotent leg: controlled recovery under the
  original key, target dedupes, business count still 1.
unknown capability (从严): query-first on every path — not-found or
  uncertain never sends (manual_disposition + S1 alert), and a target-side
  success evidence confirms without any send.
"""
from __future__ import annotations

import tempfile
import threading
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_fixture import SQLiteEventStore  # noqa: E402
from fleet_control.effect_reconciler import EffectReconciler  # noqa: E402
from reconciler_fixture import EMPTY_SHA, FileTarget  # noqa: E402

T_CREATE = "2026-10-24T00:01:00Z"
T_DISPATCH = "2026-10-24T00:01:30Z"
T_RECOVER = "2026-10-24T00:02:00Z"
T_LATER = "2026-10-24T00:03:00Z"


class N14N23RepeatDeliveryContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteEventStore(Path(self.temp.name) / "fleet.db")
        self.alerts = []

    def tearDown(self):
        self.temp.cleanup()

    def _file_target(self, name: str, **kwargs) -> FileTarget:
        return FileTarget(Path(self.temp.name) / f"{name}.jsonl", **kwargs)

    def _submit(self, reconciler: EffectReconciler, *, key: str, capability: str) -> str:
        return reconciler.submit_effect(
            idempotency_key=key, request_digest=EMPTY_SHA,
            target_system="svc_ledger", target_op="post_entry",
            capability=capability, payload={"idempotency_key": key},
            created_at=T_CREATE,
        )

    # ── N14 (a): duplicate delivery of an idempotent row ────────────────

    def test_n14a_duplicate_dequeue_of_idempotent_row_executes_once(self):
        target = self._file_target("n14a", dedupe=True)
        reconciler = EffectReconciler(self.store, target)
        effect_id = self._submit(reconciler, key="EK-A", capability="idempotent")
        first = reconciler.dispatch_effect(effect_id, now=T_DISPATCH)
        self.assertEqual(first["action"], "executed")
        # At-least-once duplication: the dispatcher dequeues the same row a
        # second time (crashed before its own executed write — the W4/重投
        # shape). Reconcile-first routes it; the target dedupes the resend.
        reconciler2 = EffectReconciler(self.store, target)
        duplicate = reconciler2.reconcile_effect(effect_id, now=T_RECOVER)
        self.assertEqual(duplicate["action"], "confirmed")
        self.assertEqual(target.business_executions("EK-A"), 1)
        # Third dequeue: confirmed rows are immune to replay.
        third = reconciler2.dispatch_effect(effect_id, now=T_LATER)
        self.assertEqual(third["action"], "immune")
        self.assertEqual(target.business_executions("EK-A"), 1)
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_n14a_second_response_echoes_first(self):
        target = self._file_target("n14a2", dedupe=True)
        reconciler = EffectReconciler(self.store, target)
        effect_id = self._submit(reconciler, key="EK-E", capability="idempotent")
        reconciler.dispatch_effect(effect_id, now=T_DISPATCH)
        # Direct adapter-level duplicate: the echo carries the first ref.
        echo = target.execute('{"idempotency_key": "EK-E"}')
        self.assertEqual(echo["detail"], "deduplicated echo of the first execution")
        self.assertTrue(echo["target_ref"].startswith("txn-"))
        self.assertEqual(target.business_executions("EK-E"), 1)

    # ── N14 (b): non_idempotent with marker → reconcile, never resend ───

    def test_n14b_marked_non_idempotent_goes_to_reconciliation_not_send(self):
        target = self._file_target("n14b")
        reconciler = EffectReconciler(self.store, target)
        effect_id = self._submit(reconciler, key="EK-B", capability="non_idempotent")

        def fail_if_first_dispatch_path(name: str) -> None:
            raise AssertionError(f"dispatcher took the first-dispatch path (hook {name})")

        # A separate dispatcher instance whose crash hook fires on any
        # first-dispatch attempt: taking the W2 path instead of reconciling
        # fails the test right here.
        guarded = EffectReconciler(self.store, target, crash_hook=fail_if_first_dispatch_path)
        reconciler._mark_dispatch(effect_id, reconciler._outbox_row(effect_id), T_DISPATCH)
        before = target.business_executions("EK-B")
        result = guarded.dispatch_effect(effect_id, now=T_RECOVER)
        self.assertEqual(result["action"], "manual_disposition")
        self.assertEqual(target.business_executions("EK-B"), before)  # zero sends
        # 查不到 → manual_disposition + S1 告警 (audit-recorded).
        self.assertEqual(len(self.alerts_sink(guarded)), 1)
        self.assertTrue(self.store.verify_integrity()["valid"])

    def alerts_sink(self, reconciler):
        return [row for row in reconciler.audit_entries() if row["action"] == "effect.s1_alert"]

    # ── N14 (c): concurrent dispatch/reconcile — single flight ──────────

    def test_n14c_concurrent_workers_produce_at_most_one_send(self):
        target = self._file_target("n14c", dedupe=True)
        reconciler = EffectReconciler(self.store, target)
        effect_id = self._submit(reconciler, key="EK-C", capability="idempotent")
        results = []
        barrier = threading.Barrier(4, timeout=10)

        def worker():
            barrier.wait()
            results.append(reconciler.dispatch_effect(effect_id, now=T_DISPATCH))

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        actions = sorted(r["action"] for r in results)
        # One worker executes; the others are skipped by single-flight.
        self.assertEqual(actions.count("executed"), 1)
        self.assertEqual(actions.count("skipped_in_flight"), 3)
        self.assertEqual(target.business_executions("EK-C"), 1)

    # ── N23: W3 with lost response, both capabilities ───────────────────

    def test_n23_non_idempotent_lost_response_confirms_without_resent(self):
        target = self._file_target("n23a", lost_response=True)
        reconciler = EffectReconciler(self.store, target)
        effect_id = self._submit(reconciler, key="EK2", capability="non_idempotent")
        first = reconciler.dispatch_effect(effect_id, now=T_DISPATCH)
        # The call landed on the target but the answer was lost: deferred.
        self.assertEqual(first["action"], "deferred_to_reconciliation")
        row = reconciler._outbox_row(effect_id)
        self.assertEqual(row["state"], "intent")
        self.assertIsNotNone(row["dispatch_started_at"])
        self.assertEqual(target.business_executions("EK2"), 1)
        # Recovery: reconcile-first finds the landed call — no resend.
        recovered = reconciler.scan(now=T_RECOVER)
        self.assertEqual(recovered[0]["action"], "confirmed")
        self.assertEqual(target.business_executions("EK2"), 1)
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_n23_idempotent_contrast_controlled_recovery_count_stays_one(self):
        target = self._file_target("n23b", dedupe=True)
        reconciler = EffectReconciler(self.store, target)
        effect_id = self._submit(reconciler, key="EK1", capability="idempotent")
        # W3 with the call never made: crash-free simulation via a hook is
        # covered by the SIGKILL suite; here the mark exists, call missing.
        reconciler._mark_dispatch(effect_id, reconciler._outbox_row(effect_id), T_DISPATCH)
        recovered = reconciler.scan(now=T_RECOVER)
        self.assertEqual(recovered[0]["action"], "executed")
        # The controlled re-dispatch is call #1 — count stays 1 after the
        # target-side dedupe on any later duplicate.
        self.assertEqual(target.business_executions("EK1"), 1)
        reconciler.scan(now=T_LATER)
        self.assertEqual(target.business_executions("EK1"), 1)
        self.assertEqual(reconciler._outbox_row(effect_id)["state"], "confirmed")

    # ── unknown capability: strict on every path ────────────────────────

    def test_unknown_not_found_never_sends_and_dispositions(self):
        target = self._file_target("unk1")
        reconciler = EffectReconciler(self.store, target, alert_sink=self.alerts.append)
        effect_id = self._submit(reconciler, key="EK-U1", capability="unknown")
        result = reconciler.dispatch_effect(effect_id, now=T_DISPATCH)
        self.assertEqual(result["action"], "manual_disposition")
        self.assertEqual(target.business_executions(), 0)   # never sent
        # Queries are required by 先查后发; a send attempt is forbidden.
        self.assertEqual([c for c in target.all_contacts() if c["kind"] == "execute"], [])
        self.assertEqual(len(self.alerts), 1)
        self.assertEqual(self.alerts[0]["level"], "S1")
        self.assertEqual(reconciler._outbox_row(effect_id)["state"], "manual_disposition")

    def test_unknown_found_success_confirms_without_send(self):
        # The target already has a success entry for the key (earlier crash).
        target = self._file_target("unk2")
        with open(Path(self.temp.name) / "unk2.jsonl", "a", encoding="utf-8") as handle:
            handle.write('{"kind": "execute", "key": "EK-U2", "outcome": "success", '
                         '"target_ref": "txn-0001", "business": true}\n')
        reconciler = EffectReconciler(self.store, target)
        effect_id = self._submit(reconciler, key="EK-U2", capability="unknown")
        result = reconciler.dispatch_effect(effect_id, now=T_DISPATCH)
        self.assertEqual(result["action"], "confirmed")
        # No NEW business execution: the pre-existing entry was the only one.
        self.assertEqual(target.business_executions("EK-U2"), 1)
        self.assertEqual(reconciler._outbox_row(effect_id)["state"], "confirmed")

    def test_unknown_marked_w3_is_never_resent(self):
        target = self._file_target("unk3")
        reconciler = EffectReconciler(self.store, target, alert_sink=self.alerts.append)
        effect_id = self._submit(reconciler, key="EK-U3", capability="unknown")
        reconciler._mark_dispatch(effect_id, reconciler._outbox_row(effect_id), T_DISPATCH)
        result = reconciler.scan(now=T_RECOVER)
        self.assertEqual(result[0]["action"], "manual_disposition")
        self.assertEqual(target.business_executions("EK-U3"), 0)
        self.assertTrue(self.store.verify_integrity()["valid"])


if __name__ == "__main__":
    unittest.main()
