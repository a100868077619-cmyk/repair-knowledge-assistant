"""Shared synthetic fixtures for the S2-P2 Task Controller / Lease Manager tests.

All data is synthetic (the S2-P1 fixture namespace style); the TaskWorld
helper drives tasks through legal §C-02 pipelines with minimal valid
evidence so table tests can start from any state.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "fleet_control"))

from fleet_control.event_store import SQLiteEventStore  # noqa: E402
from fleet_control.lease_manager import LeaseManager  # noqa: E402
from fleet_control.task_controller import TaskController  # noqa: E402

BASE_COMMIT = "b" * 40
SHA_A = "a" * 40
SHA_B = "c" * 40
SHA_C = "d" * 40
DIGEST = "e" * 64
T0 = datetime(2026, 10, 26, 12, 0, 0, tzinfo=timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


def iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def task_snapshot(state="draft", *, task_id=None, allowed_paths=None, max_wall_ms=3_600_000,
                  max_attempts=3):
    return {
        "task_id": task_id or new_id(),
        "title": "Synthetic S2-P2 task",
        "intent": "Exercise the frozen §C-02 transition table",
        "risk_level": "low",
        "allowed_paths": allowed_paths or ["docs/design"],
        "acceptance": {"criteria": ["table row exercised"]},
        "budget": {
            "max_tokens": 1000,
            "max_cost": {"amount": 0, "currency": "USD"},
            "max_wall_ms": max_wall_ms,
            "max_attempts": max_attempts,
        },
        "state": state,
        "base_commit": BASE_COMMIT,
    }


def workspace_snapshot(workspace_id, task_id, *, freeze_status="none"):
    return {
        "workspace_id": workspace_id,
        "task_id": task_id,
        "base_commit": BASE_COMMIT,
        "branch": f"task/{task_id}",
        "worktree_path": f"/tmp/wt/{workspace_id}",
        "owner_uid": "9999",
        "freeze_status": freeze_status,
    }


def commit_record(task_id, workspace_id, generation, *, record_id=None):
    return {
        "record_id": record_id or new_id(),
        "commit_sha": SHA_A,
        "parent_shas": [BASE_COMMIT],
        "task_id": task_id,
        "workspace_id": workspace_id,
        "lease_generation": generation,
        "registered_at": iso(T0),
        "source": "control_plane",
        "trailer_match": True,
    }


def put_commit(world, task_id, workspace_id, generation) -> str:
    record = commit_record(task_id, workspace_id, generation)
    world.put("CommitRecord", record["record_id"], record)
    return record["record_id"]


def merge_candidate(task_id, *, candidate_id=None):
    return {
        "candidate_id": candidate_id or new_id(),
        "task_id": task_id,
        "base_sha": BASE_COMMIT,
        "pr_head_sha": SHA_B,
        "queue_predecessor_shas": [],
        "candidate_sha": SHA_C,
        "created_at": iso(T0),
        "status": "active",
    }


def gate_record(task_id, candidate, gate_id, *, result="pass", invalidated_at=None):
    return {
        "gate_record_id": new_id(),
        "gate_id": gate_id,
        "task_id": task_id,
        "candidate_sha": candidate["candidate_sha"],
        "base_sha": candidate["base_sha"],
        "pr_head_sha": candidate["pr_head_sha"],
        "policy_version": "fleet.policy.v1.0.1",
        "executor_version": "fleet.executor.test",
        "result": result,
        "evidence_digest": DIGEST,
        "started_at": iso(T0),
        "finished_at": iso(T0 + timedelta(seconds=1)),
        "invalidated_at": invalidated_at,
    }


def approval_record(task_id, candidate, *, valid_until, issuer_type="human",
                    result="approve", revoked_at=None):
    return {
        "approval_id": new_id(),
        "task_id": task_id,
        "issuer": {"identity": "human-1", "type": issuer_type},
        "authority_ref": {"policy_version": "fleet.policy.v1.0.1"},
        "result": result,
        "binding": {
            "candidate_sha": candidate["candidate_sha"],
            "base_sha": candidate["base_sha"],
            "pr_head_sha": candidate["pr_head_sha"],
            "policy_version": "fleet.policy.v1.0.1",
        },
        "issued_at": iso(T0),
        "valid_until": valid_until,
        "revoked_at": revoked_at,
    }


def merge_record(candidate_id, *, trunk_health="green", commit_present=True):
    return {
        "merge_id": new_id(),
        "candidate_id": candidate_id,
        "merged_at": iso(T0),
        "merge_commit_sha": SHA_B,
        "post_verify": {"trunk_health": trunk_health, "commit_present": commit_present},
    }


class RecordingSupervisor:
    """C-08 steps ②–③ stand-in; records call order."""

    def __init__(self, *, confirm_result=True, fail_terminate=False):
        self.calls: list[tuple] = []
        self.confirm_result = confirm_result
        self.fail_terminate = fail_terminate

    def terminate(self, workspace_id, generation):
        self.calls.append(("terminate", workspace_id, generation))
        if self.fail_terminate:
            raise RuntimeError("namespace kill failed")

    def confirm(self, workspace_id, generation):
        self.calls.append(("confirm", workspace_id, generation))
        return self.confirm_result


def static_bundle(diff="diff --git a/f b/f", untracked=("notes.txt",), fingerprint="wsl-env-2026-10-26"):
    return {
        "git_diff_snapshot": diff,
        "untracked_files": list(untracked),
        "environment_fingerprint": fingerprint,
    }


class TaskWorld:
    """One isolated event store + both controllers with a movable clock."""

    def __init__(self, tmpdir, *, wip_limit=4, heartbeat_interval_s=30, ttl_s=120,
                 freeze_provider=None):
        self.now = T0
        self.db_path = str(Path(tmpdir) / "fleet.sqlite3")
        self.store = SQLiteEventStore(self.db_path)
        self.tasks = TaskController(
            self.store, wip_limit=wip_limit, now_fn=lambda: self.now,
            freeze_provider=freeze_provider,
            aux_path=str(Path(tmpdir) / "task_aux.sqlite3"),
        )
        self.leases = LeaseManager(
            self.store, self.tasks, now_fn=lambda: self.now,
            heartbeat_interval_s=heartbeat_interval_s, ttl_s=ttl_s,
            aux_path=str(Path(tmpdir) / "lease_aux.sqlite3"),
        )

    # ── clock ────────────────────────────────────────────────────────────

    def at(self) -> str:
        return iso(self.now)

    def advance(self, seconds: float) -> str:
        self.now = self.now + timedelta(seconds=seconds)
        return iso(self.now)

    # ── object helpers ───────────────────────────────────────────────────

    def put(self, object_type: str, object_id: str, snapshot: dict, *, actor="control_plane"):
        spec = {
            "type": "object_created",
            "object_type": object_type,
            "object_id": object_id,
            "actor": actor,
            "version_before": None,
            "version_after": 1,
            "object_snapshot": snapshot,
        }
        return self.store.commit_transition(object_type, object_id, 1, [spec], created_at=self.at())

    def create_workspace(self, task_id, *, workspace_id=None, freeze_status="none") -> str:
        workspace_id = workspace_id or new_id()
        self.put("Workspace", workspace_id, workspace_snapshot(workspace_id, task_id, freeze_status=freeze_status))
        return workspace_id

    def create_task(self, **kwargs) -> str:
        snapshot = task_snapshot(**kwargs)
        self.tasks.create_task(snapshot, at=self.at())
        return snapshot["task_id"]

    def snapshot_of(self, object_type: str, object_id: str) -> dict:
        with closing(sqlite3.connect(self.db_path)) as connection:
            row = connection.execute(
                "SELECT state_json FROM objects WHERE object_type=? AND object_id=?",
                (object_type, object_id),
            ).fetchone()
        return json.loads(row[0])

    def objects_of(self, object_type: str) -> list[dict]:
        with closing(sqlite3.connect(self.db_path)) as connection:
            rows = connection.execute(
                "SELECT object_id, state_json FROM objects WHERE object_type=?",
                (object_type,),
            ).fetchall()
        return [{"object_id": row[0], "snapshot": json.loads(row[1])} for row in rows]

    # ── pipeline steps (expected_version follows the fixed legal path) ──

    def to_ready(self, task_id):
        return self.tasks.transition(
            task_id, 1, from_state="draft", to_state="ready", actor="lead",
            evidence={"task_card": {"base_frozen": True, "base_commit": BASE_COMMIT}},
            at=self.at(),
        )

    def dispatch(self, task_id, workspace_id, session_id, *, claimed=None):
        return self.tasks.transition(
            task_id, 2, from_state="ready", to_state="assigned", actor="control_plane",
            evidence={"dispatch": {
                "workspace_id": workspace_id,
                "session_id": session_id,
                "claimed_paths": claimed or ["docs/design"],
            }},
            at=self.at(),
        )

    def start_lease(self, workspace_id, session_id):
        issued = self.leases.issue(workspace_id, session_id, at=self.at())
        self.leases.activate(workspace_id, session_id, at=self.at())
        return issued

    def to_running(self, task_id, workspace_id, session_id, *, version=3):
        return self.tasks.transition(
            task_id, version, from_state="assigned", to_state="running", actor="control_plane",
            evidence={"lease_record": {"workspace_id": workspace_id, "generation": 1}},
            at=self.at(),
        )

    def to_submitted(self, task_id, workspace_id, session_id, *, version=4, generation=1, bundle=None):
        put_commit(self, task_id, workspace_id, generation)
        return self.tasks.transition(
            task_id, version, from_state="running", to_state="submitted", actor="worker",
            evidence={"bundle": bundle or {"artifacts": ["diff", "untracked", "env"]}},
            at=self.at(),
        )

    def to_validating(self, task_id, *, version=5, candidate_id=None) -> str:
        candidate_id = candidate_id or new_id()
        self.put("MergeCandidate", candidate_id, merge_candidate(task_id, candidate_id=candidate_id))
        self.tasks.transition(
            task_id, version, from_state="submitted", to_state="validating", actor="control_plane",
            evidence={"candidate_id": candidate_id}, at=self.at(),
        )
        return candidate_id

    def add_pass_gates(self, task_id, candidate):
        for gate_id in ("G0", "G1", "G2", "G3", "G4"):
            record = gate_record(task_id, candidate, gate_id)
            self.put("GateRecord", record["gate_record_id"], record)

    def candidate_snapshot(self, candidate_id):
        return self.snapshot_of("MergeCandidate", candidate_id)

    def to_awaiting_approval(self, task_id, candidate_id, *, version=6):
        self.add_pass_gates(task_id, self.candidate_snapshot(candidate_id))
        return self.tasks.transition(
            task_id, version, from_state="validating", to_state="awaiting_approval",
            actor="control_plane", evidence={"candidate_id": candidate_id}, at=self.at(),
        )

    def approve(self, task_id, candidate_id, *, valid_until=None, **kwargs) -> str:
        candidate = self.candidate_snapshot(candidate_id)
        record = approval_record(
            task_id, candidate,
            valid_until=valid_until or iso(self.now + timedelta(hours=72)), **kwargs,
        )
        self.put("ApprovalRecord", record["approval_id"], record)
        return record["approval_id"]

    def to_merge_queued(self, task_id, candidate_id, *, approval_id=None, version=7):
        return self.tasks.transition(
            task_id, version, from_state="awaiting_approval", to_state="merge_queued",
            actor="control_plane",
            evidence={"candidate_id": candidate_id, "approval_id": approval_id},
            at=self.at(),
        )

    def to_completed(self, task_id, candidate_id, *, approval_id=None, version=8,
                     merge=None):
        merge = merge or merge_record(candidate_id)
        self.put("Merge", merge["merge_id"], merge)
        return self.tasks.transition(
            task_id, version, from_state="merge_queued", to_state="completed", actor="control_plane",
            evidence={
                "candidate_id": candidate_id,
                "merge_id": merge["merge_id"],
                "effect_snapshot": [],
            },
            at=self.at(),
        )

    # ── arbitrary-state driver for table tests ───────────────────────────

    def drive_to(self, state: str, **task_kwargs) -> tuple[str, dict]:
        """Create a task and drive it legally to the requested state.

        Returns (task_id, context) where context carries the workspace,
        session, candidate, approval and merge handles the path created.
        """
        task_id = self.create_task(**task_kwargs)
        context: dict = {}
        if state == "draft":
            return task_id, context
        self.to_ready(task_id)
        if state == "ready":
            return task_id, context
        if state == "blocked":
            self.tasks.transition(
                task_id, 2, from_state="ready", to_state="blocked", actor="human",
                evidence={"suspend_record": {"reason": "waiting on external answer"}},
                at=self.at(),
            )
            return task_id, context
        if state == "failed":
            self.tasks.transition(
                task_id, 2, from_state="ready", to_state="failed", actor="control_plane",
                evidence={"failure_record": {"reason": "unrecoverable upstream loss", "cause": "unrecoverable"}},
                at=self.at(),
            )
            return task_id, context
        if state == "cancel_requested":
            self.tasks.transition(
                task_id, 2, from_state="ready", to_state="cancel_requested", actor="lead",
                evidence={"cancel_audit": {"reason": "superseded"}, "effect_snapshot": []},
                at=self.at(),
            )
            return task_id, context
        if state == "cancelled":
            self.tasks.transition(
                task_id, 2, from_state="ready", to_state="cancel_requested", actor="lead",
                evidence={"cancel_audit": {"reason": "superseded"}, "effect_snapshot": []},
                at=self.at(),
            )
            self.tasks.transition(
                task_id, 3, from_state="cancel_requested", to_state="cancelled", actor="control_plane",
                evidence={"reconciliation_record": {"not_occurred": True}},
                at=self.at(),
            )
            return task_id, context
        if state == "quarantined":
            self.tasks.transition(
                task_id, 2, from_state="ready", to_state="quarantined", actor="control_plane",
                evidence={
                    "cause": "integrity_violation",
                    "bundle": {"records": ["integrity-report"]},
                    "human_decision": {"by": "human-1", "at": self.at(), "conclusion": "quarantine concurred"},
                },
                at=self.at(),
            )
            return task_id, context

        workspace_id = self.create_workspace(task_id)
        session_id = new_id()
        context.update(workspace_id=workspace_id, session_id=session_id)
        self.dispatch(task_id, workspace_id, session_id)
        if state == "assigned":
            return task_id, context
        self.start_lease(workspace_id, session_id)
        self.to_running(task_id, workspace_id, session_id)
        if state == "running":
            return task_id, context
        if state == "recovery_required":
            self.tasks.transition(
                task_id, 4, from_state="running", to_state="recovery_required",
                actor="control_plane",
                evidence={"event_record": {"reason": "crash", "detail": "worker lost"}},
                at=self.at(),
            )
            return task_id, context
        self.to_submitted(task_id, workspace_id, session_id)
        if state == "submitted":
            return task_id, context
        candidate_id = self.to_validating(task_id)
        context["candidate_id"] = candidate_id
        if state == "validating":
            return task_id, context
        if state == "escalated":
            candidate = self.candidate_snapshot(candidate_id)
            escalate_gate = gate_record(task_id, candidate, "G3", result="escalate")
            self.put("GateRecord", escalate_gate["gate_record_id"], escalate_gate)
            self.tasks.transition(
                task_id, 6, from_state="validating", to_state="escalated",
                actor="control_plane",
                evidence={"gate_record_id": escalate_gate["gate_record_id"]},
                at=self.at(),
            )
            return task_id, context
        self.to_awaiting_approval(task_id, candidate_id)
        if state == "awaiting_approval":
            return task_id, context
        approval_id = self.approve(task_id, candidate_id)
        context["approval_id"] = approval_id
        self.to_merge_queued(task_id, candidate_id, approval_id=approval_id)
        if state == "merge_queued":
            return task_id, context
        if state == "completed":
            self.to_completed(task_id, candidate_id, approval_id=approval_id)
            return task_id, context
        raise ValueError(f"drive_to cannot reach {state!r}")
