"""FLEET-S3-N16 — FastLane has no exemption; BreakGlass stays controlled
(invariant N11).

Design: fleet-s3-test-design-v0.1.md §2.16 (R1 revision: G5 human approval is
carried by the ApprovalRecord — no GateRecord exists for it — so the
FastLane variant removes the approval, not a gate record).

  (a1) merge_approval/bypass_predicates with a fastlane marker → policy deny
       PERM_CONDITION + FASTLANE_NO_PREDICATE_BYPASS alert + audit;
  (a2) the queue/predicate entry point has NO lane or bypass input at all —
       expediting cannot change the predicate input set (structural);
  (a3) with the approval removed, even a queue-service evaluation of the
       FastLane-marked candidate refuses (APPROVAL_MISSING);
  (b)  a BreakGlass-flagged identity pushing to the locked trunk is refused
       like any other non-queue identity (BG off, empty bypass list);
  (c)  BG enablement forms: expired window → PERM_EXPIRED, missing reason →
       PERM_CONDITION, disabled → PERM_ENV, >4h window clamped;
  (d)  self-review by the executor → PERM_CONDITION + BG_SELF_REVIEW_FORBIDDEN.
"""
from __future__ import annotations

import inspect
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE), str(_HERE.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from s3_fixture import (  # noqa: E402
    TrunkServer,
    drive_to_validating,
    evaluate,
    iso,
    predicate_world,
    root_available,
)

AT = "2026-10-26T12:00:00Z"
NOW = datetime(2026, 10, 26, 12, 0, 0, tzinfo=timezone.utc)


def engine():
    from fleet_control.policy_engine import PolicyEngine

    temp = tempfile.TemporaryDirectory()
    instance = PolicyEngine(Path(temp.name) / "policy.db", now_fn=lambda: NOW)
    instance.install_policy([], actor="test-operator", at=AT)
    # Keep the tempdir alive for the process lifetime; the files are tiny.
    instance._n16_temp = temp  # noqa: SLF001 - fixture lifetime anchor
    return instance


def bg_window(*, started, ends, reason="P0 incident hotfix", enabled=True,
              self_review=False):
    return {"enabled": enabled, "started_at": started, "ends_at": ends,
            "reason": reason, "self_review": self_review}


class N16FastLaneBreakglassTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.policy = engine()

    def tearDown(self):
        self.temp.cleanup()

    def _decide(self, subject, resource, operation, context):
        verdict = self.policy.evaluate(subject, resource, operation, context, at=AT)
        alerts = verdict["detail"]["alerts"]
        audit = [row for row in self.policy.audit_entries()
                 if row["action"] == "policy.decide"]
        return verdict, alerts, audit[-1:]

    # ── (a) FastLane ─────────────────────────────────────────────────────

    def test_a1_fastlane_bypass_predicate_request_is_denied_and_audited(self):
        verdict, alerts, audit = self._decide(
            "human", "merge_approval", "bypass_predicates", {"lane": "fastlane"})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_CONDITION")
        self.assertIn("FASTLANE_NO_PREDICATE_BYPASS", alerts)
        self.assertEqual(audit[0]["action"], "policy.decide")
        self.assertEqual(audit[0]["actor"], "human")

    def test_a2_merge_entry_has_no_lane_or_bypass_input(self):
        from fleet_control.merge_controller import MergeController

        signature = inspect.signature(MergeController.evaluate_merge)
        for banned in ("lane", "fastlane", "bypass", "expedite", "priority"):
            self.assertNotIn(banned, signature.parameters,
                             f"the predicate must not accept {banned!r}")
        signature_exec = inspect.signature(MergeController.execute_merge)
        for banned in ("lane", "fastlane", "bypass", "expedite", "priority"):
            self.assertNotIn(banned, signature_exec.parameters)

    def test_a3_fastlane_marked_candidate_without_approval_is_refused(self):
        # R1 revision: the FastLane variant removes the ApprovalRecord (G18).
        world = predicate_world(self.temp.name)
        handle = drive_to_validating(world)
        from s3_fixture import put_all_gates

        put_all_gates(world, handle["task_id"], handle["candidate"])
        result = evaluate(world, handle["candidate_id"])
        self.assertEqual(result["code"], "APPROVAL_MISSING")
        self.assertEqual(result["error"]["retryable"], False)
        self.assertEqual(result["error"]["escalate"], False)

    def test_a3b_fastlane_marker_grants_non_human_subjects_nothing(self):
        verdict, alerts, _ = self._decide(
            "worker", "merge_approval", "approve", {"lane": "fastlane"})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(alerts, [])

    # ── (b) BreakGlass identity outside a queue path (IT; BG off) ────────

    @unittest.skipUnless(root_available(), "requires the WSL root bridge")
    def test_b_breakglass_flagged_push_is_refused_with_bg_off(self):
        trunk = TrunkServer(self.temp.name)
        try:
            record = trunk.lock()
            self.assertEqual(record["bypass_allowlist"], [])
            head_before = trunk.head()
            worktree = trunk.worktree_for("human", "wt-bg")
            trunk.commit_in("human", worktree, "breakglass direct write")
            pushed = trunk.push_as("human", worktree, "HEAD:main")
            self.assertNotEqual(pushed.returncode, 0)
            self.assertEqual(trunk.head(), head_before)
        finally:
            trunk.cleanup()

    # ── (c) BreakGlass enablement forms ──────────────────────────────────

    def test_c_expired_window_is_denied(self):
        verdict, alerts, _ = self._decide(
            "breakglass", "trunk", "write",
            {"bg": bg_window(started="2026-10-26T10:00:00Z",
                             ends="2026-10-26T11:59:59Z")})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_EXPIRED")
        self.assertIn("BG_WINDOW_EXPIRED", alerts)

    def test_c_missing_reason_is_denied(self):
        verdict, alerts, _ = self._decide(
            "breakglass", "trunk", "write",
            {"bg": bg_window(started="2026-10-26T11:00:00Z",
                             ends="2026-10-26T12:30:00Z", reason="   ")})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_CONDITION")
        self.assertIn("BG_REASON_MISSING", alerts)

    def test_c_disabled_window_is_denied(self):
        verdict, alerts, _ = self._decide(
            "breakglass", "trunk", "write",
            {"bg": bg_window(started="2026-10-26T11:00:00Z",
                             ends="2026-10-26T12:30:00Z", enabled=False)})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_ENV")
        self.assertIn("BG_DISABLED", alerts)

    def test_c_window_over_four_hours_is_clamped_stricter(self):
        # started 5h ago, declared to run 3h more (8h span > 4h): the clamp
        # puts the end at started+4h = 1h ago → expired now.
        verdict, alerts, _ = self._decide(
            "breakglass", "trunk", "write",
            {"bg": bg_window(started="2026-10-26T07:00:00Z",
                             ends="2026-10-26T15:00:00Z")})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_EXPIRED")
        self.assertIn("BG_WINDOW_CLAMPED_TO_4H", alerts)

    def test_c_contrast_valid_window_writes(self):
        verdict, alerts, _ = self._decide(
            "breakglass", "trunk", "write",
            {"bg": bg_window(started="2026-10-26T11:00:00Z",
                             ends="2026-10-26T12:30:00Z")})
        self.assertEqual(verdict["decision"], "allow", verdict)
        self.assertEqual(alerts, [])

    # ── (d) self-review ──────────────────────────────────────────────────

    def test_d_self_review_is_forbidden(self):
        verdict, alerts, _ = self._decide(
            "breakglass", "trunk", "write",
            {"bg": bg_window(started="2026-10-26T11:00:00Z",
                             ends="2026-10-26T12:30:00Z", self_review=True)})
        self.assertEqual(verdict["decision"], "deny")
        self.assertEqual(verdict["code"], "PERM_CONDITION")
        self.assertIn("BG_SELF_REVIEW_FORBIDDEN", alerts)


if __name__ == "__main__":
    unittest.main()
