"""S2-P4 Workspace Manager tests (§C-01 Workspace / §C-08 lease-workspace).

Covers: worktree/branch/object creation, freeze transitions and the
freeze-everything write denial, unknown-ownership data never deleted,
the takeover step-④ evidence collector (real worktree state) and its
digest binding, and the honest dry-run namespace supervisor.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "fleet_control"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fleet_control.lease_manager import LeaseManagerError  # noqa: E402
from fleet_control.workspace_manager import (  # noqa: E402
    BUNDLE_FIELDS,
    WorkspaceManagerError,
)
from p2_fixture import RecordingSupervisor, new_id  # noqa: E402
from p4_fixture import ExecWorld, git  # noqa: E402


class WorkspaceManagerTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.world = ExecWorld(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    # ── creation ─────────────────────────────────────────────────────────

    def test_create_creates_branch_worktree_and_contract_object(self):
        handle = self.world.drive_running_real()
        ws = self.world.workspaces.workspace(handle["workspace_id"])
        self.assertEqual(ws["version"], 1)
        snapshot = ws["snapshot"]
        self.assertEqual(snapshot["branch"], f"task/{handle['task_id']}")
        self.assertEqual(snapshot["base_commit"], self.world.base_commit)
        self.assertEqual(snapshot["freeze_status"], "none")
        self.assertEqual(snapshot["task_id"], handle["task_id"])
        self.assertTrue(Path(snapshot["worktree_path"], "README.md").is_file())
        branches = git("branch", "--list", snapshot["branch"], cwd=self.world.repo_root)
        self.assertIn(snapshot["branch"], branches)

    def test_worktree_content_matches_base_commit(self):
        handle = self.world.drive_running_real()
        ws = self.world.workspaces.workspace(handle["workspace_id"])
        head = git("rev-parse", "HEAD", cwd=ws["snapshot"]["worktree_path"])
        self.assertEqual(head, self.world.base_commit)

    def test_duplicate_workspace_rejected(self):
        handle = self.world.drive_running_real()
        with self.assertRaises(WorkspaceManagerError) as caught:
            self.world.workspaces.create_workspace(
                handle["workspace_id"], handle["task_id"], self.world.base_commit, at=self.world.at(),
            )
        self.assertEqual(caught.exception.code, "PERM_RESOURCE")
        self.assertEqual(caught.exception.subcode, "WORKSPACE_EXISTS")
        rejected = [e for e in self.world.workspaces.audit_entries() if e["outcome"] == "rejected"]
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0]["code"], "PERM_RESOURCE")

    def test_invalid_inputs_rejected(self):
        for workspace_id, task_id, base in (
            ("not-a-uuid", new_id(), self.world.base_commit),
            (new_id(), "not-a-uuid", self.world.base_commit),
            (new_id(), new_id(), "ZZ" * 20),
            (new_id(), new_id(), "a" * 39),
        ):
            with self.assertRaises(WorkspaceManagerError) as caught:
                self.world.workspaces.create_workspace(workspace_id, task_id, base, at=self.world.at())
            self.assertEqual(caught.exception.code, "WORKSPACE_INPUT_INVALID")

    def test_unreachable_base_commit_rejected(self):
        with self.assertRaises(WorkspaceManagerError) as caught:
            self.world.workspaces.create_workspace(
                new_id(), new_id(), "b" * 40, at=self.world.at(),
            )
        self.assertEqual(caught.exception.code, "WORKSPACE_INPUT_INVALID")
        self.assertEqual(caught.exception.subcode, "BASE_COMMIT_UNREACHABLE")

    # ── freeze (§C-08 冻结后拒一切写) ────────────────────────────────────

    def test_freeze_quarantines_and_denies_all_writes(self):
        handle = self.world.drive_running_real()
        ws_path = Path(self.world.workspaces.workspace(handle["workspace_id"])["snapshot"]["worktree_path"])
        sentinel = ws_path / "unclaimed.txt"
        sentinel.write_text("whose data? unknown ownership\n", encoding="utf-8")

        result = self.world.workspaces.freeze(handle["workspace_id"], reason="integrity hold", at=self.world.at())
        self.assertEqual(result["freeze_status"], "quarantined")
        self.assertEqual(result["version"], 2)

        with self.assertRaises(WorkspaceManagerError) as caught:
            self.world.workspaces.require_writable(handle["workspace_id"])
        self.assertEqual(caught.exception.code, "PERM_RESOURCE")
        self.assertEqual(caught.exception.subcode, "WORKSPACE_QUARANTINED")

        # 未知归属数据不删除: quarantine isolates, it never deletes.
        self.assertTrue(sentinel.is_file())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "whose data? unknown ownership\n")
        self.assertTrue(Path(ws_path, "README.md").is_file())

    def test_freeze_transitions_only_legal_steps(self):
        handle = self.world.drive_running_real()
        wid = handle["workspace_id"]
        with self.assertRaises(WorkspaceManagerError) as caught:
            self.world.workspaces.freeze(wid, to_status="archived", reason="skip quarantine", at=self.world.at())
        self.assertEqual(caught.exception.code, "WORKSPACE_FREEZE_INVALID")
        with self.assertRaises(WorkspaceManagerError):
            self.world.workspaces.freeze(wid, to_status="none", reason="not a freeze", at=self.world.at())
        self.world.workspaces.freeze(wid, to_status="quarantined", reason="hold", at=self.world.at())
        with self.assertRaises(WorkspaceManagerError):
            self.world.workspaces.freeze(wid, to_status="quarantined", reason="repeat", at=self.world.at())
        result = self.world.workspaces.freeze(wid, to_status="archived", reason="retire", at=self.world.at())
        self.assertEqual(result["freeze_status"], "archived")
        with self.assertRaises(WorkspaceManagerError):
            self.world.workspaces.freeze(wid, to_status="quarantined", reason="backwards", at=self.world.at())

    def test_freeze_missing_workspace_rejected(self):
        with self.assertRaises(WorkspaceManagerError) as caught:
            self.world.workspaces.freeze(new_id(), reason="nothing there", at=self.world.at())
        self.assertEqual(caught.exception.code, "PERM_RESOURCE")
        self.assertEqual(caught.exception.subcode, "WORKSPACE_MISSING")

    def test_freeze_rejections_audited_and_append_only(self):
        wid = new_id()
        for _ in range(2):
            try:
                self.world.workspaces.freeze(wid, reason="missing", at=self.world.at())
            except WorkspaceManagerError:
                pass
        entries = self.world.workspaces.audit_entries()
        self.assertEqual(len(entries), 2)
        import sqlite3
        with __import__("contextlib").closing(sqlite3.connect(self.world.workspaces.aux_path)) as connection:
            with self.assertRaises(sqlite3.DatabaseError):
                connection.execute("UPDATE workspace_audit SET outcome='accepted'")
            with self.assertRaises(sqlite3.DatabaseError):
                connection.execute("DELETE FROM workspace_audit")

    # ── takeover step ④ evidence collector ───────────────────────────────

    def test_collector_returns_real_worktree_state(self):
        handle = self.world.drive_running_real()
        wt = Path(self.world.workspaces.workspace(handle["workspace_id"])["snapshot"]["worktree_path"])
        Path(wt, "docs").mkdir(exist_ok=True)
        Path(wt, "README.md").write_text("base plus local edit\n", encoding="utf-8")
        Path(wt, "notes.txt").write_text("untracked\n", encoding="utf-8")
        bundle = self.world.workspaces.collect_evidence_bundle(handle["workspace_id"], 1)
        self.assertEqual(set(bundle), set(BUNDLE_FIELDS))
        self.assertIn("README.md", bundle["git_diff_snapshot"])
        self.assertIn("-base", bundle["git_diff_snapshot"])
        self.assertIn("+base plus local edit", bundle["git_diff_snapshot"])
        self.assertEqual(bundle["untracked_files"], ["notes.txt"])
        self.assertIn("workspace_manager.v1", bundle["environment_fingerprint"])

    def test_collector_digest_matches_lease_manager_recipe(self):
        import hashlib
        import json
        handle = self.world.drive_running_real()
        bundle = self.world.workspaces.collect_evidence_bundle(handle["workspace_id"], 1)
        # independent recomputation of the lease-manager recipe:
        # sha256 over the canonical (JCS-style) JSON of the bundle
        canonical = json.dumps(bundle, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        expected = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        self.assertEqual(self.world.workspaces.evidence_bundle_digest(bundle), expected)
        # stability: same state → same digest
        again = self.world.workspaces.collect_evidence_bundle(handle["workspace_id"], 1)
        self.assertEqual(
            self.world.workspaces.evidence_bundle_digest(bundle),
            self.world.workspaces.evidence_bundle_digest(again),
        )

    def test_takeover_step4_stores_real_collector_bundle(self):
        handle = self.world.drive_running_real()
        wt = Path(self.world.workspaces.workspace(handle["workspace_id"])["snapshot"]["worktree_path"])
        Path(wt, "leftover.txt").write_text("uncommitted work\n", encoding="utf-8")
        successor = new_id()
        supervisor = RecordingSupervisor()
        result = self.world.leases.takeover(
            handle["task_id"], handle["workspace_id"],
            successor_session_id=successor,
            supervisor=supervisor,
            evidence_collector=self.world.workspaces.collect_evidence_bundle,
            at=self.world.at(),
        )
        self.assertEqual(result["successor_generation"], 2)
        stored = self.world.leases.evidence_bundle(handle["workspace_id"], 1)
        self.assertIsNotNone(stored)
        self.assertEqual(stored["content"]["untracked_files"], ["leftover.txt"])
        self.assertEqual(
            stored["digest"],
            self.world.workspaces.evidence_bundle_digest(stored["content"]),
        )
        # the successor lease is live at generation 2
        lease = self.world.leases.current_lease(handle["workspace_id"])
        self.assertEqual(lease["snapshot"]["generation"], 2)

    def test_dry_run_supervisor_refuses_confirmation_fail_closed(self):
        from fleet_control.workspace_manager import DryRunNamespaceSupervisor
        handle = self.world.drive_running_real()
        supervisor = DryRunNamespaceSupervisor()
        with self.assertRaises(LeaseManagerError) as caught:
            self.world.leases.takeover(
                handle["task_id"], handle["workspace_id"],
                successor_session_id=new_id(),
                supervisor=supervisor,
                evidence_collector=self.world.workspaces.collect_evidence_bundle,
                at=self.world.at(),
            )
        self.assertEqual(caught.exception.code, "LEASE_UNCONFIRMED")
        # takeover ③ could not confirm → the task is frozen for a human
        task = self.world.snapshot_of("Task", handle["task_id"])
        self.assertEqual(task["state"], "recovery_required")
        lease = self.world.leases.current_lease(handle["workspace_id"])
        self.assertEqual(lease["snapshot"]["state"], "termination_pending")
        self.assertEqual(lease["snapshot"]["generation"], 1)

    # ── audit shape ──────────────────────────────────────────────────────

    def test_acceptance_is_event_audited(self):
        handle = self.world.drive_running_real()
        # one Workspace object at v1 with the full snapshot = the accepted audit
        ws = self.world.workspaces.workspace(handle["workspace_id"])
        self.assertEqual(ws["version"], 1)
        self.assertEqual(ws["snapshot"]["owner_uid"], "9999")


if __name__ == "__main__":
    unittest.main()
