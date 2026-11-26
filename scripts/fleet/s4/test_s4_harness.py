#!/usr/bin/env python
"""Unit tests for the S4 shadow-pilot harness (spec integrity, budget math,
path compliance, journal chain, queue determinism, PT-01 fixture package)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from unittest import mock

S4_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(S4_DIR))
sys.path.insert(0, str(S4_DIR.parents[2] / "packages" / "fleet_control"))

import s4_harness as h  # noqa: E402
from fleet_control.budget_manager import BudgetManager  # noqa: E402

SPEC = json.loads((S4_DIR / "spec_tasks.json").read_text(encoding="utf-8"))

# Frozen tier distribution from DEC-003 tasklist §4.1 (PT-01 撤换后口径).
FROZEN_TIERS = {
    "high": {"PT-03", "PT-12", "PT-22"},
    "mid": {"PT-01", "PT-02", "PT-04", "PT-06", "PT-08", "PT-10", "PT-11",
            "PT-13", "PT-17", "PT-21", "PT-24"},
    "low": {"PT-05", "PT-07", "PT-09", "PT-14", "PT-15", "PT-16", "PT-18",
            "PT-19", "PT-20", "PT-23"},
}


class TestSpecIntegrity(unittest.TestCase):
    def test_24_unique_tasks(self):
        ids = [t["id"] for t in SPEC["tasks"]]
        self.assertEqual(len(ids), 24)
        self.assertEqual(len(set(ids)), 24)

    def test_frozen_tier_distribution(self):
        for tier, expected in FROZEN_TIERS.items():
            got = {t["id"] for t in SPEC["tasks"] if t["tier"] == tier}
            self.assertEqual(got, expected, tier)

    def test_budgets_follow_frozen_tiers(self):
        for t in SPEC["tasks"]:
            self.assertEqual(t["budget"], h.TIER_BUDGETS[t["tier"]], t["id"])

    def test_budget_totals_match_global_gate_formula(self):
        total = sum(Decimal(str(t["budget"]["max_cost_yuan"])) for t in SPEC["tasks"])
        self.assertEqual(total, Decimal("172"))
        cap = Decimal(SPEC["budget_global"]["max_cost_yuan_total"])
        self.assertEqual(cap, total * Decimal("1.1"))

    def test_every_task_has_acceptance_and_paths(self):
        for t in SPEC["tasks"]:
            self.assertTrue(t["acceptance"], t["id"])
            self.assertTrue(t["allowed_globs"], t["id"])
            self.assertIn(t["human"] in (True, False), (True,))

    def test_base_commit_frozen(self):
        self.assertEqual(SPEC["base_commit"], "3682f2cb73df974e9e336a624026c7da978cad8e")


class TestBudgetMath(unittest.TestCase):
    def test_billable_tokens_excludes_cache_reads(self):
        usage = {"inputTokens": 1000, "cacheReadTokens": 700, "outputTokens": 200,
                 "cacheWriteTokens": 50}
        self.assertEqual(h.billable_tokens(usage), 1000 - 700 + 200 + 50)

    def test_cost_is_tier_linear(self):
        task = {"budget": {"max_tokens": 100, "max_cost_yuan": 2}}
        self.assertEqual(h.cost_of(task, 50), Decimal("1.0000"))

    def test_budget_manager_trips_on_overflow(self):
        task = {"id": "T", "budget": {"max_tokens": 10, "max_cost_yuan": 1,
                                      "max_wall_ms": 1000, "max_attempts": 2}}
        bm = h.make_budget(task)
        bm.charge(tokens=8, cost_amount=0.8, wall_ms=100)
        with self.assertRaises(Exception):
            bm.charge(tokens=8, cost_amount=0.8, wall_ms=100)
        self.assertTrue(bm.tripped)

    def test_global_breaker_cap(self):
        self.assertEqual(Decimal(SPEC["budget_global"]["max_cost_yuan_total"]),
                         Decimal("189.20"))


class TestPathCompliance(unittest.TestCase):
    def test_glob_matching(self):
        rx = h.glob_to_re("scripts/tests/fixtures/qin_*.jsonl")
        self.assertTrue(rx.match("scripts/tests/fixtures/qin_a.jsonl"))
        self.assertFalse(rx.match("scripts/tests/fixtures/sub/qin_a.jsonl"))
        rx2 = h.glob_to_re("apps/client-web/src/components/**")
        self.assertTrue(rx2.match("apps/client-web/src/components/a/b.vue"))
        rx3 = h.glob_to_re("scripts/tests/fixtures/secrets_scan_*/**")
        self.assertTrue(rx3.match("scripts/tests/fixtures/secrets_scan_1/x/y.txt"))

    def test_check_paths_flags_outside(self):
        task = {"allowed_globs": ["scripts/a.py"]}
        files = {"modified_vs_head": ["scripts/a.py", "docs/other.md"], "untracked": []}
        self.assertEqual(h.check_paths(task, files), ["docs/other.md"])

    def test_s4_notes_exempt(self):
        task = {"allowed_globs": ["scripts/a.py"]}
        files = {"modified_vs_head": [], "untracked": [".s4/final.md"]}
        self.assertEqual(h.check_paths(task, files), [])


class TestJournal(unittest.TestCase):
    def test_chain_append_verify_and_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "j.jsonl"
            j = h.Journal(path)
            j.append("a", {"x": 1})
            j.append("b", {"y": 2})
            ok, n = h.Journal(path).verify()
            self.assertTrue(ok)
            self.assertEqual(n, 2)
            lines = path.read_text().splitlines()
            rec = json.loads(lines[1])
            rec["data"]["y"] = 3  # tamper
            path.write_text(json.dumps(rec) + "\n")
            ok, _ = h.Journal(path).verify()
            self.assertFalse(ok)


class TestQueue(unittest.TestCase):
    def test_queue_is_72_and_deterministic(self):
        q1 = h.build_queue(SPEC)
        q2 = h.build_queue(SPEC)
        self.assertEqual(len(q1), 72)
        self.assertEqual([r["run_id"] for r in q1], [r["run_id"] for r in q2])
        arms = {r["arm"] for r in q1}
        tasks = {r["task"] for r in q1}
        self.assertEqual(arms, {"A", "B", "C"})
        self.assertEqual(len(tasks), 24)
        for arm in "ABC":
            self.assertEqual(sum(1 for r in q1 if r["arm"] == arm), 24)


class TestPT01FixturePackage(unittest.TestCase):
    def test_fixtures_validate_against_real_checker(self):
        sys.path.insert(0, str(S4_DIR.parents[2] / "scripts"))
        from contract_draft_validation import assess_source_authority

        fixtures_path = S4_DIR / "inputs" / "PT-01" / "fixtures.jsonl"
        rows = [json.loads(l) for l in
                fixtures_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(len(rows), 15)
        checked = set()
        for fx in rows:
            got = assess_source_authority(fx["record"])["blockers"]
            exp = fx["expect"]
            if "blockers_exact" in exp:
                self.assertEqual(got, exp["blockers_exact"], fx["fixture_id"])
            else:
                for b in exp.get("blockers_contains", []):
                    self.assertIn(b, got, fx["fixture_id"])
                if exp.get("blockers_sorted_dedup"):
                    self.assertEqual(got, sorted(set(got)), fx["fixture_id"])
            checked.add(fx["fixture_id"])
        self.assertEqual(checked, {f"AUTH-{i:02d}" for i in range(1, 16)})


class TestZcodeJsonExtraction(unittest.TestCase):
    def test_extract_nested_usage_shape(self):
        sample = json.dumps({
            "sessionId": "sess_x",
            "usage": {"source": "provider", "modelRequestCount": 2,
                      "inputTokens": 100, "outputTokens": 10,
                      "cacheReadTokens": 60, "cacheWriteTokens": 0},
            "projection": {"totalTokenCount": 110},
        })
        obj = h.extract_json_object("noise before\n" + sample + "\nnoise after")
        self.assertIsNotNone(obj)
        self.assertEqual(obj["usage"]["inputTokens"], 100)

    def test_billable_from_nested(self):
        usage = {"inputTokens": 100, "outputTokens": 10, "cacheReadTokens": 60,
                 "cacheWriteTokens": 0}
        self.assertEqual(h.billable_tokens(usage), 50)


class TestMachineAcceptanceGates(unittest.TestCase):
    def test_pass_requires_successful_request_and_effective_target_change(self):
        base = {
            "path_violations": [], "acceptance_ok": True, "suites_ok": True,
            "budget_tripped": False,
        }
        self.assertEqual(h.machine_gate_failures(
            successful_model_requests=1, effective_changes=["scripts/a.py"], **base), [])
        self.assertIn("no_successful_model_request", h.machine_gate_failures(
            successful_model_requests=0, effective_changes=["scripts/a.py"], **base))
        self.assertIn("no_effective_target_changes", h.machine_gate_failures(
            successful_model_requests=1, effective_changes=[], **base))

    def test_usage_is_successful_only_with_exit_zero_and_complete_meter(self):
        good = {"ok": True, "timeout": False, "exit_code": 0, "usage": {
            "inputTokens": 100, "outputTokens": 10, "cacheReadTokens": 60,
            "cacheWriteTokens": 0, "modelRequestCount": 2}}
        self.assertTrue(h.usage_meter_is_known(good))
        self.assertEqual(h.successful_model_request_count(good), 2)
        self.assertEqual(h.successful_model_request_count({**good, "exit_code": 1}), 0)
        self.assertEqual(h.successful_model_request_count({**good, "usage": {"inputTokens": 100}}), 0)
        self.assertFalse(h.usage_meter_is_known({**good, "timeout": True, "exit_code": None, "usage": None}))


class TestMaterializedInputGate(unittest.TestCase):
    def test_unchanged_materialized_input_is_not_delivery_but_real_edit_is(self):
        injected = "apps/client-web/tests/contract-schema.test.mjs"
        target = "scripts/contract_draft_validation.py"
        task = {"allowed_globs": [injected, target]}
        with tempfile.TemporaryDirectory() as td:
            wt = Path(td)
            mat = wt / ".s4" / "materialized.json"
            mat.parent.mkdir(parents=True)
            injected_path = wt / injected
            injected_path.parent.mkdir(parents=True)
            injected_path.write_text("seed input\n", encoding="utf-8")
            hashes = {injected: h.sha256_hex(injected_path.read_bytes())}
            mat.write_text(json.dumps({"paths": [injected], "sha256": hashes}), encoding="utf-8")
            target_path = wt / target
            target_path.parent.mkdir(parents=True)
            target_path.write_text("real implementation\n", encoding="utf-8")
            files = {"modified_vs_head": [injected, target], "untracked": [], "commits_since_base": 0}
            manifest = h.load_materialized_manifest(wt)
            input_only = {"modified_vs_head": [injected], "untracked": [], "commits_since_base": 0}
            self.assertEqual(h.effective_target_changes(task, input_only, wt, manifest), [])
            self.assertIn("no_effective_target_changes", h.machine_gate_failures(
                successful_model_requests=1, effective_changes=[], path_violations=[],
                acceptance_ok=True, suites_ok=True))
            self.assertEqual(h.effective_target_changes(task, files, wt, manifest), [target])
            self.assertEqual(h.check_paths(task, files, wt, manifest), [])
            injected_path.write_text("agent changed the injected input\n", encoding="utf-8")
            self.assertEqual(h.effective_target_changes(task, files, wt, manifest), [injected, target])
            self.assertEqual(h.check_paths({"allowed_globs": [target]}, files, wt, manifest), [injected])
            injected_path.write_bytes(b"")
            self.assertEqual(h.effective_target_changes(task, files, wt, manifest), [injected, target])

    def test_empty_untracked_file_is_not_an_effective_delivery(self):
        with tempfile.TemporaryDirectory() as td:
            wt = Path(td)
            (wt / ".s4").mkdir()
            (wt / ".s4" / "materialized.json").write_text(
                json.dumps({"paths": [], "sha256": {}}), encoding="utf-8")
            empty = wt / "scripts" / "new_validator.py"
            empty.parent.mkdir(parents=True)
            empty.write_bytes(b"")
            files = {"modified_vs_head": [], "untracked": ["scripts/new_validator.py"],
                     "commits_since_base": 0}
            self.assertEqual(h.effective_target_changes(
                {"allowed_globs": ["scripts/new_validator.py"]}, files, wt, {}), [])


class TestGlobalCostGate(unittest.TestCase):
    def test_run_recovery_and_request_ledger_are_not_double_counted(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            run_dir = state_dir / "runs" / "old-run"
            run_dir.mkdir(parents=True)
            (run_dir / "run.json").write_text(json.dumps({
                "run_id": "old-run", "budget_used": {"cost_amount": "0"},
                "usage_attempted": {"cost_yuan": "2.5000"}}), encoding="utf-8")
            (run_dir / "usage-recovered.json").write_text(json.dumps({
                "cost_yuan_attempted": "3.0000"}), encoding="utf-8")
            journal = h.Journal(state_dir / "journal.jsonl")
            journal.append("request_usage", {"request_id": "old-run:attempt-1:stage-0",
                                               "run_id": "old-run", "usage_known": True,
                                               "cost_yuan": "2.5000"})
            self.assertEqual(h.observed_global_cost(state_dir, journal.path), Decimal("3.0000"))

    def test_reservation_uses_shared_headroom_and_settles_to_observed_cost(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            journal = h.Journal(state_dir / "journal.jsonl")
            h.reserve_global_cost(state_dir, "10", "r1:attempt-1:stage-0", "r1", "6", journal.path)
            with self.assertRaises(h.GlobalBudgetError):
                h.reserve_global_cost(state_dir, "10", "r2:attempt-1:stage-0", "r2", "5", journal.path)
            journal.append("request_usage", {"request_id": "r1:attempt-1:stage-0",
                                               "run_id": "r1", "usage_known": True,
                                               "cost_yuan": "4.0000"})
            snapshot = h.global_budget_snapshot(state_dir, "10", journal.path)
            self.assertEqual(snapshot["spent_cost_yuan"], "4.0000")
            self.assertEqual(snapshot["reserved_cost_yuan"], "0")
            h.reserve_global_cost(state_dir, "10", "r2:attempt-1:stage-0", "r2", "5", journal.path)
            snapshot = h.global_budget_snapshot(state_dir, "10", journal.path)
            self.assertEqual(snapshot["available_cost_yuan"], "1.0000")

    def test_concurrent_reservations_cannot_overbook_global_cap(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            journal = h.Journal(state_dir / "journal.jsonl")
            def reserve_one(n):
                try:
                    h.reserve_global_cost(state_dir, "10", f"r{n}:attempt-1:stage-0",
                                          f"r{n}", "6", journal.path)
                    return "reserved"
                except h.GlobalBudgetError:
                    return "blocked"
            with ThreadPoolExecutor(max_workers=2) as pool:
                outcomes = list(pool.map(reserve_one, (1, 2)))
            self.assertEqual(outcomes.count("reserved"), 1)
            snapshot = h.global_budget_snapshot(state_dir, "10", journal.path)
            self.assertEqual(snapshot["reserved_cost_yuan"], "6")

    def test_read_only_snapshot_does_not_persist_a_trip(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            run_dir = state_dir / "runs" / "recovered-run"
            run_dir.mkdir(parents=True)
            (run_dir / "usage-recovered.json").write_text(json.dumps({
                "cost_yuan_attempted": "11.0000"}), encoding="utf-8")
            snapshot = h.global_budget_snapshot(state_dir, "10", persist=False)
            self.assertTrue(snapshot["tripped"])
            self.assertFalse((state_dir / "global-budget.json").exists())

    def test_unknown_usage_latches_breaker_and_retains_reservation(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            journal = h.Journal(state_dir / "journal.jsonl")
            h.reserve_global_cost(state_dir, "10", "r1:attempt-1:stage-0", "r1", "3", journal.path)
            journal.append("request_usage", {"request_id": "r1:attempt-1:stage-0",
                                               "run_id": "r1", "usage_known": False,
                                               "cost_yuan": None})
            snapshot = h.global_budget_snapshot(state_dir, "10", journal.path)
            self.assertTrue(snapshot["tripped"])
            self.assertEqual(snapshot["reserved_cost_yuan"], "3")
            with self.assertRaises(h.GlobalBudgetError):
                h.reserve_global_cost(state_dir, "10", "r2:attempt-1:stage-0", "r2", "1", journal.path)

    def test_dead_unresolved_reservation_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            ledger = {"schema_version": 1, "cap_yuan": "10", "tripped": False,
                      "trip_reason": None, "reservations": {
                          "r1:attempt-1:stage-0": {"request_id": "r1:attempt-1:stage-0",
                          "run_id": "r1", "reserved_cost_yuan": "3", "pid": 99999999,
                          "created_at": "2026-10-29T00:00:00Z"}}}
            (state_dir / "global-budget.json").write_text(json.dumps(ledger), encoding="utf-8")
            snapshot = h.global_budget_snapshot(state_dir, "10")
            self.assertTrue(snapshot["tripped"])
            self.assertEqual(snapshot["trip_reason"], "unresolved_request_reservation")

    def test_recovered_cost_over_cap_trips_before_next_dispatch(self):
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            run_dir = state_dir / "runs" / "recovered-run"
            run_dir.mkdir(parents=True)
            (run_dir / "usage-recovered.json").write_text(json.dumps({
                "cost_yuan_attempted": "11.0000"}), encoding="utf-8")
            snapshot = h.global_budget_snapshot(state_dir, "10")
            self.assertEqual(snapshot["spent_cost_yuan"], "11.0000")
            self.assertTrue(snapshot["tripped"])

    def test_rejected_task_budget_charge_does_not_erase_request_cost(self):
        task = {"id": "T", "brief": "offline test", "allowed_globs": ["scripts/a.py"],
                "budget": {"max_tokens": 10, "max_cost_yuan": 1,
                           "max_wall_ms": 1000, "max_attempts": 1}}
        dispatch = {"ok": True, "timeout": False, "exit_code": 0, "wall_ms": 10,
                    "result": "done", "usage": {"inputTokens": 20, "outputTokens": 0,
                    "cacheReadTokens": 0, "cacheWriteTokens": 0, "modelRequestCount": 1}}
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            journal = h.Journal(state_dir / "journal.jsonl")
            version = h.capture_harness_version()
            with mock.patch.object(h, "dispatch_zcode", return_value=dispatch):
                result = h.dispatch_arm("A", task, state_dir, h.make_budget(task), journal,
                                        "r1", 1, version, Decimal("1.5"), state_dir)
            self.assertEqual(result["stopped"], "global_budget_exhausted")
            self.assertEqual(h.observed_global_cost(state_dir, journal.path), Decimal("2.0000"))
            snapshot = h.global_budget_snapshot(state_dir, Decimal("1.5"), journal.path)
            self.assertTrue(snapshot["tripped"])


class TestRunGlobalPreflight(unittest.TestCase):
    def test_run_defers_before_baseline_when_max_reservation_does_not_fit(self):
        task = {"id": "T", "brief": "offline test", "allowed_globs": ["scripts/a.py"],
                "baseline_suites": [], "human": False,
                "budget": {"max_tokens": 100, "max_cost_yuan": 10,
                           "max_wall_ms": 1000, "max_attempts": 1}}
        spec = {"base_commit": "0" * 40, "tasks": [task]}
        state = {"baselines": {}, "global_cost": {"cost": 0.0}}
        run = {"run_id": "deferred-run", "task": "T", "arm": "A"}
        snapshot = {"tripped": False, "trip_reason": None, "spent_cost_yuan": "7",
                    "reserved_cost_yuan": "2", "available_cost_yuan": "5",
                    "active_reservations": 1, "cap_yuan": "14"}
        version = {"schema_version": 1, "git_commit": "0" * 40,
                   "harness_sha256": "1" * 64, "spec_sha256": "2" * 64,
                   "budget_manager_sha256": "3" * 64,
                   "python_version": "3.12", "python_executable": "/python", "dirty_paths": []}
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            journal = h.Journal(state_dir / "journal.jsonl")
            with mock.patch.object(h, "STATE_DIR", state_dir), \
                 mock.patch.object(h, "global_budget_snapshot", return_value=snapshot), \
                 mock.patch.object(h, "measure_baselines") as measure:
                record = h.execute_run(run, spec, {"T": task}, state, journal,
                                       state["global_cost"], version, Decimal("14"))
            self.assertEqual(record["status"], "deferred_global_budget")
            self.assertEqual(record["fail_reason"], "insufficient_global_headroom")
            self.assertEqual(record["attempts"], [])
            self.assertFalse((state_dir / "runs" / "deferred-run" / "run.json").exists())
            measure.assert_not_called()
            ok, count = journal.verify()
            self.assertTrue(ok)
            self.assertEqual(count, 1)


class TestDeferredQueueHandling(unittest.TestCase):
    def test_cmd_run_requeues_a_deferred_run(self):
        args = type("Args", (), {"run_id": None})()
        run = {"run_id": "r-deferred", "task": "PT-01", "arm": "A"}
        version = {"schema_version": 1, "git_commit": "0" * 40,
                   "harness_sha256": "1" * 64, "spec_sha256": "2" * 64,
                   "budget_manager_sha256": "3" * 64,
                   "python_version": "3.12", "python_executable": "/python", "dirty_paths": []}
        state = {"experiment_started_at": h.utcnow(), "global_cost": {"cost": 0.0}}
        journal = mock.Mock()
        journal.path = Path("/tmp/s4-test-journal.jsonl")
        snapshot = {"tripped": False, "trip_reason": None, "spent_cost_yuan": "1",
                    "reserved_cost_yuan": "0", "available_cost_yuan": "100",
                    "active_reservations": 0, "cap_yuan": "189.20"}
        deferred = {"status": "deferred_global_budget", "fail_reason": "insufficient_global_headroom"}
        with mock.patch.object(h, "capture_harness_version", return_value=version), \
             mock.patch.object(h, "load_or_init", return_value=state), \
             mock.patch.object(h, "Journal", return_value=journal), \
             mock.patch.object(h, "global_budget_snapshot", return_value=snapshot), \
             mock.patch.object(h, "claim_next_run", return_value=run), \
             mock.patch.object(h, "execute_run", return_value=deferred), \
             mock.patch.object(h, "save_state"), \
             mock.patch.object(h, "complete_run") as complete:
            h.cmd_run(args)
        complete.assert_called_once_with("r-deferred", "queued")


class TestHarnessVersion(unittest.TestCase):
    def test_version_records_commit_and_source_hashes(self):
        version = h.capture_harness_version()
        self.assertRegex(version["git_commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(version["harness_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(version["spec_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(version["budget_manager_sha256"], r"^[0-9a-f]{64}$")

    def test_version_lookup_failure_is_fail_closed_before_state_initialization(self):
        args = type("Args", (), {"run_id": None})()
        with mock.patch.object(h, "capture_harness_version", side_effect=RuntimeError("no git")), \
             mock.patch.object(h, "load_or_init") as load_state:
            with self.assertRaises(SystemExit):
                h.cmd_run(args)
            load_state.assert_not_called()

    def test_version_drift_blocks_dispatch_before_model_call(self):
        task = {"id": "T", "brief": "offline test", "allowed_globs": ["scripts/a.py"],
                "budget": {"max_tokens": 100, "max_cost_yuan": 1,
                           "max_wall_ms": 1000, "max_attempts": 1}}
        version = h.capture_harness_version()
        changed = {**version, "harness_sha256": "0" * 64}
        with tempfile.TemporaryDirectory() as td:
            state_dir = Path(td)
            journal = h.Journal(state_dir / "journal.jsonl")
            with mock.patch.object(h, "capture_harness_version", return_value=changed), \
                 mock.patch.object(h, "dispatch_zcode") as dispatch:
                result = h.dispatch_arm("A", task, state_dir, h.make_budget(task), journal,
                                        "r1", 1, version, Decimal("10"), state_dir)
            self.assertEqual(result["stopped"], "harness_version_changed")
            dispatch.assert_not_called()

    def test_version_lookup_subprocess_failure_raises(self):
        with mock.patch.object(h.subprocess, "run",
                              side_effect=subprocess.CalledProcessError(1, ["git"])):
            with self.assertRaises(RuntimeError):
                h.capture_harness_version()


if __name__ == "__main__":
    unittest.main()
