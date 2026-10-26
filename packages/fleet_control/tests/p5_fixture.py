"""Shared synthetic fixtures for the S2-P5 Gate Engine / Merge Controller tests.

All data is synthetic (S2 fixture namespace style). ``MergeWorld`` composes
the P1 store, P2 TaskWorld (Task FSM + Lease machinery), the P5 GateEngine
and MergeController on one event store with one movable clock, so predicate
and disposal tests can start from a fully queued candidate.
"""
from __future__ import annotations

import sys
import uuid
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "fleet_control"))

from fleet_control.effect_reconciler import TargetAdapter  # noqa: E402
from fleet_control.event_store import SQLiteEventStore  # noqa: E402
from fleet_control.gate_engine import GateEngine, GateTimeoutError  # noqa: E402
from fleet_control.merge_controller import MergeController  # noqa: E402
from p2_fixture import (  # noqa: E402
    BASE_COMMIT,
    DIGEST,
    SHA_A,
    TaskWorld,
    approval_record,
    iso,
)

POLICY_VERSION = "fleet.policy.v1.0.1"
EXECUTOR_VERSION = "fleet.executor.test"
EXECUTOR_VERSION_B = "fleet.executor.test-v2"
PR_HEAD = "c" * 40
MERGE_SHA = "a1b2c3d4e5f6a7b8c9d0a1b2c3d4e5f6a7b8c9d0"
REVERT_SHA = "f0e1d2c3b4a5f6e7d8c9f0e1d2c3b4a5f6e7d8c9"


def new_id() -> str:
    return str(uuid.uuid4())


class ScriptedGateExecutor:
    """Per-gate scripted executor; records call order.

    Script values: "pass"/"reject"/"escalate"/"error" outcomes, the string
    "timeout" (raises GateTimeoutError → no GateRecord, N03(d)), or an
    Exception instance to raise (executor fault → recorded as error).
    """

    def __init__(self, script: dict[str, object] | None = None, digest: str = DIGEST):
        self.script = dict(script or {})
        self.digest = digest
        self.calls: list[str] = []

    def run(self, gate_id: str, task_id: str, candidate: dict) -> dict:
        self.calls.append(gate_id)
        outcome = self.script.get(gate_id, "pass")
        if outcome == "timeout":
            raise GateTimeoutError(gate_id)
        if isinstance(outcome, Exception):
            raise outcome
        return {"result": outcome, "evidence_digest": self.digest}


def all_pass_executors(**script: object) -> dict[str, ScriptedGateExecutor]:
    return {gate_id: ScriptedGateExecutor(script) for gate_id in ("G0", "G1", "G2", "G3", "G4")}


class FakeVCS:
    """The trunk adapter behind the unique exit (records every call)."""

    def __init__(self):
        self.merges: list[str] = []
        self.reverts: list[str] = []

    def merge(self, candidate: dict) -> str:
        # Idempotent per candidate (crash-window contract, merge_controller docstring).
        self.merges.append(candidate["candidate_id"])
        return MERGE_SHA

    def revert(self, merge_commit_sha: str) -> str:
        self.reverts.append(merge_commit_sha)
        return REVERT_SHA


class FakeVerifier:
    def __init__(self, trunk_health: str = "green", commit_present: bool = True):
        self.trunk_health = trunk_health
        self.commit_present = commit_present
        self.calls: list[dict] = []

    def verify(self, merge: dict) -> dict:
        self.calls.append(dict(merge))
        return {"trunk_health": self.trunk_health, "commit_present": self.commit_present}


class RevertAdapter(TargetAdapter):
    """vcs/revert target for the P6 reconciler: evidence-driven answers."""

    system = "vcs"
    op = "revert"

    def __init__(self, vcs: FakeVCS):
        self.vcs = vcs

    def query(self, idempotency_key: str, request_digest: str) -> dict:
        if self.vcs.reverts:
            return {"status": "found_success", "target_ref": self.vcs.reverts[-1],
                    "detail": "revert commit present on trunk"}
        return {"status": "not_found"}

    def execute(self, payload_json: str) -> dict:
        raise AssertionError("unknown-capability revert effects must never be blind-sent")


