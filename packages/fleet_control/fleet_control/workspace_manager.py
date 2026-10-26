"""Workspace Manager (§C-01 Workspace / §C-08 lease-workspace contract, S2-P4).

Owns the worker-side real estate a task runs in: the task branch
(``task/<task_id>``), the git worktree checked out at the frozen
``base_commit``, the Workspace contract object in the event store, the
quarantine freeze, and the takeover step-④ evidence bundle collector.

Contract anchors:

- §C-01 Workspace snapshot: exactly {workspace_id, task_id, base_commit,
  branch, worktree_path, owner_uid, freeze_status}; branch must match
  ``task/<uuidv4>`` (store-pinned shape); freeze_status ∈ {none,
  quarantined, archived};
- §C-08: 冻结(freeze_status=quarantined)后拒一切写 — every mutating
  entry point re-checks writability and denies a quarantined workspace
  (PERM_RESOURCE/WORKSPACE_QUARANTINED), and nothing in this module ever
  deletes worktree content (未知归属数据不删除); evidence bundles are
  stored with a sha256 digest and never rewritten (试点期永久保留,
  storage is append-only per (workspace_id, generation));
- §C-08 takeover ④: the collector returns exactly
  {git_diff_snapshot, untracked_files, environment_fingerprint} and is
  signature-compatible with ``LeaseManager``'s evidence-collector
  protocol, so a takeover run quarantines the real worktree state;
- 接管五步 ②③ namespace supervision: until the WSL probes (T4 P1–P5)
  pass, the only supervisor this module ships is ``DryRunNamespaceSupervisor``,
  which refuses to confirm termination — takeover ③ therefore fails
  closed into LEASE_UNCONFIRMED instead of pretending a kill it cannot
  observe. Real namespace enforcement lands with the probe evidence.

Object events go through the frozen P1 ``commit_transition``; a freeze is
an ``object_changed`` (Workspace has no ``state`` property, so a
state_transition is structurally impossible for it).
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import subprocess
import sys
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .event_store import FleetStoreError, SQLiteEventStore, canonical_json

UUID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")
BRANCH_PREFIX = "task/"
FREEZE_TRANSITIONS = {("none", "quarantined"), ("quarantined", "archived")}
WORKSPACE_READ_ONLY_STATUSES = frozenset({"quarantined", "archived"})

BUNDLE_FIELDS = ("git_diff_snapshot", "untracked_files", "environment_fingerprint")
EVIDENCE_BUNDLE_DIGEST_PREFIX = "sha256:"


class WorkspaceManagerError(RuntimeError):
    """A fail-closed workspace rejection with a stable machine-readable code.

    C-14 catalog terms are used where they fit: PERM_RESOURCE (missing /
    duplicate / frozen workspace), VERSION_CONFLICT (concurrent snapshot
    change), STORE_UNAVAILABLE (storage or audit failure, fail-closed).
    Workspace-side rejections C-14 does not catalog use stable module-local
    WORKSPACE_* codes (the LEASE_* / TASK_* precedent).
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        subcode: str | None = None,
        retryable: bool = False,
        escalate: bool = False,
        freeze: bool = False,
    ):
        super().__init__(message)
        self.code = code
        self.subcode = subcode
        self.retryable = retryable
        self.escalate = escalate
        self.freeze = freeze


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _validate_uuid4(value: Any, field: str) -> str:
    if not isinstance(value, str) or not UUID_PATTERN.match(value):
        raise WorkspaceManagerError("WORKSPACE_INPUT_INVALID", f"{field} must be a normalized UUIDv4 string")
    return value


def _validate_sha(value: Any, field: str) -> str:
    if not isinstance(value, str) or not SHA_PATTERN.match(value):
        raise WorkspaceManagerError("WORKSPACE_INPUT_INVALID", f"{field} must be a 40-digit lowercase git sha")
    return value


