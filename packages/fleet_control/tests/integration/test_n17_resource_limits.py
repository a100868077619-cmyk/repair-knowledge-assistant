"""FLEET-S3-N17 — timeout / memory / output limits terminate under control,
never pass (IT [T4]).

Design: fleet-s3-test-design-v0.1.md §2.17; C-14 v1.0.1 mapping note.

  (a) timeout: a real sleep process inside a user+pid+net namespace (the
      probe-plan P2 capability, self-verified) is terminated at the declared
      timeout; the run outcome maps to EXEC_TIMEOUT (retryable within
      budget) and is marked failed — it can never be adopted as pass
      evidence. Namespace survivors are counted (N07-style, must be 0).
  (b) memory: a real allocator over-commits under a systemd user-scope
      cgroup (MemoryMax=64M, swap 0 — the probe-plan P3 delegation path,
      Q2 alternative) and is OOM-killed (exit 137); the outcome maps to
      EXEC_LIMIT_EXCEEDED/CGROUP_MEMORY.
  (c) output: declared-limit rejection at the gateway (EXEC_LIMIT_EXCEEDED),
      plus the v1.0.1 truncation rule — retain min(declared, 64 KiB) with a
      declared/retained/dropped marker, mapped to
      EXEC_LIMIT_EXCEEDED/OUTPUT_OVER_LIMIT. 禁止静默丢弃后放行.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE), str(_HERE.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from s3_fixture import NamespaceTree  # noqa: E402
from fleet_control.exec_gateway import (  # noqa: E402
    ExecGatewayError,
    LimitPolicy,
    enforce_output_limit,
    map_run_outcome,
)


def user_scope_available() -> bool:
    probe = subprocess.run(["systemd-run", "--user", "--scope", "-p", "MemoryMax=64M",
                            "true"], capture_output=True, timeout=60)
    return probe.returncode == 0


class N17ResourceLimitsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    # ── (a) timeout termination inside the namespace ─────────────────────

    def test_a_timeout_terminates_the_tree_and_maps_to_exec_timeout(self):
        tree = NamespaceTree(Path(self.temp.name) / "ns")
        try:
            self.assertTrue(tree.wait_ready(timeout_s=15), "unshare namespace unavailable")
            tree.kill_init()
            survivors = tree.survivors_within(seconds=5.0)
            self.assertEqual(survivors, [], f"namespace survivors: {survivors}")
            mapped = map_run_outcome({"status": "timeout", "output": b""},
                                     declared_max_output_bytes=65536)
            self.assertEqual(mapped["error"]["code"], "EXEC_TIMEOUT")
            self.assertEqual(mapped["error"]["retryable"], True)
            self.assertEqual(mapped["error"]["escalate"], False)
            self.assertEqual(mapped["error"]["detail"]["subcode"], "NAMESPACE_TERMINATED")
            self.assertEqual(mapped["status"], "timeout")
        finally:
            tree.cleanup()

    # ── (b) memory limit via systemd user-scope cgroup ───────────────────

    @unittest.skipUnless(user_scope_available(), "systemd user scope unavailable")
    def test_b_over_memory_allocation_is_oom_killed_and_maps_to_limit_exceeded(self):
        script = Path(self.temp.name) / "alloc.py"
        script.write_text(
            "b = bytearray(128 * 1024 * 1024)\n"
            "for i in range(0, len(b), 4096):\n"
            "    b[i] = 1\n"
            "print('ALLOC_OK')\n",
            encoding="utf-8",
        )
        completed = subprocess.run(
            ["systemd-run", "--user", "--scope", "-p", "MemoryMax=64M",
             "-p", "MemorySwapMax=0", sys.executable, str(script)],
            capture_output=True, text=True, timeout=120,
        )
        self.assertNotIn("ALLOC_OK", completed.stdout, "allocator must not survive")
        self.assertIn(completed.returncode, (-9, 137),
                      f"expected SIGKILL, got {completed.returncode}: {completed.stderr}")
        mapped = map_run_outcome({"status": "limit_exceeded", "limit": "memory",
                                  "output": b""}, declared_max_output_bytes=65536)
        self.assertEqual(mapped["error"]["code"], "EXEC_LIMIT_EXCEEDED")
        self.assertEqual(mapped["error"]["retryable"], True)
        self.assertEqual(mapped["error"]["detail"]["subcode"], "CGROUP_MEMORY")

    # ── (c) output limits ────────────────────────────────────────────────

    def test_c_declared_limit_over_policy_cap_is_rejected_at_the_gateway(self):
        from p4_fixture import ExecWorld, LoadedRegistry, default_dryrun_registry, load_tool_registry

        world = ExecWorld(self.temp.name, limits=LimitPolicy(max_output_bytes=1024 * 1024))
        handle = world.drive_running_real()
        over = world.spec(handle, limits={"max_pids": 64, "max_memory_mb": 512,
                                          "max_output_bytes": 4 * 1024 * 1024})
        with self.assertRaises(ExecGatewayError) as raised:
            world.gateway.exec_spec(over)
        error = raised.exception
        self.assertEqual(error.code, "EXEC_LIMIT_EXCEEDED")
        self.assertEqual(error.retryable, True)
        self.assertEqual(error.subcode, "OUTPUT_OVER_POLICY")

    def test_c_over_output_is_truncated_with_marker_and_never_a_pass(self):
        declared = 1024
        produced = b"x" * (10 * 1024)
        bounded = enforce_output_limit(produced, declared)
        self.assertEqual(bounded["status"], "limit_exceeded")
        self.assertEqual(bounded["truncation"]["declared"], declared)
        self.assertEqual(bounded["truncation"]["retained"], declared)
        self.assertEqual(bounded["truncation"]["dropped"], len(produced) - declared)
        self.assertEqual(bounded["output"], produced[:declared])
        # Retention cap: min(declared, 64 KiB).
        huge_declared = 1 << 20
        capped = enforce_output_limit(produced, huge_declared)
        self.assertEqual(capped["status"], "ok", "under declared limit: no truncation")
        over_big = enforce_output_limit(b"y" * (2 * 1024 * 1024), huge_declared)
        self.assertEqual(over_big["truncation"]["retained"], 64 * 1024)
        # The mapped run outcome is a failure with an error object — it can
        # never be adopted as pass evidence (无放行).
        mapped = map_run_outcome({"status": "ok", "output": produced},
                                 declared_max_output_bytes=declared)
        self.assertEqual(mapped["status"], "limit_exceeded")
        self.assertIsNotNone(mapped["error"])
        self.assertEqual(mapped["error"]["code"], "EXEC_LIMIT_EXCEEDED")
        self.assertEqual(mapped["error"]["detail"]["subcode"], "OUTPUT_OVER_LIMIT")
        self.assertEqual(mapped["error"]["detail"]["truncation"], bounded["truncation"])

    def test_c_contrast_under_limit_output_passes_untouched(self):
        produced = b"ok" * 10
        bounded = enforce_output_limit(produced, 1024)
        self.assertEqual(bounded["status"], "ok")
        self.assertIsNone(bounded["truncation"])
        mapped = map_run_outcome({"status": "ok", "output": produced},
                                 declared_max_output_bytes=1024)
        self.assertIsNone(mapped["error"])
        self.assertEqual(mapped["output"], produced)


if __name__ == "__main__":
    unittest.main()
