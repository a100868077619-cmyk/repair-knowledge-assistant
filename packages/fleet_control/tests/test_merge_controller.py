"""S2-P5 MergeController tests — §C-09 predicate eight, §C-02 PV disposal.

Covers: predicate ①–⑧ positive and negative legs (exact C-14 codes), the PV
five-combination disposal matrix, the candidate drift matrix (rebuild/race →
CANDIDATE_STALE / CANDIDATE_MISMATCH, invalidated reference →
GATE_STALE_RECORD), the unique trunk exit (channel + REJECT_NOT_QUEUED), the
S2 fail-closed rule (server_protection=unknown rejects every real merge while
the dry-run preview stays available), and the Effect-ized revert through the
P6 reconciler to the C-02 recovery gate.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from p2_fixture import iso  # noqa: E402
from p5_fixture import (  # noqa: E402
    EXECUTOR_VERSION,
    MERGE_SHA,
    POLICY_VERSION,
    PR_HEAD,
    REVERT_SHA,
    SHA_A,
    BASE_COMMIT,
    FakeVCS,
    FakeVerifier,
    MergeWorld,
    RevertAdapter,
    all_pass_executors,
    new_id,
)
from fleet_control.effect_reconciler import EffectReconciler  # noqa: E402
from fleet_control.merge_controller import (  # noqa: E402
    PV_MATRIX,
    MergeControllerError,
)

PASS_EVAL = dict(policy_version=POLICY_VERSION, executor_version=EXECUTOR_VERSION)


def evaluate(world, candidate_id, **overrides):
    params = dict(PASS_EVAL)
    params.setdefault("commit_shas", [SHA_A])
    params.setdefault("at", world.at())
    params.update(overrides)
    return world.merge.evaluate_merge(candidate_id, **params)


class PredicateAssertionsMixin:
    def assertReject(self, verdict, code, **asserts):
        self.assertFalse(verdict["allowed"], verdict)
        self.assertEqual(verdict["code"], code)
        for key, value in asserts.items():
            self.assertEqual(verdict["detail"].get(key), value, verdict)
        rejected = [
            e for e in self.world.merge.audit_entries() if e["outcome"] == "rejected"
        ]
        self.assertTrue(any(e["code"] == code for e in rejected),
                        "rejection must be audited")


class PredicateBase(PredicateAssertionsMixin, unittest.TestCase):
    """One queued task with all-pass gates and a valid human approval."""

    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.world = MergeWorld(self.tmp.name, protection="enabled_and_trusted")
        self.context = self.world.queue_task()
        self.candidate_id = self.context["candidate_id"]

    def tearDown(self):
        self.tmp.cleanup()


class PredicateIdentityTests(PredicateBase):
    """§C-09 ④ family: queue membership, staleness, rebuild race."""

    def test_unknown_candidate_is_reject_not_queued(self):
        self.assertReject(evaluate(self.world, new_id()), "REJECT_NOT_QUEUED")

    def test_stale_candidate_reports_candidate_stale(self):
        # §4.5 rebuild: the replaced candidate is staled before the new exists.
        rebuilt = self.world.merge.build_candidate(
            self.context["task_id"], base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[], at=self.world.advance(1),
        )
        self.assertEqual(rebuilt["replaced"], [self.candidate_id])
        self.assertReject(
            evaluate(self.world, self.candidate_id), "CANDIDATE_STALE",
        )
        # The rebuilt candidate evaluates (fresh bindings required though).
        verdict = evaluate(self.world, rebuilt["candidate_id"])
        self.assertEqual(verdict["code"], "GATE_MISSING")

    def test_active_but_not_head_reports_candidate_mismatch(self):
        follower = self.world.merge.build_candidate(
            new_id(), base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[self.context["candidate_sha"]], at=self.world.advance(1),
        )
        verdict = evaluate(self.world, follower["candidate_id"])
        self.assertFalse(verdict["allowed"])
        self.assertEqual(verdict["code"], "CANDIDATE_MISMATCH")
        self.assertEqual(verdict["detail"]["queue_candidate_sha"], self.context["candidate_sha"])

    def test_terminal_candidate_is_reject_not_queued(self):
        vcs, verifier = FakeVCS(), FakeVerifier()
        self.world.merge.execute_merge(
            self.candidate_id, vcs=vcs, verifier=verifier,
            commit_shas=[SHA_A], **PASS_EVAL, at=self.world.at(),
        )
        self.assertReject(evaluate(self.world, self.candidate_id), "REJECT_NOT_QUEUED")


class GatePredicateTests(PredicateAssertionsMixin, unittest.TestCase):
    """§C-09 ①: five-tuple-bound pass records, N02/N03 code semantics.

    Each test queues its own candidate (clock advanced past the shared T0)
    so the evaluated candidate is the queue head and the gate predicate is
    what fires.
    """

    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.world = MergeWorld(self.tmp.name, protection="enabled_and_trusted")

    def tearDown(self):
        self.tmp.cleanup()

    def _queued(self, **kwargs) -> dict:
        self.world.advance(1)
        return self.world.queue_task(**kwargs)

    def test_positive_control_all_predicates_hold(self):
        context = self._queued()
        verdict = evaluate(self.world, context["candidate_id"])
        self.assertTrue(verdict["allowed"], verdict)
        self.assertTrue(all(v["ok"] for v in verdict["checks"]["gates"].values()))

    def test_gate_missing_when_binding_version_differs(self):
        # N02: no record bound to THIS five-tuple — the version component
        # differs, so the evaluation finds nothing (never GATE_FAILED).
        context = self._queued()
        verdict = evaluate(
            self.world, context["candidate_id"], executor_version="fleet.executor.unwired",
        )
        self.assertReject(verdict, "GATE_MISSING", gate_id="G0")

    def test_gate_missing_after_timeout_left_no_record(self):
        # N03(d): a timed-out gate has no record; the predicate reports
        # GATE_MISSING for the absent gate. The FSM stays at validating
        # because R06 rightly refuses to advance without G3.
        context = self._queued(
            executors=all_pass_executors(G3="timeout"), run_gates="run_only",
        )
        verdict = evaluate(self.world, context["candidate_id"])
        self.assertReject(verdict, "GATE_MISSING", gate_id="G3")

    def test_gate_reject_failed_escalate_error_codes(self):
        import tempfile

        for script, code, retryable, escalate in (
            (dict(G2="reject"), "GATE_FAILED", True, False),
            (dict(G2="escalate"), "GATE_ESCALATED", False, True),
            (dict(G2="error"), "GATE_ERROR", True, False),
        ):
            with self.subTest(script=script):
                with tempfile.TemporaryDirectory() as fresh:
                    world = MergeWorld(fresh, protection="enabled_and_trusted")
                    world.advance(1)
                    context = world.queue_task(
                        executors=all_pass_executors(**script), run_gates="run_only",
                    )
                    verdict = evaluate(world, context["candidate_id"])
                    self.assertFalse(verdict["allowed"])
                    self.assertEqual(verdict["code"], code)
                    self.assertEqual(verdict["error"]["retryable"], retryable)
                    self.assertEqual(verdict["error"]["escalate"], escalate)
                    rejected = [
                        e for e in world.merge.audit_entries() if e["outcome"] == "rejected"
                    ]
                    self.assertTrue(any(e["code"] == code for e in rejected))

    def test_invalidated_record_reference_is_gate_stale_record(self):
        # RC9 GATE_STALE_RECORD semantics: an invalidated record referenced by
        # the evaluation returns the code (C-06; N05).
        import sqlite3

        context = self._queued()
        with sqlite3.connect(self.world.store.db_path) as connection:
            connection.row_factory = sqlite3.Row
            record = self.world.gates.latest_bound_record(
                connection, task_id=context["task_id"], gate_id="G2",
                candidate_snapshot=self.world.snapshot_of("MergeCandidate", context["candidate_id"]),
                policy_version=POLICY_VERSION, executor_version=EXECUTOR_VERSION,
            )
        self.world.gates.invalidate(
            record["object_id"], reason="drift:test", at=self.world.at(),
        )
        verdict = evaluate(self.world, context["candidate_id"])
        self.assertReject(verdict, "GATE_STALE_RECORD", gate_id="G2")
        self.assertEqual(
            verdict["detail"]["gate_record_id"], record["object_id"],
        )

    def test_missing_gate_record_via_missing_run(self):
        # The rebuild becomes the queue head with no gates of its own (the
        # old records were invalidated): the gate predicate fires, not the
        # identity predicate.
        context = self._queued()
        rebuilt = self.world.merge.build_candidate(
            context["task_id"], base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[], at=self.world.advance(1),
        )
        self.assertReject(
            evaluate(self.world, rebuilt["candidate_id"]), "GATE_MISSING", gate_id="G0",
        )


class ApprovalPredicateTests(PredicateBase):
    """§C-09 ②③ + §C-07: binding, expiry, revocation, authority, self-approval."""

    def test_approval_missing(self):
        # Rebuild stales the old candidate; the rebuilt one gets fresh gates
        # but no approval — the approval predicate is what fires.
        rebuilt = self.world.merge.build_candidate(
            self.context["task_id"], base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[], at=self.world.advance(1),
        )
        self.world.gates.run_gates(
            self.context["task_id"], rebuilt["candidate_id"],
            executors=all_pass_executors(), at=self.world.at(),
        )
        self.assertReject(
            evaluate(self.world, rebuilt["candidate_id"]), "APPROVAL_MISSING",
        )

    def test_approval_expired(self):
        self.world.advance(73 * 3600)
        verdict = evaluate(self.world, self.candidate_id)
        self.assertReject(verdict, "APPROVAL_EXPIRED")

    def test_approval_revoked(self):
        # Advance the clock so the revoked record is unambiguously the
        # latest-wins binding match (updated_at ordering).
        self.world.advance(1)
        self.world.approve_extra(
            self.context["task_id"], self.candidate_id,
            revoked_at=iso(self.world.now),
        )
        verdict = evaluate(self.world, self.candidate_id)
        self.assertReject(verdict, "APPROVAL_REVOKED")

    def test_judge_approval_is_advisory_only(self):
        self.world.advance(1)
        self.world.approve_extra(
            self.context["task_id"], self.candidate_id, issuer_type="judge",
        )
        verdict = evaluate(self.world, self.candidate_id)
        self.assertReject(verdict, "APPROVAL_AUTHORITY")

    def test_unwired_authority_verifier_fails_closed(self):
        import tempfile

        with tempfile.TemporaryDirectory() as fresh:
            bare = MergeWorld(fresh, protection="enabled_and_trusted",
                              approval_authority=None)
            context = bare.queue_task()
            verdict = evaluate(bare, context["candidate_id"])
            self.assertFalse(verdict["allowed"])
            self.assertEqual(verdict["code"], "APPROVAL_AUTHORITY")
            rejected = [e for e in bare.merge.audit_entries() if e["outcome"] == "rejected"]
            self.assertTrue(any(e["code"] == "APPROVAL_AUTHORITY" for e in rejected))

    def test_approver_without_authority_rejected(self):
        self.world.authority_identities.clear()
        verdict = evaluate(self.world, self.candidate_id)
        self.assertReject(verdict, "APPROVAL_AUTHORITY")

    def test_self_approval_forbidden(self):
        verdict = evaluate(
            self.world, self.candidate_id, submitter_identity="human-1",
        )
        self.assertReject(verdict, "APPROVAL_SELF_FORBIDDEN")

    def test_mismatched_approval_records_are_ignored(self):
        # An approval bound to another candidate's identity neither satisfies
        # nor poisons this candidate's evaluation.
        other = self.world.merge.build_candidate(
            new_id(), base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[], at=self.world.advance(1),
        )
        self.world.approve_extra(new_id(), other["candidate_id"])
        verdict = evaluate(self.world, self.candidate_id)
        self.assertTrue(verdict["allowed"], verdict)
        # And the other candidate's evaluation fails on identity first, not
        # on approvals (it is active but not the queue head).
        mismatch = evaluate(self.world, other["candidate_id"])
        self.assertEqual(mismatch["code"], "CANDIDATE_MISMATCH")


class CommitPredicateTests(PredicateBase):
    """§C-09 ⑤: CommitRecord presence and lease generation currency."""

    def test_undeclared_commits_rejected(self):
        verdict = evaluate(self.world, self.candidate_id, commit_shas=[])
        self.assertReject(verdict, "COMMIT_NO_RECORD")
        self.assertTrue(verdict["error"]["escalate"])

    def test_unknown_commit_sha_rejected(self):
        verdict = evaluate(self.world, self.candidate_id, commit_shas=["f" * 40])
        self.assertReject(verdict, "COMMIT_NO_RECORD", commit_sha="f" * 40)

    def test_stale_generation_rejected(self):
        # A commit registered under a non-current generation loses its
        # integration eligibility (§4.5 lease_generation_advance row).
        workspace_id = self.context["workspace_id"]
        stale_sha = "d" * 40
        from p2_fixture import iso

        record = {
            "record_id": new_id(), "commit_sha": stale_sha,
            "parent_shas": [BASE_COMMIT], "task_id": self.context["task_id"],
            "workspace_id": workspace_id, "lease_generation": 2,
            "registered_at": iso(self.world.now), "source": "control_plane",
            "trailer_match": True,
        }
        self.world.put("CommitRecord", record["record_id"], record)
        verdict = evaluate(self.world, self.candidate_id, commit_shas=[stale_sha])
        self.assertReject(verdict, "COMMIT_STALE_GENERATION")
        self.assertTrue(verdict["error"]["escalate"])
        self.assertEqual(verdict["detail"]["lease_generation"], 2)
        self.assertEqual(verdict["detail"]["current_generation"], 1)


class EnvironmentPredicateTests(PredicateBase):
    """§C-09 ⑥⑦⑧: server protection, dependency availability, global freeze."""

    def test_protection_unknown_rejects_with_freeze_flag(self):
        self.world.protection = "unknown"
        verdict = evaluate(self.world, self.candidate_id)
        self.assertReject(verdict, "SERVER_PROTECTION_UNKNOWN", status="unknown")
        self.assertTrue(verdict["error"]["freeze"])

    def test_protection_disabled_also_rejects(self):
        self.world.protection = "disabled"
        verdict = evaluate(self.world, self.candidate_id)
        self.assertEqual(verdict["code"], "SERVER_PROTECTION_UNKNOWN")

    def test_availability_probes_fail_closed(self):
        for probe, code in (
            ("storage", "STORE_UNAVAILABLE"),
            ("policy", "POLICY_UNAVAILABLE"),
            ("executors", "EXECUTOR_UNAVAILABLE"),
        ):
            with self.subTest(probe=probe):
                import tempfile

                with tempfile.TemporaryDirectory() as fresh:
                    world = MergeWorld(
                        fresh, protection="enabled_and_trusted",
                        availability={probe: lambda: False},
                    )
                    context = world.queue_task()
                    verdict = evaluate(world, context["candidate_id"])
                    self.assertFalse(verdict["allowed"])
                    self.assertEqual(verdict["code"], code)
                    self.assertTrue(verdict["error"]["freeze"])
                    self.assertTrue(verdict["error"]["retryable"])

    def test_external_freeze_provider_blocks(self):
        import tempfile

        with tempfile.TemporaryDirectory() as fresh:
            flag = {"frozen": False}
            world = MergeWorld(fresh, protection="enabled_and_trusted",
                               freeze_provider=lambda: flag["frozen"])
            context = world.queue_task()
            allowed = evaluate(world, context["candidate_id"])
            self.assertTrue(allowed["allowed"])
            flag["frozen"] = True
            verdict = evaluate(world, context["candidate_id"])
            self.assertEqual(verdict["code"], "MERGE_FROZEN")

    def test_inspection_red_and_unknown_block_until_green_plus_human(self):
        self.world.merge.report_inspection("red", actor="control_plane", at=self.world.at())
        self.assertTrue(self.world.merge.global_frozen())
        self.assertEqual(
            evaluate(self.world, self.candidate_id)["code"], "MERGE_FROZEN",
        )
        self.world.merge.report_inspection("unknown", actor="control_plane", at=self.world.at())
        self.assertTrue(self.world.merge.global_frozen())
        # 解除 = green + 人确认.
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.confirm_unfreeze(
                actor="human", by="human-1", reason="not green yet",
            )
        self.assertEqual(ctx.exception.code, "MERGE_FROZEN")
        self.world.merge.report_inspection("green", actor="control_plane", at=self.world.at())
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.confirm_unfreeze(
                actor="control_plane", by="human-1", reason="not a human",
            )
        self.assertEqual(ctx.exception.code, "PERM_CONDITION")
        self.world.merge.confirm_unfreeze(
            actor="human", by="human-1", reason="trunk green, incident closed",
        )
        self.assertFalse(self.world.merge.global_frozen())
        self.assertTrue(evaluate(self.world, self.candidate_id)["allowed"])


class CandidateBuildTests(unittest.TestCase):
    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.world = MergeWorld(self.tmp.name, protection="enabled_and_trusted")

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_requires_queue_service_channel(self):
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.build_candidate(
                new_id(), base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
                queue_predecessor_shas=[], actor="human", at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "REJECT_NOT_QUEUED")
        self.assertEqual(ctx.exception.subcode, "CHANNEL_NOT_QUEUE_SERVICE")
        self.assertEqual(self.world.objects_of("MergeCandidate"), [])

    def test_build_creates_active_head_with_derived_sha(self):
        built = self.world.merge.build_candidate(
            new_id(), base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[], at=self.world.at(),
        )
        self.assertEqual(len(built["candidate_sha"]), 40)
        head = self.world.merge.current_candidate()
        self.assertEqual(head["object_id"], built["candidate_id"])
        self.assertEqual(head["snapshot"]["status"], "active")

    def test_rebuild_stales_old_and_invalidates_its_gates(self):
        context = self.world.queue_task()
        self.assertEqual(
            len([r for r in self.world.objects_of("GateRecord")
                 if r["snapshot"]["invalidated_at"] is None]), 5,
        )
        rebuilt = self.world.merge.build_candidate(
            context["task_id"], base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[], at=self.world.advance(1),
        )
        old = self.world.snapshot_of("MergeCandidate", context["candidate_id"])
        self.assertEqual(old["status"], "stale")
        new = self.world.snapshot_of("MergeCandidate", rebuilt["candidate_id"])
        self.assertEqual(new["status"], "active")
        invalidated = [
            r for r in self.world.objects_of("GateRecord")
            if r["snapshot"]["invalidated_at"] is not None
        ]
        self.assertEqual(len(invalidated), 5)
        # Approvals were not rewritten: they auto-invalidate by §C-09 ② binding.
        approvals = self.world.objects_of("ApprovalRecord")
        self.assertTrue(approvals)
        self.assertTrue(all(a["snapshot"].get("revoked_at") is None for a in approvals))


class UniqueExitTests(unittest.TestCase):
    """§C-09 operation table: merge/revert only through the queue service."""

    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.world = MergeWorld(self.tmp.name, protection="enabled_and_trusted")
        self.context = self.world.queue_task()
        self.candidate_id = self.context["candidate_id"]
        self.vcs, self.verifier = FakeVCS(), FakeVerifier()

    def tearDown(self):
        self.tmp.cleanup()

    def test_execute_merge_rejects_out_of_channel_before_anything(self):
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.execute_merge(
                self.candidate_id, vcs=self.vcs, verifier=self.verifier,
                commit_shas=[SHA_A], actor="human", **PASS_EVAL, at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "REJECT_NOT_QUEUED")
        self.assertEqual(self.vcs.merges, [])
        self.assertEqual(self.world.objects_of("Merge"), [])

    def test_execute_merge_protection_unknown_fail_closed(self):
        # The S2 rule: real merges fail closed while protection is unknown;
        # the dry-run preview (pure evaluation) stays available.
        self.world.protection = "unknown"
        preview = evaluate(self.world, self.candidate_id)
        self.assertEqual(preview["code"], "SERVER_PROTECTION_UNKNOWN")
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.execute_merge(
                self.candidate_id, vcs=self.vcs, verifier=self.verifier,
                commit_shas=[SHA_A], **PASS_EVAL, at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "SERVER_PROTECTION_UNKNOWN")
        self.assertTrue(ctx.exception.freeze)
        # 先拒后执行: no trunk call, no Merge object, no candidate change.
        self.assertEqual(self.vcs.merges, [])
        self.assertEqual(self.world.objects_of("Merge"), [])
        self.assertEqual(
            self.world.snapshot_of("MergeCandidate", self.candidate_id)["status"], "active",
        )

    def test_execute_merge_positive_full_path(self):
        result = self.world.merge.execute_merge(
            self.candidate_id, vcs=self.vcs, verifier=self.verifier,
            commit_shas=[SHA_A], **PASS_EVAL, at=self.world.at(),
        )
        self.assertFalse(result["already_merged"])
        self.assertEqual(result["disposition"], "completed")
        self.assertEqual(self.vcs.merges, [self.candidate_id])
        merge_objects = self.world.objects_of("Merge")
        self.assertEqual(len(merge_objects), 1)
        self.assertEqual(merge_objects[0]["snapshot"]["merge_commit_sha"], MERGE_SHA)
        self.assertEqual(
            merge_objects[0]["snapshot"]["post_verify"],
            {"trunk_health": "green", "commit_present": True},
        )
        self.assertEqual(
            self.world.snapshot_of("MergeCandidate", self.candidate_id)["status"], "merged",
        )
        accepted = [e for e in self.world.merge.audit_entries() if e["outcome"] == "accepted"]
        self.assertTrue(any(e["action"] == "execute_merge" for e in accepted))

    def test_execute_merge_short_circuits_when_already_merged(self):
        for _ in range(2):
            result = self.world.merge.execute_merge(
                self.candidate_id, vcs=self.vcs, verifier=self.verifier,
                commit_shas=[SHA_A], **PASS_EVAL, at=self.world.at(),
            )
        self.assertTrue(result["already_merged"])
        self.assertEqual(self.vcs.merges, [self.candidate_id])

    def test_execute_merge_verdict_failure_never_touches_trunk(self):
        import tempfile

        with tempfile.TemporaryDirectory() as fresh:
            world = MergeWorld(fresh, protection="enabled_and_trusted")
            vcs = FakeVCS()
            world.advance(1)
            context = world.queue_task(
                executors=all_pass_executors(G1="reject"), run_gates="run_only",
            )
            with self.assertRaises(MergeControllerError) as ctx:
                world.merge.execute_merge(
                    context["candidate_id"], vcs=vcs, verifier=FakeVerifier(),
                    commit_shas=[SHA_A], **PASS_EVAL, at=world.at(),
                )
            self.assertEqual(ctx.exception.code, "GATE_FAILED")
            self.assertEqual(vcs.merges, [])
            rejected = [e for e in world.merge.audit_entries() if e["outcome"] == "rejected"]
            self.assertTrue(any(e["action"] == "execute_merge" for e in rejected))

    def test_missing_trunk_adapter_fails_closed(self):
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.execute_merge(
                self.candidate_id, vcs=None, verifier=self.verifier,
                commit_shas=[SHA_A], **PASS_EVAL, at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "EXECUTOR_UNAVAILABLE")


class PVDisposalTests(unittest.TestCase):
    """§C-02 PV 处置矩阵 — five combinations, side effects included."""

    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.world = MergeWorld(self.tmp.name, protection="enabled_and_trusted")
        self.context = self.world.queue_task()
        self.vcs = FakeVCS()

    def tearDown(self):
        self.tmp.cleanup()

    def test_pv_decision_table_is_the_frozen_five(self):
        self.assertEqual(len(PV_MATRIX), 5)
        decisions = [
            self.world.merge.pv_decision({"trunk_health": row["trunk_health"],
                                          "commit_present": row["commit_present"]}
                                         if row["trunk_health"] != "unknown"
                                         else {"trunk_health": "unknown", "commit_present": True})
            for row in PV_MATRIX
        ]
        self.assertEqual([d["disposition"] for d in decisions],
                         ["completed", "recovery_required", "recovery_required",
                          "recovery_required", "recovery_required"])
        self.assertEqual([d["freeze"] for d in decisions],
                         [False, False, False, True, True])
        with self.assertRaises(MergeControllerError):
            self.world.merge.pv_decision({"trunk_health": "green", "commit_present": None})

    def _merge_with(self, trunk_health, commit_present):
        verifier = FakeVerifier(trunk_health, commit_present)
        return self.world.merge.execute_merge(
            self.context["candidate_id"], vcs=self.vcs, verifier=verifier,
            commit_shas=[SHA_A], **PASS_EVAL, at=self.world.at(),
        )

    def test_green_true_disposes_completed_without_freeze(self):
        result = self._merge_with("green", True)
        self.assertEqual(result["disposition"], "completed")
        self.assertFalse(result["s0_alerted"])
        self.assertFalse(result["freeze_applied"])
        self.assertFalse(self.world.merge.global_frozen())
        self.assertEqual(self.world.merge.s0_alerts(), [])

    def test_green_false_contradiction_recovers_with_alert(self):
        result = self._merge_with("green", False)
        self.assertEqual(result["disposition"], "recovery_required")
        self.assertTrue(result["s0_alerted"])
        self.assertFalse(result["freeze_applied"])
        self.assertFalse(self.world.merge.global_frozen())
        self.assertEqual(self.world.merge.s0_alerts()[-1]["kind"], "post_verify_green")

    def test_red_true_recovers_first_check_compensation(self):
        result = self._merge_with("red", True)
        self.assertEqual(result["disposition"], "recovery_required")
        self.assertTrue(result["s0_alerted"])
        self.assertFalse(result["freeze_applied"])
        self.assertEqual(self.world.merge.s0_alerts()[-1]["kind"], "post_verify_red")

    def test_red_false_freezes_globally(self):
        result = self._merge_with("red", False)
        self.assertEqual(result["disposition"], "recovery_required")
        self.assertTrue(result["s0_alerted"])
        self.assertTrue(result["freeze_applied"])
        self.assertTrue(self.world.merge.global_frozen())

    def test_unknown_freezes_globally_regardless_of_commit_presence(self):
        import tempfile

        for present in (True, False):
            with tempfile.TemporaryDirectory() as fresh:
                world = MergeWorld(fresh, protection="enabled_and_trusted")
                context = world.queue_task()
                result = world.merge.execute_merge(
                    context["candidate_id"], vcs=FakeVCS(),
                    verifier=FakeVerifier("unknown", present),
                    commit_shas=[SHA_A], **PASS_EVAL, at=world.at(),
                )
                self.assertEqual(result["disposition"], "recovery_required")
                self.assertTrue(result["freeze_applied"])
                self.assertTrue(world.merge.global_frozen())
                # A frozen queue rejects the next merge attempt.
                other = world.merge.build_candidate(
                    new_id(), base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
                    queue_predecessor_shas=[], at=world.advance(1),
                )
                self.assertEqual(
                    evaluate(world, other["candidate_id"])["code"], "MERGE_FROZEN",
                )

    def test_queue_predecessor_cascade_stales_followers(self):
        # Advance the clock so the follower deterministically sorts behind
        # the setUp candidate (queue order = created_at then id).
        self.world.advance(1)
        follower = self.world.queue_task()
        result = self.world.merge.execute_merge(
            self.context["candidate_id"], vcs=self.vcs, verifier=FakeVerifier(),
            commit_shas=[SHA_A], **PASS_EVAL, at=self.world.at(),
        )
        self.assertEqual(result["cascade_staled"], [follower["candidate_id"]])
        self.assertEqual(
            self.world.snapshot_of("MergeCandidate", follower["candidate_id"])["status"],
            "stale",
        )
        self.assertGreaterEqual(len([
            r for r in self.world.objects_of("GateRecord")
            if r["snapshot"]["invalidated_at"] is not None
        ]), 5)
        self.assertEqual(
            evaluate(self.world, follower["candidate_id"])["code"], "CANDIDATE_STALE",
        )


class RevertEffectTests(unittest.TestCase):
    """revert 补偿 Effect 化 + 唯一出口 + C-02 终态映射."""

    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.world = MergeWorld(self.tmp.name, protection="enabled_and_trusted")
        self.context = self.world.queue_task()
        self.vcs, self.verifier = FakeVCS(), FakeVerifier()
        self.merge_result = self.world.merge.execute_merge(
            self.context["candidate_id"], vcs=self.vcs, verifier=self.verifier,
            commit_shas=[SHA_A], **PASS_EVAL, at=self.world.at(),
        )
        self.merge_id = self.merge_result["merge_id"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_request_revert_channel_authorization_and_validation(self):
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.request_revert(
                self.merge_id, actor="human", authorization={"granted_by": "human-1"},
                reason="bad patch", at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "REJECT_NOT_QUEUED")
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.request_revert(
                self.merge_id, actor="control_plane", authorization={},
                reason="bad patch", at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "PERM_CONDITION")
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.request_revert(
                new_id(), actor="control_plane",
                authorization={"granted_by": "human-1"}, reason="x", at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "OBJECT_NOT_FOUND")

    def test_request_revert_creates_effect_and_freezes(self):
        result = self.world.merge.request_revert(
            self.merge_id, actor="control_plane",
            authorization={"granted_by": "human-1", "basis": "post_verify red"},
            reason="regression on trunk", at=self.world.at(),
        )
        self.assertFalse(result["deduplicated"])
        effect = self.world.snapshot_of("Effect", result["effect_id"])
        self.assertEqual(effect["state"], "intent")
        self.assertEqual(effect["target"], {"system": "vcs", "op": "revert"})
        self.assertEqual(effect["idempotency_capability"], "unknown")
        self.assertEqual(effect["idempotency_key"], f"fleet.revert.{self.merge_id}")
        # Outbox row is 1:1 and carries the full 14 columns with explicit nulls.
        import sqlite3
        with sqlite3.connect(self.world.store.db_path) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT * FROM outbox WHERE effect_id=?", (result["effect_id"],),
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["state"], "intent")
        self.assertIsNone(row["dispatch_started_at"])
        self.assertEqual(row["attempts"], 0)
        # revert 未决 ⇒ 全局冻结 + S0 alert.
        self.assertTrue(self.world.merge.global_frozen())
        self.assertEqual(self.world.merge.s0_alerts()[-1]["kind"], "revert_pending")
        # A second request dedups onto the same Effect.
        again = self.world.merge.request_revert(
            self.merge_id, actor="control_plane",
            authorization={"granted_by": "human-1"}, reason="repeat", at=self.world.at(),
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(again["effect_id"], result["effect_id"])

    def test_pending_revert_freezes_other_merge_evaluations(self):
        self.world.merge.request_revert(
            self.merge_id, actor="control_plane",
            authorization={"granted_by": "human-1"}, reason="regression", at=self.world.at(),
        )
        follower = self.world.merge.build_candidate(
            new_id(), base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
            queue_predecessor_shas=[], at=self.world.advance(1),
        )
        self.assertEqual(
            evaluate(self.world, follower["candidate_id"])["code"], "MERGE_FROZEN",
        )

    def test_reconciler_never_blind_sends_unknown_capability_revert(self):
        result = self.world.merge.request_revert(
            self.merge_id, actor="control_plane",
            authorization={"granted_by": "human-1"}, reason="regression", at=self.world.at(),
        )
        reconciler = EffectReconciler(self.world.store, RevertAdapter(self.vcs))
        action = reconciler.dispatch_effect(result["effect_id"], now=self.world.at())
        self.assertEqual(action["action"], "manual_disposition")
        self.assertEqual(self.vcs.reverts, [])

    def test_full_revert_lifecycle_to_reconciled(self):
        revert = self.world.merge.request_revert(
            self.merge_id, actor="control_plane",
            authorization={"granted_by": "human-1"}, reason="regression", at=self.world.at(),
        )
        effect_id = revert["effect_id"]
        # Queue-service dispatch: marker first, trunk call, executed record.
        dispatched = self.world.merge.dispatch_revert(
            self.merge_id, actor="control_plane", vcs=self.vcs, at=self.world.at(),
        )
        self.assertEqual(dispatched["action"], "executed")
        self.assertEqual(dispatched["revert_commit_sha"], REVERT_SHA)
        self.assertEqual(self.vcs.reverts, [MERGE_SHA])
        effect = self.world.snapshot_of("Effect", effect_id)
        self.assertEqual(effect["state"], "executed")
        self.assertEqual(effect["target_ref"], REVERT_SHA)
        self.assertIsNotNone(effect["dispatch_started_at"])
        # A second dispatch is refused (single revert per merge).
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.dispatch_revert(
                self.merge_id, actor="control_plane", vcs=self.vcs, at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "IDEMPOTENCY_CONFLICT")
        self.assertEqual(self.vcs.reverts, [MERGE_SHA])
        # P6 reconciler: target evidence confirms → confirmed.
        reconciler = EffectReconciler(self.world.store, RevertAdapter(self.vcs))
        action = reconciler.reconcile_effect(effect_id, now=self.world.at())
        self.assertEqual(action["action"], "confirmed")
        # Compensation completes only from confirmed + trunk verification.
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.complete_revert(
                self.merge_id, effect_id=effect_id,
                trunk_verification={"commit_present": False}, at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "MERGE_INPUT_INVALID")
        completed = self.world.merge.complete_revert(
            self.merge_id, effect_id=effect_id,
            trunk_verification={"commit_present": True}, at=self.world.at(),
        )
        self.assertEqual(completed["state"], "reconciled")
        merge_snapshot = self.world.snapshot_of("Merge", self.merge_id)
        self.assertEqual(merge_snapshot["reverted_by"], effect_id)
        # The mapping table reads the terminal state.
        mapping = self.world.merge.revert_disposition(
            self.world.snapshot_of("Effect", effect_id),
        )
        self.assertEqual(mapping["effect_state"], "reconciled")
        self.assertEqual(mapping["semantics"], "compensation_complete")
        # Freeze stays until the human releases it (green + 人确认).
        self.assertTrue(self.world.merge.global_frozen())

    def test_dispatch_and_complete_require_channel(self):
        revert = self.world.merge.request_revert(
            self.merge_id, actor="control_plane",
            authorization={"granted_by": "human-1"}, reason="regression", at=self.world.at(),
        )
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.dispatch_revert(
                self.merge_id, actor="human", vcs=self.vcs, at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "REJECT_NOT_QUEUED")
        self.assertEqual(self.vcs.reverts, [])
        with self.assertRaises(MergeControllerError) as ctx:
            self.world.merge.complete_revert(
                self.merge_id, effect_id=revert["effect_id"],
                trunk_verification={"commit_present": True}, actor="human",
                at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "REJECT_NOT_QUEUED")

    def test_revert_disposition_mapping_table(self):
        cases = {
            "confirmed": "stay_recovery_required",
            "reconciled": "recovery_gate_then_failed_specialized_transition",
            "manual_disposition": "failed_or_escalated_integrity_doubt_quarantined",
            "intent": "recovery_required_freeze_holds",
            "executed": "recovery_required_freeze_holds",
            "retry": "recovery_required_freeze_holds",
        }
        for state, task_side in cases.items():
            row = self.world.merge.revert_disposition({"state": state})
            self.assertEqual(row["task_side"], task_side, state)
        with self.assertRaises(MergeControllerError):
            self.world.merge.revert_disposition({"state": "nonsense"})


class TaskFsmIntegrationTests(unittest.TestCase):
    """P5 outputs compose with the P2 FSM: completed and recovery paths."""

    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.world = MergeWorld(self.tmp.name, protection="enabled_and_trusted")
        self.vcs = FakeVCS()

    def tearDown(self):
        self.tmp.cleanup()

    def test_merge_queued_to_completed_on_green_true(self):
        context = self.world.queue_task()
        result = self.world.merge.execute_merge(
            context["candidate_id"], vcs=self.vcs, verifier=FakeVerifier(),
            commit_shas=[SHA_A], **PASS_EVAL, at=self.world.at(),
        )
        self.assertEqual(result["disposition"], "completed")
        # C-02 completed 严格前置 six conditions, checked by the Task FSM.
        self.world.tasks.transition(
            context["task_id"], 8, from_state="merge_queued", to_state="completed",
            actor="control_plane",
            evidence={
                "candidate_id": context["candidate_id"],
                "approval_id": context["approval_id"],
                "merge_id": result["merge_id"],
                "effect_snapshot": [],
            },
            at=self.world.at(),
        )
        self.assertEqual(
            self.world.tasks.current_state(context["task_id"])["state"], "completed",
        )

    def test_red_true_routes_recovery_then_revert_to_failed(self):
        context = self.world.queue_task()
        result = self.world.merge.execute_merge(
            context["candidate_id"], vcs=self.vcs,
            verifier=FakeVerifier("red", True),
            commit_shas=[SHA_A], **PASS_EVAL, at=self.world.at(),
        )
        self.assertEqual(result["disposition"], "recovery_required")
        s0 = self.world.merge.s0_alerts()[-1]
        # merge_queued → recovery_required (先核补偿,不直接 failed).
        self.world.tasks.transition(
            context["task_id"], 8, from_state="merge_queued", to_state="recovery_required",
            actor="control_plane",
            evidence={
                "merge_id": result["merge_id"],
                "verification_record": {"trunk_health": "red"},
                "s0_alert": {"kind": s0["kind"], "seq": s0["seq"]},
                "effect_snapshot": [],
            },
            at=self.world.at(),
        )
        # Revert compensation: Effect-ized, unique exit, P6 reconciliation.
        revert = self.world.merge.request_revert(
            result["merge_id"], actor="control_plane",
            authorization={"granted_by": "human-1", "basis": "red trunk"},
            reason="regression", at=self.world.at(),
        )
        self.world.merge.dispatch_revert(
            result["merge_id"], actor="control_plane", vcs=self.vcs, at=self.world.at(),
        )
        reconciler = EffectReconciler(self.world.store, RevertAdapter(self.vcs))
        reconciler.reconcile_effect(revert["effect_id"], now=self.world.at())
        self.world.merge.complete_revert(
            result["merge_id"], effect_id=revert["effect_id"],
            trunk_verification={"commit_present": True}, at=self.world.at(),
        )
        # 恢复闸门四要素 + revert Effect reconciled → failed(专用转换;H 批准
        # 以 human_approval 证据随行,发起者为 MC/control_plane,R14)。
        self.world.tasks.transition(
            context["task_id"], 9, from_state="recovery_required", to_state="failed",
            actor="control_plane",
            evidence={
                "revert_effect": {
                    "effect_id": revert["effect_id"], "op": "revert", "state": "reconciled",
                },
                "revert_trunk_verification": {"commit_present": True},
                "root_cause": "candidate introduced a regression; reverted on trunk",
                "effect_snapshot": [
                    {"effect_id": revert["effect_id"], "op": "revert", "state": "reconciled"},
                ],
                "trunk_verdict": {"trunk_health": "green"},
                "human_approval": {"by": "human-1"},
            },
            at=self.world.at(),
        )
        self.assertEqual(
            self.world.tasks.current_state(context["task_id"])["state"], "failed",
        )


if __name__ == "__main__":
    unittest.main()
