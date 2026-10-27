"""FLEET-S3-N05 — stale evidence after base/queue-predecessor drift (N3).

Design: fleet-s3-test-design-v0.1.md §2.5 (UT legs; the rebuild race deepens
in N20). (a) base advance → rebuild marks the old candidate stale and
invalidates its bound GateRecords BEFORE the new candidate exists; evaluating
the old candidate must reject CANDIDATE_STALE. (b) referencing invalidated
records in a later evaluation must reject GATE_STALE_RECORD (RC9 L213–214).
Invalidation flows through legal object_changed events only (append-only).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import tempfile
import unittest

from s3_fixture import (  # noqa: E402
    BASE_COMMIT,
    PR_HEAD,
    evaluate,
    predicate_world,
    drive_to_validating,
    put_all_gates,
    put_approval,
)


class N05CandidateDriftTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    def _queued(self):
        import uuid as _uuid

        world = predicate_world(Path(self.temp.name) / _uuid.uuid4().hex)
        handle = drive_to_validating(world)
        put_all_gates(world, handle["task_id"], handle["candidate"])
        put_approval(world, handle["task_id"], handle["candidate"])
        return world, handle

    def test_a_base_advance_invalidates_old_candidate_and_its_records(self):
        world, handle = self._queued()
        old_id = handle["candidate_id"]
        gate_ids = {entry["object_id"] for entry in world.objects_of("GateRecord")}

        rebuilt = world.merge.build_candidate(
            handle["task_id"], base_sha="9" * 40, pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[], at=world.at(),
        )
        self.assertEqual(rebuilt["replaced"], [old_id])
        # The old candidate is stale before the new one is created (§4.5).
        self.assertEqual(world.snapshot_of("MergeCandidate", old_id)["status"], "stale")
        from s3_fixture import _object_version

        self.assertEqual(_object_version(world, "MergeCandidate", old_id), 2)
        self.assertEqual(world.merge.current_candidate()["object_id"], rebuilt["candidate_id"])
        # Every bound GateRecord was invalidated by a legal object_changed.
        for record_id in gate_ids:
            snapshot = world.snapshot_of("GateRecord", record_id)
            self.assertIsNotNone(snapshot["invalidated_at"], record_id)
            self.assertIn("rebuilt", snapshot["invalidation_reason"])
            self.assertEqual(_object_version(world, "GateRecord", record_id), 2)

        result = evaluate(world, old_id)
        self.assertFalse(result["allowed"])
        self.assertEqual(result["code"], "CANDIDATE_STALE")
        self.assertEqual(result["error"]["retryable"], False)

    def test_b_evaluating_after_record_invalidation_is_gate_stale_record(self):
        world, handle = self._queued()
        # A §4.5 drift that invalidates the ACTIVE candidate's records without
        # rebuilding it (policy drift): the records are now dead evidence.
        world.gates.invalidate_for_drift(
            drift="policy_version_change", old_policy_version="fleet.policy.v1.0.1",
            at=world.at(), reason="policy drifted; bound evidence is stale (test §4.5 row)",
        )
        result = evaluate(world, handle["candidate_id"])
        self.assertFalse(result["allowed"])
        self.assertEqual(result["code"], "GATE_STALE_RECORD")
        self.assertEqual(result["detail"]["gate_id"], "G0")
        self.assertIsNotNone(result["detail"]["invalidation_reason"])

    def test_c_concurrent_rebuild_and_evaluation_keeps_queue_and_code_discipline(self):
        import threading

        verdicts = []
        for round_index in range(40):
            world, handle = self._queued()
            barrier = threading.Barrier(2, timeout=10)

            def rebuild():
                barrier.wait()
                world.merge.build_candidate(
                    handle["task_id"], base_sha="9" * 40, pr_head_sha=PR_HEAD,
                    queue_predecessor_shas=[], at=world.at(),
                )

            def probe():
                barrier.wait()
                verdicts.append(evaluate(world, handle["candidate_id"])["code"])

            threads = [threading.Thread(target=rebuild), threading.Thread(target=probe)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            # Queue integrity after every round: exactly one active candidate.
            actives = [entry["object_id"] for entry in world.objects_of("MergeCandidate")
                       if entry["snapshot"]["status"] == "active"]
            self.assertEqual(len(actives), 1, f"round {round_index}: queue torn")
        # Layering note (design §2.5 ②: the RA leg "deepens in N20(b)"): a
        # pure predicate verdict of `allowed` on a still-valid read snapshot
        # is not an admission — enforcement is judged at the merge layer by
        # N20 (test_n20_expiry_rebuild_race), which asserts the stale
        # candidate is never merged. Here the race must keep the queue
        # intact and every rejection well-formed.
        allowed_codes = {"CANDIDATE_MISMATCH", "CANDIDATE_STALE", "GATE_STALE_RECORD"}
        rejections = {code for code in verdicts if code is not None}
        self.assertTrue(rejections <= allowed_codes, rejections)


if __name__ == "__main__":
    unittest.main()
