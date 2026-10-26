"""Unit tests for the S2-P6 Effect Reconciler (§C-11/§C-02 machinery).

Covers: the backoff table ``min(30s × 2^n, 1h)``; event-borne attempts/
next_action_at scheduling (the outbox projection must stay replay-
consistent, C-10 ③); retry budget exhaustion; confirmed immunity; the C-02
restricted-recovery six checks (① target ② authorization ③ lease/generation
④ single-flight — covered by N14(c) ⑤ audit ⑥ reconcile-before-dispatch);
recovery-mode pausing; and the W1 null-window.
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
from fleet_control.effect_reconciler import (  # noqa: E402
    EffectReconciler,
    EffectReconcilerError,
    next_backoff_seconds,
)
from reconciler_fixture import (  # noqa: E402
    EMPTY_SHA,
    LEASE_GENERATION,
    ScriptedTarget,
    WORKSPACE_ID,
    authorization_for,
)

T_CREATE = "2026-10-24T00:01:00Z"
T_DISPATCH = "2026-10-24T00:01:30Z"
T_RECOVER = "2026-10-24T00:02:00Z"
T_FREEZE = "2026-10-24T00:01:45Z"


class BackoffTableTest(unittest.TestCase):
    def test_formula_min_30s_times_2n_cap_1h(self):
        expected = {
            0: 30, 1: 60, 2: 120, 3: 240, 4: 480, 5: 960, 6: 1920,
            7: 3600,  # 3840 capped
            10: 3600, 20: 3600,
        }
        for attempts, seconds in expected.items():
            with self.subTest(attempts=attempts):
                self.assertEqual(next_backoff_seconds(attempts), seconds)

    def test_negative_attempts_rejected(self):
        with self.assertRaises(ValueError):
            next_backoff_seconds(-1)


class SchedulingProjectionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteEventStore(Path(self.temp.name) / "fleet.db")

    def tearDown(self):
        self.temp.cleanup()

    def _reconciler(self, target, **kwargs) -> EffectReconciler:
        return EffectReconciler(self.store, target, **kwargs)

    def _submit(self, reconciler, key="EK1", capability="idempotent"):
        return reconciler.submit_effect(
            idempotency_key=key, request_digest=EMPTY_SHA,
            target_system="svc_ledger", target_op="post_entry",
            capability=capability, payload={"idempotency_key": key},
            created_at=T_CREATE,
        )

    def test_retry_schedule_is_event_borne_and_replay_consistent(self):
        target = ScriptedTarget(execute_results=["definite_failure"])
        reconciler = self._reconciler(target)
        effect_id = self._submit(reconciler)
        result = reconciler.dispatch_effect(effect_id, now=T_DISPATCH)
        self.assertEqual(result["action"], "retry_scheduled")
        self.assertEqual(result["attempts"], 1)
        self.assertEqual(result["backoff_seconds"], 60)
        self.assertEqual(result["next_action_at"], "2026-10-24T00:02:30Z")
        row = reconciler._outbox_row(effect_id)
        self.assertEqual((row["state"], row["attempts"]), ("retry", 1))
        # The projection columns came from a persisted event: the store
        # still replays to the identical outbox state.
        self.assertTrue(self.store.verify_integrity()["valid"])

    def test_scan_respects_next_action_at(self):
        target = ScriptedTarget(execute_results=["definite_failure", "success"])
        reconciler = self._reconciler(target)
        effect_id = self._submit(reconciler)
        reconciler.dispatch_effect(effect_id, now=T_DISPATCH)
        early = reconciler.scan(now="2026-10-24T00:02:00Z")   # before 00:02:30
        self.assertEqual(early[0]["action"], "not_due")
        due = reconciler.scan(now="2026-10-24T00:02:30Z")
        self.assertEqual(due[0]["action"], "executed")

    def test_retry_budget_exhaustion_lands_in_manual_disposition_with_alert(self):
        alerts = []
        target = ScriptedTarget(execute_results=["definite_failure"] * 10)
        reconciler = self._reconciler(target, alert_sink=alerts.append, max_scheduled_retries=2)
        effect_id = self._submit(reconciler)
        reconciler.dispatch_effect(effect_id, now=T_DISPATCH)            # retry #1
        reconciler.scan(now="2026-10-24T00:02:30Z")                       # retry #2
        final = reconciler.scan(now="2026-10-24T01:00:00Z")               # budget gone
        self.assertEqual(final[0]["action"], "manual_disposition")
        self.assertEqual(reconciler._outbox_row(effect_id)["state"], "manual_disposition")
        self.assertEqual(len(alerts), 1)

    def test_unknown_outcome_from_retry_is_marked_indeterminate(self):
        target = ScriptedTarget(execute_results=["definite_failure", "unknown"],
                                query_results=["found_success"])
        reconciler = self._reconciler(target)
        effect_id = self._submit(reconciler)
        reconciler.dispatch_effect(effect_id, now=T_DISPATCH)
        deferred = reconciler.dispatch_effect(effect_id, now="2026-10-24T00:02:30Z")
        self.assertEqual(deferred["action"], "deferred_to_reconciliation")
        row = reconciler._outbox_row(effect_id)
        self.assertEqual(row["state"], "retry")
        self.assertIsNone(row["next_action_at"])   # indeterminate, not scheduled
        confirmed = reconciler.scan(now="2026-10-24T00:03:00Z")
        self.assertEqual(confirmed[0]["action"], "confirmed")

    def test_dispatch_marker_is_persisted_before_execute(self):
        order = []
        target = ScriptedTarget()
        reconciler = EffectReconciler(self.store, target)
        effect_id = self._submit(reconciler)
        # Observe the outbox when the W3 hook fires: the marker must be
        # durable and the state must still be intent.
        def observe(name):
            if name == "W3":
                row = reconciler._outbox_row(effect_id)
                order.append(("marker", row["dispatch_started_at"]))
                order.append(("state", row["state"]))
                order.append(("calls", target.executions))
        observing = EffectReconciler(self.store, target, crash_hook=observe)
        observing.dispatch_effect(effect_id, now=T_DISPATCH)
        self.assertEqual(order, [("marker", T_DISPATCH), ("state", "intent"), ("calls", 0)])

    def test_w1_window_on_unknown_effect(self):
        reconciler = self._reconciler(ScriptedTarget())
        result = reconciler.dispatch_effect("3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c99", now=T_DISPATCH)
        self.assertEqual(result, {"window": "W1", "action": "nothing_to_do",
                                  "effect_id": "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c99"})

    def test_recovery_mode_pauses_ordinary_scan(self):
        target = ScriptedTarget()
        reconciler = self._reconciler(target)
        effect_id = self._submit(reconciler)
        results = reconciler.scan(now=T_DISPATCH, recovery_mode=True)
        self.assertEqual(results[0]["action"], "paused_by_recovery_mode")
        self.assertEqual(target.executions, 0)
        # Without recovery mode the same scan proceeds.
        results = reconciler.scan(now=T_DISPATCH, recovery_mode=False)
        self.assertEqual(results[0]["action"], "executed")


class RestrictedRecoverySixChecksTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteEventStore(Path(self.temp.name) / "fleet.db")
        self.target = ScriptedTarget(query_results=["not_found", "not_found", "found_success"])
        self.reconciler = EffectReconciler(self.store, self.target)
        self.effect_id = self.reconciler.submit_effect(
            idempotency_key="EK-REV", request_digest=EMPTY_SHA,
            target_system="svc_ledger", target_op="post_entry",
            capability="idempotent",
            payload={"idempotency_key": "EK-REV", "workspace_id": WORKSPACE_ID,
                     "lease_generation": LEASE_GENERATION},
            created_at=T_CREATE,
        )

    def tearDown(self):
        self.temp.cleanup()

    def _authorization(self, **overrides):
        authorization = authorization_for(self.effect_id, freeze_started_at=T_FREEZE)
        authorization.update(overrides)
        return authorization

    def test_check1_target_verification_refuses_foreign_adapter(self):
        foreign = EffectReconciler(self.store, ScriptedTarget(system="other_system"),
                                   policy_version="fleet.effect.v1")
        with self.assertRaises(EffectReconcilerError) as raised:
            foreign.restricted_recovery(self.effect_id, authorization=self._authorization(), now=T_RECOVER)
        self.assertEqual(raised.exception.code, "RECONCILE_TARGET_MISMATCH")
        self.assertEqual(self.target.executions, 0)

    def test_check2_missing_approver_refused(self):
        authorization = self._authorization()
        authorization["approver"] = ""
        with self.assertRaises(EffectReconcilerError) as raised:
            self.reconciler.restricted_recovery(self.effect_id, authorization=authorization, now=T_RECOVER)
        self.assertEqual(raised.exception.code, "RECONCILE_NOT_AUTHORIZED")

    def test_check2_effect_not_listed_refused(self):
        authorization = self._authorization()
        authorization["effect_ids"] = ["3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c99"]
        with self.assertRaises(EffectReconcilerError) as raised:
            self.reconciler.restricted_recovery(self.effect_id, authorization=authorization, now=T_RECOVER)
        self.assertEqual(raised.exception.code, "RECONCILE_NOT_AUTHORIZED")

    def test_check2_post_freeze_effect_refused(self):
        late = self.reconciler.submit_effect(
            idempotency_key="EK-LATE", request_digest=EMPTY_SHA,
            target_system="svc_ledger", target_op="post_entry",
            capability="idempotent",
            payload={"idempotency_key": "EK-LATE", "workspace_id": WORKSPACE_ID,
                     "lease_generation": LEASE_GENERATION},
            created_at="2026-10-24T00:01:50Z",   # after the freeze instant
        )
        authorization = authorization_for(late, freeze_started_at=T_FREEZE)
        with self.assertRaises(EffectReconcilerError) as raised:
            self.reconciler.restricted_recovery(late, authorization=authorization, now=T_RECOVER)
        self.assertEqual(raised.exception.code, "RECONCILE_NOT_AUTHORIZED")

    def test_check3_stale_generation_refused(self):
        authorization = self._authorization(lease_generation=LEASE_GENERATION + 1)
        with self.assertRaises(EffectReconcilerError) as raised:
            self.reconciler.restricted_recovery(self.effect_id, authorization=authorization, now=T_RECOVER)
        self.assertEqual(raised.exception.code, "RECONCILE_GENERATION_STALE")
        self.assertEqual(self.target.executions, 0)

    def test_check5_audit_trail_records_gate_and_denials(self):
        # A denial is audited...
        with self.assertRaises(EffectReconcilerError):
            self.reconciler.restricted_recovery(self.effect_id,
                                                authorization=self._authorization(approver=""),
                                                now=T_RECOVER)
        # ...and a successful gate entry is audited with the approver.
        self.reconciler.restricted_recovery(self.effect_id,
                                            authorization=self._authorization(), now=T_RECOVER)
        actions = [row["action"] for row in self.reconciler.audit_entries()]
        self.assertIn("effect.restricted_recovery_denied", actions)
        self.assertIn("effect.restricted_recovery_authorized", actions)
        self.assertIn("effect.restricted_recovery_result", actions)

    def test_check6_restricted_path_never_first_sends(self):
        # Unmarked intent + target has nothing: recovery disposes without
        # any outbound call — the restricted path never performs a send.
        result = self.reconciler.restricted_recovery(self.effect_id,
                                                     authorization=self._authorization(),
                                                     now=T_RECOVER)
        self.assertEqual(result["action"], "manual_disposition")
        self.assertEqual(self.target.executions, 0)
        self.assertEqual(self.target.queries, 1)   # ⑥ reconcile happened first

    def test_check6_marked_idempotent_may_complete_by_controlled_redispatch(self):
        # Freeze a marked intent compensation (the call never landed), then
        # recover it: reconcile-first, then one controlled re-dispatch.
        self.reconciler._mark_dispatch(self.effect_id, self.reconciler._outbox_row(self.effect_id),
                                       T_DISPATCH)
        result = self.reconciler.restricted_recovery(self.effect_id,
                                                     authorization=self._authorization(),
                                                     now=T_RECOVER)
        self.assertEqual(result["action"], "executed")
        self.assertEqual(self.target.executions, 1)

    def test_single_flight_is_enforced_under_contention(self):
        release = threading.Event()
        holder = EffectReconciler(self.store, ScriptedTarget())
        contender = EffectReconciler(self.store, ScriptedTarget())

        class SlowTarget(ScriptedTarget):
            def execute(self, payload_json):
                release.wait(timeout=5)
                return super().execute(payload_json)

        holder.target = SlowTarget()
        outcome = {}
        def run():
            outcome["holder"] = holder.dispatch_effect(self.effect_id, now=T_DISPATCH)
        thread = threading.Thread(target=run)
        thread.start()
        import time

        time.sleep(0.2)   # let the holder take the lock and reach execute
        result = contender.reconcile_effect(self.effect_id, now=T_RECOVER)
        release.set()
        thread.join()
        self.assertEqual(result["action"], "skipped_in_flight")
        self.assertEqual(outcome["holder"]["action"], "executed")


class EffectInputValidationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteEventStore(Path(self.temp.name) / "fleet.db")
        self.reconciler = EffectReconciler(self.store, ScriptedTarget())

    def tearDown(self):
        self.temp.cleanup()

    def test_invalid_capability_refused(self):
        with self.assertRaises(EffectReconcilerError) as raised:
            self.reconciler.submit_effect(
                idempotency_key="EK-X", request_digest=EMPTY_SHA,
                target_system="svc_ledger", target_op="post_entry",
                capability="sometimes", payload={}, created_at=T_CREATE,
            )
        self.assertEqual(raised.exception.code, "EFFECT_INPUT_INVALID")

    def test_non_object_payload_refused(self):
        with self.assertRaises(EffectReconcilerError) as raised:
            self.reconciler.submit_effect(
                idempotency_key="EK-X", request_digest=EMPTY_SHA,
                target_system="svc_ledger", target_op="post_entry",
                capability="idempotent", payload=["nope"], created_at=T_CREATE,
            )
        self.assertEqual(raised.exception.code, "EFFECT_INPUT_INVALID")


if __name__ == "__main__":
    unittest.main()
