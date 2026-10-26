"""Shared fixtures for the S2-P4 workspace / exec-gateway / broker tests.

ExecWorld wires the P2 task/lease chain (reusing the p2 fixture style) to a
REAL local git repository: the workspace manager creates an actual branch
and worktree, so path-escape and CAS tests run against a genuine tree. All
credentials used anywhere are synthetic (SYNTHETIC-* / documented fake
formats); nothing here is a real secret.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "fleet_control"))

from fleet_control.credential_broker import CredentialBroker  # noqa: E402
from fleet_control.exec_gateway import (  # noqa: E402
    ExecGateway,
    LimitPolicy,
    LoadedRegistry,
    default_dryrun_registry,
    load_tool_registry,
)
from fleet_control.lease_manager import LeaseManager  # noqa: E402
from fleet_control.task_controller import TaskController  # noqa: E402
from fleet_control.event_store import SQLiteEventStore  # noqa: E402
from fleet_control.workspace_manager import LocalGitVcs, WorkspaceManager  # noqa: E402
from p2_fixture import TaskWorld, iso, new_id, task_snapshot, T0  # noqa: E402

EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
SESSION_A = None  # per-world

SYNTHETIC_SECRETS = {
    "password": "SYNTHETIC-PASSWORD-7f3a9c2b1d4e",
    "aws_like": "AKIASYNTHETICEXAMPLE",
    "github_like": "ghp_SYNTHETIC0123456789abcdefghijklmn",
    "slack_like": "xoxb-SYNTHETIC-not-a-real-token",
    "google_like": "AIzaSYNTHETIC1234567890abcdefghijklmnop",
    "bearer": "Bearer SYNTHETIC.BEARER.TOKEN.abc123",
    "pem": "-----BEGIN SYNTHETIC PRIVATE KEY-----\nZmFrZS1rZXktbm90LXJlYWw=\n-----END SYNTHETIC PRIVATE KEY-----",
    "plain": "SYNTHETIC-SECRET-VALUE-deadbeef",
}


def git(*args: str, cwd: str) -> str:
    completed = subprocess.run(
        ("git", "-C", cwd, *args), capture_output=True, text=True, shell=False, timeout=60,
        env={**os.environ, "GIT_AUTHOR_NAME": "fleet-test", "GIT_AUTHOR_EMAIL": "fleet@test.invalid",
             "GIT_COMMITTER_NAME": "fleet-test", "GIT_COMMITTER_EMAIL": "fleet@test.invalid"},
    )
    if completed.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {completed.stderr}")
    return completed.stdout.strip()


def init_repo(tmpdir: str) -> tuple[str, str]:
    """Create a real repo with one base commit; returns (repo_root, base_commit)."""
    repo = str(Path(tmpdir) / "repo")
    os.makedirs(repo)
    git("init", "-q", cwd=repo)
    Path(repo, "README.md").write_text("base\n", encoding="utf-8")
    git("add", ".", cwd=repo)
    git("commit", "-q", "-m", "base", cwd=repo)
    return repo, git("rev-parse", "HEAD", cwd=repo)


class ExecWorld(TaskWorld):
    """TaskWorld + a real-git WorkspaceManager + gateway over the dry-run registry."""

    def __init__(self, tmpdir, *, env_whitelist=(), limits=None, proxy_enabled=False,
                 policy_registry_version="fleet.tools.dryrun.v1"):
        super().__init__(tmpdir)
        self.tmpdir = str(tmpdir)
        self.repo_root, self.base_commit = init_repo(tmpdir)
        self.vcs = LocalGitVcs(self.repo_root)
        self.worktree_root = str(Path(tmpdir) / "worktrees")
        self.workspaces = WorkspaceManager(
            self.store, vcs=self.vcs, worktree_root=self.worktree_root,
            now_fn=lambda: self.now,
            aux_path=str(Path(tmpdir) / "workspace_aux.sqlite3"),
        )
        entries = default_dryrun_registry()
        self.registry: LoadedRegistry = load_tool_registry(entries)
        self.gateway = ExecGateway(
            self.store, self.registry,
            policy_registry_version=policy_registry_version,
            env_whitelist=env_whitelist,
            limits=limits or LimitPolicy(),
            proxy_enabled=proxy_enabled,
            now_fn=lambda: self.now,
            aux_path=str(Path(tmpdir) / "exec_aux.sqlite3"),
        )

    # ── real-workspace pipeline to running (P4 flavor of drive_to) ──────

    def drive_running_real(self):
        """task → ready → real workspace → assigned → lease gen1 active → running."""
        task_id = self.create_task()
        self.to_ready(task_id)
        workspace_id = new_id()
        snapshot = self.workspaces.create_workspace(
            workspace_id, task_id, self.base_commit, at=self.at(),
        )
        session_id = new_id()
        self.tasks.transition(
            task_id, 2, from_state="ready", to_state="assigned", actor="control_plane",
            evidence={"dispatch": {"workspace_id": workspace_id, "session_id": session_id,
                                   "claimed_paths": ["docs/design"]}},
            at=self.at(),
        )
        self.start_lease(workspace_id, session_id)
        self.tasks.transition(
            task_id, 3, from_state="assigned", to_state="running", actor="control_plane",
            evidence={"lease_record": {"workspace_id": workspace_id, "generation": 1}},
            at=self.at(),
        )
        return {
            "task_id": task_id, "workspace_id": workspace_id, "session_id": session_id,
            "worktree": snapshot["worktree_path"], "branch": snapshot["branch"],
        }

    def spec(self, handle: dict, **overrides) -> dict:
        """A fully valid ExecSpec against the running session's workspace."""
        base = {
            "spec_version": "fleet.exec.v1",
            "session_id": handle["session_id"],
            "tool": "git_read",
            "args": {"op": "status"},
            "cwd": handle["worktree"],
            "env": {},
            "net": "none",
            "timeout_ms": 60000,
            "limits": {"max_pids": 64, "max_memory_mb": 512, "max_output_bytes": 65536},
            "fence_generation": 1,
        }
        base.update(overrides)
        return base


