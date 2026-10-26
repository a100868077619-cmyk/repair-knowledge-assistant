"""S2-P5 GateEngine tests — §C-06 lifecycle + architecture §4.5 drift matrix.

Every fail-closed path is asserted with its C-14 code; rejections must leave
no object writes and must be audited (append-only auxiliary table).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from p5_fixture import (  # noqa: E402
    DIGEST,
    EXECUTOR_VERSION,
    EXECUTOR_VERSION_B,
    POLICY_VERSION,
    MergeWorld,
    ScriptedGateExecutor,
    all_pass_executors,
)
from fleet_control.gate_engine import (  # noqa: E402
    DRIFT_MATRIX,
    GATE_IDS,
    GateEngine,
    GateEngineError,
)


class GateEngineTestCase(unittest.TestCase):
    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.world = MergeWorld(self.tmp.name)
        self.context = self.world.queue_task(run_gates=False)
        self.engine = self.world.gates
        self.candidate_id = self.context["candidate_id"]
        self.task_id = self.context["task_id"]

    def tearDown(self):
        self.tmp.cleanup()

    # ── orchestration ────────────────────────────────────────────────────

    def test_run_gates_all_pass_binds_five_tuple(self):
        report = self.engine.run_gates(
            self.task_id, self.candidate_id, executors=all_pass_executors(), at=self.world.at(),
        )
        self.assertTrue(report["completed"])
        self.assertIsNone(report["stopped_at"])
        self.assertEqual([r["gate_id"] for r in report["records"]], list(GATE_IDS))
        candidate = self.world.snapshot_of("MergeCandidate", self.candidate_id)
        for record in report["records"]:
            self.assertEqual(record["candidate_sha"], candidate["candidate_sha"])
            self.assertEqual(record["base_sha"], candidate["base_sha"])
            self.assertEqual(record["pr_head_sha"], candidate["pr_head_sha"])
            self.assertEqual(record["policy_version"], POLICY_VERSION)
            self.assertEqual(record["executor_version"], EXECUTOR_VERSION)
            self.assertEqual(record["result"], "pass")
            self.assertEqual(record["evidence_digest"], DIGEST)
            self.assertIsNone(record["invalidated_at"])
            stored = self.world.snapshot_of("GateRecord", record["gate_record_id"])
            self.assertEqual(stored, record)

    def test_run_gates_executes_in_contract_order(self):
        executor = ScriptedGateExecutor()
        self.engine.run_gates(self.task_id, self.candidate_id, executors={
            gate_id: executor for gate_id in GATE_IDS
        }, at=self.world.at())
        self.assertEqual(executor.calls, list(GATE_IDS))

    def test_run_gates_stops_on_reject_and_records_it(self):
        executors = all_pass_executors(G2="reject")
        report = self.engine.run_gates(
            self.task_id, self.candidate_id, executors=executors, at=self.world.at(),
        )
        self.assertFalse(report["completed"])
        self.assertEqual(report["stopped_at"], {"gate_id": "G2", "outcome": "reject"})
        # G3/G4 never ran: the failed gate is the last recorded one.
        self.assertEqual([r["gate_id"] for r in report["records"]], ["G0", "G1", "G2"])
        self.assertEqual(executors["G3"].calls, [])
        self.assertEqual(self.world.objects_of("GateRecord").__len__(), 3)

    def test_run_gates_escalate_stops_the_run(self):
        report = self.engine.run_gates(
            self.task_id, self.candidate_id,
            executors=all_pass_executors(G1="escalate"), at=self.world.at(),
        )
        self.assertEqual(report["stopped_at"], {"gate_id": "G1", "outcome": "escalate"})
        self.assertEqual(report["records"][-1]["result"], "escalate")

    def test_executor_fault_records_gate_error(self):
        boom = RuntimeError("sandbox probe failed")
        report = self.engine.run_gates(
            self.task_id, self.candidate_id,
            executors=all_pass_executors(G4=boom), at=self.world.at(),
        )
        self.assertEqual(report["stopped_at"], {"gate_id": "G4", "outcome": "error"})
        last = report["records"][-1]
        self.assertEqual(last["result"], "error")
        self.assertNotEqual(last["evidence_digest"], DIGEST)
        self.assertEqual(len(last["evidence_digest"]), 64)

    def test_timeout_produces_no_gate_record(self):
        # S3 N03(d): a timed-out gate has no GateRecord; the CP disposes
        # escalated and the merge predicate later reports GATE_MISSING.
        report = self.engine.run_gates(
            self.task_id, self.candidate_id,
            executors=all_pass_executors(G3="timeout"), at=self.world.at(),
        )
        self.assertEqual(report["stopped_at"], {"gate_id": "G3", "outcome": "timeout"})
        self.assertEqual([r["gate_id"] for r in report["records"]], ["G0", "G1", "G2"])
        gate_ids = {r["snapshot"]["gate_id"] for r in self.world.objects_of("GateRecord")}
        self.assertEqual(gate_ids, {"G0", "G1", "G2"})

    def test_missing_executor_fails_closed(self):
        executors = all_pass_executors()
        del executors["G4"]
        with self.assertRaises(GateEngineError) as ctx:
            self.engine.run_gates(
                self.task_id, self.candidate_id, executors=executors, at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "EXECUTOR_UNAVAILABLE")
        self.assertTrue(ctx.exception.freeze)
        self.assertEqual(self.world.objects_of("GateRecord"), [])
        rejected = [e for e in self.engine.audit_entries() if e["outcome"] == "rejected"]
        self.assertTrue(any(e["code"] == "EXECUTOR_UNAVAILABLE" for e in rejected))

    def test_non_control_plane_actor_rejected(self):
        with self.assertRaises(GateEngineError) as ctx:
            self.engine.run_gates(
                self.task_id, self.candidate_id, executors=all_pass_executors(),
                actor="worker", at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "GATE_INPUT_INVALID")
        self.assertEqual(ctx.exception.subcode, "ACTOR_NOT_CONTROL_PLANE")
        self.assertEqual(self.world.objects_of("GateRecord"), [])

    def test_unknown_candidate_rejected(self):
        with self.assertRaises(GateEngineError) as ctx:
            self.engine.run_gates(
                self.task_id, "00000000-0000-4000-8000-000000000000",
                executors=all_pass_executors(), at=self.world.at(),
            )
        self.assertEqual(ctx.exception.code, "OBJECT_NOT_FOUND")

    def test_candidate_task_mismatch_rejected(self):
        other = self.world.queue_task()
        with self.assertRaises(GateEngineError) as ctx:
            self.engine.run_gates(
                other["task_id"], self.candidate_id,
                executors=all_pass_executors(), at=self.world.at(),
            )
        self.assertEqual(ctx.exception.subcode, "CANDIDATE_TASK_MISMATCH")

    # ── invalidation lifecycle (§C-06 append-only) ───────────────────────

    def _pass_records(self):
        report = self.engine.run_gates(
            self.task_id, self.candidate_id, executors=all_pass_executors(), at=self.world.at(),
        )
        return report["records"]

    def test_invalidate_sets_fields_and_keeps_history(self):
        record = self._pass_records()[0]
        moment = self.world.advance(60)
        result = self.engine.invalidate(
            record["gate_record_id"], reason="drift:pr_head_sha_change", at=moment,
        )
        self.assertEqual(result["invalidated_at"], moment)
        stored = self.world.snapshot_of("GateRecord", record["gate_record_id"])
        self.assertEqual(stored["invalidated_at"], moment)
        self.assertEqual(stored["invalidation_reason"], "drift:pr_head_sha_change")
        # Append-only: the creation event and the object_changed event coexist.
        import json
        import sqlite3
        with sqlite3.connect(self.world.store.db_path) as connection:
            rows = connection.execute(
                "SELECT type, payload_json FROM events WHERE json_extract(payload_json,'$.object_id')=? "
                "ORDER BY seq",
                (record["gate_record_id"],),
            ).fetchall()
        self.assertEqual([row[0] for row in rows], ["object_created", "object_changed"])
        creation_snapshot = json.loads(rows[0][1])["object_snapshot"]
        self.assertIsNone(creation_snapshot["invalidated_at"])

    def test_invalidate_twice_rejected_as_stale(self):
        record = self._pass_records()[1]
        self.engine.invalidate(record["gate_record_id"], reason="first", at=self.world.at())
        with self.assertRaises(GateEngineError) as ctx:
            self.engine.invalidate(record["gate_record_id"], reason="second", at=self.world.at())
        self.assertEqual(ctx.exception.code, "GATE_STALE_RECORD")

    def test_invalidate_requires_reason(self):
        record = self._pass_records()[0]
        with self.assertRaises(GateEngineError) as ctx:
            self.engine.invalidate(record["gate_record_id"], reason="   ", at=self.world.at())
        self.assertEqual(ctx.exception.code, "GATE_INPUT_INVALID")
        stored = self.world.snapshot_of("GateRecord", record["gate_record_id"])
        self.assertIsNone(stored["invalidated_at"])

    # ── §4.5 drift invalidation matrix ───────────────────────────────────

    def test_drift_matrix_is_complete_and_verbatim(self):
        by_drift = {row["drift"]: row for row in DRIFT_MATRIX}
        self.assertEqual(set(by_drift), {
            "pr_head_sha_change", "base_sha_advance", "queue_predecessor_change",
            "policy_version_change", "executor_version_change",
            "lease_generation_advance", "server_protection_not_enabled",
        })
        self.assertEqual(
            by_drift["lease_generation_advance"]["enforced_by"],
            "merge_predicate_COMMIT_STALE_GENERATION",
        )
        self.assertEqual(
            by_drift["server_protection_not_enabled"]["enforced_by"],
            "merge_predicate_SERVER_PROTECTION_UNKNOWN",
        )

    def test_environment_drift_rows_are_predicate_scoped(self):
        self._pass_records()
        for drift in ("lease_generation_advance", "server_protection_not_enabled"):
            with self.assertRaises(GateEngineError) as ctx:
                self.engine.invalidate_for_drift(drift=drift, at=self.world.at())
            self.assertEqual(ctx.exception.subcode, "DRIFT_ROW_NOT_RECORD_SCOPED")
        # The environment rows never touch records: invalidation is for the
        # five record-scoped rows only.
        self.assertEqual(len(self.world.objects_of("GateRecord")), 5)
        for stored in self.world.objects_of("GateRecord"):
            self.assertIsNone(stored["snapshot"]["invalidated_at"])

    def test_pr_head_and_base_and_queue_drift_invalidate_candidate_bindings(self):
        for drift in ("pr_head_sha_change", "base_sha_advance", "queue_predecessor_change"):
            # Fresh pass records per row: invalidation only touches records
            # that are still valid, and a re-run binds new records.
            self._pass_records()
            result = self.engine.invalidate_for_drift(
                drift=drift, candidate_id=self.candidate_id, at=self.world.at(),
            )
            self.assertEqual(len(result["invalidated"]), 5, drift)
            self.assertIn("binding equality", result["approval_note"])
            # A second application finds nothing left to invalidate.
            again = self.engine.invalidate_for_drift(
                drift=drift, candidate_id=self.candidate_id, at=self.world.at(),
            )
            self.assertEqual(again["invalidated"], [])
        for stored in self.world.objects_of("GateRecord"):
            self.assertIsNotNone(stored["snapshot"]["invalidated_at"])

    def test_pr_head_drift_requires_candidate_scope(self):
        with self.assertRaises(GateEngineError) as ctx:
            self.engine.invalidate_for_drift(drift="pr_head_sha_change", at=self.world.at())
        self.assertEqual(ctx.exception.subcode, "SCOPE_MISSING")

    def test_policy_version_drift_scopes_to_old_version(self):
        self._pass_records()
        # Records under a different policy version are outside the row scope.
        engine_next = GateEngine(
            self.world.store,
            policy_version="fleet.policy.vNext",
            executor_version=EXECUTOR_VERSION,
            now_fn=lambda: self.world.now,
            aux_path=str(Path(self.tmp.name) / "gate_next_aux.sqlite3"),
        )
        self.world.advance(60)
        engine_next.run_gates(
            self.task_id, self.candidate_id, executors=all_pass_executors(), at=self.world.at(),
        )
        result = self.engine.invalidate_for_drift(
            drift="policy_version_change", old_policy_version=POLICY_VERSION, at=self.world.at(),
        )
        invalidated_ids = {entry["gate_record_id"] for entry in result["invalidated"]}
        self.assertEqual(len(invalidated_ids), 5)
        for stored in self.world.objects_of("GateRecord"):
            snapshot = stored["snapshot"]
            if snapshot["policy_version"] == POLICY_VERSION:
                self.assertIn(stored["object_id"], invalidated_ids)
                self.assertIsNotNone(snapshot["invalidated_at"])
            else:
                self.assertIsNone(snapshot["invalidated_at"])

    def test_executor_version_drift_honors_declared_compatibility(self):
        self._pass_records()
        # Records from a second engine under a different executor version.
        engine_b = GateEngine(
            self.world.store,
            policy_version=POLICY_VERSION,
            executor_version=EXECUTOR_VERSION_B,
            now_fn=lambda: self.world.now,
            aux_path=str(Path(self.tmp.name) / "gate_b_aux.sqlite3"),
        )
        self.world.advance(60)
        engine_b.run_gates(
            self.task_id, self.candidate_id, executors=all_pass_executors(), at=self.world.at(),
        )
        # v1 stays declared compatible; only unlisted versions would die.
        result = engine_b.invalidate_for_drift(
            drift="executor_version_change", new_executor_version=EXECUTOR_VERSION_B,
            compatible_executor_versions=(EXECUTOR_VERSION,), at=self.world.at(),
        )
        self.assertEqual(result["invalidated"], [])
        # Without the compatibility declaration the default is total: every
        # record not on the new executor version is invalidated.
        result = engine_b.invalidate_for_drift(
            drift="executor_version_change", new_executor_version=EXECUTOR_VERSION_B,
            at=self.world.at(),
        )
        self.assertEqual(len(result["invalidated"]), 5)
        for stored in self.world.objects_of("GateRecord"):
            if stored["snapshot"]["executor_version"] == EXECUTOR_VERSION:
                self.assertIsNotNone(stored["snapshot"]["invalidated_at"])

    def test_unknown_drift_row_rejected(self):
        with self.assertRaises(GateEngineError) as ctx:
            self.engine.invalidate_for_drift(drift="solar_flare", at=self.world.at())
        self.assertEqual(ctx.exception.code, "GATE_INPUT_INVALID")

    # ── latest-wins record selection (predicate ① input) ─────────────────

    def test_latest_bound_record_is_latest_wins_within_five_tuple(self):
        self._pass_records()
        self.world.advance(60)
        # A re-run under a different executor version is a different binding.
        engine_b = GateEngine(
            self.world.store,
            policy_version=POLICY_VERSION,
            executor_version=EXECUTOR_VERSION_B,
            now_fn=lambda: self.world.now,
            aux_path=str(Path(self.tmp.name) / "gate_b_aux.sqlite3"),
        )
        engine_b.run_gates(
            self.task_id, self.candidate_id, executors=all_pass_executors(), at=self.world.at(),
        )
        candidate = self.world.snapshot_of("MergeCandidate", self.candidate_id)
        import sqlite3
        with sqlite3.connect(self.world.store.db_path) as connection:
            connection.row_factory = sqlite3.Row
            latest_v1 = self.engine.latest_bound_record(
                connection, task_id=self.task_id, gate_id="G2",
                candidate_snapshot=candidate,
                policy_version=POLICY_VERSION, executor_version=EXECUTOR_VERSION,
            )
            latest_v2 = self.engine.latest_bound_record(
                connection, task_id=self.task_id, gate_id="G2",
                candidate_snapshot=candidate,
                policy_version=POLICY_VERSION, executor_version=EXECUTOR_VERSION_B,
            )
        self.assertEqual(latest_v1["snapshot"]["executor_version"], EXECUTOR_VERSION)
        self.assertEqual(latest_v2["snapshot"]["executor_version"], EXECUTOR_VERSION_B)

    def test_later_reject_supersedes_earlier_pass(self):
        self._pass_records()
        self.world.advance(60)
        self.engine.run_gates(
            self.task_id, self.candidate_id,
            executors=all_pass_executors(G0="reject"), at=self.world.at(),
        )
        candidate = self.world.snapshot_of("MergeCandidate", self.candidate_id)
        import sqlite3
        with sqlite3.connect(self.world.store.db_path) as connection:
            connection.row_factory = sqlite3.Row
            latest = self.engine.latest_bound_record(
                connection, task_id=self.task_id, gate_id="G0",
                candidate_snapshot=candidate,
                policy_version=POLICY_VERSION, executor_version=EXECUTOR_VERSION,
            )
        self.assertEqual(latest["snapshot"]["result"], "reject")

    def test_invalidated_record_remains_selectable_for_stale_reference(self):
        records = self._pass_records()
        self.engine.invalidate(records[0]["gate_record_id"], reason="drift", at=self.world.at())
        candidate = self.world.snapshot_of("MergeCandidate", self.candidate_id)
        import sqlite3
        with sqlite3.connect(self.world.store.db_path) as connection:
            connection.row_factory = sqlite3.Row
            latest = self.engine.latest_bound_record(
                connection, task_id=self.task_id, gate_id="G0",
                candidate_snapshot=candidate,
                policy_version=POLICY_VERSION, executor_version=EXECUTOR_VERSION,
            )
        self.assertIsNotNone(latest["snapshot"]["invalidated_at"])


if __name__ == "__main__":
    unittest.main()