class MergeWorld:
    """P2 TaskWorld + P5 engines on one store, one clock, one freeze state."""

    _UNSET = object()

    def __init__(
        self,
        tmpdir,
        *,
        protection: str = "unknown",
        authority_identities: tuple[str, ...] = ("human-1",),
        availability: dict | None = None,
        freeze_provider=None,
        inspection_provider=None,
        approval_authority=_UNSET,
    ):
        self.protection = protection
        self.authority_identities = set(authority_identities)
        self._taskworld = TaskWorld(
            Path(tmpdir), wip_limit=4, freeze_provider=self._late_frozen,
        )
        self.gates = GateEngine(
            self.store,
            policy_version=POLICY_VERSION,
            executor_version=EXECUTOR_VERSION,
            now_fn=lambda: self.now,
            aux_path=str(Path(tmpdir) / "gate_aux.sqlite3"),
        )
        self.merge = MergeController(
            self.store,
            gate_engine=self.gates,
            now_fn=lambda: self.now,
            aux_path=str(Path(tmpdir) / "merge_aux.sqlite3"),
            protection_provider=lambda: self.protection,
            availability=availability,
            freeze_provider=freeze_provider,
            inspection_provider=inspection_provider,
            # _UNSET → the default wired checker; explicit None → unwired
            # (fail-closed APPROVAL_AUTHORITY for the unwired-verifier test).
            approval_authority=(
                self._authority if approval_authority is MergeWorld._UNSET else approval_authority
            ),
        )

    # ── late-bound wiring ────────────────────────────────────────────────

    def _late_frozen(self) -> bool:
        # TaskController's freeze view: the merge controller's queue freeze.
        return self.merge.global_frozen()

    def _authority(self, identity: str, policy_version: str) -> bool:
        return identity in self.authority_identities and policy_version == POLICY_VERSION

    # ── TaskWorld delegation ─────────────────────────────────────────────

    @property
    def store(self) -> SQLiteEventStore:
        return self._taskworld.store

    @property
    def now(self):
        return self._taskworld.now

    @property
    def tasks(self):
        return self._taskworld.tasks

    @property
    def taskworld(self) -> TaskWorld:
        return self._taskworld

    def at(self) -> str:
        return self._taskworld.at()

    def advance(self, seconds: float) -> str:
        return self._taskworld.advance(seconds)

    def put(self, object_type: str, object_id: str, snapshot: dict, **kwargs) -> dict:
        return self._taskworld.put(object_type, object_id, snapshot, **kwargs)

    def snapshot_of(self, object_type: str, object_id: str) -> dict:
        return self._taskworld.snapshot_of(object_type, object_id)

    def objects_of(self, object_type: str) -> list[dict]:
        return self._taskworld.objects_of(object_type)

    # ── pipeline: task legally queued with MC-built candidate ────────────

    def queue_task(self, *, executors=None, run_gates=True, **task_kwargs) -> dict:
        """draft→…→merge_queued with the candidate built by MergeController.

        Returns {task_id, candidate_id, approval_id, candidate_sha}.
        ``run_gates``: True → run gates and advance to merge_queued;
        "run_only" → run the scripted gates but stop at validating (for
        missing-gate predicates the FSM must not advance, R06); False → no
        gate run at all, stop at validating (engine-level tests).
        """
        world = self._taskworld
        task_id = world.create_task(**task_kwargs)
        world.to_ready(task_id)
        workspace_id = world.create_workspace(task_id)
        session_id = new_id()
        world.dispatch(task_id, workspace_id, session_id)
        world.start_lease(workspace_id, session_id)
        world.to_running(task_id, workspace_id, session_id)
        world.to_submitted(task_id, workspace_id, session_id)
        built = self.merge.build_candidate(
            task_id,
            base_sha=BASE_COMMIT,
            pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[],
            at=self.at(),
        )
        candidate_id = built["candidate_id"]
        world.tasks.transition(
            task_id, 5, from_state="submitted", to_state="validating",
            actor="control_plane", evidence={"candidate_id": candidate_id}, at=self.at(),
        )
        if run_gates:
            self.gates.run_gates(
                task_id, candidate_id,
                executors=executors or all_pass_executors(), at=self.at(),
            )
        if run_gates is True:
            world.tasks.transition(
                task_id, 6, from_state="validating", to_state="awaiting_approval",
                actor="control_plane", evidence={"candidate_id": candidate_id}, at=self.at(),
            )
            approval_id = world.approve(task_id, candidate_id)
            world.tasks.transition(
                task_id, 7, from_state="awaiting_approval", to_state="merge_queued",
                actor="control_plane",
                evidence={"candidate_id": candidate_id, "approval_id": approval_id},
                at=self.at(),
            )
        else:
            # Engine/predicate tests stop at validating: the FSM refuses
            # validating→awaiting_approval without bound pass records (R06).
            approval_id = None
        return {
            "task_id": task_id, "workspace_id": workspace_id, "session_id": session_id,
            "candidate_id": candidate_id, "approval_id": approval_id,
            "candidate_sha": built["candidate_sha"],
        }

    def queue_two_tasks(self, **kwargs) -> tuple[dict, dict]:
        """Two queued tasks: the first is the queue head, the second follows."""
        first = self.queue_task(**kwargs)
        second = self.queue_task(**kwargs)
        return first, second

    def approve_extra(self, task_id: str, candidate_id: str, **kwargs) -> str:
        """Create an additional ApprovalRecord directly (predicate variants)."""
        candidate = self.snapshot_of("MergeCandidate", candidate_id)
        record = approval_record(
            task_id, candidate,
            valid_until=kwargs.pop("valid_until", iso(self.now + timedelta(hours=72))),
            **kwargs,
        )
        self.put("ApprovalRecord", record["approval_id"], record)
        return record["approval_id"]
