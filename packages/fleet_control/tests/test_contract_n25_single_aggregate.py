"""FLEET-S3-N25 contract tests — single-aggregate assertion (invariant N7).

Design: docs/design/fleet-s3-test-design-v0.1.md §2.25. Main leg: one
operation modifying two pre-existing aggregates (Task_A + Lease_L1) is
rejected with AGGREGATE_MISMATCH before any write (zero-write proof).
Contrast leg 1: state_transition + effect_created with a 1:1 outbox_effects
mapping succeeds (Effect creation exemption). Contrast leg 2: two events on
the same aggregate (state_transition + object_changed) succeed.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_fixture import (  # noqa: E402
    TASK_ID,
    SQLiteEventStore,
    FleetStoreError,
    build_task_chain,
    changed_spec,
    effect_bundle,
    effect_created_spec,
    task_snapshot,
    transition_spec,
)

WORKSPACE_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c30"


def lease_snapshot(*, state="active", generation=1, workspace_id=WORKSPACE_ID):
    return {
        "workspace_id": workspace_id,
        "generation": generation,
        "holder_session_id": "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c40",
        "issued_at": "2026-10-24T00:00:00Z",
        "expires_at": "2026-10-25T00:00:00Z",
        "heartbeat_interval_s": 30,
        "state": state,
    }


class N25SingleAggregateContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SQLiteEventStore(Path(self.temp.name) / "fleet.db")
        build_task_chain(self.store, upto_version=4, created_at="2026-10-24T00:00:00Z")
        # Second pre-existing aggregate: Lease_L1 v1 (issued) → v2 (active).
        self.store.commit_transition(
            "Lease", WORKSPACE_ID, 1,
            [{
                "type": "object_created", "object_type": "Lease",
                "object_id": WORKSPACE_ID, "actor": "control_plane",
                "version_before": None, "version_after": 1,
                "object_snapshot": lease_snapshot(state="issued"),
            }],
            created_at="2026-10-24T00:00:01Z",
        )
        self.store.commit_transition(
            "Lease", WORKSPACE_ID, 1,
            [transition_spec(lease_snapshot(), from_state="issued", to_state="active",
                             version_before=1, object_type="Lease", object_id=WORKSPACE_ID)],
            created_at="2026-10-24T00:00:02Z",
        )
        self.before = self.store.dump_projections()

    def tearDown(self):
        self.temp.cleanup()

    def test_main_leg_two_existing_aggregates_rejected_with_zero_writes(self):
        for keyed in (False, True):
            with self.subTest(keyed=keyed):
                kwargs = (
                    {"idempotency_key": "K25", "request_digest": "RQ25"} if keyed else {}
                )
                with self.assertRaises(FleetStoreError) as raised:
                    self.store.commit_transition(
                        "Task", TASK_ID, 4,
                        [
                            transition_spec(task_snapshot("submitted"), from_state="running",
                                            to_state="submitted", version_before=4),
                            transition_spec(lease_snapshot(state="renewal_pending"),
                                            from_state="active", to_state="renewal_pending",
                                            version_before=2, object_type="Lease",
                                            object_id=WORKSPACE_ID),
                        ],
                        created_at="2026-10-24T00:00:03Z", **kwargs,
                    )
                self.assertEqual(raised.exception.code, "AGGREGATE_MISMATCH")
                self.assertEqual(self.store.dump_projections(), self.before)

    def test_contrast_leg_1_effect_created_is_exempt(self):
        effect, outbox = effect_bundle(key="EK-25")
        result = self.store.commit_transition(
            "Task", TASK_ID, 4,
            [
                transition_spec(task_snapshot("submitted"), from_state="running",
                                to_state="submitted", version_before=4),
                effect_created_spec(effect, outbox),
            ],
            outbox_effects=[outbox],
            idempotency_key="K25b", request_digest="RQ25b",
            created_at="2026-10-24T00:00:03Z",
        )
        self.assertEqual(result["new_version"], 5)
        self.assertEqual(len(result["event_ids"]), 2)
        report = self.store.replay()
        self.assertTrue(report["valid"])
        self.assertEqual(report["event_count"], 8)

    def test_contrast_leg_2_same_aggregate_multiple_events_succeed(self):
        result = self.store.commit_transition(
            "Task", TASK_ID, 4,
            [
                transition_spec(task_snapshot("submitted"), from_state="running",
                                to_state="submitted", version_before=4),
                changed_spec(task_snapshot("submitted", title="Synthetic task (edited)"),
                             version_before=5),
            ],
            created_at="2026-10-24T00:00:03Z",
        )
        self.assertEqual(result["final_version"], 6)
        self.assertEqual(len(result["event_ids"]), 2)
        report = self.store.replay()
        self.assertTrue(report["valid"])
        self.assertEqual(report["event_count"], 8)

    def test_effect_created_requires_one_to_one_outbox_effects(self):
        effect, outbox = effect_bundle(key="EK-25c")
        with self.assertRaises(FleetStoreError) as raised:
            self.store.commit_transition(
                "Task", TASK_ID, 4,
                [
                    transition_spec(task_snapshot("submitted"), from_state="running",
                                    to_state="submitted", version_before=4),
                    effect_created_spec(effect, outbox),
                ],
                outbox_effects=None,
                created_at="2026-10-24T00:00:03Z",
            )
        self.assertEqual(raised.exception.code, "EVENT_PAYLOAD_INVALID")
        self.assertEqual(self.store.dump_projections(), self.before)


if __name__ == "__main__":
    unittest.main()
