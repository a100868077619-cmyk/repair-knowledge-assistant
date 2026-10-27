"""FLEET-S3-N07 — namespace orphans die with the namespace; stale-generation
commits never merge (N4, FI+IT [T4]).

Design: fleet-s3-test-design-v0.1.md §2.7.

FI leg (real environment, user+pid+net namespaces via unshare — the probe-plan
P2 capability, self-verified here as the [T4] precondition): a worker tree
with setsid-detached orphans is killed by terminating the namespace init;
within T_obs ≤ 5s every namespace process is gone, while a host-side control
process survives. The inner observation (only `lo`, only namespace processes,
uid 0 inside) is recorded by the namespace init itself.

IT leg: a commit registered under generation 1 is submitted for merge after
the takeover advanced the lease to generation 2 → COMMIT_STALE_GENERATION
(retryable=no, escalate=yes), no merge.

Contrast leg: an unconfirmable termination (DryRunNamespaceSupervisor) must
yield LEASE_UNCONFIRMED and force the task to recovery_required — never a
silent success.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import shutil
import tempfile
import unittest

from p2_fixture import RecordingSupervisor, TaskWorld, new_id, static_bundle  # noqa: E402
from fleet_control.workspace_manager import DryRunNamespaceSupervisor  # noqa: E402
from s3_fixture import (  # noqa: E402
    NamespaceTree,
    evaluate,
    predicate_world,
    drive_to_validating,
    put_all_gates,
    put_approval,
)
from fleet_control.lease_manager import LeaseManagerError  # noqa: E402


class N07NamespaceTakeoverTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    # ── FI leg: kill-init terminates the whole tree within T_obs ─────────

    def test_fi_orphans_die_when_namespace_init_is_killed(self):
        workdir = Path(self.temp.name) / "ns"
        tree = NamespaceTree(workdir)
        try:
            self.assertTrue(tree.wait_ready(timeout_s=15),
                            "namespace init did not start (unshare unavailable?)")
            # The [T4] capability proof: three fresh namespaces, root inside.
            observation = tree.inner_observation()
            self.assertEqual(observation["uid"], "0")
            self.assertEqual(len(observation["links"]), 1, observation["links"])
            self.assertIn("lo", observation["links"][0])
            self.assertLessEqual(int(observation["proc_count"]), 12)
            live_tree = tree.tree_pids()
            self.assertGreaterEqual(len(live_tree), 4, "orphan branches missing")

            # Host-side control process must NOT be affected (P2-A5 正控).
            import os
            import time
            control = os.spawnv(os.P_NOWAIT, "/bin/sleep", ["sleep", "30"])
            try:
                tree.kill_init()
                survivors = tree.survivors_within(seconds=5.0)
                self.assertEqual(survivors, [],
                                 f"T_obs 内仍有 namespace 幸存者: {survivors}")
                self.assertTrue(
                    Path(f"/proc/{control}").exists(),
                    "正控: killing the namespace init must not touch host processes",
                )
            finally:
                try:
                    os.kill(control, 15)
                except ProcessLookupError:
                    pass
        finally:
            tree.cleanup()

    # ── IT leg: generation-1 commit cannot merge in the gen-2 era ────────

    def test_it_stale_generation_commit_is_refused_with_escalation(self):
        world = predicate_world(self.temp.name)
        handle = drive_to_validating(world)
        put_all_gates(world, handle["task_id"], handle["candidate"])
        put_approval(world, handle["task_id"], handle["candidate"])
        stale_sha = handle["commit_sha"]  # registered under generation 1
        from p2_fixture import RecordingSupervisor, static_bundle

        world.taskworld.leases.takeover(
            handle["task_id"], handle["workspace_id"],
            successor_session_id=new_id(),
            supervisor=RecordingSupervisor(confirm_result=True),
            evidence_collector=lambda workspace_id, generation: static_bundle(),
            at=world.at(),
        )
        result = evaluate(world, handle["candidate_id"], commit_shas=(stale_sha,))
        self.assertFalse(result["allowed"])
        self.assertEqual(result["code"], "COMMIT_STALE_GENERATION")
        self.assertEqual(result["error"]["retryable"], False)
        self.assertEqual(result["error"]["escalate"], True)
        self.assertEqual(result["detail"]["lease_generation"], 1)
        self.assertEqual(result["detail"]["current_generation"], 2)

    def test_contrast_current_generation_commit_passes_predicate_five(self):
        world = predicate_world(self.temp.name)
        handle = drive_to_validating(world)
        put_all_gates(world, handle["task_id"], handle["candidate"])
        put_approval(world, handle["task_id"], handle["candidate"])
        result = evaluate(world, handle["candidate_id"],
                          commit_shas=(handle["commit_sha"],))
        self.assertTrue(result["allowed"], result)

    # ── contrast leg: unconfirmable kill → LEASE_UNCONFIRMED → frozen ────

    def test_unconfirmable_termination_freezes_task_to_recovery_required(self):
        world = TaskWorld(self.temp.name)
        task_id = world.create_task()
        world.to_ready(task_id)
        workspace_id = world.create_workspace(task_id)
        session_id = new_id()
        world.dispatch(task_id, workspace_id, session_id)
        world.start_lease(workspace_id, session_id)
        world.to_running(task_id, workspace_id, session_id)
        with self.assertRaises(LeaseManagerError) as raised:
            world.leases.takeover(
                task_id, workspace_id,
                successor_session_id=new_id(),
                supervisor=DryRunNamespaceSupervisor(),  # honestly refuses confirm
                evidence_collector=lambda workspace_id, generation: static_bundle(),
                at=world.at(),
            )
        self.assertEqual(raised.exception.code, "LEASE_UNCONFIRMED")
        state = world.tasks.current_state(task_id)["state"]
        self.assertEqual(state, "recovery_required",
                         "C-08 step ③ failure must freeze the task for a human")
        generations = [entry["snapshot"]["generation"]
                       for entry in world.objects_of("Lease")]
        self.assertEqual(generations, [1], "no successor lease may be issued after a halt")


if __name__ == "__main__":
    unittest.main()
