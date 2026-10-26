"""S2-P3 Policy Engine tests (contract v1.0.0 §C-03 / §C-14, architecture §2.2).

Coverage map to the S2-P3 DoD:
- full canonical-matrix judgment table (every subject × resource operation
  cell of architecture §2.2, transcribed) with an audit assertion per row;
- deny > allow > default precedence and the five rejection codes
  PERM_ROLE / PERM_RESOURCE / PERM_ENV / PERM_EXPIRED / PERM_CONDITION;
- full-decision audit: every allow/deny appends exactly one append-only
  record (§C-03 全判定审计);
- STORE/POLICY unavailable fail-closed (§C-14, N12) — no allow verdict can
  exist while either dependency is unusable;
- N11 FastLane/BreakGlass judgment paths (S3 design §2.16 (c)(d) pure
  functions): expired timebox, missing reason, self-review, predicate
  bypass → reject + alert + audit.

N16 legs (a)/(b) (merge-queue REJECT_NOT_QUEUED and server-side refusal)
belong to the merge-controller scope, not the policy engine.
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "fleet_control"))
from fleet_control.policy_engine import (  # noqa: E402
    POLICY_VERSION,
    PolicyEngine,
    PolicyUnavailableError,
)

T0 = datetime(2026, 10, 26, 0, 0, 0, tzinfo=timezone.utc)
AT = "2026-10-26T00:00:00Z"
TRACE_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01"
VALID_BG = {
    "enabled": True,
    "started_at": "2026-10-25T23:30:00Z",
    "ends_at": "2026-10-26T03:30:00Z",  # exactly 4h
    "reason": "P0 incident hotfix",
    "self_review": False,
}
EXPIRED_BG = {
    "enabled": True,
    "started_at": "2026-10-25T18:00:00Z",
    "ends_at": "2026-10-25T22:00:00Z",  # ended before the fixed clock
    "reason": "P0 incident hotfix",
    "self_review": False,
}


def fixed_clock():
    return T0


class EngineCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "policy.db"
        self.engine = PolicyEngine(
            self.db,
            proxy_allowlist=("proxy.internal", "mirror.internal"),
            model_egress_enabled=False,
            now_fn=fixed_clock,
        )
        self.engine.install_policy([], actor="test-operator", at=AT)

    def tearDown(self):
        self.temp.cleanup()

    def judge(self, subject, resource, operation, context=None, **kwargs):
        return self.engine.evaluate(subject, resource, operation, context, at=AT, **kwargs)

    def raw(self):
        connection = sqlite3.connect(self.db)
        connection.row_factory = sqlite3.Row
        return connection


# Expected verdicts for every canonical §2.2 cell this engine exposes as an
# operation. Rows: (subject, resource, operation, context, decision, code).
# FastLane rows use subject "human" with lane="fastlane".
MATRIX_TABLE = [
    # ── worktree write (own-worktree scope; L/J/P: —) ────────────────────
    ("worker", "worktree", "write", {"own_worktree": True}, "allow", None),
    ("worker", "worktree", "write", {}, "deny", "PERM_RESOURCE"),
    ("lead", "worktree", "write", {}, "deny", "PERM_ROLE"),
    ("judge", "worktree", "write", {}, "deny", "PERM_ROLE"),
    ("platform_service", "worktree", "write", {}, "deny", "PERM_ROLE"),
    ("human", "worktree", "write", {"own_worktree": True}, "allow", None),
    ("human", "worktree", "write", {"own_worktree": True, "lane": "fastlane"}, "allow", None),
    ("breakglass", "worktree", "write", {"own_worktree": True, "bg": VALID_BG}, "allow", None),
    # ── trunk write (N1: mainline single writer) ─────────────────────────
    ("worker", "trunk", "write", {}, "deny", "PERM_ROLE"),
    ("lead", "trunk", "write", {}, "deny", "PERM_ROLE"),
    ("judge", "trunk", "write", {}, "deny", "PERM_ROLE"),
    ("human", "trunk", "write", {}, "deny", "PERM_ROLE"),
    ("human", "trunk", "write", {"lane": "fastlane"}, "deny", "PERM_ROLE"),
    ("platform_service", "trunk", "write", {"purpose": "merge_queue"}, "allow", None),
    ("platform_service", "trunk", "write", {"purpose": "other"}, "deny", "PERM_RESOURCE"),
    ("breakglass", "trunk", "write", {"bg": VALID_BG}, "allow", None),
    ("breakglass", "trunk", "write", {"bg": EXPIRED_BG}, "deny", "PERM_EXPIRED"),
    # ── network egress ───────────────────────────────────────────────────
    ("worker", "network", "egress", {"egress_target": "proxy.internal"}, "allow", None),
    ("worker", "network", "egress", {"egress_target": "evil.example"}, "deny", "PERM_ENV"),
    ("worker", "network", "egress", {}, "deny", "PERM_ENV"),
    ("lead", "network", "egress", {"egress_target": "mirror.internal"}, "allow", None),
    ("lead", "network", "egress", {"egress_target": "evil.example"}, "deny", "PERM_ENV"),
    ("judge", "network", "egress", {}, "deny", "PERM_ENV"),  # DEC-002: model egress structurally off
    ("platform_service", "network", "egress", {"job_authorized": True}, "allow", None),
    ("platform_service", "network", "egress", {}, "deny", "PERM_RESOURCE"),
    ("human", "network", "egress", {}, "allow", None),
    ("human", "network", "egress", {"lane": "fastlane"}, "allow", None),
    ("breakglass", "network", "egress", {"bg": VALID_BG}, "allow", None),
    # ── credential direct access (workers go through the Broker, C-05) ───
    ("worker", "credential", "access_direct", {}, "deny", "PERM_ROLE"),
    ("lead", "credential", "access_direct", {}, "deny", "PERM_ROLE"),
    ("judge", "credential", "access_direct", {}, "deny", "PERM_ROLE"),
    ("platform_service", "credential", "access_direct", {"job_authorized": True}, "allow", None),
    ("platform_service", "credential", "access_direct", {}, "deny", "PERM_RESOURCE"),
    ("human", "credential", "access_direct", {}, "allow", None),
    ("human", "credential", "access_direct", {"lane": "fastlane"}, "allow", None),
    ("breakglass", "credential", "access_direct", {"bg": VALID_BG}, "allow", None),
    # ── budget ───────────────────────────────────────────────────────────
    ("worker", "budget", "adjust", {}, "deny", "PERM_ROLE"),
    ("worker", "budget", "request_adjustment", {}, "allow", None),
    ("lead", "budget", "adjust", {"squad_member": True, "budget_delta_pct": 10}, "allow", None),
    ("lead", "budget", "adjust", {"squad_member": True, "budget_delta_pct": 25}, "deny", "PERM_RESOURCE"),
    ("lead", "budget", "adjust", {"squad_member": True}, "deny", "PERM_RESOURCE"),
    ("lead", "budget", "adjust", {"budget_delta_pct": 10}, "deny", "PERM_RESOURCE"),
    ("lead", "budget", "request_adjustment", {}, "deny", "PERM_ROLE"),
    ("judge", "budget", "adjust", {}, "deny", "PERM_ROLE"),
    ("judge", "budget", "request_adjustment", {}, "deny", "PERM_ROLE"),
    ("platform_service", "budget", "adjust", {}, "deny", "PERM_ROLE"),
    ("human", "budget", "adjust", {}, "allow", None),
    ("human", "budget", "adjust", {"lane": "fastlane"}, "allow", None),
    ("human", "budget", "request_adjustment", {}, "deny", "PERM_ROLE"),
    ("breakglass", "budget", "adjust", {"bg": VALID_BG}, "allow", None),
    # ── task_state ───────────────────────────────────────────────────────
    ("worker", "task_state", "transition", {}, "deny", "PERM_ROLE"),
    ("worker", "task_state", "submit_transition_request", {}, "allow", None),
    ("lead", "task_state", "transition", {}, "deny", "PERM_ROLE"),
    ("lead", "task_state", "reorder_squad_queue", {"squad_member": True}, "allow", None),
    ("lead", "task_state", "reorder_squad_queue", {}, "deny", "PERM_RESOURCE"),
    ("judge", "task_state", "transition", {}, "deny", "PERM_ROLE"),
    ("judge", "task_state", "submit_review_conclusion", {}, "allow", None),
    ("judge", "task_state", "submit_transition_request", {}, "deny", "PERM_ROLE"),
    ("platform_service", "task_state", "transition", {"freeze_policy_allows": True}, "allow", None),
    ("platform_service", "task_state", "transition", {}, "deny", "PERM_ENV"),
    ("human", "task_state", "transition", {}, "allow", None),
    ("human", "task_state", "transition", {"lane": "fastlane"}, "allow", None),
    ("breakglass", "task_state", "transition", {"bg": VALID_BG}, "allow", None),
    # ── merge_approval ───────────────────────────────────────────────────
    ("worker", "merge_approval", "approve", {}, "deny", "PERM_ROLE"),
    ("lead", "merge_approval", "approve", {}, "deny", "PERM_ROLE"),
    ("lead", "merge_approval", "suggest", {}, "allow", None),
    ("judge", "merge_approval", "approve", {}, "deny", "PERM_ROLE"),
    ("judge", "merge_approval", "suggest", {}, "allow", None),
    ("platform_service", "merge_approval", "approve", {}, "deny", "PERM_ROLE"),
    ("platform_service", "merge_approval", "execute_frozen_policy",
     {"freeze_policy_allows": True}, "allow", None),
    ("platform_service", "merge_approval", "execute_frozen_policy", {}, "deny", "PERM_ENV"),
    ("human", "merge_approval", "approve", {"self_approval": False}, "allow", None),
    ("human", "merge_approval", "approve", {"self_approval": True}, "deny", "PERM_CONDITION"),
    ("human", "merge_approval", "approve", {"lane": "fastlane", "self_approval": False}, "allow", None),
    ("breakglass", "merge_approval", "approve", {"bg": VALID_BG, "self_approval": False}, "allow", None),
    # ── data_downgrade approve (data-responsibility role only, §C-03) ────
    ("worker", "data_downgrade", "approve", {"data_responsibility_role": True}, "deny", "PERM_ROLE"),
    ("lead", "data_downgrade", "approve", {"data_responsibility_role": True}, "deny", "PERM_ROLE"),
    ("judge", "data_downgrade", "approve", {"data_responsibility_role": True}, "deny", "PERM_ROLE"),
    ("platform_service", "data_downgrade", "approve", {"data_responsibility_role": True}, "deny", "PERM_ROLE"),
    ("human", "data_downgrade", "approve", {"data_responsibility_role": True}, "allow", None),
    ("human", "data_downgrade", "approve", {}, "deny", "PERM_ROLE"),
    ("human", "data_downgrade", "approve", {"data_responsibility_role": True, "lane": "fastlane"}, "allow", None),
    ("breakglass", "data_downgrade", "approve", {"data_responsibility_role": True, "bg": VALID_BG}, "allow", None),
    # ── policy_admin ─────────────────────────────────────────────────────
    ("worker", "policy_admin", "modify", {}, "deny", "PERM_ROLE"),
    ("worker", "policy_admin", "modify_via_pr", {}, "deny", "PERM_ROLE"),
    ("lead", "policy_admin", "modify", {}, "deny", "PERM_ROLE"),
    ("lead", "policy_admin", "modify_via_pr", {}, "allow", None),
    ("judge", "policy_admin", "modify", {}, "deny", "PERM_ROLE"),
    ("judge", "policy_admin", "modify_via_pr", {}, "deny", "PERM_ROLE"),
    ("platform_service", "policy_admin", "modify", {}, "deny", "PERM_ROLE"),
    ("human", "policy_admin", "modify", {}, "allow", None),
    ("human", "policy_admin", "modify_via_pr", {}, "allow", None),
    ("human", "policy_admin", "modify", {"lane": "fastlane"}, "allow", None),
    ("breakglass", "policy_admin", "modify", {"bg": VALID_BG, "phase": "post_incident_review"}, "allow", None),
    ("breakglass", "policy_admin", "modify", {"bg": VALID_BG}, "deny", "PERM_CONDITION"),
    # ── audit / anchor (agents ✗; platform append-only; humans read) ─────
    ("worker", "audit", "append", {}, "deny", "PERM_ROLE"),
    ("worker", "audit", "read", {}, "deny", "PERM_ROLE"),
    ("lead", "audit", "append", {}, "deny", "PERM_ROLE"),
    ("lead", "audit", "read", {}, "deny", "PERM_ROLE"),
    ("judge", "audit", "read", {}, "deny", "PERM_ROLE"),
    ("platform_service", "audit", "append", {}, "allow", None),
    ("platform_service", "audit", "read", {}, "deny", "PERM_ROLE"),
    ("human", "audit", "append", {}, "deny", "PERM_ROLE"),
    ("human", "audit", "read", {}, "allow", None),
    ("human", "audit", "read", {"lane": "fastlane"}, "allow", None),
    ("breakglass", "audit", "read", {"bg": VALID_BG}, "allow", None),
    ("worker", "anchor", "write", {}, "deny", "PERM_ROLE"),
    ("platform_service", "anchor", "write", {}, "allow", None),
    ("platform_service", "anchor", "read", {}, "deny", "PERM_ROLE"),
    ("human", "anchor", "read", {}, "allow", None),
    ("breakglass", "anchor", "read", {"bg": VALID_BG}, "allow", None),
    # ── control_plane alias resolves to platform_service (§C-10) ─────────
    ("control_plane", "trunk", "write", {"purpose": "merge_queue"}, "allow", None),
    ("control_plane", "trunk", "write", {}, "deny", "PERM_RESOURCE"),
    ("control_plane", "audit", "read", {}, "deny", "PERM_ROLE"),
    # ── unknown identities/resources and malformed requests ──────────────
    ("intruder", "worktree", "write", {}, "deny", "PERM_ROLE"),
    ("worker", "database", "write", {}, "deny", "PERM_RESOURCE"),
    ("worker", "worktree", "  ", {}, "deny", "PERM_CONDITION"),
    ("worker", "worktree", "write", {"nonsense_flag": True}, "deny", "PERM_CONDITION"),
]


class MatrixTableTest(EngineCase):
    def test_full_matrix_judgments_with_audit(self):
        for index, (subject, resource, operation, context, decision, code) in enumerate(MATRIX_TABLE, start=1):
            verdict = self.judge(subject, resource, operation, context)
            self.assertEqual(verdict["decision"], decision, f"row {index}: {subject}/{resource}/{operation}")
            self.assertEqual(verdict["code"], code, f"row {index}: {subject}/{resource}/{operation}")
            self.assertEqual(verdict["policy_version"], POLICY_VERSION)
            if decision == "allow":
                self.assertEqual(verdict["detail"]["alerts"], [], f"row {index}")
        entries = self.engine.audit_entries()
        decide_rows = [e for e in entries if e["action"] == "policy.decide"]
        self.assertEqual(len(decide_rows), len(MATRIX_TABLE))
        for entry, (subject, resource, operation, _, decision, _) in zip(decide_rows, MATRIX_TABLE):
            self.assertEqual(entry["actor"], subject)
            self.assertEqual(entry["policy_version"], POLICY_VERSION)
            self.assertEqual(entry["detail"]["decision"], decision)
            self.assertEqual(entry["detail"]["resource"], resource)
            self.assertEqual(entry["detail"]["operation"], operation)

    def test_fastlane_expedite_is_recorded_but_grants_nothing_new(self):
        verdict = self.judge("human", "merge_approval", "approve", {"lane": "fastlane", "self_approval": False})
        self.assertEqual(verdict["decision"], "allow")
        self.assertTrue(verdict["detail"]["expedited"])
        # Same request without the lane: same verdict — expediting adds no grant.
        plain = self.judge("human", "merge_approval", "approve", {"self_approval": False})
        self.assertEqual(plain["decision"], "allow")

    def test_every_rejection_code_exercised(self):
        seen = {row[5] for row in MATRIX_TABLE if row[4] == "deny"}
        self.assertEqual(
            seen,
            {"PERM_ROLE", "PERM_RESOURCE", "PERM_ENV", "PERM_EXPIRED", "PERM_CONDITION"},
        )


class PrecedenceTest(EngineCase):
    def test_explicit_deny_rule_beats_matrix_allow(self):
        self.engine.install_policy([
            {
                "rule_id": "deny-worker-worktree",
                "policy_version": POLICY_VERSION,
                "subject": "worker",
                "resource": "worktree",
                "operation": "write",
                "effect": "deny",
                "reason_code": "PERM_RESOURCE",
            },
        ], actor="test-operator", at=AT)
        verdict = self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_RESOURCE")
        self.assertEqual(verdict["detail"]["rule_id"], "deny-worker-worktree")

    def test_allow_rule_on_denied_cell_conflicts_to_stricter_side(self):
        self.engine.install_policy([
            {
                "rule_id": "grant-judge-worktree",
                "policy_version": POLICY_VERSION,
                "subject": "judge",
                "resource": "worktree",
                "operation": "write",
                "effect": "allow",
                "conditions": [{"context_flag": "own_worktree"}],
            },
        ], actor="test-operator", at=AT)
        verdict = self.judge("judge", "worktree", "write", {"own_worktree": True})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_ROLE")
        self.assertTrue(verdict["detail"].get("conflict"))
        alerts = self.engine.audit_entries()[-1]["detail"]["alerts"]
        self.assertIn("RULE_MATRIX_CONFLICT_RESOLVED_DENY", alerts)

    def test_expired_allow_rule_reports_perm_expired(self):
        # judge/budget/adjust has no canonical grant, so an expired allow
        # rule is the only candidate: the precise diagnosis is
        # PERM_EXPIRED, not a bare PERM_ROLE default.
        self.engine.install_policy([
            {
                "rule_id": "stale-grant",
                "policy_version": POLICY_VERSION,
                "subject": "judge",
                "resource": "budget",
                "operation": "adjust",
                "effect": "allow",
                "valid_until": "2026-10-25T00:00:00Z",
            },
        ], actor="test-operator", at=AT)
        verdict = self.judge("judge", "budget", "adjust", {})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_EXPIRED")
        self.assertEqual(verdict["detail"]["rule_id"], "stale-grant")

    def test_deny_rule_with_unmet_condition_does_not_fire(self):
        self.engine.install_policy([
            {
                "rule_id": "deny-outsider-worktree",
                "policy_version": POLICY_VERSION,
                "subject": "worker",
                "resource": "worktree",
                "operation": "write",
                "effect": "deny",
                "conditions": [{"context_flag": "data_responsibility_role"}],
            },
        ], actor="test-operator", at=AT)
        verdict = self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(verdict["decision"], "allow")
        # The deny rule did not fire; the grant came from the matrix cell.
        self.assertEqual(verdict["detail"]["rule_id"], "matrix")

    def test_policy_snapshot_is_read_per_judgment(self):
        first = self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(first["decision"], "allow")
        self.engine.install_policy([
            {
                "rule_id": "freeze-worktree",
                "policy_version": POLICY_VERSION,
                "subject": "worker",
                "resource": "worktree",
                "operation": "write",
                "effect": "deny",
            },
        ], actor="test-operator", at=AT)
        second = self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(second["decision"], "deny")


class HardProhibitionTest(EngineCase):
    def test_self_approval_denied_with_alert_even_for_humans(self):
        verdict = self.judge("human", "merge_approval", "approve", {"self_approval": True})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_CONDITION")
        self.assertIn("SELF_APPROVAL_FORBIDDEN", verdict["detail"]["alerts"])
        self.assertIn("SELF_APPROVAL_FORBIDDEN", self.engine.audit_entries()[-1]["detail"]["alerts"])

    def test_self_permission_edit_denied(self):
        verdict = self.judge("human", "policy_admin", "modify", {"modifies_own_permissions": True})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_CONDITION")

    def test_acceptance_relaxation_denied(self):
        verdict = self.judge("human", "policy_admin", "modify", {"relaxes_acceptance": True})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_CONDITION")

    def test_fastlane_predicate_bypass_denied_with_alert(self):
        verdict = self.judge("human", "merge_approval", "bypass_predicates", {"lane": "fastlane"})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_CONDITION")
        self.assertIn("FASTLANE_NO_PREDICATE_BYPASS", verdict["detail"]["alerts"])
        entry = self.engine.audit_entries()[-1]
        self.assertEqual(entry["action"], "policy.decide")
        self.assertIn("FASTLANE_NO_PREDICATE_BYPASS", entry["detail"]["alerts"])

    def test_non_fastlane_bypass_attempt_is_plain_default_deny(self):
        verdict = self.judge("worker", "merge_approval", "bypass_predicates", {})
        self.assertEqual((verdict["decision"], verdict["code"]), ("deny", "PERM_ROLE"))


class BreakGlassTest(EngineCase):
    """N11 / S3 design §2.16 (c)(d): BG judgment pure functions."""

    def test_bg_disabled_by_default_is_perm_env_with_alert(self):
        verdict = self.judge("breakglass", "trunk", "write", {"bg": {**VALID_BG, "enabled": False}})
        self.assertEqual((verdict["decision"], verdict["code"]), ("deny", "PERM_ENV"))
        self.assertIn("BG_DISABLED", verdict["detail"]["alerts"])

    def test_bg_without_context_is_rejected(self):
        verdict = self.judge("breakglass", "trunk", "write", {})
        self.assertEqual((verdict["decision"], verdict["code"]), ("deny", "PERM_CONDITION"))

    def test_bg_expired_timebox_is_perm_expired_with_alert(self):
        expired = {**VALID_BG, "started_at": "2026-10-25T18:00:00Z", "ends_at": "2026-10-25T22:00:00Z"}
        verdict = self.judge("breakglass", "trunk", "write", {"bg": expired})
        self.assertEqual((verdict["decision"], verdict["code"]), ("deny", "PERM_EXPIRED"))
        self.assertIn("BG_WINDOW_EXPIRED", verdict["detail"]["alerts"])

    def test_bg_window_over_four_hours_is_clamped(self):
        # Started 12h before the fixed clock with a 24h declaration: the
        # effective window is clamped to started_at + 4h, which already
        # elapsed → clamped alert + expired.
        long_window = {**VALID_BG, "started_at": "2026-10-25T12:00:00Z", "ends_at": "2026-10-26T12:00:00Z"}
        verdict = self.judge("breakglass", "trunk", "write", {"bg": long_window})
        self.assertEqual((verdict["decision"], verdict["code"]), ("deny", "PERM_EXPIRED"))
        alerts = verdict["detail"]["alerts"]
        self.assertIn("BG_WINDOW_CLAMPED_TO_4H", alerts)
        self.assertIn("BG_WINDOW_EXPIRED", alerts)

    def test_bg_window_over_four_hours_clamped_but_still_open(self):
        # Declared 6h window, fixed clock 2h in: clamped to 4h, still open.
        long_window = {**VALID_BG, "ends_at": "2026-10-26T05:30:00Z"}
        verdict = self.judge("breakglass", "trunk", "write", {"bg": long_window})
        self.assertEqual((verdict["decision"], verdict["code"]), ("allow", None))
        self.assertIn("BG_WINDOW_CLAMPED_TO_4H", verdict["detail"]["alerts"])

    def test_bg_missing_reason_is_perm_condition_with_alert(self):
        no_reason = {**VALID_BG, "reason": "   "}
        verdict = self.judge("breakglass", "trunk", "write", {"bg": no_reason})
        self.assertEqual((verdict["decision"], verdict["code"]), ("deny", "PERM_CONDITION"))
        self.assertIn("BG_REASON_MISSING", verdict["detail"]["alerts"])

    def test_bg_self_review_denied_as_hard_prohibition(self):
        verdict = self.judge("breakglass", "trunk", "write", {"bg": {**VALID_BG, "self_review": True}})
        self.assertEqual((verdict["decision"], verdict["code"]), ("deny", "PERM_CONDITION"))
        self.assertIn("BG_SELF_REVIEW_FORBIDDEN", verdict["detail"]["alerts"])
        # The hard prohibition holds even when everything else is valid.
        self.assertTrue(verdict["detail"]["decision"] == "deny")

    def test_bg_rejections_are_audited_with_alerts(self):
        expired = {**VALID_BG, "started_at": "2026-10-25T18:00:00Z", "ends_at": "2026-10-25T22:00:00Z"}
        self.judge("breakglass", "trunk", "write", {"bg": expired})
        self.judge("breakglass", "trunk", "write", {"bg": {**VALID_BG, "reason": ""}})
        self.judge("breakglass", "merge_approval", "approve", {"bg": {**VALID_BG, "self_review": True}})
        alerts = [e["detail"]["alerts"] for e in self.engine.audit_entries()[-3:]]
        self.assertIn("BG_WINDOW_EXPIRED", alerts[0])
        self.assertIn("BG_REASON_MISSING", alerts[1])
        self.assertIn("BG_SELF_REVIEW_FORBIDDEN", alerts[2])


class AuditTest(EngineCase):
    def test_every_judgment_appends_exactly_one_record(self):
        before = len(self.engine.audit_entries())
        for _ in range(5):
            self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(len(self.engine.audit_entries()), before + 5)

    def test_audit_record_shape(self):
        self.judge("worker", "worktree", "write", {"own_worktree": True}, trace_id=TRACE_ID)
        entry = self.engine.audit_entries()[-1]
        self.assertEqual(entry["actor"], "worker")
        self.assertEqual(entry["action"], "policy.decide")
        self.assertEqual(entry["policy_version"], POLICY_VERSION)
        self.assertEqual(entry["at"], AT)
        self.assertEqual(entry["detail"]["trace_id"], TRACE_ID)
        self.assertEqual(entry["detail"]["subject_resolved"], "worker")
        self.assertIn("seq", entry)

    def test_audit_log_is_append_only(self):
        self.judge("worker", "worktree", "write", {"own_worktree": True})
        with self.raw() as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE policy_audit SET actor='tampered' WHERE seq=1")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM policy_audit WHERE seq=1")

    def test_control_plane_alias_audited_under_original_name(self):
        self.judge("control_plane", "trunk", "write", {"purpose": "merge_queue"})
        entry = self.engine.audit_entries()[-1]
        self.assertEqual(entry["actor"], "control_plane")
        self.assertEqual(entry["detail"]["subject_resolved"], "platform_service")

    def test_policy_unavailable_judgment_is_itself_audited(self):
        with self.raw() as connection:
            connection.execute("DELETE FROM policy_meta")
        with self.assertRaises(PolicyUnavailableError):
            self.judge("worker", "worktree", "write", {"own_worktree": True})
        entry = self.engine.audit_entries()[-1]
        self.assertEqual(entry["action"], "policy.unavailable")
        self.assertEqual(entry["policy_version"], "unknown")


class FailClosedTest(EngineCase):
    """N12: STORE/POLICY unavailable → fail-closed, never an allow."""

    def test_fresh_store_without_policy_is_policy_unavailable(self):
        fresh = PolicyEngine(Path(self.temp.name) / "fresh.db", now_fn=fixed_clock)
        with self.assertRaises(PolicyUnavailableError) as raised:
            fresh.evaluate("human", "budget", "adjust", {}, at=AT)
        self.assertEqual(raised.exception.code, "POLICY_UNAVAILABLE")
        self.assertTrue(raised.exception.retryable)
        self.assertTrue(raised.exception.freeze)

    def test_unknown_active_policy_version_is_policy_unavailable(self):
        with self.raw() as connection:
            connection.execute(
                "UPDATE policy_meta SET value='fleet.policy.v999' WHERE key='active_policy_version'"
            )
        with self.assertRaises(PolicyUnavailableError) as raised:
            self.judge("human", "budget", "adjust", {})
        self.assertEqual(raised.exception.code, "POLICY_UNAVAILABLE")

    def test_corrupted_rule_row_is_policy_unavailable(self):
        with self.raw() as connection:
            connection.execute(
                "INSERT INTO policy_rules(rule_id,policy_version,subject,resource,operation,"
                "effect,conditions_json,reason_code,valid_until,created_at) "
                "VALUES('broken','fleet.policy.v1.0.1','worker','worktree','write',"
                "'deny','{not json',NULL,NULL,?)",
                (AT,),
            )
        with self.assertRaises(PolicyUnavailableError) as raised:
            self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(raised.exception.code, "POLICY_UNAVAILABLE")

    def test_rule_referencing_unknown_resource_is_policy_unavailable(self):
        with self.raw() as connection:
            connection.execute(
                "INSERT INTO policy_rules(rule_id,policy_version,subject,resource,operation,"
                "effect,conditions_json,reason_code,valid_until,created_at) "
                "VALUES('bad-rule','fleet.policy.v1.0.1','worker','crypto_mining','write',"
                "'deny','[]',NULL,NULL,?)",
                (AT,),
            )
        with self.assertRaises(PolicyUnavailableError) as raised:
            self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(raised.exception.code, "POLICY_UNAVAILABLE")

    def test_corrupted_store_file_fails_at_construction(self):
        broken = Path(self.temp.name) / "broken.db"
        broken.write_bytes(b"this is not a sqlite database" * 10)
        with self.assertRaises(sqlite3.DatabaseError):
            PolicyEngine(broken, now_fn=fixed_clock)

    def test_store_corruption_after_init_is_store_unavailable(self):
        self.engine.install_policy([], actor="test-operator", at=AT)
        self.db.write_bytes(b"corrupted beyond recognition" * 100)
        with self.assertRaises(PolicyUnavailableError) as raised:
            self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(raised.exception.code, "STORE_UNAVAILABLE")
        self.assertTrue(raised.exception.retryable)
        self.assertTrue(raised.exception.freeze)

    def test_dropped_audit_table_fails_closed_instead_of_returning_verdict(self):
        with self.raw() as connection:
            connection.execute("DROP TABLE policy_audit")
        with self.assertRaises(PolicyUnavailableError) as raised:
            self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(raised.exception.code, "STORE_UNAVAILABLE")

    def test_unavailable_verdicts_never_leave_an_allow_audit(self):
        with self.raw() as connection:
            connection.execute("DROP TABLE policy_audit")
        for _ in range(3):
            with self.assertRaises(PolicyUnavailableError):
                self.judge("human", "budget", "adjust", {})
        with self.raw() as connection:
            connection.executescript(
                """
                CREATE TABLE policy_audit(
                  seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
                  actor TEXT NOT NULL, action TEXT NOT NULL, detail_json TEXT NOT NULL,
                  policy_version TEXT NOT NULL);
                """
            )
        allows = [
            e for e in self.engine.audit_entries()
            if e.get("detail", {}).get("decision") == "allow"
        ]
        self.assertEqual(allows, [])


class InstallValidationTest(EngineCase):
    def _rule(self, **overrides):
        rule = {
            "rule_id": "r1",
            "policy_version": POLICY_VERSION,
            "subject": "worker",
            "resource": "worktree",
            "operation": "write",
            "effect": "deny",
        }
        rule.update(overrides)
        return rule

    def test_invalid_rules_are_rejected_and_change_nothing(self):
        before = self.judge("worker", "worktree", "write", {"own_worktree": True})
        for bad in (
            self._rule(policy_version="fleet.policy.v0.9"),
            self._rule(subject="superuser"),
            self._rule(resource="mainframe"),
            self._rule(effect="maybe"),
            self._rule(effect="allow", reason_code="PERM_ROLE"),
            self._rule(effect="deny", reason_code="PERM_WAT"),
            self._rule(conditions=[{"context_flag": "self_approval"}]),  # not a rule condition flag
        ):
            with self.assertRaises(ValueError):
                self.engine.install_policy([bad], actor="test-operator", at=AT)
        after = self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(after["decision"], before["decision"])

    def test_install_rejects_duplicate_rule_ids(self):
        with self.assertRaises(ValueError):
            self.engine.install_policy(
                [self._rule(), self._rule()], actor="test-operator", at=AT
            )

    def test_valid_deny_rule_installs_and_applies(self):
        result = self.engine.install_policy([self._rule()], actor="test-operator", at=AT)
        self.assertEqual(result["rule_count"], 1)
        verdict = self.judge("worker", "worktree", "write", {"own_worktree": True})
        self.assertEqual(verdict["decision"], "deny")
        install_rows = [e for e in self.engine.audit_entries() if e["action"] == "policy.install"]
        self.assertEqual(len(install_rows), 2)  # setUp install + this install


if __name__ == "__main__":
    unittest.main()
