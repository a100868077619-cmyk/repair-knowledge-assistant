"""S2-P3 Budget Manager tests (§C-01 Task.budget, roadmap §8).

Coverage: four-factor validation per the frozen §C-01 schema, all-or-nothing
deduction, deterministic exhaustion subcodes, the circuit breaker (trip on
any exhaustion; BUDGET_TRIPPED afterwards — no unbounded retries for
completion rate), and authority-gated extension with the §2.2 lead ±20%
squad cap.
"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "fleet_control"))
from fleet_control.budget_manager import BudgetError, BudgetManager  # noqa: E402
from fleet_control.policy_engine import POLICY_VERSION  # noqa: E402

TASK_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c10"
AT = "2026-10-26T00:00:00Z"

BUDGET = {
    "max_tokens": 10_000,
    "max_cost": {"amount": 5.0, "currency": "USD"},
    "max_wall_ms": 60_000,
    "max_attempts": 3,
}


def fixed_clock():
    return datetime(2026, 10, 26, tzinfo=timezone.utc)


def allow_decision(subject="human"):
    """A PolicyEngine-shaped allow decision for budget.adjust."""
    return {
        "decision": "allow",
        "code": None,
        "policy_version": POLICY_VERSION,
        "detail": {
            "subject_resolved": subject,
            "resource": "budget",
            "operation": "adjust",
            "decision": "allow",
            "code": None,
        },
    }


class ValidationTest(unittest.TestCase):
    def test_valid_budget_accepted(self):
        manager = BudgetManager(BUDGET, task_id=TASK_ID)
        self.assertFalse(manager.tripped)
        self.assertEqual(manager.status()["remaining"]["attempts"], 3)

    def test_each_schema_violation_rejected(self):
        cases = [
            {},
            {**BUDGET, "extra": 1},
            {k: v for k, v in BUDGET.items() if k != "max_wall_ms"},
            {**BUDGET, "max_tokens": 0},
            {**BUDGET, "max_tokens": "10000"},
            {**BUDGET, "max_wall_ms": 999},
            {**BUDGET, "max_attempts": 0},
            {**BUDGET, "max_attempts": 11},
            {**BUDGET, "max_cost": {"amount": 5.0}},
            {**BUDGET, "max_cost": {"amount": 5.0, "currency": "US"}},
            {**BUDGET, "max_cost": {"amount": 5.0, "currency": "USD", "extra": 1}},
            {**BUDGET, "max_cost": {"amount": float("nan"), "currency": "USD"}},
            {**BUDGET, "max_cost": {"amount": "abc", "currency": "USD"}},
        ]
        for budget in cases:
            with self.assertRaises(BudgetError) as raised:
                BudgetManager(budget, task_id=TASK_ID)
            self.assertEqual(raised.exception.code, "BUDGET_INVALID")


class ChargeTest(unittest.TestCase):
    def setUp(self):
        self.manager = BudgetManager(BUDGET, task_id=TASK_ID)

    def test_charges_accumulate_across_all_factors(self):
        self.manager.charge(tokens=4_000, cost_amount=1.25, wall_ms=10_000, at=AT)
        self.manager.begin_attempt(at=AT)
        status = self.manager.status()
        self.assertEqual(status["used"]["tokens"], 4_000)
        self.assertEqual(status["used"]["cost_amount"], "1.25")
        self.assertEqual(status["used"]["wall_ms"], 10_000)
        self.assertEqual(status["used"]["attempts"], 1)

    def test_exact_limit_reaches_boundary_without_tripping(self):
        self.manager.charge(tokens=10_000, cost_amount=5.0, wall_ms=60_000, at=AT)
        status = self.manager.status()
        self.assertFalse(status["tripped"])
        self.assertEqual(sorted(status["at_limit"]), ["cost", "tokens", "wall_ms"])

    def test_charge_overflow_is_all_or_nothing(self):
        self.manager.charge(tokens=4_000, cost_amount=1.0, wall_ms=10_000, at=AT)
        with self.assertRaises(BudgetError) as raised:
            self.manager.charge(tokens=2_000, cost_amount=1.0, wall_ms=999_999, at=AT)
        self.assertEqual(raised.exception.code, "BUDGET_EXHAUSTED")
        self.assertEqual(raised.exception.subcode, "WALL_MS")
        status = self.manager.status()
        self.assertEqual(status["used"]["tokens"], 4_000)
        self.assertEqual(status["used"]["cost_amount"], "1.0")
        self.assertEqual(status["used"]["wall_ms"], 10_000)
        self.assertTrue(status["tripped"])

    def test_exhaustion_subcodes_are_deterministic_per_factor(self):
        with self.assertRaises(BudgetError) as tokens_error:
            self.manager.charge(tokens=10_001, at=AT)
        self.assertEqual(tokens_error.exception.subcode, "TOKENS")

        cost_manager = BudgetManager(
            {**BUDGET, "max_tokens": 10**9}, task_id=TASK_ID
        )
        with self.assertRaises(BudgetError) as cost_error:
            cost_manager.charge(cost_amount="5.01", at=AT)
        self.assertEqual(cost_error.exception.subcode, "COST")

        attempts_manager = BudgetManager(BUDGET, task_id=TASK_ID)
        for _ in range(3):
            attempts_manager.begin_attempt(at=AT)
        with self.assertRaises(BudgetError) as attempts_error:
            attempts_manager.begin_attempt(at=AT)
        self.assertEqual(attempts_error.exception.subcode, "ATTEMPTS")

    def test_invalid_charge_inputs_rejected_without_state_change(self):
        for kwargs in (
            {"tokens": -1},
            {"tokens": 1.5},
            {"wall_ms": -5},
            {"cost_amount": -0.01},
            {"cost_amount": float("inf")},
        ):
            with self.assertRaises(BudgetError) as raised:
                self.manager.charge(at=AT, **kwargs)
            self.assertEqual(raised.exception.code, "BUDGET_INVALID")
        self.assertEqual(self.manager.status()["used"]["tokens"], 0)
        self.assertFalse(self.manager.tripped)


class CircuitBreakerTest(unittest.TestCase):
    def test_trip_blocks_all_further_spending(self):
        manager = BudgetManager(BUDGET, task_id=TASK_ID)
        manager.begin_attempt(at=AT)
        with self.assertRaises(BudgetError):
            manager.charge(tokens=999_999, at=AT)
        self.assertTrue(manager.tripped)
        with self.assertRaises(BudgetError) as tripped_error:
            manager.charge(tokens=1, at=AT)
        self.assertEqual(tripped_error.exception.code, "BUDGET_TRIPPED")
        with self.assertRaises(BudgetError) as tripped_attempt:
            manager.begin_attempt(at=AT)
        self.assertEqual(tripped_attempt.exception.code, "BUDGET_TRIPPED")
        actions = [entry["action"] for entry in manager.ledger()]
        self.assertIn("trip", actions)
        self.assertEqual(actions[-1], "reject")

    def test_attempts_exhaustion_trips_breaker(self):
        manager = BudgetManager({**BUDGET, "max_attempts": 2}, task_id=TASK_ID)
        manager.begin_attempt(at=AT)
        manager.begin_attempt(at=AT)
        with self.assertRaises(BudgetError) as raised:
            manager.begin_attempt(at=AT)
        self.assertEqual(raised.exception.subcode, "ATTEMPTS")
        self.assertTrue(manager.tripped)

    def test_rejections_are_recorded_in_the_ledger(self):
        manager = BudgetManager(BUDGET, task_id=TASK_ID)
        with self.assertRaises(BudgetError):
            manager.charge(tokens=999_999, at=AT)
        rejects = [e for e in manager.ledger() if e["action"] == "reject"]
        self.assertEqual(len(rejects), 1)
        self.assertEqual(rejects[0]["detail"]["code"], "BUDGET_EXHAUSTED")
        self.assertEqual(rejects[0]["detail"]["subcode"], "TOKENS")


class ExtensionTest(unittest.TestCase):
    def test_extension_requires_allow_decision(self):
        manager = BudgetManager(BUDGET, task_id=TASK_ID)
        new_budget = {**BUDGET, "max_tokens": 20_000}
        with self.assertRaises(BudgetError) as missing:
            manager.extend(new_budget, authority={}, actor="human")
        self.assertEqual(missing.exception.code, "BUDGET_AUTHORITY_REQUIRED")
        with self.assertRaises(BudgetError) as denied:
            manager.extend(
                new_budget,
                authority={**allow_decision(), "decision": "deny", "code": "PERM_ROLE"},
                actor="human",
            )
        self.assertEqual(denied.exception.code, "BUDGET_AUTHORITY_REQUIRED")
        with self.assertRaises(BudgetError) as wrong_op:
            manager.extend(
                new_budget,
                authority={
                    **allow_decision(),
                    "detail": {**allow_decision()["detail"], "operation": "read"},
                },
                actor="human",
            )
        self.assertEqual(wrong_op.exception.code, "BUDGET_AUTHORITY_REQUIRED")
        with self.assertRaises(BudgetError) as stale:
            manager.extend(
                new_budget,
                authority={**allow_decision(), "policy_version": "fleet.policy.v0.1"},
                actor="human",
            )
        self.assertEqual(stale.exception.code, "BUDGET_AUTHORITY_REQUIRED")
        self.assertFalse(manager.tripped)

    def test_authority_subject_must_be_the_extending_actor(self):
        manager = BudgetManager(BUDGET, task_id=TASK_ID)
        with self.assertRaises(BudgetError) as raised:
            manager.extend({**BUDGET, "max_tokens": 20_000}, authority=allow_decision("human"), actor="worker")
        self.assertEqual(raised.exception.code, "BUDGET_AUTHORITY_REQUIRED")
        # A worker/lead/judge/platform_service decision cannot authorize at all.
        with self.assertRaises(BudgetError) as agent:
            manager.extend({**BUDGET, "max_tokens": 20_000}, authority=allow_decision("judge"), actor="judge")
        self.assertEqual(agent.exception.code, "BUDGET_AUTHORITY_REQUIRED")

    def test_human_extension_applies_and_clears_trip(self):
        manager = BudgetManager(BUDGET, task_id=TASK_ID)
        with self.assertRaises(BudgetError):
            manager.charge(tokens=999_999, at=AT)
        self.assertTrue(manager.tripped)
        status = manager.extend(
            {**BUDGET, "max_tokens": 20_000, "max_cost": {"amount": 10.0, "currency": "USD"}},
            authority=allow_decision("human"),
            actor="human",
            at=AT,
        )
        self.assertFalse(status["tripped"])
        self.assertEqual(status["budget"]["max_tokens"], 20_000)
        manager.charge(tokens=15_000, at=AT)
        self.assertEqual(manager.status()["used"]["tokens"], 15_000)
        extends = [e for e in manager.ledger() if e["action"] == "extend"]
        self.assertEqual(len(extends), 1)
        self.assertEqual(extends[0]["detail"]["actor"], "human")

    def test_lead_extension_capped_at_twenty_percent(self):
        manager = BudgetManager(BUDGET, task_id=TASK_ID)
        with self.assertRaises(BudgetError) as over:
            manager.extend(
                {**BUDGET, "max_tokens": 12_001},  # +20.01%
                authority=allow_decision("lead"),
                actor="lead",
                at=AT,
            )
        self.assertEqual(over.exception.code, "BUDGET_AUTHORITY_REQUIRED")
        status = manager.extend(
            {**BUDGET, "max_tokens": 12_000, "max_cost": {"amount": 6.0, "currency": "USD"}},  # exactly +20%
            authority=allow_decision("lead"),
            actor="lead",
            at=AT,
        )
        self.assertEqual(status["budget"]["max_tokens"], 12_000)
        self.assertEqual(status["budget"]["max_cost"]["amount"], "6.0")

    def test_currency_change_rejected_even_for_humans(self):
        manager = BudgetManager(BUDGET, task_id=TASK_ID)
        with self.assertRaises(BudgetError) as raised:
            manager.extend(
                {**BUDGET, "max_cost": {"amount": 10.0, "currency": "CNY"}},
                authority=allow_decision("human"),
                actor="human",
                at=AT,
            )
        self.assertEqual(raised.exception.code, "BUDGET_INVALID")
        self.assertFalse(manager.tripped)


if __name__ == "__main__":
    unittest.main()
