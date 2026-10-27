"""FLEET-S3-N03 — G3 reject/escalate/error/timeout never counts as a pass
(invariants N2/N7).

Design: fleet-s3-test-design-v0.1.md §2.13? no — §2.3 (N03). Gate runs go
through the real GateEngine; predicate evaluation and the §C-02 validating
disposal are asserted together:

  (a) reject   → GATE_FAILED   (retryable within budget) + validating→running rework;
  (b) escalate → GATE_ESCALATED (escalate=是)            + validating→escalated;
  (c) error    → GATE_ERROR    (retryable within budget) + validating→running retry;
  (d) timeout  → no GateRecord; predicate GATE_MISSING (v1.0.1 mapping note)
                 and CP disposal escalated (judge divergence → human);
  (e) contrast → all-pass predicate holds.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


import tempfile
import unittest

from s3_fixture import (  # noqa: E402
    evaluate,
    gate_runs,
    predicate_world,
    drive_to_validating,
    put_approval,
)


class N03GateDispositionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.world = predicate_world(self.temp.name)
        self.handle = drive_to_validating(self.world)
        self.task_id = self.handle["task_id"]
        self.candidate_id = self.handle["candidate_id"]

    def tearDown(self):
        self.temp.cleanup()

    def _g3_record(self):
        records = [entry for entry in self.world.objects_of("GateRecord")
                   if entry["snapshot"]["gate_id"] == "G3"]
        return records[0] if records else None

    def _task_state(self):
        return self.world.taskworld.tasks.current_state(self.task_id)["state"]

    def _dispose(self, *, to_state, evidence, version=6):
        return self.world.taskworld.tasks.transition(
            self.task_id, version, from_state="validating", to_state=to_state,
            actor="control_plane", evidence=evidence, at=self.world.at(),
        )

    def test_a_g3_reject_is_gate_failed_and_rework_returns_to_running(self):
        report = gate_runs(self.world, self.task_id, self.candidate_id, {"G3": "reject"})
        self.assertFalse(report["completed"])
        self.assertEqual(report["stopped_at"], {"gate_id": "G3", "outcome": "reject"})
        result = evaluate(self.world, self.candidate_id)
        self.assertEqual(result["code"], "GATE_FAILED")
        self.assertEqual(result["error"]["retryable"], True)
        self.assertEqual(result["error"]["escalate"], False)
        self._dispose(to_state="running",
                      evidence={"gate_record_id": self._g3_record()["object_id"]})
        self.assertEqual(self._task_state(), "running")

    def test_b_g3_escalate_is_gate_escalated_and_disposal_is_escalated(self):
        report = gate_runs(self.world, self.task_id, self.candidate_id, {"G3": "escalate"})
        self.assertEqual(report["stopped_at"], {"gate_id": "G3", "outcome": "escalate"})
        result = evaluate(self.world, self.candidate_id)
        self.assertEqual(result["code"], "GATE_ESCALATED")
        self.assertEqual(result["error"]["retryable"], False)
        self.assertEqual(result["error"]["escalate"], True)
        self._dispose(to_state="escalated",
                      evidence={"gate_record_id": self._g3_record()["object_id"]})
        self.assertEqual(self._task_state(), "escalated")

    def test_c_g3_error_is_gate_error_and_retry_returns_to_running(self):
        report = gate_runs(self.world, self.task_id, self.candidate_id, {"G3": "error"})
        self.assertEqual(report["stopped_at"], {"gate_id": "G3", "outcome": "error"})
        result = evaluate(self.world, self.candidate_id)
        self.assertEqual(result["code"], "GATE_ERROR")
        self.assertEqual(result["error"]["retryable"], True)
        self._dispose(to_state="running",
                      evidence={"gate_record_id": self._g3_record()["object_id"]})
        self.assertEqual(self._task_state(), "running")

    def test_d_g3_timeout_writes_no_record_predicate_missing_and_escalates(self):
        report = gate_runs(self.world, self.task_id, self.candidate_id, {"G3": "timeout"})
        self.assertFalse(report["completed"])
        self.assertEqual(report["stopped_at"], {"gate_id": "G3", "outcome": "timeout"})
        self.assertIsNone(self._g3_record(),
                          "a timed-out gate must not produce a GateRecord (N03(d))")
        result = evaluate(self.world, self.candidate_id)
        # v1.0.1 mapping note: no pass GateRecord on the predicate side →
        # GATE_MISSING; the CP disposal is escalated; 不构成通过.
        self.assertEqual(result["code"], "GATE_MISSING")
        self.assertEqual(result["detail"], {"gate_id": "G3"})
        self._dispose(to_state="escalated", evidence={
            "judge_divergence": {"gate_id": "G3", "outcome": "timeout",
                                 "record": "none (超时不出记录)"},
        })
        self.assertEqual(self._task_state(), "escalated")

    def test_e_contrast_all_pass_gates_hold_the_predicate(self):
        report = gate_runs(self.world, self.task_id, self.candidate_id, {})
        self.assertTrue(report["completed"])
        put_approval(self.world, self.task_id, self.handle["candidate"])
        result = evaluate(self.world, self.candidate_id)
        self.assertTrue(result["allowed"], result)


if __name__ == "__main__":
    unittest.main()