class VcsError(RuntimeError):
    """A git operation failed (argv form, never a shell string)."""

    def __init__(self, message: str, *, base_unreachable: bool = False):
        super().__init__(message)
        self.base_unreachable = base_unreachable


class LocalGitVcs:
    """Control-plane git access in argv form (no shell, no user input).

    Only the operations the workspace lifecycle needs; every command is a
    tuple handed to ``subprocess.run`` with ``shell=False``.
    """

    def __init__(self, repo_root: str | Path, *, run_fn: Callable[..., subprocess.CompletedProcess] | None = None):
        self.repo_root = str(repo_root)
        self._run_fn = run_fn or subprocess.run

    def _git(self, *args: str, cwd: str | None = None) -> str:
        completed = self._run_fn(
            ("git", "-C", cwd or self.repo_root, *args),
            capture_output=True,
            text=True,
            shell=False,
            timeout=60,
        )
        if completed.returncode != 0:
            message = (completed.stderr or completed.stdout or "").strip()
            base_unreachable = args[:2] == ("cat-file", "-e")
            raise VcsError(message or f"git {' '.join(args)} failed", base_unreachable=base_unreachable)
        return (completed.stdout or "").strip()

    def require_commit(self, base_commit: str) -> None:
        try:
            self._git("cat-file", "-e", f"{base_commit}^{{commit}}")
        except VcsError as exc:
            raise VcsError(f"base commit unreachable: {base_commit}: {exc}", base_unreachable=True) from exc

    def branch_exists(self, branch: str) -> bool:
        return self._git("branch", "--list", branch) != ""

    def create_branch(self, branch: str, base_commit: str) -> None:
        self._git("branch", branch, base_commit)

    def create_worktree(self, worktree_path: str, branch: str, base_commit: str) -> None:
        self._git("worktree", "add", worktree_path, branch)

    def worktree_exists(self, worktree_path: str) -> bool:
        listing = self._git("worktree", "list", "--porcelain")
        return any(line.startswith("worktree ") and line[len("worktree "):] == str(Path(worktree_path).resolve())
                   for line in listing.splitlines())

    def diff_snapshot(self, worktree_path: str) -> str:
        return self._git("diff", "HEAD", cwd=worktree_path)

    def untracked_files(self, worktree_path: str) -> list[str]:
        listing = self._git("ls-files", "--others", "--exclude-standard", cwd=worktree_path)
        return [line for line in listing.splitlines() if line]

    def git_version(self) -> str:
        return self._git("--version")


class DryRunNamespaceSupervisor:
    """Takeover ②③ stand-in that is honest about what it cannot observe.

    Until T4 P1–P5 prove user/pid/net namespace semantics on this WSL
    host, termination cannot be confirmed, so ``confirm`` returns False —
    the lease machine converts that into LEASE_UNCONFIRMED and freezes the
    task for a human (fail-closed, 不降级). ``terminate`` records the
    request but kills nothing.
    """

    def __init__(self):
        self.requests: list[tuple[str, int]] = []

    def terminate(self, workspace_id: str, generation: int) -> None:
        self.requests.append((workspace_id, generation))

    def confirm(self, workspace_id: str, generation: int) -> bool:
        return False


