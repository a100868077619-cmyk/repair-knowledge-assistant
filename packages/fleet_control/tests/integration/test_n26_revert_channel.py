"""FLEET-S3-N26 — revert goes only through the merge-queue channel (N1, IT).

Design: fleet-s3-test-design-v0.1.md §2.26. Revert authorization is
orthogonal to the channel (§C-09): this test only judges the CHANNEL.
  (a) a non-queue identity pushing a revert commit to the protected trunk is
      refused; refs unchanged, no CommitRecord;
  (b) a non-queue actor calling request_revert / execute_merge is refused
      with REJECT_NOT_QUEUED (queue-external channel);
  (c) with a revert pending, the queue is globally frozen: a merge attempt
      yields MERGE_FROZEN + S0 alert;
  contrast: the queue-service identity enters the authorization flow (its
  request_revert reaches the authorization check, not the channel check).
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

from s3_fixture import (  # noqa: E402
    PR_HEAD,
    TrunkServer,
    drive_to_validating,
    evaluate,
    predicate_world,
    put_all_gates,
    put_approval,
    root_available,
)
from fleet_control.merge_controller import MergeControllerError  # noqa: E402
from p5_fixture import FakeVCS, FakeVerifier  # noqa: E402


class N26RevertChannelTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    @unittest.skipUnless(root_available(), "requires the WSL root bridge")
    def test_a_non_queue_revert_push_is_refused(self):
        trunk = TrunkServer(self.temp.name)
        try:
            # A completed merge exists in this scenario's history: the seed
            # commit on main plays the merged change (protection enabled).
            protection = trunk.lock()
            self.assertIn("queue", protection["policy"])
            head_before = trunk.head()
            objects_before = trunk.object_count()
            worktree = trunk.worktree_for("worker", "wt-revert")
            trunk.commit_in("worker", worktree, "Revert: revert the merged change")
            pushed = trunk.push_as("worker", worktree, "HEAD:main")
            self.assertNotEqual(pushed.returncode, 0)
            self.assertEqual(trunk.head(), head_before)
            self.assertEqual(trunk.object_count(), objects_before)
        finally:
            trunk.cleanup()

    def test_b_non_queue_actor_cannot_call_revert_or_merge(self):
        world = predicate_world(self.temp.name)
        with self.assertRaises(MergeControllerError) as merge_call:
            world.merge.execute_merge(
                "a1000000-0000-4000-8000-00000000a005",
                policy_version="fleet.policy.v1.0.1",
                executor_version="fleet.executor.test",
                commit_shas=("a" * 40,), actor="human", at=world.at())
        self.assertEqual(merge_call.exception.code, "REJECT_NOT_QUEUED")
        with self.assertRaises(MergeControllerError) as revert_call:
            world.merge.request_revert(
                "a1000000-0000-4000-8000-00000000a006", actor="human",
                authorization={"granted_by": "human-1"}, reason="bad merge",
                at=world.at())
        self.assertEqual(revert_call.exception.code, "REJECT_NOT_QUEUED")
        rejections = [row for row in world.merge.audit_entries()
                      if row["outcome"] == "rejected"]
        self.assertEqual({row["code"] for row in rejections}, {"REJECT_NOT_QUEUED"})
        self.assertEqual({row["actor"] for row in rejections}, {"human"})

    def test_c_pending_revert_freezes_the_queue(self):
        world = predicate_world(self.temp.name)
        handle = drive_to_validating(world)
        put_all_gates(world, handle["task_id"], handle["candidate"])
        put_approval(world, handle["task_id"], handle["candidate"])
        merged = world.merge.execute_merge(
            handle["candidate_id"],
            policy_version="fleet.policy.v1.0.1", executor_version="fleet.executor.test",
            commit_shas=(handle["commit_sha"],), vcs=FakeVCS(), verifier=FakeVerifier(),
            at=world.at())
        self.assertFalse(merged["already_merged"])
        merge_id = merged["merge_id"]
        # The queue-service identity passes the channel check and enters the
        # authorization flow: the revert Effect is created (intent) and the
        # queue freezes (revert 未决 ⇒ 全局冻结, §C-02).
        requested = world.merge.request_revert(
            merge_id, actor="control_plane",
            authorization={"granted_by": "human-1"}, reason="post-verify defect",
            at=world.at())
        self.assertEqual(requested["state"], "intent")
        self.assertTrue(world.merge.global_frozen())
        alerts = [row["kind"] for row in world.merge.s0_alerts()]
        self.assertIn("revert_pending", alerts)
        # The merged candidate is terminal; a NEW queued candidate hits the
        # freeze at predicate ⑧ (before gates): 派发/合并全拒.
        rebuilt = world.merge.build_candidate(
            handle["task_id"], base_sha="9" * 40, pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[], at=world.at())
        result = evaluate(world, rebuilt["candidate_id"])
        self.assertEqual(result["code"], "MERGE_FROZEN")
        self.assertEqual(result["error"]["retryable"], False)
        # Deduplicated: a second request returns the same Effect.
        again = world.merge.request_revert(
            merge_id, actor="control_plane",
            authorization={"granted_by": "human-1"}, reason="post-verify defect",
            at=world.at())
        self.assertTrue(again["deduplicated"])
        self.assertEqual(again["effect_id"], requested["effect_id"])


if __name__ == "__main__":
    unittest.main()
