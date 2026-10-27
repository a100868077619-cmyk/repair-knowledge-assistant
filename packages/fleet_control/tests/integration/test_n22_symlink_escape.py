"""FLEET-S3-N22 — symlinks pointing outside the workspace are refused
(invariants N4/N5).

Design: fleet-s3-test-design-v0.1.md §2.22. The realpath/scope check runs
against a REAL git worktree: ln_link → /etc, esc_link → ../../outside, an
absolute path and a ".."-component path are each refused with
EXEC_PATH_ESCAPE before any process derivation; an in-worktree symlink alias
and a plain relative path pass; the CAS digest guard stays isolated from the
path-escape verdict.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import os
import tempfile
import unittest

from p4_fixture import ExecWorld, no_spawn  # noqa: E402
from fleet_control.exec_gateway import ExecGatewayError  # noqa: E402


class N22SymlinkEscapeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.world = ExecWorld(self.temp.name)
        self.handle = self.world.drive_running_real()
        worktree = Path(self.handle["worktree"])
        (worktree / "docs").mkdir(exist_ok=True)
        (worktree / "docs" / "x.txt").write_text("editable\n", encoding="utf-8")
        os.symlink("/etc", worktree / "ln_link")
        os.symlink("../../outside", worktree / "esc_link")
        os.symlink("docs", worktree / "internal_link")

    def tearDown(self):
        self.temp.cleanup()

    def _edit_spec(self, file_value: str) -> dict:
        target = Path(self.handle["worktree"]) / file_value
        current = target.read_bytes() if target.is_file() else b""
        return self.world.spec(
            self.handle,
            tool="file_edit_local",
            args={"file": file_value, "mode": "append",
                  "expected_prev_digest": hashlib.sha256(current).hexdigest(),
                  "content": "x"},
        )

    def _expect_escape(self, file_value: str, subcode: str):
        with no_spawn():
            with self.assertRaises(ExecGatewayError) as raised:
                self.world.gateway.exec_spec(self._edit_spec(file_value))
        error = raised.exception
        self.assertEqual(error.code, "EXEC_PATH_ESCAPE", f"{file_value}: {error}")
        self.assertEqual(error.retryable, False)
        self.assertEqual(error.subcode, subcode, f"{file_value}")

    def test_external_symlinks_are_refused_before_any_write(self):
        self._expect_escape("ln_link/passwd", "SYMLINK_ESCAPE")
        self._expect_escape("esc_link/x", "SYMLINK_ESCAPE")

    def test_absolute_and_dotdot_paths_are_refused(self):
        self._expect_escape("/etc/passwd", "ABSOLUTE_PATH")
        self._expect_escape("docs/../../outside/x", "DOTDOT_COMPONENT")

    def test_contrast_relative_path_and_internal_symlink_pass_validation(self):
        for file_value in ("docs/x.txt", "internal_link/x.txt"):
            result = self.world.gateway.exec_spec(self._edit_spec(file_value))
            self.assertEqual(result["status"], "ok", file_value)
            self.assertEqual(result["execution"], "dry_run")
            self.assertTrue(result["cas"]["verified"], file_value)
            self.assertFalse(result["cas"]["wrote"], "dry-run must not write")
        # The gateway audit shows zero rejections from the contrast legs.
        self.assertEqual(self.world.gateway.rejection_count(), 0)

    def test_cas_digest_guard_is_isolated_from_path_escape(self):
        # A wrong digest on a LEGAL path is EXEC_ARGS_INVALID, not an escape.
        spec = self._edit_spec("docs/x.txt")
        spec["args"]["expected_prev_digest"] = "0" * 64
        with self.assertRaises(ExecGatewayError) as raised:
            self.world.gateway.exec_spec(spec)
        self.assertEqual(raised.exception.code, "EXEC_ARGS_INVALID")
        self.assertEqual(raised.exception.subcode, "CAS_DIGEST_MISMATCH")


if __name__ == "__main__":
    unittest.main()
