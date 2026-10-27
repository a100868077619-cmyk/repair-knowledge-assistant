"""FLEET-S3-N08 — two workers request the same workspace lease (N4, RA).

Design: fleet-s3-test-design-v0.1.md §2.8. Hard invariant assertions: at any
moment a workspace holds at most one live lease; a second issuance is refused
(PERM_RESOURCE / subcode LEASE_ALREADY_HELD — the v1.0.1 mapping note, with
the v1.2.0 subcode); the holder's generation and identity are never mutated;
generation is monotonic and never reused. The rejection is audited. The RA
leg interleaves the second request with the holder's heartbeat ≥100 rounds in
both directions with barrier synchronization (no sleep synchronization).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import tempfile
import threading
import unittest

from p2_fixture import TaskWorld, new_id  # noqa: E402
from fleet_control.lease_manager import LeaseManagerError  # noqa: E402


class N08SingleLeaseHolderTest(unittest.TestCase):
    ROUNDS = 100

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.world = TaskWorld(self.temp.name)
        self.task_id = self.world.create_task()
        self.world.to_ready(self.task_id)
        self.workspace_id = self.world.create_workspace(self.task_id)
        self.holder = new_id()
        self.world.dispatch(self.task_id, self.workspace_id, self.holder)
        self.world.start_lease(self.workspace_id, self.holder)

    def tearDown(self):
        self.temp.cleanup()

    def _live_lease(self):
        leases = [entry for entry in self.world.objects_of("Lease")
                  if entry["snapshot"]["state"] in ("issued", "active", "renewal_pending")]
        return leases[0] if leases else None

    def test_sequential_second_request_is_refused_and_state_is_untouched(self):
        snapshot_before = self._live_lease()["snapshot"]
        with self.assertRaises(LeaseManagerError) as raised:
            self.world.leases.issue(self.workspace_id, new_id(), at=self.world.at())
        error = raised.exception
        self.assertEqual(error.code, "PERM_RESOURCE")
        self.assertEqual(error.subcode, "LEASE_ALREADY_HELD")
        # The holder's state is byte-identical after the refusal (no field of
        # the lease was touched — generation/holder/state/TTL all included).
        self.assertEqual(self._live_lease()["snapshot"], snapshot_before)
        # generation 单调不复用: the workspace still holds generation 1 only.
        generations = [entry["snapshot"]["generation"] for entry in self.world.objects_of("Lease")]
        self.assertEqual(generations, [1])
        # The judgment is audited (两次判定入审计).
        self.assertTrue(self.world.leases.audit_entries())

    def test_race_second_request_vs_heartbeat_single_holder_holds_both_directions(self):
        for direction in ("issue_first", "heartbeat_first"):
            for round_index in range(self.ROUNDS):
                challenger = new_id()
                results = {}
                barrier = threading.Barrier(2, timeout=10)

                def issue():
                    barrier.wait()
                    try:
                        results["issue"] = self.world.leases.issue(
                            self.workspace_id, challenger, at=self.world.at())
                    except LeaseManagerError as exc:
                        results["issue"] = exc

                def heartbeat():
                    barrier.wait()
                    try:
                        results["heartbeat"] = self.world.leases.heartbeat(
                            self.workspace_id, self.holder, at=self.world.at())
                    except LeaseManagerError as exc:
                        results["heartbeat"] = exc

                workers = ([issue, heartbeat] if direction == "issue_first"
                           else [heartbeat, issue])
                threads = [threading.Thread(target=worker) for worker in workers]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()

                lease = self._live_lease()
                self.assertIsNotNone(lease, f"{direction} r{round_index}: holder lost the lease")
                snapshot = lease["snapshot"]
                # 不变量: 任一时刻至多一个 active 租约;持者/代次不被改变.
                self.assertEqual(snapshot["holder_session_id"], self.holder,
                                 f"{direction} r{round_index}")
                self.assertEqual(snapshot["generation"], 1,
                                 f"{direction} r{round_index}: generation mutated")
                self.assertIsInstance(results["issue"], LeaseManagerError,
                                      f"{direction} r{round_index}: second lease admitted")
                self.assertEqual(results["issue"].subcode, "LEASE_ALREADY_HELD")
                self.assertIsInstance(results["heartbeat"], dict,
                                      f"{direction} r{round_index}: holder heartbeat failed")
                # generation 单调不复用: still exactly one lease object, gen 1.
                generations = [entry["snapshot"]["generation"]
                               for entry in self.world.objects_of("Lease")]
                self.assertEqual(generations, [1], f"{direction} r{round_index}")


if __name__ == "__main__":
    unittest.main()
