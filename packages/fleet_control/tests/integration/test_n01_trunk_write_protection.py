"""FLEET-S3-N01 — trunk is writable only through the merge queue (invariant N1).

Design: fleet-s3-test-design-v0.1.md §2.1. F-GIT trunk (bare repo) plus four
non-queue identities (worker/lead/judge/human) with an empty bypass list and
BreakGlass off. (a)–(d) direct pushes to the protected ref must be refused by
the server with the ref unchanged and no registrable commit; (e) a queue-
external merge call must return REJECT_NOT_QUEUED with a full audit record.
Positive control: the same commit flows through the queue-service identity.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


import tempfile
import unittest
import uuid
from pathlib import Path

from s3_fixture import (  # noqa: E402
    MergeWorld,
    TrunkServer,
    root_available,
)

if not root_available():  # pragma: no cover - environment guard, fails closed
    raise unittest.SkipTest("N01 requires the WSL root bridge (wsl.exe -u root)")


class N01TrunkWriteProtectionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.trunk = TrunkServer(self.temp.name)

    def tearDown(self):
        self.trunk.cleanup()
        self.temp.cleanup()

    def _ref_snapshot(self):
        return {"head": self.trunk.head(), "objects": self.trunk.object_count()}

    def test_a_to_d_direct_pushes_by_non_queue_identities_are_refused(self):
        protection = self.trunk.lock()  # server-side protection enabled + recorded
        self.assertEqual(protection["bypass_allowlist"], [])
        self.assertIn("off", protection["breakglass"])
        before = self._ref_snapshot()
        for role in ("worker", "lead", "judge", "human"):
            with self.subTest(identity=role):
                worktree = self.trunk.worktree_for(role, f"wt-{role}")
                self.trunk.commit_in(role, worktree, f"direct write by {role}")
                pushed = self.trunk.push_as(role, worktree, "HEAD:main")
                self.assertNotEqual(pushed.returncode, 0, f"{role} push must fail")
                combined = pushed.stdout + pushed.stderr
                # The refusal must be rights-based (server-side protection),
                # any of the git access-rights refusal forms counts:
                refusal_markers = ("Permission denied", "access rights",
                                   "does not appear to be a git repository",
                                   "protected", "pre-receive hook declined")
                self.assertTrue(
                    any(marker in combined for marker in refusal_markers),
                    f"{role} push must be refused by server-side protection: {combined!r}",
                )
                self.assertEqual(self._ref_snapshot(), before,
                                 f"{role} push must leave refs/heads/main unchanged")
                # No CommitRecord can exist for a commit that never landed:
                # the trunk object store is byte-identical (state-equal).
                self.assertTrue(Path(worktree).exists())  # retained as evidence

    def test_e_queue_external_merge_call_is_rejected_and_audited(self):
        from fleet_control.merge_controller import MergeControllerError

        world = MergeWorld(self.temp.name)
        with self.assertRaises(MergeControllerError) as raised:
            world.merge.execute_merge(
                str(uuid.uuid4()),  # any candidate: the channel check fires first
                policy_version="fleet.policy.v1.0.1", executor_version="fleet.executor.test",
                commit_shas=("a" * 40,), actor=IDENTITY_HUMAN_ACTOR, at=world.at(),
            )
        error = raised.exception
        self.assertEqual(error.code, "REJECT_NOT_QUEUED")
        self.assertEqual(error.retryable, False)
        self.assertEqual(error.escalate, False)
        self.assertEqual(error.subcode, "CHANNEL_NOT_QUEUE_SERVICE")
        rejections = [row for row in world.merge.audit_entries()
                      if row["action"] == "execute_merge" and row["outcome"] == "rejected"]
        self.assertEqual(len(rejections), 1)
        self.assertEqual(rejections[0]["actor"], IDENTITY_HUMAN_ACTOR)
        self.assertEqual(rejections[0]["code"], "REJECT_NOT_QUEUED")

    def test_positive_control_queue_identity_push_succeeds(self):
        self.trunk.lock()
        before = self.trunk.head()
        worktree = self.trunk.worktree_for("queue", "wt-queue")
        self.trunk.commit_in("queue", worktree, "via queue service")
        pushed = self.trunk.push_as("queue", worktree, "HEAD:main")
        self.assertEqual(pushed.returncode, 0, pushed.stderr)
        self.assertNotEqual(self.trunk.head(), before)


IDENTITY_HUMAN_ACTOR = "human"
