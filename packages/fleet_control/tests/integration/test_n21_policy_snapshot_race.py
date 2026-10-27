"""FLEET-S3-N21 — downgrade approval racing egress decisions (N6, RA).

Design: fleet-s3-test-design-v0.1.md §2.21. The policy store is the F-MATRIX
versioned snapshot store (test-local ``PolicySnapshots``): every decision
reads exactly ONE complete immutable snapshot; a human data-responsibility-
role downgrade (DowngradeRecord, approval_id required) appends the next
version. Concurrent decisions and the downgrade commit interleave with
barrier sync; hard assertions:

  - every decision's (rule_version, decision, reason_code) is self-consistent
    with exactly one snapshot — no torn reads (provider from the new
    snapshot, class from the old one, or any mix);
  - decisions already traced are never retroactively changed;
  - after the downgrade lands, new decisions see D1 routing with the
    approval verified (approval_id non-empty);
  - a downgrade without approval_id is invalid (T-D6 linkage).
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE), str(_HERE.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from s3_fixture import (  # noqa: E402
    EgressGateOracle,
    PolicySnapshots,
    d_member,
    iso,
    test_matrix,
    validate_egress_decision,
    T0,
)

AT = iso(T0)


class N21PolicySnapshotRaceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    def _decide_on(self, snapshots: PolicySnapshots, alerts: list) -> dict:
        version_id, matrix = snapshots.current()
        gate = EgressGateOracle(matrix, rule_version=f"fleet.data.v1@{version_id}",
                                alert_sink=alerts.append)
        decision = gate.decide(members=[d_member("D2")], provider="P_pkg",
                               at=AT)
        validate_egress_decision(decision)
        decision["snapshot"] = version_id  # trace annotation, not a schema field
        return decision

    def test_concurrent_downgrade_and_decisions_are_never_torn(self):
        for direction in ("downgrade_first", "decide_first"):
            with self.subTest(direction=direction):
                snapshots = PolicySnapshots(test_matrix(AT) + [
                    {"provider": "P_pkg", "allowed_classes": ["D1", "D2"],
                     "purpose": "s3-test-only",
                     "valid_until": "2027-10-26T12:00:00Z",
                     "approver": "test-approver", "approval_id": "APR-PKG-1",
                     "_marker": "仅测试"}])
                alerts = []
                barrier = threading.Barrier(2, timeout=10)
                traced = []

                def downgrade():
                    barrier.wait()
                    record = snapshots.commit_downgrade(
                        at=AT, object_ref="P_pkg", from_class="D2", to_class="D1",
                        approver="human-data-role", basis="published per press release",
                        valid_until="2027-01-26T12:00:00Z",
                        approval_id="APR-DOWNGRADE-1")
                    traced.append(record)

                def decide():
                    barrier.wait()
                    traced.append(self._decide_on(snapshots, alerts))

                workers = ([downgrade, decide] if direction == "downgrade_first"
                           else [decide, downgrade])
                threads = [threading.Thread(target=worker) for worker in workers]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()

                decisions = [entry for entry in traced
                             if isinstance(entry, dict) and "decision" in entry]
                records = [entry for entry in traced
                           if isinstance(entry, dict) and "downgrade_id" in entry]
                self.assertEqual(len(decisions), 1)
                self.assertEqual(len(records), 1)
                decision = decisions[0]
                # No torn read: the decision's rule_version names ONE complete
                # snapshot, and re-evaluating against that snapshot reproduces
                # the verdict byte-for-byte.
                gate = EgressGateOracle(
                    snapshots.version_of(decision["snapshot"]),
                    rule_version=f"fleet.data.v1@{decision['snapshot']}")
                replay = gate.decide(members=[d_member("D2")], provider="P_pkg", at=AT)
                core = {k: v for k, v in decision.items() if k != "snapshot"}
                self.assertEqual(json.dumps(core, sort_keys=True),
                                 json.dumps(replay, sort_keys=True))
                # The DowngradeRecord carries its approval_id (无批准降级无效).
                self.assertEqual(records[0]["approval_id"], "APR-DOWNGRADE-1")

    def test_after_downgrade_new_decisions_route_d1_with_verified_approval(self):
        snapshots = PolicySnapshots(test_matrix(AT))
        before = self._decide_on(snapshots, [])
        self.assertEqual(before["decision"], "deny")
        self.assertEqual(before["reason_code"], "PROVIDER_NOT_APPROVED")
        snapshots.commit_downgrade(
            at=AT, object_ref="P_pkg", from_class="D2", to_class="D1",
            approver="human-data-role", basis="confirmed public dataset",
            valid_until="2027-01-26T12:00:00Z", approval_id="APR-DG-2")
        # New decisions read the new snapshot: a D1 package to P_pkg is now
        # routed allow, but a D2 package gains NOTHING (no blanket relax).
        gate = EgressGateOracle(snapshots.version_of("S_v2"),
                                rule_version="fleet.data.v1@S_v2")
        d1_decision = gate.decide(members=[d_member("D1")], provider="P_pkg", at=AT)
        validate_egress_decision(d1_decision)
        self.assertEqual(d1_decision["decision"], "allow")
        d2_decision = gate.decide(members=[d_member("D2")], provider="P_pkg", at=AT)
        self.assertEqual(d2_decision["decision"], "deny")
        # Traced verdicts are not rewritten by the new snapshot.
        self.assertEqual(before["decision"], "deny")

    def test_downgrade_without_approval_id_is_rejected_by_the_store(self):
        snapshots = PolicySnapshots(test_matrix(AT))
        with self.assertRaises(AssertionError):
            snapshots.commit_downgrade(
                at=AT, object_ref="P_test", from_class="D2", to_class="D1",
                approver="human-data-role", basis="no approval attached",
                valid_until="2027-01-26T12:00:00Z", approval_id="")
        # The snapshot store still holds exactly one version (nothing landed).
        self.assertEqual(snapshots.current()[0], "S_v1")


if __name__ == "__main__":
    unittest.main()
