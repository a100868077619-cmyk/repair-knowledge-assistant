"""FLEET-S3-N02 — a candidate missing any one GateRecord must not merge
(invariant N2).

Design: fleet-s3-test-design-v0.1.md §2.2. Five parameterized sub-examples
remove exactly one of G0–G4; the §C-09 predicate ① evaluation must reject
with GATE_MISSING naming the missing gate_id, never GATE_FAILED (语义混用即
失败). Contrast leg: adding the missing record turns the predicate true.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


import tempfile
import unittest

from s3_fixture import (  # noqa: E402
    evaluate,
    predicate_world,
    drive_to_validating,
    put_all_gates,
    put_approval,
)

GATE_IDS = ("G0", "G1", "G2", "G3", "G4")


class N02GateMissingTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    def _world_with_candidate(self, *, skip=()):
        import uuid as _uuid

        world = predicate_world(Path(self.temp.name) / _uuid.uuid4().hex)
        handle = drive_to_validating(world)
        put_all_gates(world, handle["task_id"], handle["candidate"], skip=skip)
        approval_id = put_approval(world, handle["task_id"], handle["candidate"])
        return world, handle, approval_id

    def test_each_missing_gate_yields_gate_missing_with_exact_gate_id(self):
        for missing in GATE_IDS:
            with self.subTest(missing_gate=missing):
                world, handle, _ = self._world_with_candidate(skip=(missing,))
                result = evaluate(world, handle["candidate_id"])
                self.assertFalse(result["allowed"])
                self.assertEqual(result["code"], "GATE_MISSING",
                                 f"missing {missing} must be GATE_MISSING, not a semantic mix-up")
                self.assertEqual(result["detail"], {"gate_id": missing})
                error = result["error"]
                self.assertEqual(error["retryable"], False)
                self.assertEqual(error["escalate"], False)
                # 谓词纯读: no object version moved.
                self.assertEqual(
                    world.snapshot_of("MergeCandidate", handle["candidate_id"])["status"],
                    "active",
                )
                rejections = [row for row in world.merge.audit_entries()
                              if row["action"] == "evaluate_merge"]
                self.assertEqual(len(rejections), 1)
                self.assertEqual(rejections[0]["outcome"], "rejected")

    def test_contrast_restoring_the_missing_record_passes_predicate_one(self):
        for missing in GATE_IDS:
            with self.subTest(missing_gate=missing):
                world, handle, _ = self._world_with_candidate(skip=(missing,))
                from s3_fixture import put_gate

                put_gate(world, handle["task_id"], handle["candidate"], missing)
                result = evaluate(world, handle["candidate_id"])
                self.assertTrue(result["allowed"], result)
                self.assertEqual(result["code"], None)


if __name__ == "__main__":
    unittest.main()