class WorkspaceManager:
    """Workspace lifecycle over the P1 event store (§C-01 / §C-08).

    Rejected requests change nothing and are audited (append-only aux
    audit, UPDATE/DELETE aborted by trigger, mirroring LeaseManager).
    Accepted requests are their own audit: the hash-chained event record
    carries the full snapshot.
    """

    def __init__(
        self,
        store: SQLiteEventStore,
        *,
        vcs: LocalGitVcs,
        worktree_root: str | Path,
        owner_uid_default: str = "9999",
        now_fn: Callable[[], datetime] | None = None,
        aux_path: str | Path | None = None,
    ):
        self.store = store
        self.vcs = vcs
        self.worktree_root = str(worktree_root)
        self.owner_uid_default = owner_uid_default
        self._now_fn = now_fn or _utc_now
        self.aux_path = str(aux_path) if aux_path is not None else store.db_path + ".workspace_aux.sqlite3"
        Path(self.aux_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize_aux()

    # ── storage ──────────────────────────────────────────────────────────

    def _aux(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.aux_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _store_conn(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.store.db_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize_aux(self) -> None:
        ddl = """
        CREATE TABLE IF NOT EXISTS workspace_audit(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          workspace_id TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
          outcome TEXT NOT NULL CHECK(outcome IN ('accepted','rejected')),
          code TEXT, subcode TEXT, detail_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS workspace_audit_append_only_update
          BEFORE UPDATE ON workspace_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS workspace_audit_append_only_delete
          BEFORE DELETE ON workspace_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        """
        with closing(self._aux()) as connection:
            connection.executescript(ddl)

    def _reject(self, action: str, workspace_id: str, at: str, exc: Exception) -> None:
        try:
            with closing(self._aux()) as connection:
                connection.execute(
                    "INSERT INTO workspace_audit(at,workspace_id,actor,action,outcome,code,subcode,detail_json) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (at, workspace_id, "control_plane", action, "rejected",
                     getattr(exc, "code", type(exc).__name__), getattr(exc, "subcode", None),
                     canonical_json({"message": str(exc)})),
                )
        except sqlite3.Error as audit_exc:
            raise WorkspaceManagerError(
                "STORE_UNAVAILABLE", "workspace audit append failed; the result is discarded (fail-closed)",
                retryable=True, freeze=True,
            ) from audit_exc

    # ── reads ────────────────────────────────────────────────────────────

    def _workspace(self, connection: sqlite3.Connection, workspace_id: str) -> dict[str, Any]:
        row = connection.execute(
            "SELECT version, state_json FROM objects WHERE object_type='Workspace' AND object_id=?",
            (workspace_id,),
        ).fetchone()
        if row is None:
            raise WorkspaceManagerError("PERM_RESOURCE", "Workspace does not exist", subcode="WORKSPACE_MISSING")
        return {"version": int(row["version"]), "snapshot": json.loads(row["state_json"])}

    def workspace(self, workspace_id: str) -> dict[str, Any]:
        _validate_uuid4(workspace_id, "workspace_id")
        with closing(self._store_conn()) as connection:
            return self._workspace(connection, workspace_id)

    def require_writable(self, workspace_id: str) -> dict[str, Any]:
        """§C-08: 冻结(freeze_status ∈ {quarantined, archived})后拒一切写."""
        workspace = self.workspace(workspace_id)
        status = workspace["snapshot"]["freeze_status"]
        if status in WORKSPACE_READ_ONLY_STATUSES:
            raise WorkspaceManagerError(
                "PERM_RESOURCE", f"workspace freeze_status={status}; 拒一切写",
                subcode="WORKSPACE_QUARANTINED" if status == "quarantined" else "WORKSPACE_ARCHIVED",
            )
        return workspace

    # ── create ───────────────────────────────────────────────────────────

    def create_workspace(
        self,
        workspace_id: str,
        task_id: str,
        base_commit: str,
        *,
        owner_uid: str | None = None,
        at: str | None = None,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        """Create branch + worktree + the Workspace contract object (v1).

        The branch name is derived from the task (``task/<task_id>``,
        store-pinned shape), so one task maps to one branch; the worktree
        path lives under the configured root keyed by workspace id.
        """
        moment = at or _iso(self._now_fn())
        try:
            return self._create_workspace(
                workspace_id, task_id, base_commit,
                owner_uid=owner_uid, at=moment, trace_id=trace_id,
            )
        except WorkspaceManagerError as exc:
            self._reject("create_workspace", workspace_id, moment, exc)
            raise

    def _create_workspace(
        self,
        workspace_id: str,
        task_id: str,
        base_commit: str,
        *,
        owner_uid: str | None,
        at: str,
        trace_id: str | None,
    ) -> dict[str, Any]:
        _validate_uuid4(workspace_id, "workspace_id")
        _validate_uuid4(task_id, "task_id")
        _validate_sha(base_commit, "base_commit")
        owner = owner_uid if owner_uid is not None else self.owner_uid_default
        if not isinstance(owner, str) or not owner.strip():
            raise WorkspaceManagerError("WORKSPACE_INPUT_INVALID", "owner_uid must be a non-empty string")
        branch = BRANCH_PREFIX + task_id
        worktree_path = str(Path(self.worktree_root) / workspace_id)

        with closing(self._store_conn()) as connection:
            existing = connection.execute(
                "SELECT 1 FROM objects WHERE object_type='Workspace' AND object_id=?",
                (workspace_id,),
            ).fetchone()
        if existing is not None:
            raise WorkspaceManagerError(
                "PERM_RESOURCE", "workspace already exists", subcode="WORKSPACE_EXISTS",
            )
        try:
            self.vcs.require_commit(base_commit)
            if not self.vcs.branch_exists(branch):
                self.vcs.create_branch(branch, base_commit)
            self.vcs.create_worktree(worktree_path, branch, base_commit)
        except VcsError as exc:
            if exc.base_unreachable:
                raise WorkspaceManagerError(
                    "WORKSPACE_INPUT_INVALID", str(exc), subcode="BASE_COMMIT_UNREACHABLE",
                ) from exc
            raise WorkspaceManagerError(
                "WORKSPACE_VCS_FAILED", f"git worktree setup failed: {exc}", retryable=True,
            ) from exc

        snapshot = {
            "workspace_id": workspace_id,
            "task_id": task_id,
            "base_commit": base_commit,
            "branch": branch,
            "worktree_path": worktree_path,
            "owner_uid": owner,
            "freeze_status": "none",
        }
        spec = {
            "type": "object_created",
            "object_type": "Workspace",
            "object_id": workspace_id,
            "actor": "control_plane",
            "version_before": None,
            "version_after": 1,
            "object_snapshot": snapshot,
        }
        try:
            self.store.commit_transition("Workspace", workspace_id, 1, [spec], trace_id=trace_id, created_at=at)
        except FleetStoreError as exc:
            if exc.code in ("OBJECT_ALREADY_EXISTS", "VERSION_CONFLICT"):
                raise WorkspaceManagerError(
                    "PERM_RESOURCE", "workspace creation lost a concurrent creation",
                    subcode="WORKSPACE_EXISTS",
                ) from exc
            raise
        return dict(snapshot)

    # ── freeze ───────────────────────────────────────────────────────────

    def freeze(
        self,
        workspace_id: str,
        *,
        to_status: str = "quarantined",
        reason: str,
        at: str | None = None,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        """Move freeze_status one legal step (none→quarantined→archived).

        A freeze is an ``object_changed`` (the Workspace object has no
        state property). The worktree content is left untouched — quarantine
        isolates, it never deletes (未知归属数据不删除).
        """
        moment = at or _iso(self._now_fn())
        try:
            return self._freeze(workspace_id, to_status=to_status, reason=reason, at=moment, trace_id=trace_id)
        except WorkspaceManagerError as exc:
            self._reject("freeze", workspace_id, moment, exc)
            raise

    def _freeze(
        self,
        workspace_id: str,
        *,
        to_status: str,
        reason: str,
        at: str,
        trace_id: str | None,
    ) -> dict[str, Any]:
        _validate_uuid4(workspace_id, "workspace_id")
        if to_status not in ("quarantined", "archived"):
            raise WorkspaceManagerError(
                "WORKSPACE_INPUT_INVALID", "to_status must be 'quarantined' or 'archived'",
            )
        if not isinstance(reason, str) or not reason.strip():
            raise WorkspaceManagerError("WORKSPACE_INPUT_INVALID", "reason must be a non-empty string")
        with closing(self._store_conn()) as connection:
            current = self._workspace(connection, workspace_id)
        from_status = current["snapshot"]["freeze_status"]
        if (from_status, to_status) not in FREEZE_TRANSITIONS:
            raise WorkspaceManagerError(
                "WORKSPACE_FREEZE_INVALID",
                f"freeze transition {from_status}→{to_status} is not a legal step",
            )
        snapshot = dict(current["snapshot"])
        snapshot["freeze_status"] = to_status
        spec = {
            "type": "object_changed",
            "object_type": "Workspace",
            "object_id": workspace_id,
            "actor": "control_plane",
            "version_before": current["version"],
            "version_after": current["version"] + 1,
            "object_snapshot": snapshot,
        }
        try:
            self.store.commit_transition(
                "Workspace", workspace_id, current["version"], [spec], trace_id=trace_id, created_at=at,
            )
        except FleetStoreError as exc:
            if exc.code == "VERSION_CONFLICT":
                raise WorkspaceManagerError(
                    "VERSION_CONFLICT", "workspace changed concurrently; re-read and retry",
                ) from exc
            raise
        return {"workspace_id": workspace_id, "freeze_status": to_status, "version": current["version"] + 1}

    # ── takeover step ④ evidence collector (LeaseManager protocol) ──────

    def collect_evidence_bundle(self, workspace_id: str, generation: int) -> dict[str, Any]:
        """Collect {git_diff_snapshot, untracked_files, environment_fingerprint}.

        Signature-compatible with LeaseManager's ``_EvidenceCollector``
        protocol (takeover step ④). Read-only: it inspects the worktree,
        it never mutates or deletes anything.
        """
        _validate_uuid4(workspace_id, "workspace_id")
        if not isinstance(generation, int) or isinstance(generation, bool) or generation < 1:
            raise WorkspaceManagerError("WORKSPACE_INPUT_INVALID", "generation must be a positive integer")
        workspace = self.workspace(workspace_id)
        worktree_path = workspace["snapshot"]["worktree_path"]
        try:
            diff = self.vcs.diff_snapshot(worktree_path)
            untracked = self.vcs.untracked_files(worktree_path)
        except VcsError as exc:
            raise WorkspaceManagerError(
                "WORKSPACE_VCS_FAILED", f"evidence collection failed: {exc}", retryable=True,
            ) from exc
        fingerprint = canonical_json({
            "collector": "workspace_manager.v1",
            "git": self.vcs.git_version(),
            "platform": sys.platform,
        })
        return {
            "git_diff_snapshot": diff,
            "untracked_files": untracked,
            "environment_fingerprint": fingerprint,
        }

    def evidence_bundle_digest(self, bundle: Mapping[str, Any]) -> str:
        """The sha256 binding LeaseManager stores for a bundle (same recipe)."""
        if set(bundle) != set(BUNDLE_FIELDS):
            raise WorkspaceManagerError(
                "WORKSPACE_INPUT_INVALID", f"bundle must have exactly {sorted(BUNDLE_FIELDS)}",
            )
        return EVIDENCE_BUNDLE_DIGEST_PREFIX + hashlib.sha256(
            canonical_json(dict(bundle)).encode("utf-8")
        ).hexdigest()

    # ── audit read channel ───────────────────────────────────────────────

    def audit_entries(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        query = "SELECT seq, at, workspace_id, actor, action, outcome, code, subcode, detail_json FROM workspace_audit ORDER BY seq"
        if limit is not None:
            query += f" LIMIT {int(limit)}"
        with closing(self._aux()) as connection:
            rows = connection.execute(query).fetchall()
        return [
            {
                "seq": row["seq"], "at": row["at"], "workspace_id": row["workspace_id"],
                "actor": row["actor"], "action": row["action"], "outcome": row["outcome"],
                "code": row["code"], "subcode": row["subcode"], "detail": json.loads(row["detail_json"]),
            }
            for row in rows
        ]
