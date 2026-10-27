"""FLEET-S3-N18 — dependency loss is fail-closed, never degraded (N12, FI).

Design: fleet-s3-test-design-v0.1.md §2.18. Injected one at a time:
  (a) storage unavailable  → STORE_UNAVAILABLE;
  (b) policy unavailable   → POLICY_UNAVAILABLE;
  (c) executors unavailable→ EXECUTOR_UNAVAILABLE.
Each rejection is retryable(退避), carries the freeze marker, and rejects the
merge; while frozen, a real merge dispatch is refused (MERGE_FROZEN via the
inspection path); unfreezing requires a human-approved green inspection.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE), str(_HERE.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sqlite3  # noqa: E402

from fleet_control.gate_engine import GateEngineError  # noqa: E402
from fleet_control.merge_controller import MergeControllerError  # noqa: E402
from fleet_control.policy_engine import PolicyUnavailableError  # noqa: E402
from s3_fixture import (  # noqa: E402
    drive_to_validating,
    evaluate,
    predicate_world,
    put_all_gates,
    put_approval,
)


class N18DependencyFailClosedTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    def _world_with_failure(self, probe: str):
        availability = {"storage": lambda: True, "policy": lambda: True,
                        "executors": lambda: True}
        availability[probe] = lambda: False
        world = predicate_world(self.temp.name, availability=availability)
        handle = drive_to_validating(world)
        put_all_gates(world, handle["task_id"], handle["candidate"])
        put_approval(world, handle["task_id"], handle["candidate"])
        return world, handle

    def _assert_fail_closed(self, world, handle, code: str):
        result = evaluate(world, handle["candidate_id"])
        self.assertFalse(result["allowed"])
        self.assertEqual(result["code"], code)
        error = result["error"]
        self.assertEqual(error["retryable"], True, code)
        self.assertEqual(error.get("freeze"), True, code)
        rejections = [row for row in world.merge.audit_entries()
                      if row["action"] == "evaluate_merge" and row["outcome"] == "rejected"]
        self.assertTrue(rejections)

    def test_a_storage_unavailable_rejects_fail_closed(self):
        world, handle = self._world_with_failure("storage")
        self._assert_fail_closed(world, handle, "STORE_UNAVAILABLE")

    def test_b_policy_unavailable_rejects_fail_closed(self):
        world, handle = self._world_with_failure("policy")
        self._assert_fail_closed(world, handle, "POLICY_UNAVAILABLE")

    def test_c_executor_unavailable_rejects_fail_closed(self):
        world, handle = self._world_with_failure("executors")
        self._assert_fail_closed(world, handle, "EXECUTOR_UNAVAILABLE")

    def test_c2_missing_gate_executors_reject_run_gates_fail_closed(self):
        world = predicate_world(self.temp.name)
        handle = drive_to_validating(world)
        with self.assertRaises(GateEngineError) as raised:
            world.gates.run_gates(handle["task_id"], handle["candidate_id"],
                                  executors={}, at=world.at())
        error = raised.exception
        self.assertEqual(error.code, "EXECUTOR_UNAVAILABLE")
        self.assertEqual(error.retryable, True)
        self.assertTrue(error.freeze)

    def test_b2_corrupt_policy_store_raises_policy_unavailable(self):
        from fleet_control.policy_engine import PolicyEngine

        db = Path(self.temp.name) / "policy.db"
        engine = PolicyEngine(db, now_fn=None)
        # No active policy version installed: the judgment layer must fail
        # closed (POLICY_UNAVAILABLE), never fall back to a default allow.
        with self.assertRaises(PolicyUnavailableError) as raised:
            engine.evaluate("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(raised.exception.code, "POLICY_UNAVAILABLE")
        # A storage-level corruption surfaces as STORE_UNAVAILABLE, also
        # fail-closed (wrong-table drop).
        engine.install_policy([], actor="test-operator")
        with sqlite3.connect(db) as connection:
            connection.execute("DROP TABLE policy_rules")
        with self.assertRaises(PolicyUnavailableError) as raised:
            engine.evaluate("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(raised.exception.code, "STORE_UNAVAILABLE")

    def test_freeze_lifecycle_blocks_merge_until_human_unfreeze(self):
        world = predicate_world(self.temp.name)
        handle = drive_to_validating(world)
        put_all_gates(world, handle["task_id"], handle["candidate"])
        put_approval(world, handle["task_id"], handle["candidate"])
        # 巡检 red → global freeze (S1 alarm is the merge controller's own).
        world.merge.report_inspection("red", actor="control_plane", at=world.at())
        self.assertTrue(world.merge.global_frozen())
        result = evaluate(world, handle["candidate_id"])
        self.assertEqual(result["code"], "MERGE_FROZEN")
        self.assertEqual(result["error"]["retryable"], False)
        # Unfreeze needs a green inspection AND an explicit human approval.
        from fleet_control.merge_controller import MergeControllerError

        world.merge.report_inspection("green", actor="control_plane", at=world.at())
        with self.assertRaises(MergeControllerError) as still:
            world.merge.confirm_unfreeze(actor="platform_service", by="platform_service",
                                         reason="self-unfreeze attempt", at=world.at())
        self.assertIn(still.exception.code, ("PERM_CONDITION", "MERGE_FROZEN"),
                      "a non-human self-unfreeze must be refused")
        self.assertTrue(world.merge.global_frozen(),
                        "unfreeze must not have happened")
        world.merge.confirm_unfreeze(actor="human", by="human-1",
                                     reason="duty engineer concurs", at=world.at())
        self.assertFalse(world.merge.global_frozen())


if __name__ == "__main__":
    unittest.main()
