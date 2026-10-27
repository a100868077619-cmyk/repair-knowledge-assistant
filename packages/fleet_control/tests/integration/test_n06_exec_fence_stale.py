"""FLEET-S3-N06 — an old-generation ExecSpec is refused before any execution
(invariant N4).

Design: fleet-s3-test-design-v0.1.md §2.6. A legal gen-1 ExecSpec is submitted
after the C-08 takeover advanced the lease to generation 2. The gateway must
reject with EXEC_FENCE_STALE (retryable=no) at the entry check, deriving zero
processes (先拒后执行). Contrast: the same shape at fence_generation=2 under
the successor session is accepted (dry-run; the S1 toolset spawns nothing).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import tempfile
import unittest

from p2_fixture import RecordingSupervisor, static_bundle  # noqa: E402
from p4_fixture import ExecWorld  # noqa: E402
from s3_fixture import new_id  # noqa: E402
from fleet_control.exec_gateway import ExecGatewayError  # noqa: E402


class N06ExecFenceStaleTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.world = ExecWorld(self.temp.name)
        self.handle = self.world.drive_running_real()
        # C-08 takeover five steps advance the lease to generation 2.
        result = self.world.leases.takeover(
            self.handle["task_id"], self.handle["workspace_id"],
            successor_session_id=self.successor_session,
            supervisor=RecordingSupervisor(confirm_result=True),
            evidence_collector=lambda workspace_id, generation: static_bundle(),
            at=self.world.at(),
        )
        self.assertEqual(result["successor_generation"], 2)

    @property
    def successor_session(self) -> str:
        if not hasattr(self, "_successor"):
            self._successor = new_id()
        return self._successor

    def tearDown(self):
        self.temp.cleanup()

    def _spec(self, *, session_id, fence_generation):
        return self.world.spec(
            self.handle, session_id=session_id, fence_generation=fence_generation,
        )

    def test_old_holder_generation_one_spec_is_refused_with_zero_spawn(self):
        from p4_fixture import no_spawn

        stale_holder = self._spec(session_id=self.handle["session_id"], fence_generation=1)
        with no_spawn():
            with self.assertRaises(ExecGatewayError) as raised:
                self.world.gateway.exec_spec(stale_holder)
        error = raised.exception
        self.assertEqual(error.code, "EXEC_FENCE_STALE")
        self.assertEqual(error.retryable, False)
        self.assertEqual(error.subcode, "FENCE_NO_LEASE",
                         "the superseded holder no longer holds any live lease")
        rejections = [row for row in self.world.gateway.audit_entries()
                      if row["outcome"] == "rejected"]
        self.assertEqual(len(rejections), 1)
        self.assertEqual(rejections[0]["code"], "EXEC_FENCE_STALE")
        self.assertEqual(rejections[0]["spawned"], 0)

    def test_old_fence_generation_under_successor_session_is_refused(self):
        stale_generation = self._spec(session_id=self.successor_session, fence_generation=1)
        with self.assertRaises(ExecGatewayError) as raised:
            self.world.gateway.exec_spec(stale_generation)
        error = raised.exception
        self.assertEqual(error.code, "EXEC_FENCE_STALE")
        self.assertEqual(error.subcode, "FENCE_GENERATION_MISMATCH")
        self.assertIn("current lease generation 2", str(error))

    def test_contrast_current_generation_spec_is_accepted_dry_run(self):
        current = self._spec(session_id=self.successor_session, fence_generation=2)
        result = self.world.gateway.exec_spec(current)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["execution"], "dry_run")
        self.assertEqual(result["lease_generation"], 2)
        self.assertEqual(result["spawned"], 0)


if __name__ == "__main__":
    unittest.main()
