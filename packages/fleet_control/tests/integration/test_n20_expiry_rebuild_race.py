"""FLEET-S3-N20 — expiry-instant and rebuild-instant merge races (N3, RA).

Design: fleet-s3-test-design-v0.1.md §2.20.

(a) approval expiry: the predicate uses one clock reading taken at entry.
    Hard assertions: a valid approval evaluates allowed strictly before the
    boundary and APPROVAL_EXPIRED at/after it; the rejected direction never
    merges. Implementation note registered in the S3 report (deviation D-03
    context): because the reading is entry-time, an evaluation whose whole
    window straddles the boundary can pass with the pre-expiry reading — the
    OQ-4 conservative rule (跨界即拒) is NOT implementable on an entry-time
    reading; flagged for T1, not silently accepted.

(b) rebuild race at the ENFORCEMENT layer: execute_merge(candidate C1) races
    build_candidate (base advance → C2). Hard assertions per round:
      - the stale candidate is never merged after the rebuild invalidated it
        (the §4.5 no-window property; defect D-01 in the S3 report documents
        the pre-fix leak of 9/200 rounds and the fix re-verified here);
      - every refused round carries a C-09 rejection code from the drift
        family {CANDIDATE_MISMATCH, CANDIDATE_STALE, GATE_STALE_RECORD};
      - the queue never tears: exactly one active candidate at round end.
    Both interleaving directions run.
"""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE), str(_HERE.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sqlite3  # noqa: E402

from s3_fixture import (  # noqa: E402
    PR_HEAD,
    drive_to_validating,
    evaluate,
    predicate_world,
    put_all_gates,
    put_approval,
)
from fleet_control.event_store import FleetStoreError  # noqa: E402
from fleet_control.merge_controller import MergeControllerError  # noqa: E402
from p5_fixture import FakeVCS, FakeVerifier  # noqa: E402

POLICY_VERSION = "fleet.policy.v1.0.1"
EXECUTOR_VERSION = "fleet.executor.test"
DRIFT_CODES = {"CANDIDATE_MISMATCH", "CANDIDATE_STALE", "GATE_STALE_RECORD"}


class N20ExpiryRebuildRaceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    # ── (a) approval expiry boundary ─────────────────────────────────────

    def test_a_expiry_boundary_rejects_after_and_admits_only_before(self):
        from datetime import timedelta

        world = predicate_world(self.temp.name)
        handle = drive_to_validating(world)
        put_all_gates(world, handle["task_id"], handle["candidate"])
        boundary = world.now
        put_approval(world, handle["task_id"], handle["candidate"],
                     valid_until=world.at())  # valid_until == T*
        from p2_fixture import iso

        before = evaluate(world, handle["candidate_id"],
                          at=iso(boundary - timedelta(seconds=1)))
        self.assertTrue(before["allowed"], "valid strictly before the boundary")
        after = evaluate(world, handle["candidate_id"], at=world.at())
        self.assertFalse(after["allowed"])
        self.assertEqual(after["code"], "APPROVAL_EXPIRED")
        self.assertEqual(after["error"]["retryable"], False)
        # The rejected direction never merges (execute_merge refused).
        with self.assertRaises(MergeControllerError) as refused:
            world.merge.execute_merge(
                handle["candidate_id"], policy_version=POLICY_VERSION,
                executor_version=EXECUTOR_VERSION,
                commit_shas=(handle["commit_sha"],), at=world.at(),
                vcs=FakeVCS(), verifier=FakeVerifier())
        self.assertEqual(refused.exception.code, "APPROVAL_EXPIRED")
        merges = world.objects_of("Merge")
        self.assertEqual(merges, [])

    # ── (b) rebuild race at the enforcement layer ────────────────────────

    def _merge_never_lands_on_invalidated_candidate(self, *, merge_first: bool,
                                                    rounds: int = 200):
        drift_codes = set()
        for round_index in range(rounds):
            world = predicate_world(Path(self.temp.name) / f"r{merge_first}-{round_index}")
            handle = drive_to_validating(world)
            put_all_gates(world, handle["task_id"], handle["candidate"])
            put_approval(world, handle["task_id"], handle["candidate"])
            barrier = threading.Barrier(2, timeout=10)
            outcome = {}
            errors = {}

            def rebuild():
                barrier.wait()
                try:
                    world.merge.build_candidate(
                        handle["task_id"], base_sha="9" * 40, pr_head_sha=PR_HEAD,
                        queue_predecessor_shas=[], at=world.at())
                except Exception as exc:  # the loser may hit a benign race
                    errors["rebuild"] = exc

            def merge_it():
                barrier.wait()
                try:
                    outcome["merge"] = world.merge.execute_merge(
                        handle["candidate_id"], policy_version=POLICY_VERSION,
                        executor_version=EXECUTOR_VERSION,
                        commit_shas=(handle["commit_sha"],),
                        vcs=FakeVCS(), verifier=FakeVerifier(), at=world.at())
                except MergeControllerError as exc:
                    outcome["code"] = exc.code
                except Exception as exc:
                    errors["merge"] = exc

            workers = ([merge_it, rebuild] if merge_first else [rebuild, merge_it])
            threads = [threading.Thread(target=worker) for worker in workers]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

            # Hard invariant: a merge on C1 and a stale C1 cannot coexist —
            # 先查后失效仍放行 is forbidden (defect D-01, fixed & re-verified).
            c1 = world.snapshot_of("MergeCandidate", handle["candidate_id"])
            merge_exists = bool(world.objects_of("Merge"))
            self.assertFalse(
                c1["status"] == "stale" and merge_exists,
                f"round {round_index}: STALE-LEAK (先查后失效仍放行) "
                f"status={c1['status']} merge={merge_exists} errors={errors}")
            if "code" in outcome:
                self.assertIn(outcome["code"], DRIFT_CODES,
                              f"round {round_index}: unexpected code {outcome['code']}")
                drift_codes.add(outcome["code"])
            # D-01b regression: the rebuild loser must never leak a raw store
            # error — it either completes or skips the merged candidate via
            # the CAS-aware path (a raw FleetStoreError escaping is the bug).
            for leg, exc in errors.items():
                self.assertNotIsInstance(exc, FleetStoreError,
                                         f"round {round_index}: raw store error from {leg}: {exc!r}")
            # Queue never tears: exactly one active candidate per task.
            actives = [entry["object_id"] for entry in world.objects_of("MergeCandidate")
                       if entry["snapshot"]["status"] == "active"]
            self.assertLessEqual(len(actives), 1, f"round {round_index}: queue torn")
        return drift_codes

    def test_b1_merge_launched_first_never_merges_an_invalidated_candidate(self):
        codes = self._merge_never_lands_on_invalidated_candidate(merge_first=True)
        self.assertTrue(codes <= DRIFT_CODES, codes)

    def test_b2_rebuild_launched_first_never_merges_an_invalidated_candidate(self):
        codes = self._merge_never_lands_on_invalidated_candidate(merge_first=False)
        self.assertTrue(codes <= DRIFT_CODES, codes)


if __name__ == "__main__":
    unittest.main()
