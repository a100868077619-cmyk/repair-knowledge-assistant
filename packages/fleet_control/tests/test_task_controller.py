"""S2-P2 Task Controller tests (§C-01 Task Schema, §C-02 Task FSM, §C-14).

Coverage: the frozen §C-02 transition table row by row (every row accepts
its contract evidence and every non-table (from, to) pair is rejected),
expected_version optimistic concurrency, per-row evidence validation
against store-resident records, the P2-4 state-only snapshot rule, and the
fail-closed audit path.

These are slice-level (UT) evidences: the transition engine itself is the
P1 event store, whose N11/N12/N19/N25 contract tests remain authoritative.
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_fixture import (  # noqa: E402
    BASE_COMMIT,
    RecordingSupervisor,
    TaskWorld,
    approval_record,
    gate_record,
    merge_candidate,
    merge_record,
    new_id,
    put_commit,
)

from fleet_control.event_store import FleetStoreError, SQLiteEventStore  # noqa: E402
from fleet_control.task_controller import (  # noqa: E402
    TASK_STATES,
    TRANSITION_ROWS,
    TaskController,
    TaskControllerError,
    legal_targets,
    resolve_row,
)

# ── the §C-02 table, independently transcribed for the row-by-row test ─────
# row_id → list of (from_state, to_state, actor, evidence-kind) the row must
# accept; sources/targets mirror the frozen table, not the code.
ROADS = {
    "R01": [("draft", "ready", "lead", "task_card")],
    "R02": [("ready", "assigned", "control_plane", "dispatch")],
    "R03": [("assigned", "running", "control_plane", "lease_record")],
    "R04": [("running", "submitted", "worker", "bundle")],
    "R05": [("submitted", "validating", "control_plane", "candidate_id")],
    "R06": [("validating", "awaiting_approval", "control_plane", "candidate_id")],
    "R07": [("validating", "running", "control_plane", "gate_record_id")],
    "R08": [("validating", "escalated", "control_plane", "gate_record_id")],
    "R09": [
        ("escalated", "running", "human", "disposition"),
        ("escalated", "failed", "human", "disposition"),
        ("escalated", "quarantined", "human", "disposition"),
    ],
    "R10": [("awaiting_approval", "merge_queued", "control_plane", "candidate_id")],
    "R11": [("awaiting_approval", "validating", "control_plane", "candidate_id")],
    "R12": [("merge_queued", "completed", "control_plane", "merge_id")],
    "R13": [("merge_queued", "recovery_required", "control_plane", "recovery_entry")],
    "R14": [("recovery_required", "failed", "control_plane", "effect_snapshot")],
    "R15": [("running", "recovery_required", "control_plane", "event_record")],
    "R16": [
        ("recovery_required", "merge_queued", "human", "recovery_exit"),
        ("recovery_required", "escalated", "human", "recovery_exit"),
        ("recovery_required", "completed", "human", "recovery_exit"),
        ("recovery_required", "quarantined", "human", "recovery_exit"),
    ],
    "R17": [
        ("quarantined", "merge_queued", "human", "investigation"),
        ("quarantined", "failed", "human", "investigation"),
        ("quarantined", "escalated", "human", "investigation"),
    ],
    "R18": [("ready", "quarantined", "control_plane", "cause")],
    "R19": [("ready", "cancel_requested", "lead", "cancel_audit")],
    "R20": [("cancel_requested", "cancelled", "control_plane", "reconciliation_record")],
    "R21": [("ready", "blocked", "human", "suspend_record")],
    "R22": [("blocked", "ready", "human", "resume_record")],
    "R23": [("ready", "failed", "control_plane", "failure_record")],
}

RECOVERY_GATE = lambda world, effects=None: {  # noqa: E731
    "root_cause": "post-verify red, external commit; compensated",
    "effect_snapshot": effects or [],
    "trunk_verdict": {"trunk_health": "green"},
    "human_approval": {"by": "human-1", "at": world.at()},
}


def expected_legal_pairs() -> set[tuple[str, str]]:
    """The §C-02 table fully expanded, transcribed independently of the code.

    Dedicated rows come from ROADS; the 任意 rows (quarantined /
    cancel_requested / blocked / failed) expand over every non-terminal
    source state, minus the pairs the dedicated rows already own (first
    match wins: escalated/recovery_required exits).
    """
    pairs: set[tuple[str, str]] = set()
    for entries in ROADS.values():
        for from_state, to_state, _, _ in entries:
            pairs.add((from_state, to_state))
    non_terminal = [s for s in TASK_STATES if s not in ("completed", "failed", "cancelled", "quarantined")]
    for source in non_terminal:
        pairs.add((source, "quarantined"))
        if source != "cancel_requested":
            pairs.add((source, "cancel_requested"))
        if source != "blocked":
            pairs.add((source, "blocked"))
            pairs.add(("blocked", source))
        if source != "failed":
            pairs.add((source, "failed"))
    return pairs


def tmp_world(test, **kwargs) -> TaskWorld:
    tmpdir = test.enterContext(tempfile.TemporaryDirectory())
    return TaskWorld(tmpdir, **kwargs)


def step_auto(world: TaskWorld, task_id: str, to_state: str, actor: str, evidence: dict,
              *, from_state: str | None = None):
    """Transition with the version read from the current projection."""
    current = world.tasks.current_state(task_id)
    return world.tasks.transition(
        task_id, current["version"],
        from_state=from_state or current["state"], to_state=to_state,
        actor=actor, evidence=evidence, at=world.at(),
    )


class TableShapeTest(unittest.TestCase):
    def test_table_has_23_rows_in_contract_order(self):
        self.assertEqual(
            [row.row_id for row in TRANSITION_ROWS],
            [f"R{n:02d}" for n in range(1, 24)],
        )

    def test_resolved_legal_set_matches_the_transcribed_table(self):
        resolved = {
            (source, target)
            for source in TASK_STATES
            for target in legal_targets(source)
        }
        self.assertEqual(resolved, expected_legal_pairs())
        # 77 legal pairs out of 16×16; every other pair must be rejected.
        self.assertEqual(len(resolved), 77)

    def test_self_transitions_and_terminal_states_have_no_rows(self):
        for state in TASK_STATES:
            self.assertIsNone(resolve_row(state, state))
        # completed/failed/cancelled are true terminal states; quarantined
        # keeps its dedicated §C-02 mis-quarantine exits (R17).
        for terminal in ("completed", "failed", "cancelled"):
            self.assertEqual(legal_targets(terminal), frozenset())
        self.assertEqual(legal_targets("quarantined"), frozenset({"merge_queued", "failed", "escalated"}))


class TableHappyPathTest(unittest.TestCase):
    @staticmethod
    def _evidence(world: TaskWorld, kind: str, ctx: dict) -> dict:
        at = world.at()
        if kind == "task_card":
            return {"task_card": {"base_frozen": True, "base_commit": BASE_COMMIT}}
        if kind == "dispatch":
            return {"dispatch": {"workspace_id": ctx["workspace_id"], "session_id": ctx["session_id"],
                                 "claimed_paths": ["docs/design"]}}
        if kind == "lease_record":
            return {"lease_record": {"workspace_id": ctx["workspace_id"], "generation": 1}}
        if kind == "bundle":
            return {"bundle": {"artifacts": ["diff", "untracked", "env"]}}
        if kind == "candidate_id":
            return {"candidate_id": ctx["candidate_id"]}
        if kind == "gate_record_id":
            return {"gate_record_id": ctx["gate_record_id"]}
        if kind == "disposition":
            return {"disposition": {"conclusion": "human disposal conclusion"}}
        if kind == "recovery_exit":
            evidence = {"disposition": {"conclusion": "四要素解除"}}
            evidence.update(RECOVERY_GATE(world))
            return evidence
        if kind == "merge_id":
            return {"candidate_id": ctx["candidate_id"], "merge_id": ctx["merge_id"],
                    "effect_snapshot": ctx.get("effect_snapshot", [])}
        if kind == "recovery_entry":
            return {"candidate_id": ctx["candidate_id"], "merge_id": ctx["merge_id"],
                    "verification_record": {"checked": True},
                    "s0_alert": {"channel": "S0", "at": world.at()},
                    "effect_snapshot": []}
        if kind == "effect_snapshot":
            revert = {"effect_id": new_id(), "op": "revert", "state": "reconciled"}
            return {
                "effect_snapshot": [revert],
                "revert_trunk_verification": {"commit_present": True},
                **RECOVERY_GATE(world, [revert]),
            }
        if kind == "event_record":
            return {"event_record": {"reason": "crash", "detail": "worker lost"}}
        if kind == "investigation":
            return {"investigation": {"conclusion": "误隔离,澄清完成"}}
        if kind == "cause":
            return {"cause": "integrity_violation", "bundle": {"records": ["r"]},
                    "human_decision": {"by": "human-1", "at": at, "conclusion": "ok"}}
        if kind == "cancel_audit":
            return {"cancel_audit": {"reason": "superseded"}, "effect_snapshot": []}
        if kind == "reconciliation_record":
            return {"reconciliation_record": {"not_occurred": True}}
        if kind == "suspend_record":
            return {"suspend_record": {"reason": "waiting on upstream"}}
        if kind == "resume_record":
            return {"resume_record": {"reason": "upstream answered"}}
        if kind == "failure_record":
            return {"failure_record": {"reason": "unrecoverable", "cause": "unrecoverable"}}
        raise AssertionError(kind)

    def _prepare_source(self, world: TaskWorld, from_state: str, row_id: str) -> tuple[str, dict]:
        task_id, ctx = world.drive_to(from_state)
        if row_id == "R02":
            # ready→assigned needs a fresh, unleased workspace.
            ctx["workspace_id"] = world.create_workspace(task_id)
            ctx["session_id"] = new_id()
        elif row_id == "R03":
            # assigned→running needs the dispatched session's active lease.
            world.start_lease(ctx["workspace_id"], ctx["session_id"])
        elif row_id == "R04":
            # running→submitted needs a CommitRecord at the current generation.
            put_commit(world, task_id, ctx["workspace_id"], 1)
        elif row_id == "R05":
            # submitted→validating needs an active candidate.
            candidate = merge_candidate(task_id)
            world.put("MergeCandidate", candidate["candidate_id"], candidate)
            ctx["candidate_id"] = candidate["candidate_id"]
        elif row_id == "R06":
            # validating→awaiting_approval needs G0–G4 pass records.
            world.add_pass_gates(task_id, world.candidate_snapshot(ctx["candidate_id"]))
        elif row_id == "R10":
            # awaiting_approval→merge_queued needs a valid human approval.
            world.approve(task_id, ctx["candidate_id"])
        elif row_id == "R07":
            candidate = world.candidate_snapshot(ctx["candidate_id"])
            reject = gate_record(task_id, candidate, "G1", result="reject")
            world.put("GateRecord", reject["gate_record_id"], reject)
            ctx["gate_record_id"] = reject["gate_record_id"]
        elif row_id == "R08":
            candidate = world.candidate_snapshot(ctx["candidate_id"])
            escalate = gate_record(task_id, candidate, "G3", result="escalate")
            world.put("GateRecord", escalate["gate_record_id"], escalate)
            ctx["gate_record_id"] = escalate["gate_record_id"]
        elif row_id == "R11":
            # Expiry leg: bind the approval, then let it pass valid_until.
            world.approve(task_id, ctx["candidate_id"])
            world.advance(timedelta(hours=73).total_seconds())
        elif row_id in ("R12", "R13"):
            merge = merge_record(ctx["candidate_id"])
            if row_id == "R13":
                merge["post_verify"] = {"trunk_health": "red", "commit_present": True}
            world.put("Merge", merge["merge_id"], merge)
            ctx["merge_id"] = merge["merge_id"]
        elif row_id == "R16":
            # Recovery with a merge in play: merge_queued → R13 (red merge)
            # → recovery_required. A second green merge stands by for the
            # completed exit (合并存在且 green).
            task_id, ctx = world.drive_to("merge_queued")
            red = merge_record(ctx["candidate_id"], trunk_health="red", commit_present=True)
            world.put("Merge", red["merge_id"], red)
            version = world.tasks.current_state(task_id)["version"]
            world.tasks.transition(
                task_id, version, from_state="merge_queued", to_state="recovery_required",
                actor="control_plane",
                evidence={"candidate_id": ctx["candidate_id"], "merge_id": red["merge_id"],
                          "verification_record": {"checked": True},
                          "s0_alert": {"channel": "S0", "at": world.at()},
                          "effect_snapshot": []},
                at=world.at(),
            )
            green = merge_record(ctx["candidate_id"])
            world.put("Merge", green["merge_id"], green)
            ctx["green_merge_id"] = green["merge_id"]
        return task_id, ctx

    def test_every_table_row_accepts_its_contract_evidence(self):
        plan = [
            ("R01", "draft"), ("R02", "ready"), ("R03", "assigned"),
            ("R04", "running"), ("R05", "submitted"), ("R06", "validating"),
            ("R07", "validating"), ("R08", "validating"),
            ("R09", "escalated"), ("R10", "awaiting_approval"),
            ("R11", "awaiting_approval"), ("R12", "merge_queued"),
            ("R13", "merge_queued"), ("R14", "recovery_required"),
            ("R15", "running"), ("R16", "recovery_required"),
            ("R17", "quarantined"), ("R18", "ready"), ("R19", "ready"),
            ("R20", "cancel_requested"), ("R21", "ready"), ("R22", "blocked"),
            ("R23", "ready"),
        ]
        for row_id, from_state in plan:
            for _, to_state, actor, evidence_kind in ROADS[row_id]:
                with self.subTest(row=row_id, to=to_state):
                    world = tmp_world(self)
                    task_id, ctx = self._prepare_source(world, from_state, row_id)
                    version = world.tasks.current_state(task_id)["version"]
                    evidence = self._evidence(world, evidence_kind, ctx)
                    if row_id == "R16" and to_state == "completed":
                        evidence["merge_id"] = ctx["green_merge_id"]
                        evidence["candidate_id"] = ctx["candidate_id"]
                    result = world.tasks.transition(
                        task_id, version, from_state=from_state, to_state=to_state,
                        actor=actor, evidence=evidence,
                        at=world.at(),
                    )
                    self.assertEqual(result["row"], row_id)
                    self.assertEqual(world.tasks.current_state(task_id)["state"], to_state)
                    self.assertEqual(world.tasks.current_state(task_id)["version"], version + 1)

    def test_state_transition_changes_only_the_state_attribute(self):
        world = tmp_world(self)
        task_id, _ = world.drive_to("ready")
        before = world.tasks.current_state(task_id)["snapshot"]
        step_auto(world, task_id, "blocked", "human",
                  {"suspend_record": {"reason": "hold"}})
        after = world.tasks.current_state(task_id)["snapshot"]
        diff = {key for key in before if before[key] != after[key]}
        self.assertEqual(diff, {"state"})


class IllegalTransitionTest(unittest.TestCase):
    def test_every_non_table_pair_is_rejected(self):
        legal = expected_legal_pairs()
        rejected = 0
        for from_state in TASK_STATES:
            world = tmp_world(self)
            task_id, _ = world.drive_to(from_state)
            version = world.tasks.current_state(task_id)["version"]
            for to_state in TASK_STATES:
                if (from_state, to_state) in legal:
                    continue
                with self.subTest(from_state=from_state, to_state=to_state):
                    with self.assertRaises(TaskControllerError) as caught:
                        world.tasks.transition(
                            task_id, version, from_state=from_state, to_state=to_state,
                            actor="control_plane", evidence={}, at=world.at(),
                        )
                    self.assertEqual(caught.exception.code, "TASK_TRANSITION_ILLEGAL")
                    rejected += 1
        self.assertEqual(rejected, 256 - 77)

    def test_declared_from_state_mismatch_is_rejected(self):
        world = tmp_world(self)
        task_id, _ = world.drive_to("ready")
        with self.assertRaises(TaskControllerError) as caught:
            world.tasks.transition(
                task_id, 2, from_state="draft", to_state="ready", actor="lead",
                evidence={"task_card": {"base_frozen": True, "base_commit": BASE_COMMIT}},
                at=world.at(),
            )
        self.assertEqual(caught.exception.code, "TASK_STATE_MISMATCH")

    def test_unknown_states_are_rejected(self):
        world = tmp_world(self)
        task_id, _ = world.drive_to("ready")
        for bad in ("drafting", "", "READY"):
            with self.subTest(state=bad):
                with self.assertRaises(TaskControllerError) as caught:
                    world.tasks.transition(
                        task_id, 2, from_state="ready", to_state=bad, actor="lead",
                        evidence={}, at=world.at(),
                    )
                self.assertEqual(caught.exception.code, "TASK_TRANSITION_ILLEGAL")


class InitiatorTest(unittest.TestCase):
    def test_rows_reject_actors_outside_their_initiator_vocabulary(self):
        cases = [
            ("R01", "draft", "ready", "control_plane", {"task_card": {"base_frozen": True, "base_commit": BASE_COMMIT}}),
            ("R02", "ready", "assigned", "lead", {"dispatch": {"workspace_id": new_id(), "session_id": new_id(), "claimed_paths": ["docs/design"]}}),
            ("R03", "assigned", "running", "worker", {"lease_record": {"workspace_id": new_id(), "generation": 1}}),
            ("R04", "running", "submitted", "control_plane", {"bundle": {"a": 1}}),
            ("R12", "merge_queued", "completed", "human", {"merge_id": new_id(), "candidate_id": new_id(), "effect_snapshot": []}),
            ("R14", "recovery_required", "failed", "human", {"effect_snapshot": []}),
            ("R21", "ready", "blocked", "lead", {"suspend_record": {"reason": "x"}}),
        ]
        for row_id, from_state, to_state, actor, evidence in cases:
            with self.subTest(row=row_id, actor=actor):
                world = tmp_world(self)
                task_id, _ = world.drive_to(from_state)
                version = world.tasks.current_state(task_id)["version"]
                with self.assertRaises(TaskControllerError) as caught:
                    world.tasks.transition(
                        task_id, version, from_state=from_state, to_state=to_state,
                        actor=actor, evidence=evidence, at=world.at(),
                    )
                self.assertEqual(caught.exception.code, "TASK_INITIATOR_INVALID")

    def test_cancel_from_running_requires_human(self):
        world = tmp_world(self)
        task_id, _ = world.drive_to("running")
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "cancel_requested", "lead",
                      {"cancel_audit": {"reason": "x"}, "effect_snapshot": []})
        self.assertEqual(caught.exception.code, "TASK_INITIATOR_INVALID")
        step_auto(world, task_id, "cancel_requested", "human",
                  {"cancel_audit": {"reason": "x"}, "effect_snapshot": []})
        self.assertEqual(world.tasks.current_state(task_id)["state"], "cancel_requested")


class EvidenceTest(unittest.TestCase):
    def test_each_row_rejects_empty_evidence(self):
        plan = [
            ("R01", "draft", "ready", "lead"),
            ("R02", "ready", "assigned", "control_plane"),
            ("R03", "assigned", "running", "control_plane"),
            ("R04", "running", "submitted", "worker"),
            ("R05", "submitted", "validating", "control_plane"),
            ("R06", "validating", "awaiting_approval", "control_plane"),
            ("R08", "validating", "escalated", "control_plane"),
            ("R09", "escalated", "running", "human"),
            ("R10", "awaiting_approval", "merge_queued", "control_plane"),
            ("R13", "merge_queued", "recovery_required", "control_plane"),
            ("R14", "recovery_required", "failed", "control_plane"),
            ("R15", "running", "recovery_required", "control_plane"),
            ("R16", "recovery_required", "merge_queued", "human"),
            ("R17", "quarantined", "merge_queued", "human"),
            ("R19", "ready", "cancel_requested", "lead"),
            ("R20", "cancel_requested", "cancelled", "control_plane"),
            ("R21", "ready", "blocked", "human"),
            ("R22", "blocked", "ready", "human"),
            ("R23", "ready", "failed", "control_plane"),
        ]
        for row_id, from_state, to_state, actor in plan:
            with self.subTest(row=row_id):
                world = tmp_world(self)
                task_id, _ = world.drive_to(from_state)
                version = world.tasks.current_state(task_id)["version"]
                with self.assertRaises(TaskControllerError) as caught:
                    world.tasks.transition(
                        task_id, version, from_state=from_state, to_state=to_state,
                        actor=actor, evidence={}, at=world.at(),
                    )
                self.assertIn(caught.exception.code,
                              ("TASK_EVIDENCE_MISSING", "TASK_EVIDENCE_INVALID"))

    def test_draft_ready_task_card_must_match_frozen_base(self):
        world = tmp_world(self)
        task_id = world.create_task()
        with self.assertRaises(TaskControllerError) as caught:
            world.tasks.transition(
                task_id, 1, from_state="draft", to_state="ready", actor="lead",
                evidence={"task_card": {"base_frozen": False, "base_commit": BASE_COMMIT}},
                at=world.at(),
            )
        self.assertEqual(caught.exception.code, "TASK_EVIDENCE_INVALID")
        with self.assertRaises(TaskControllerError) as caught:
            world.tasks.transition(
                task_id, 1, from_state="draft", to_state="ready", actor="lead",
                evidence={"task_card": {"base_frozen": True, "base_commit": "a" * 40}},
                at=world.at(),
            )
        self.assertEqual(caught.exception.code, "TASK_EVIDENCE_INVALID")

    def test_ready_assigned_wip_ownership_and_lease_guards(self):
        world = tmp_world(self, wip_limit=1)
        first = world.create_task()
        world.to_ready(first)
        ws = world.create_workspace(first)
        session = new_id()
        world.dispatch(first, ws, session)
        world.start_lease(ws, session)
        world.to_running(first, ws, session)
        # WIP full: one task already assigned/running.
        second = world.create_task()
        world.to_ready(second)
        ws2 = world.create_workspace(second)
        with self.assertRaises(TaskControllerError) as caught:
            world.dispatch(second, ws2, new_id())
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("TASK_PRECONDITION_FAILED", "WIP_FULL"))

        world = tmp_world(self, wip_limit=8)
        holder = world.create_task(allowed_paths=["docs/design"])
        world.to_ready(holder)
        holder_ws = world.create_workspace(holder)
        holder_session = new_id()
        world.dispatch(holder, holder_ws, holder_session)
        world.start_lease(holder_ws, holder_session)
        world.to_running(holder, holder_ws, holder_session)
        # Ownership conflict: claimed path overlaps the active task's scope.
        other = world.create_task(allowed_paths=["docs"])
        world.to_ready(other)
        other_ws = world.create_workspace(other)
        with self.assertRaises(TaskControllerError) as caught:
            world.dispatch(other, other_ws, new_id(), claimed=["docs/design/sub"])
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("TASK_PRECONDITION_FAILED", "OWNERSHIP_CONFLICT"))
        # Lease not issuable: a non-overlapping dispatch onto a leased
        # workspace is still denied (single holder).
        third = world.create_task(allowed_paths=["services/api"])
        world.to_ready(third)
        with self.assertRaises(TaskControllerError) as caught:
            world.dispatch(third, holder_ws, new_id(), claimed=["services/api"])
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("TASK_PRECONDITION_FAILED", "LEASE_NOT_ISSUABLE"))
        # Workspace missing / frozen.
        fourth = world.create_task(allowed_paths=["unique/path"])
        world.to_ready(fourth)
        with self.assertRaises(TaskControllerError) as caught:
            world.dispatch(fourth, new_id(), new_id(), claimed=["unique/path"])
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("TASK_PRECONDITION_FAILED", "WORKSPACE_MISSING"))
        frozen_ws = world.create_workspace(fourth, freeze_status="quarantined")
        with self.assertRaises(TaskControllerError) as caught:
            world.dispatch(fourth, frozen_ws, new_id(), claimed=["unique/path"])
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("TASK_PRECONDITION_FAILED", "WORKSPACE_QUARANTINED"))

    def test_assigned_running_requires_active_current_generation_lease(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("assigned")
        with self.assertRaises(TaskControllerError) as caught:
            world.tasks.transition(
                task_id, 3, from_state="assigned", to_state="running", actor="control_plane",
                evidence={"lease_record": {"workspace_id": ctx["workspace_id"], "generation": 1}},
                at=world.at(),
            )
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("TASK_PRECONDITION_FAILED", "LEASE_NOT_ACTIVE"))
        world.start_lease(ctx["workspace_id"], ctx["session_id"])
        # Generation advances via a full takeover; the rogue successor now
        # holds the current generation → the dispatched session mismatches.
        rogue = new_id()
        world.leases.takeover(
            task_id, ctx["workspace_id"], successor_session_id=rogue,
            supervisor=RecordingSupervisor(), evidence_collector=lambda ws, gen: {
                "git_diff_snapshot": "", "untracked_files": [], "environment_fingerprint": "env",
            },
            at=world.at(),
        )
        world.leases.activate(ctx["workspace_id"], rogue, at=world.at())
        with self.assertRaises(TaskControllerError) as caught:
            world.tasks.transition(
                task_id, 3, from_state="assigned", to_state="running", actor="control_plane",
                evidence={"lease_record": {"workspace_id": ctx["workspace_id"], "generation": 2}},
                at=world.at(),
            )
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("TASK_PRECONDITION_FAILED", "LEASE_NOT_CURRENT"))

    def test_running_submitted_commit_record_guards(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("running")
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "submitted", "worker", {"bundle": {"artifacts": ["x"]}})
        self.assertEqual(caught.exception.code, "COMMIT_NO_RECORD")
        stale = {
            "record_id": new_id(), "commit_sha": "a" * 40, "parent_shas": [BASE_COMMIT],
            "task_id": task_id, "workspace_id": ctx["workspace_id"],
            "lease_generation": 99, "registered_at": world.at(),
            "source": "control_plane", "trailer_match": True,
        }
        world.put("CommitRecord", stale["record_id"], stale)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "submitted", "worker", {"bundle": {"artifacts": ["x"]}})
        self.assertEqual((caught.exception.code, caught.exception.escalate),
                         ("COMMIT_STALE_GENERATION", True))

    def test_running_submitted_wall_budget(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("running", max_wall_ms=1000)
        commit = {
            "record_id": new_id(), "commit_sha": "a" * 40, "parent_shas": [BASE_COMMIT],
            "task_id": task_id, "workspace_id": ctx["workspace_id"],
            "lease_generation": 1, "registered_at": world.at(),
            "source": "control_plane", "trailer_match": True,
        }
        world.put("CommitRecord", commit["record_id"], commit)
        world.advance(2)  # 2s elapsed > 1000ms wall budget
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "submitted", "worker", {"bundle": {"artifacts": ["x"]}})
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("BUDGET_EXHAUSTED", "WALL_MS"))

    def test_validating_gate_guards(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("validating")
        candidate = world.candidate_snapshot(ctx["candidate_id"])
        g0 = gate_record(task_id, candidate, "G0")
        world.put("GateRecord", g0["gate_record_id"], g0)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "awaiting_approval", "control_plane",
                      {"candidate_id": ctx["candidate_id"]})
        self.assertEqual(caught.exception.code, "GATE_MISSING")
        for gate_id in ("G1", "G2", "G3", "G4"):
            record = gate_record(task_id, candidate, gate_id)
            world.put("GateRecord", record["gate_record_id"], record)
        step_auto(world, task_id, "awaiting_approval", "control_plane",
                  {"candidate_id": ctx["candidate_id"]})
        self.assertEqual(world.tasks.current_state(task_id)["state"], "awaiting_approval")

        world = tmp_world(self)
        task_id, ctx = world.drive_to("validating")
        candidate = world.candidate_snapshot(ctx["candidate_id"])
        for gate_id in ("G0", "G1", "G2", "G3"):
            record = gate_record(task_id, candidate, gate_id)
            world.put("GateRecord", record["gate_record_id"], record)
        stale = gate_record(task_id, candidate, "G4", invalidated_at=world.at())
        world.put("GateRecord", stale["gate_record_id"], stale)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "awaiting_approval", "control_plane",
                      {"candidate_id": ctx["candidate_id"]})
        self.assertEqual(caught.exception.code, "GATE_STALE_RECORD")

    def test_validating_retry_attempts_exhausted(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("validating", max_attempts=1)
        candidate = world.candidate_snapshot(ctx["candidate_id"])
        reject = gate_record(task_id, candidate, "G1", result="reject")
        world.put("GateRecord", reject["gate_record_id"], reject)
        # First retry is within max_attempts=1 → running.
        step_auto(world, task_id, "running", "control_plane",
                  {"gate_record_id": reject["gate_record_id"]})
        # Full pipeline back to validating.
        put_commit(world, task_id, ctx["workspace_id"], 1)
        step_auto(world, task_id, "submitted", "worker", {"bundle": {"artifacts": ["x"]}})
        step_auto(world, task_id, "validating", "control_plane",
                  {"candidate_id": ctx["candidate_id"]})
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "running", "control_plane",
                      {"gate_record_id": reject["gate_record_id"]})
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("BUDGET_EXHAUSTED", "ATTEMPTS"))

    def test_validating_escalated_requires_escalate_gate_or_divergence(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("validating")
        candidate = world.candidate_snapshot(ctx["candidate_id"])
        ok_gate = gate_record(task_id, candidate, "G2", result="pass")
        world.put("GateRecord", ok_gate["gate_record_id"], ok_gate)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "escalated", "control_plane",
                      {"gate_record_id": ok_gate["gate_record_id"]})
        self.assertEqual(caught.exception.code, "TASK_EVIDENCE_INVALID")
        step_auto(world, task_id, "escalated", "control_plane",
                  {"judge_divergence": {"judges": ["j1", "j2"], "outcome": "timeout-split"}})
        self.assertEqual(world.tasks.current_state(task_id)["state"], "escalated")

    def test_approval_guards_for_merge_queued(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("awaiting_approval")
        candidate = world.candidate_snapshot(ctx["candidate_id"])
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "merge_queued", "control_plane",
                      {"candidate_id": ctx["candidate_id"]})
        self.assertEqual(caught.exception.code, "APPROVAL_MISSING")
        judge = approval_record(task_id, candidate,
                                valid_until=iso_later(world, 72), issuer_type="judge")
        world.put("ApprovalRecord", judge["approval_id"], judge)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "merge_queued", "control_plane",
                      {"candidate_id": ctx["candidate_id"], "approval_id": judge["approval_id"]})
        self.assertEqual(caught.exception.code, "APPROVAL_AUTHORITY")
        expired = approval_record(task_id, candidate, valid_until=iso_later(world, -1))
        world.put("ApprovalRecord", expired["approval_id"], expired)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "merge_queued", "control_plane",
                      {"candidate_id": ctx["candidate_id"], "approval_id": expired["approval_id"]})
        self.assertEqual(caught.exception.code, "APPROVAL_EXPIRED")
        revoked = approval_record(task_id, candidate, valid_until=iso_later(world, 72),
                                  revoked_at=world.at())
        world.put("ApprovalRecord", revoked["approval_id"], revoked)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "merge_queued", "control_plane",
                      {"candidate_id": ctx["candidate_id"], "approval_id": revoked["approval_id"]})
        self.assertEqual(caught.exception.code, "APPROVAL_REVOKED")
        drifted = approval_record(task_id, {**candidate, "candidate_sha": "f" * 40},
                                  valid_until=iso_later(world, 72))
        world.put("ApprovalRecord", drifted["approval_id"], drifted)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "merge_queued", "control_plane",
                      {"candidate_id": ctx["candidate_id"], "approval_id": drifted["approval_id"]})
        self.assertEqual(caught.exception.code, "APPROVAL_MISSING")

    def test_awaiting_back_to_validating_expiry_and_revocation_legs(self):
        # Expiry leg (CP): the bound approval is past valid_until.
        world = tmp_world(self)
        task_id, ctx = world.drive_to("awaiting_approval")
        world.approve(task_id, ctx["candidate_id"])
        world.advance(timedelta(hours=73).total_seconds())
        step_auto(world, task_id, "validating", "control_plane",
                  {"candidate_id": ctx["candidate_id"]})
        self.assertEqual(world.tasks.current_state(task_id)["state"], "validating")

        # CP before expiry is rejected; human revocation of a revoked
        # approval is accepted.
        world = tmp_world(self)
        task_id, ctx = world.drive_to("awaiting_approval")
        world.approve(task_id, ctx["candidate_id"])
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "validating", "control_plane",
                      {"candidate_id": ctx["candidate_id"]})
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("TASK_PRECONDITION_FAILED", "APPROVAL_NOT_EXPIRED"))
        world = tmp_world(self)
        task_id, ctx = world.drive_to("awaiting_approval")
        # Re-bind a revoked approval (same binding four-tuple) and revoke as human.
        candidate = world.candidate_snapshot(ctx["candidate_id"])
        revoked = approval_record(task_id, candidate,
                                  valid_until=iso_later(world, 72), revoked_at=world.at())
        world.put("ApprovalRecord", revoked["approval_id"], revoked)
        step_auto(world, task_id, "validating", "human",
                  {"candidate_id": ctx["candidate_id"], "approval_id": revoked["approval_id"]})
        self.assertEqual(world.tasks.current_state(task_id)["state"], "validating")


def iso_later(world, hours):
    return (world.now + timedelta(hours=hours)).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class CompletedPreconditionsTest(unittest.TestCase):
    def test_happy_path_meets_all_six_preconditions(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("merge_queued")
        world.to_completed(task_id, ctx["candidate_id"], approval_id=ctx["approval_id"])
        self.assertEqual(world.tasks.current_state(task_id)["state"], "completed")

    def test_pv_matrix_non_green_routes_to_recovery_not_completed(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("merge_queued")
        merge = merge_record(ctx["candidate_id"], trunk_health="red", commit_present=True)
        world.put("Merge", merge["merge_id"], merge)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "completed", "control_plane",
                      {"candidate_id": ctx["candidate_id"], "merge_id": merge["merge_id"],
                       "effect_snapshot": []})
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("TASK_PRECONDITION_FAILED", "PV_NOT_COMPLETED_ELIGIBLE"))
        # The correct route for that PV cell is recovery_required (R13).
        step_auto(world, task_id, "recovery_required", "control_plane",
                  {"candidate_id": ctx["candidate_id"], "merge_id": merge["merge_id"],
                   "verification_record": {"checked": True},
                   "s0_alert": {"channel": "S0", "at": world.at()},
                   "effect_snapshot": []})
        self.assertEqual(world.tasks.current_state(task_id)["state"], "recovery_required")

    def test_post_verify_unknown_is_inconclusive(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("merge_queued")
        merge = merge_record(ctx["candidate_id"], trunk_health="unknown", commit_present=False)
        world.put("Merge", merge["merge_id"], merge)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "completed", "control_plane",
                      {"candidate_id": ctx["candidate_id"], "merge_id": merge["merge_id"],
                       "effect_snapshot": []})
        self.assertEqual((caught.exception.code, caught.exception.escalate, caught.exception.freeze),
                         ("POST_VERIFY_INCONCLUSIVE", True, True))

    def test_unreconciled_revert_effect_blocks_completed(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("merge_queued")
        merge = merge_record(ctx["candidate_id"])
        world.put("Merge", merge["merge_id"], merge)
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "completed", "control_plane",
                      {"candidate_id": ctx["candidate_id"], "merge_id": merge["merge_id"],
                       "effect_snapshot": [{"effect_id": new_id(), "op": "revert", "state": "confirmed"}]})
        self.assertEqual(caught.exception.code, "TASK_EVIDENCE_INVALID")

    def test_global_freeze_blocks_completed(self):
        freeze = {"on": False}
        world = tmp_world(self, freeze_provider=lambda: freeze["on"])
        task_id, ctx = world.drive_to("merge_queued")
        merge = merge_record(ctx["candidate_id"])
        world.put("Merge", merge["merge_id"], merge)
        freeze["on"] = True
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "completed", "control_plane",
                      {"candidate_id": ctx["candidate_id"], "merge_id": merge["merge_id"],
                       "effect_snapshot": []})
        self.assertEqual(caught.exception.code, "MERGE_FROZEN")

    def test_recovery_episode_must_balance_before_completed(self):
        world = tmp_world(self)
        task_id, ctx = world.drive_to("merge_queued")
        merge = merge_record(ctx["candidate_id"], trunk_health="red", commit_present=True)
        world.put("Merge", merge["merge_id"], merge)
        # Open a recovery episode (R13, red PV), close it via the human exit
        # (R16) with the four release elements, then completed passes on a
        # fresh green merge.
        step_auto(world, task_id, "recovery_required", "control_plane",
                  {"candidate_id": ctx["candidate_id"], "merge_id": merge["merge_id"],
                   "verification_record": {"checked": True},
                   "s0_alert": {"channel": "S0", "at": world.at()},
                   "effect_snapshot": []})
        evidence = {"disposition": {"conclusion": "补偿核验通过"}, **RECOVERY_GATE(world)}
        step_auto(world, task_id, "merge_queued", "human", evidence)
        green = merge_record(ctx["candidate_id"])
        world.put("Merge", green["merge_id"], green)
        step_auto(world, task_id, "completed", "control_plane",
                  {"candidate_id": ctx["candidate_id"], "merge_id": green["merge_id"],
                   "effect_snapshot": []})
        self.assertEqual(world.tasks.current_state(task_id)["state"], "completed")


class RecoveryQuarantineTest(unittest.TestCase):
    def test_recovery_failed_dedicated_row_requirements(self):
        world = tmp_world(self)
        task_id, _ = world.drive_to("recovery_required")
        base = {"root_cause": "x", "trunk_verdict": {"trunk_health": "green"},
                "human_approval": {"by": "human-1", "at": world.at()},
                "revert_trunk_verification": {"commit_present": True}}
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "failed", "control_plane", base)
        self.assertEqual(caught.exception.code, "TASK_EVIDENCE_MISSING")
        confirmed = {**base,
                     "effect_snapshot": [{"effect_id": new_id(), "op": "revert", "state": "confirmed"}]}
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "failed", "control_plane", confirmed)
        self.assertEqual(caught.exception.code, "TASK_EVIDENCE_INVALID")
        good = {**base,
                "effect_snapshot": [{"effect_id": new_id(), "op": "revert", "state": "reconciled"}]}
        step_auto(world, task_id, "failed", "control_plane", good)
        self.assertEqual(world.tasks.current_state(task_id)["state"], "failed")

    def test_quarantine_generic_requires_human_decision_and_cause(self):
        world = tmp_world(self)
        task_id, _ = world.drive_to("ready")
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "quarantined", "control_plane",
                      {"cause": "integrity_violation", "bundle": {"r": 1}})
        self.assertEqual(caught.exception.code, "TASK_EVIDENCE_MISSING")
        with self.assertRaises(TaskControllerError) as caught:
            step_auto(world, task_id, "quarantined", "control_plane",
                      {"cause": "because", "bundle": {"r": 1},
                       "human_decision": {"by": "h", "at": world.at()}})
        self.assertEqual(caught.exception.code, "TASK_EVIDENCE_INVALID")
        step_auto(world, task_id, "quarantined", "control_plane",
                  {"cause": "stale_generation", "bundle": {"r": 1},
                   "human_decision": {"by": "human-1", "at": world.at(), "conclusion": "ok"}})
        self.assertEqual(world.tasks.current_state(task_id)["state"], "quarantined")

    def test_quarantine_exit_requires_human_investigation(self):
        world = tmp_world(self)
        task_id, _ = world.drive_to("quarantined")
        step_auto(world, task_id, "escalated", "human",
                  {"investigation": {"conclusion": "误隔离,澄清完成"}})
        self.assertEqual(world.tasks.current_state(task_id)["state"], "escalated")


class ConcurrencyTest(unittest.TestCase):
    def test_stale_expected_version_is_rejected_and_audited(self):
        world = tmp_world(self)
        task_id, _ = world.drive_to("ready")
        step_auto(world, task_id, "blocked", "human", {"suspend_record": {"reason": "hold"}})
        with self.assertRaises(FleetStoreError) as caught:
            world.tasks.transition(
                task_id, 2, from_state="ready", to_state="failed", actor="control_plane",
                evidence={"failure_record": {"reason": "x", "cause": "unrecoverable"}},
                at=world.at(),
            )
        self.assertEqual(caught.exception.code, "VERSION_CONFLICT")
        rejections = [row for row in world.tasks.audit_entries() if row["outcome"] == "rejected"]
        self.assertTrue(any(row["code"] == "VERSION_CONFLICT" for row in rejections))

    def test_two_concurrent_transitions_exactly_one_wins(self):
        world = tmp_world(self)
        task_id, _ = world.drive_to("ready")
        barrier = threading.Barrier(2)
        outcomes: list[str] = []

        def attempt():
            barrier.wait()
            try:
                world.tasks.transition(
                    task_id, 2, from_state="ready", to_state="failed", actor="control_plane",
                    evidence={"failure_record": {"reason": "x", "cause": "unrecoverable"}},
                )
                outcomes.append("ok")
            except FleetStoreError as exc:
                outcomes.append(exc.code)

        threads = [threading.Thread(target=attempt) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(outcomes), ["VERSION_CONFLICT", "ok"])
        self.assertEqual(world.tasks.current_state(task_id)["state"], "failed")

    def test_idempotent_key_replay_and_conflict(self):
        world = tmp_world(self)
        task_id = world.create_task()
        card = {"task_card": {"base_frozen": True, "base_commit": BASE_COMMIT}}
        first = world.tasks.transition(
            task_id, 1, from_state="draft", to_state="ready", actor="lead",
            evidence=card, at=world.at(), idempotency_key="op-1", request_digest="digest-1",
        )
        replay = world.tasks.transition(
            task_id, 1, from_state="draft", to_state="ready", actor="lead",
            evidence=card, at=world.at(), idempotency_key="op-1", request_digest="digest-1",
        )
        self.assertTrue(replay["store_result"].get("deduplicated"))
        self.assertEqual(replay["store_result"]["result"], first["store_result"])
        with self.assertRaises(FleetStoreError) as caught:
            world.tasks.transition(
                task_id, 1, from_state="draft", to_state="ready", actor="lead",
                evidence=card, at=world.at(), idempotency_key="op-1", request_digest="digest-2",
            )
        self.assertEqual(caught.exception.code, "IDEMPOTENCY_CONFLICT")


class FailClosedAuditTest(unittest.TestCase):
    def test_rejections_are_audited_and_append_only(self):
        world = tmp_world(self)
        task_id, _ = world.drive_to("ready")
        with self.assertRaises(TaskControllerError):
            world.tasks.transition(
                task_id, 2, from_state="ready", to_state="assigned", actor="worker",
                evidence={}, at=world.at(),
            )
        entries = world.tasks.audit_entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["outcome"], "rejected")
        self.assertEqual(entries[0]["code"], "TASK_INITIATOR_INVALID")
        with closing(sqlite3.connect(world.tasks.aux_path)) as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE task_audit SET outcome='accepted'")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM task_audit")

    def test_store_unavailable_fail_closed(self):
        world = tmp_world(self)
        task_id = world.create_task()
        with open(world.db_path, "wb") as handle:
            handle.write(b"this is not a sqlite database" * 64)
        with self.assertRaises(TaskControllerError) as caught:
            world.tasks.transition(
                task_id, 1, from_state="draft", to_state="ready", actor="lead",
                evidence={"task_card": {"base_frozen": True, "base_commit": BASE_COMMIT}},
                at=world.at(),
            )
        self.assertEqual((caught.exception.code, caught.exception.retryable, caught.exception.freeze),
                         ("STORE_UNAVAILABLE", True, True))

    def test_wip_limit_must_be_explicit(self):
        tmpdir = self.enterContext(tempfile.TemporaryDirectory())
        store = SQLiteEventStore(str(Path(tmpdir) / "wsl.sqlite3"))
        with self.assertRaises(TypeError):
            TaskController(store)  # noqa: missing wip_limit — fail-closed construction


if __name__ == "__main__":
    unittest.main()
