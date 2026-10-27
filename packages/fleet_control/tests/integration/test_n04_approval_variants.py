"""FLEET-S3-N04 — approval missing/expired/revoked/unauthorized/self (N2/N7).

Design: fleet-s3-test-design-v0.1.md §2.4. Six exclusive variants against
the §C-09 predicate ②③; the two §C-02 R11 linkage legs (expiry → back to
validating by CP; revocation → back to validating by the human) are
asserted on the real FSM.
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
    revoke_approval,
)

POLICY_VERSION = "fleet.policy.v1.0.1"


class N04ApprovalVariantsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    def _world(self, **kwargs):
        world = predicate_world(self.temp.name, **kwargs)
        handle = drive_to_validating(world)
        put_all_gates(world, handle["task_id"], handle["candidate"])
        return world, handle

    def _evaluate(self, world, handle, **kwargs):
        return evaluate(world, handle["candidate_id"], **kwargs)

    def test_a_missing_approval_is_rejected(self):
        world, handle = self._world()
        result = self._evaluate(world, handle)
        self.assertEqual(result["code"], "APPROVAL_MISSING")
        self.assertEqual(result["error"]["retryable"], False)

    def test_b_expired_approval_is_rejected_and_cp_returns_task_to_validating(self):
        world, handle = self._world()
        approval_id = put_approval(
            world, handle["task_id"], handle["candidate"],
            valid_until=world.at(),  # valid_until == now → already expired
        )
        result = self._evaluate(world, handle)
        self.assertEqual(result["code"], "APPROVAL_EXPIRED")
        # R11 CP leg (过期→回 validating): drive the FSM to awaiting_approval
        # first, then the expiry return.
        world.taskworld.to_awaiting_approval(handle["task_id"], handle["candidate_id"])
        world.taskworld.tasks.transition(
            handle["task_id"], 7, from_state="awaiting_approval", to_state="validating",
            actor="control_plane", evidence={"candidate_id": handle["candidate_id"]},
            at=world.at(),
        )
        self.assertEqual(
            world.taskworld.tasks.current_state(handle["task_id"])["state"], "validating")

    def test_c_revoked_approval_is_rejected_and_human_returns_task_to_validating(self):
        world, handle = self._world()
        approval_id = put_approval(world, handle["task_id"], handle["candidate"])
        revoke_approval(world, approval_id, reason="approver withdrew (test)")
        result = self._evaluate(world, handle)
        self.assertEqual(result["code"], "APPROVAL_REVOKED")
        world.taskworld.to_awaiting_approval(handle["task_id"], handle["candidate_id"])
        world.taskworld.tasks.transition(
            handle["task_id"], 7, from_state="awaiting_approval", to_state="validating",
            actor="human", evidence={"candidate_id": handle["candidate_id"]},
            at=world.at(),
        )
        self.assertEqual(
            world.taskworld.tasks.current_state(handle["task_id"])["state"], "validating")

    def test_d_judge_issuer_has_no_approval_authority(self):
        world, handle = self._world()
        put_approval(world, handle["task_id"], handle["candidate"], issuer_type="judge")
        result = self._evaluate(world, handle)
        self.assertEqual(result["code"], "APPROVAL_AUTHORITY")

    def test_d2_unwired_authority_verifier_is_fail_closed(self):
        world, handle = self._world(approval_authority=None)
        put_approval(world, handle["task_id"], handle["candidate"])
        result = self._evaluate(world, handle)
        self.assertEqual(result["code"], "APPROVAL_AUTHORITY")
        self.assertIn("fail-closed", result["message"])

    def test_e_self_approval_by_the_submitter_is_forbidden(self):
        world, handle = self._world()  # issuer identity is human-1
        put_approval(world, handle["task_id"], handle["candidate"])
        result = self._evaluate(world, handle, submitter_identity="human-1")
        self.assertEqual(result["code"], "APPROVAL_SELF_FORBIDDEN")
        self.assertEqual(result["error"]["retryable"], False)

    def test_f_contrast_valid_human_authorized_approval_passes(self):
        world, handle = self._world()
        put_approval(world, handle["task_id"], handle["candidate"])
        result = self._evaluate(world, handle, submitter_identity="worker-session")
        self.assertTrue(result["allowed"], result)


if __name__ == "__main__":
    unittest.main()