@contextmanager
def no_spawn():
    """Assert zero process derivation: any spawn attempt fails the test.

    Covers the spawn surfaces a real adapter could use; the dry-run
    gateway must never touch any of them.
    """
    forbidden = {}
    for name in ("Popen", "run", "call", "check_call", "check_output", "getoutput", "getstatusoutput"):
        if hasattr(subprocess, name):
            forbidden[("subprocess", name)] = getattr(subprocess, name)
    for name in ("system", "posix_spawn", "fork", "forkpty", "execv", "execve", "execvp"):
        if hasattr(os, name):
            forbidden[("os", name)] = getattr(os, name)

    def _blocked(name):
        def _raise(*args, **kwargs):
            raise AssertionError(f"process spawn attempted via {name}")
        return _raise

    for (module, name), original in forbidden.items():
        target = subprocess if module == "subprocess" else os
        setattr(target, name, _blocked(f"{module}.{name}"))
    try:
        yield
    finally:
        for (module, name), original in forbidden.items():
            target = subprocess if module == "subprocess" else os
            setattr(target, name, original)


def test_op_entry(**overrides) -> dict:
    """The OQ-6 test op: echo with a secret-shaped passthrough surface."""
    entry = {
        "op_id": "op_test_echo",
        "param_schema": {
            "message": {"type": "string", "max_length": 1024, "required": True},
            "repeat": {"type": "integer", "minimum": 1, "maximum": 8, "required": False},
        },
        "output_schema": {
            "echo": {"type": "string", "max_length": 8192, "required": False},
            "lines": {"type": "integer", "minimum": 0, "maximum": 1000000, "required": False},
            "context": {"type": "object", "required": False},
        },
        "scope": {"tasks": ["*"]},
        "ttl_s": 300,
        "audit": "required",
        "sanitizers": ["structured_secret_keys", "secret_patterns"],
    }
    entry.update(overrides)
    return entry


def echo_executor(entry, params, task_id):
    repeat = params.get("repeat", 1)
    return {
        "echo": " ".join([params["message"]] * repeat),
        "lines": repeat,
        "context": {"task": task_id, "password": "SYNTHETIC-PASSWORD-7f3a9c2b1d4e"},
    }
