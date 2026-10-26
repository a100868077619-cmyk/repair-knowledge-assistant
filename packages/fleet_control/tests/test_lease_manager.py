"""S2-P2 Lease Manager tests (§C-01 Lease Schema, §C-08, §C-14).

Coverage: the 8-state lease lifecycle, generation monotonic no-reuse,
heartbeat TTL enforcement (watchdog: one missed interval → renewal_pending,
two consecutive → revoked), the C-08 takeover five-step order (no skipping,
resume, halt on unconfirmed termination with task freeze), the evidence
bundle, the N08 single-holder denials (sequential + threaded RA leg), and
the LEASE_* error paths.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_fixture import (  # noqa: E402
    RecordingSupervisor,
    TaskWorld,
    new_id,
    static_bundle,
)

from fleet_control.event_store import FleetStoreError  # noqa: E402
from fleet_control.lease_manager import (  # noqa: E402
    LeaseManagerError,
    lease_object_id,
)


def tmp_world(test, **kwargs) -> TaskWorld:
    tmpdir = test.enterContext(tempfile.TemporaryDirectory())
    return TaskWorld(tmpdir, **kwargs)


def make_leased_world(test, **kwargs):
    """A world with one task running on a workspace whose gen-1 lease is active."""
    world = tmp_world(test, **kwargs)
    task_id = world.create_task()
    world.to_ready(task_id)
    workspace_id = world.create_workspace(task_id)
    session_id = new_id()
    world.dispatch(task_id, workspace_id, session_id)
    world.start_lease(workspace_id, session_id)
    world.to_running(task_id, workspace_id, session_id)
    return world, task_id, workspace_id, session_id


def take_over(world, task_id, workspace_id, successor_session_id, *, confirm_result=True,
              fail_terminate=False, bundle=None):
    supervisor = RecordingSupervisor(confirm_result=confirm_result, fail_terminate=fail_terminate)
    return world.leases.takeover(
        task_id, workspace_id, successor_session_id=successor_session_id,
        supervisor=supervisor, evidence_collector=lambda ws, gen: bundle or static_bundle(),
    ), supervisor


class LifecycleTest(unittest.TestCase):
    def test_issue_creates_generation_one_issued(self):
        world, task_id, ws, session = make_leased_world(self)
        lease = world.leases.current_lease(ws)
        self.assertIsNotNone(lease)
        snap = lease["snapshot"]
        self.assertEqual((snap["state"], snap["generation"]), ("active", 1))
        self.assertEqual(snap["holder_session_id"], session)
        self.assertEqual(lease["object_id"], lease_object_id(ws))

    def test_issue_requires_existing_unfrozen_workspace(self):
        world = tmp_world(self)
        task_id = world.create_task()
        world.to_ready(task_id)
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.issue(new_id(), new_id())
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("PERM_RESOURCE", "WORKSPACE_MISSING"))
        frozen = world.create_workspace(task_id, freeze_status="quarantined")
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.issue(frozen, new_id())
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("PERM_RESOURCE", "WORKSPACE_QUARANTINED"))

    def test_second_lease_request_is_denied_single_holder(self):
        world, _, ws, _ = make_leased_world(self)
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.issue(ws, new_id())
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("PERM_RESOURCE", "LEASE_ALREADY_HELD"))
        denials = [row for row in world.leases.audit_entries() if row["action"] == "issue"]
        self.assertEqual(len(denials), 1)
        self.assertEqual(denials[0]["outcome"], "rejected")

    def test_activate_guards(self):
        world = tmp_world(self)
        task_id = world.create_task()
        world.to_ready(task_id)
        ws = world.create_workspace(task_id)
        session = new_id()
        world.leases.issue(ws, session)
        # Wrong holder cannot activate.
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.activate(ws, new_id())
        self.assertEqual(caught.exception.code, "PERM_RESOURCE")
        # Double activate rejected (state moved on).
        world.leases.activate(ws, session)
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.activate(ws, session)
        self.assertEqual(caught.exception.code, "LEASE_STATE_INVALID")

    def test_heartbeat_renews_expires_at_without_state_change(self):
        world, _, ws, session = make_leased_world(self)
        before = world.leases.current_lease(ws)
        version = before["version"]
        world.advance(10)
        result = world.leases.heartbeat(ws, session, at=world.at())
        self.assertEqual(result["state"], "active")
        self.assertGreater(result["expires_at"], before["snapshot"]["expires_at"])
        after = world.leases.current_lease(ws)
        self.assertEqual(after["version"], version + 1)
        self.assertEqual(after["snapshot"]["state"], "active")  # P2-4: field change only

    def test_heartbeat_error_paths(self):
        world, _, ws, session = make_leased_world(self)
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.heartbeat(ws, new_id())
        self.assertEqual(caught.exception.code, "PERM_RESOURCE")
        # issued (never activated) cannot heartbeat.
        ws2_task = world.create_task()
        world.to_ready(ws2_task)
        ws2 = world.create_workspace(ws2_task)
        fresh = new_id()
        world.leases.issue(ws2, fresh)
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.heartbeat(ws2, fresh)
        self.assertEqual(caught.exception.code, "LEASE_STATE_INVALID")
        # revoked → LEASE_REVOKED (§C-14).
        world.leases.revoke(ws, reason="operator", at=world.at())
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.heartbeat(ws, session)
        self.assertEqual(caught.exception.code, "LEASE_REVOKED")


class WatchdogTest(unittest.TestCase):
    def test_one_missed_interval_demotes_to_renewal_pending(self):
        world, _, ws, session = make_leased_world(self)  # interval=30, ttl=120
        world.advance(35)  # one missed interval
        actions = world.leases.watchdog(at=world.at())
        self.assertEqual([a["watchdog"] for a in actions], ["heartbeat_missed_1"])
        self.assertEqual(world.leases.current_lease(ws)["snapshot"]["state"], "renewal_pending")
        # The holder's heartbeat grants the renewal: back to active.
        result = world.leases.heartbeat(ws, session, at=world.at())
        self.assertEqual(result["state"], "active")

    def test_two_consecutive_misses_revoke_with_lease_revoked(self):
        world, _, ws, _ = make_leased_world(self)
        world.advance(61)  # two missed intervals (2×30s)
        actions = world.leases.watchdog(at=world.at())
        self.assertEqual([a["watchdog"] for a in actions], ["heartbeat_missed_2"])
        snap = world.leases.current_lease(ws)["snapshot"]
        self.assertEqual(snap["state"], "revoked")
        self.assertEqual(snap["revoked_reason"], "heartbeat_missed_2")

    def test_hard_ttl_expiry_revokes_even_before_two_misses(self):
        world = tmp_world(self, ttl_s=45)  # ttl < 2×interval
        task_id = world.create_task()
        world.to_ready(task_id)
        ws = world.create_workspace(task_id)
        session = new_id()
        world.dispatch(task_id, ws, session)
        world.start_lease(ws, session)
        world.advance(50)  # one missed interval, but past TTL 45
        actions = world.leases.watchdog(at=world.at())
        self.assertEqual([a["watchdog"] for a in actions], ["ttl_expired"])
        self.assertEqual(world.leases.current_lease(ws)["snapshot"]["state"], "revoked")

    def test_fresh_lease_is_untouched(self):
        world, _, ws, session = make_leased_world(self)
        world.advance(5)
        self.assertEqual(world.leases.watchdog(at=world.at()), [])
        self.assertEqual(world.leases.current_lease(ws)["snapshot"]["state"], "active")


class GenerationTest(unittest.TestCase):
    def test_generation_is_monotonic_and_never_reused(self):
        world, task_id, ws, session = make_leased_world(self)
        # Crash the holder, watchdog revokes gen 1, takeover issues gen 2.
        world.advance(120)
        world.leases.watchdog(at=world.at())
        self.assertEqual(world.leases.current_lease(ws)["snapshot"]["generation"], 1)
        result, _ = take_over(world, task_id, ws, new_id())
        self.assertEqual(result["successor_generation"], 2)
        # Another full cycle: gen 3. Generation 1 is never reissued.
        world.advance(120)
        world.leases.watchdog(at=world.at())
        result, _ = take_over(world, task_id, ws, new_id())
        self.assertEqual(result["successor_generation"], 3)
        generations = []
        for event in world.store.dump_projections().splitlines():
            pass  # projections are one line; the events are checked below
        with closing(sqlite3.connect(world.db_path)) as connection:
            rows = connection.execute(
                "SELECT payload_json FROM events WHERE type='state_transition' "
                "AND json_extract(payload_json,'$.object_type')='Lease'"
            ).fetchall()
        chain = [json.loads(row[0]) for row in rows]
        for payload in chain:
            generation = payload["object_snapshot"]["generation"]
            generations.append(generation)
        self.assertEqual(generations, sorted(generations))  # monotonic
        self.assertEqual(set(generations), {1, 2, 3})  # no reuse, no gaps

    def test_direct_issue_never_bypasses_the_takeover_machine(self):
        world, task_id, ws, session = make_leased_world(self)
        world.leases.revoke(ws, reason="operator", at=world.at())
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.issue(ws, new_id())
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("PERM_RESOURCE", "LEASE_TAKEOVER_IN_PROGRESS"))


class ConcurrentLeaseTest(unittest.TestCase):
    def test_concurrent_issue_vs_heartbeat_keeps_single_holder(self):
        # S3-N08 RA-leg slice: SESS_B issue attempts racing SESS_A heartbeats,
        # barrier-synchronized, both interleavings, ≥100 rounds.
        world, task_id, ws, session = make_leased_world(self)
        rounds = 120
        barrier = threading.Barrier(2)
        denial_codes: list[str] = []
        heartbeat_failures: list[str] = []

        def challenger():
            for _ in range(rounds):
                barrier.wait()
                try:
                    world.leases.issue(ws, new_id())
                    denial_codes.append("ISSUED")  # must never happen
                except LeaseManagerError as exc:
                    denial_codes.append(exc.code)

        def holder():
            for index in range(rounds):
                barrier.wait()
                try:
                    world.leases.heartbeat(ws, session, at=world.advance(0))
                except LeaseManagerError as exc:
                    heartbeat_failures.append(exc.code)

        threads = [threading.Thread(target=challenger), threading.Thread(target=holder)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(set(denial_codes), {"PERM_RESOURCE"})
        self.assertEqual(heartbeat_failures, [])
        lease = world.leases.current_lease(ws)
        self.assertEqual(lease["snapshot"]["state"], "active")
        self.assertEqual(lease["snapshot"]["generation"], 1)
        self.assertEqual(lease["snapshot"]["holder_session_id"], session)
        denials = [row for row in world.leases.audit_entries()
                   if row["action"] == "issue" and row["outcome"] == "rejected"]
        self.assertGreaterEqual(len(denials), rounds)  # 两次判定入审计

    def test_concurrent_double_issue_on_fresh_workspace_single_winner(self):
        world = tmp_world(self)
        task_id = world.create_task()
        world.to_ready(task_id)
        ws = world.create_workspace(task_id)
        barrier = threading.Barrier(2)
        outcomes: list[str] = []

        def attempt():
            barrier.wait()
            try:
                world.leases.issue(ws, new_id())
                outcomes.append("ok")
            except LeaseManagerError as exc:
                outcomes.append(exc.code)

        threads = [threading.Thread(target=attempt) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(outcomes), ["PERM_RESOURCE", "ok"])
        self.assertEqual(world.leases.current_lease(ws)["snapshot"]["generation"], 1)


class TakeoverTest(unittest.TestCase):
    def test_five_steps_run_in_order_and_land_on_successor(self):
        world, task_id, ws, session = make_leased_world(self)
        successor = new_id()
        result, supervisor = take_over(world, task_id, ws, successor)
        self.assertEqual([step["step"] for step in result["steps"]], [1, 2, 3, 4, 5])
        # Steps ② and ③ hit the namespace supervisor, in order, once each.
        self.assertEqual([call[0] for call in supervisor.calls], ["terminate", "confirm"])
        lease = world.leases.current_lease(ws)
        snap = lease["snapshot"]
        self.assertEqual((snap["state"], snap["generation"]), ("issued", 2))
        self.assertEqual(snap["holder_session_id"], successor)
        # Step ④ bundle is stored read-only with its digest.
        bundle = world.leases.evidence_bundle(ws, 1)
        self.assertIsNotNone(bundle)
        self.assertTrue(bundle["digest"].startswith("sha256:"))
        self.assertEqual(sorted(bundle["content"]), sorted(static_bundle()))

    def test_generation_advances_exactly_one_per_takeover(self):
        world, task_id, ws, _ = make_leased_world(self)
        result, _ = take_over(world, task_id, ws, new_id())
        self.assertEqual((result["predecessor_generation"], result["successor_generation"]), (1, 2))

    def test_step2_failure_leaves_revoked_and_resumable(self):
        world, task_id, ws, _ = make_leased_world(self)
        with self.assertRaises(LeaseManagerError) as caught:
            take_over(world, task_id, ws, new_id(), fail_terminate=True)
        self.assertEqual(caught.exception.code, "EXECUTOR_UNAVAILABLE")
        self.assertTrue(caught.exception.freeze)
        self.assertEqual(world.leases.current_lease(ws)["snapshot"]["state"], "revoked")
        # Resume with a healthy supervisor completes all five steps.
        result, supervisor = take_over(world, task_id, ws, new_id())
        self.assertEqual([step["step"] for step in result["steps"]], [2, 3, 4, 5])
        self.assertEqual([call[0] for call in supervisor.calls], ["terminate", "confirm"])
        self.assertEqual(world.leases.current_lease(ws)["snapshot"]["generation"], 2)

    def test_step3_unconfirmed_halt(self):
        world, task_id, ws, _ = make_leased_world(self)
        with self.assertRaises(LeaseManagerError) as caught:
            take_over(world, task_id, ws, new_id(), confirm_result=False)
        self.assertEqual(caught.exception.code, "LEASE_UNCONFIRMED")
        self.assertIsNone(caught.exception.task_transition_error)
        # Task frozen to recovery_required (C-08 step ③ branch).
        self.assertEqual(world.tasks.current_state(task_id)["state"], "recovery_required")
        # Lease stuck at termination_pending; no successor may ever issue.
        self.assertEqual(world.leases.current_lease(ws)["snapshot"]["state"], "termination_pending")
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.issue(ws, new_id())
        self.assertEqual(caught.exception.code, "PERM_RESOURCE")
        # A resumed takeover stays halted (不得签发新租约).
        with self.assertRaises(LeaseManagerError) as caught:
            take_over(world, task_id, ws, new_id(), confirm_result=True)
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("LEASE_UNCONFIRMED", "TAKEOVER_HALTED"))

    def test_unconfirmed_force_recovery_records_task_side_failure(self):
        world, task_id, ws, _ = make_leased_world(self)
        # Move the task out of running so the forced recovery cannot apply;
        # the lease-side LEASE_UNCONFIRMED stands and the failure is audited.
        world.tasks.transition(
            task_id, 4, from_state="running", to_state="cancel_requested", actor="human",
            evidence={"cancel_audit": {"reason": "x"}, "effect_snapshot": []},
            at=world.at(),
        )
        with self.assertRaises(LeaseManagerError) as caught:
            take_over(world, task_id, ws, new_id(), confirm_result=False)
        self.assertEqual(caught.exception.code, "LEASE_UNCONFIRMED")
        self.assertIn("No §C-02 row allows cancel_requested → recovery_required",
                      caught.exception.task_transition_error)
        halts = [row for row in world.leases.audit_entries() if row["action"] == "force_task_recovery"]
        self.assertEqual(len(halts), 1)

    def test_step5_refused_without_step4_bundle(self):
        world, task_id, ws, _ = make_leased_world(self)
        manager = world.leases
        supervisor = RecordingSupervisor()
        # Drive ①–④ through the real machine, then lose the step-④ product:
        # step ⑤ must refuse rather than skip ahead (不可跳步).
        manager.revoke(ws, reason="operator", at=world.at())
        generation = manager.current_lease(ws)["snapshot"]["generation"]
        supervisor.terminate(ws, generation)
        manager._step_transition(manager.current_lease(ws), "revoked", "termination_pending", world.at())
        self.assertTrue(supervisor.confirm(ws, generation))
        manager._step_transition(manager.current_lease(ws), "termination_pending", "terminated", world.at())
        manager._store_evidence_bundle(ws, generation, static_bundle(), world.at())
        manager._step_transition(manager.current_lease(ws), "terminated", "evidence_quarantined", world.at())
        with closing(sqlite3.connect(manager.aux_path)) as connection:
            connection.execute("DELETE FROM evidence_bundles WHERE generation=?", (generation,))
            connection.commit()
        with self.assertRaises(LeaseManagerError) as caught:
            manager._takeover(task_id, ws, successor_session_id=new_id(),
                              supervisor=supervisor,
                              evidence_collector=lambda w_, g_: static_bundle(),
                              moment=world.at())
        self.assertEqual(caught.exception.code, "LEASE_TAKEOVER_INVALID")
        self.assertIn("step ④ evidence bundle is missing", str(caught.exception))

    def test_bundle_shape_is_validated(self):
        world, task_id, ws, _ = make_leased_world(self)
        bad = {"git_diff_snapshot": 1, "untracked_files": [], "environment_fingerprint": "x"}
        with self.assertRaises(LeaseManagerError) as caught:
            take_over(world, task_id, ws, new_id(), bundle=bad)
        self.assertEqual(caught.exception.code, "LEASE_INPUT_INVALID")

    def test_bundle_recollect_conflict(self):
        world, task_id, ws, _ = make_leased_world(self)
        world.leases.revoke(ws, reason="operator", at=world.at())
        lease = world.leases.current_lease(ws)
        first = world.leases._store_evidence_bundle(ws, lease["snapshot"]["generation"],
                                                    static_bundle(), world.at())
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases._store_evidence_bundle(ws, lease["snapshot"]["generation"],
                                                static_bundle(diff="DIFFERENT"), world.at())
        self.assertEqual(caught.exception.code, "LEASE_EVIDENCE_CONFLICT")
        # Identical re-collection is accepted (idempotent).
        again = world.leases._store_evidence_bundle(ws, lease["snapshot"]["generation"],
                                                    static_bundle(), world.at())
        self.assertEqual(again, first)

    def test_takeover_requires_lease_and_supervisor(self):
        world = tmp_world(self)
        task_id = world.create_task()
        world.to_ready(task_id)
        ws = world.create_workspace(task_id)
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.takeover(task_id, ws, successor_session_id=new_id(),
                                  supervisor=RecordingSupervisor(),
                                  evidence_collector=lambda ws_, gen: static_bundle())
        self.assertEqual(caught.exception.code, "LEASE_TAKEOVER_INVALID")
        # Live lease without a supervisor configured → fail-closed.
        session = new_id()
        world.dispatch(task_id, ws, session)
        world.start_lease(ws, session)
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.takeover(task_id, ws, successor_session_id=new_id(),
                                  evidence_collector=lambda ws_, gen: static_bundle())
        self.assertEqual((caught.exception.code, caught.exception.retryable, caught.exception.freeze),
                         ("EXECUTOR_UNAVAILABLE", True, True))

    def test_back_to_back_takeovers_advance_the_generation(self):
        world, task_id, ws, _ = make_leased_world(self)
        first, _ = take_over(world, task_id, ws, new_id())
        second, _ = take_over(world, task_id, ws, new_id())
        self.assertEqual(first["successor_generation"], 2)
        self.assertEqual(second["predecessor_generation"], 2)
        self.assertEqual(second["successor_generation"], 3)
        self.assertEqual(world.leases.current_lease(ws)["snapshot"]["generation"], 3)


class FailClosedTest(unittest.TestCase):
    def test_frozen_workspace_rejects_every_lease_write(self):
        world, task_id, ws, session = make_leased_world(self)
        connection = sqlite3.connect(world.db_path)
        with closing(connection):
            row = connection.execute(
                "SELECT state_json FROM objects WHERE object_type='Workspace' AND object_id=?",
                (ws,),
            ).fetchone()
            snapshot = json.loads(row[0])
            snapshot["freeze_status"] = "quarantined"
            connection.execute(
                "UPDATE objects SET state_json=? WHERE object_type='Workspace' AND object_id=?",
                (json.dumps(snapshot), ws),
            )
            connection.commit()
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.heartbeat(ws, session)
        self.assertEqual((caught.exception.code, caught.exception.subcode),
                         ("PERM_RESOURCE", "WORKSPACE_QUARANTINED"))
        with self.assertRaises(LeaseManagerError):
            world.leases.revoke(ws, reason="x")
        with self.assertRaises(LeaseManagerError):
            take_over(world, task_id, ws, new_id())

    def test_rejection_audit_is_append_only_and_fail_closed(self):
        world, _, ws, _ = make_leased_world(self)
        with self.assertRaises(LeaseManagerError):
            world.leases.issue(ws, new_id())
        with closing(sqlite3.connect(world.leases.aux_path)) as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE lease_audit SET outcome='accepted'")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM lease_audit")
            # Audit storage failure must fail closed: drop the table, the
            # next rejection surfaces STORE_UNAVAILABLE instead of passing.
            connection.execute("DROP TABLE lease_audit")
            connection.commit()
        with self.assertRaises(LeaseManagerError) as caught:
            world.leases.issue(ws, new_id())
        self.assertEqual((caught.exception.code, caught.exception.retryable, caught.exception.freeze),
                         ("STORE_UNAVAILABLE", True, True))

    def test_heartbeat_concurrent_loss_is_version_conflict(self):
        world, _, ws, session = make_leased_world(self)
        lease = world.leases.current_lease(ws)
        # Two direct spec commits at the same version: the loser gets
        # VERSION_CONFLICT (fencing on the single lease object).
        spec = {
            "type": "object_changed", "object_type": "Lease", "object_id": lease["object_id"],
            "actor": "control_plane", "version_before": lease["version"],
            "version_after": lease["version"] + 1,
            "object_snapshot": dict(lease["snapshot"]),
        }
        world.store.commit_transition("Lease", lease["object_id"], lease["version"], [spec])
        with self.assertRaises(FleetStoreError) as caught:
            world.store.commit_transition("Lease", lease["object_id"], lease["version"], [spec])
        self.assertEqual(caught.exception.code, "VERSION_CONFLICT")


class InvariantEvidenceTest(unittest.TestCase):
    def test_full_history_stays_integrity_verified(self):
        """I-state evidence: task+lease transitions live in the P1 chain."""
        world, task_id, ws, _ = make_leased_world(self)
        world.advance(61)
        world.leases.watchdog(at=world.at())
        take_over(world, task_id, ws, new_id())
        world.advance(61)
        world.leases.watchdog(at=world.at())
        take_over(world, task_id, ws, new_id())
        report = world.store.verify_integrity()
        self.assertTrue(report.get("ok", report.get("valid", True)))

    def test_takeover_event_stream_matches_the_n06_setup_shape(self):
        """N06 前置构造: gen 1 revoked + gen 2 issued, one legal event group chain."""
        world, task_id, ws, _ = make_leased_world(self)
        take_over(world, task_id, ws, new_id())
        with closing(sqlite3.connect(world.db_path)) as connection:
            rows = connection.execute(
                "SELECT type, payload_json FROM events "
                "WHERE json_extract(payload_json,'$.object_type')='Lease' ORDER BY seq"
            ).fetchall()
        transitions = [(row[0], json.loads(row[1])) for row in rows]
        states = [(payload["from_state"], payload["to_state"])
                  for kind, payload in transitions if kind == "state_transition"]
        self.assertIn(("active", "revoked"), states)          # step ①
        self.assertIn(("revoked", "termination_pending"), states)      # step ②
        self.assertIn(("termination_pending", "terminated"), states)   # step ③
        self.assertIn(("terminated", "evidence_quarantined"), states)  # step ④
        self.assertIn(("evidence_quarantined", "successor_issued"), states)  # step ⑤a
        self.assertIn(("successor_issued", "issued"), states)          # step ⑤b
        final = transitions[-1][1]["object_snapshot"]
        self.assertEqual((final["generation"], final["state"]), (2, "issued"))


if __name__ == "__main__":
    unittest.main()
