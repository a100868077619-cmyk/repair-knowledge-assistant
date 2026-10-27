#!/usr/bin/env python
"""Unit tests for the S4 shadow-pilot harness (spec integrity, budget math,
path compliance, journal chain, queue determinism, PT-01 fixture package)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
