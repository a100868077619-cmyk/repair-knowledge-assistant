"""FLEET-S3-N19 contract tests — two concurrent commit_transition calls on the
same version (invariant N7).

Design: docs/design/fleet-s3-test-design-v0.1.md §2.19. Two legal transitions
from Task v5 (submitted) race with distinct idempotency keys and the same
expected_version; BEGIN IMMEDIATE serializes them. Exactly one wins with
new_version=6; the loser gets VERSION_CONFLICT (retryable=no) and must
succeed after re-reading and reconstructing at expected_version=6. The race
runs ≥100 rounds in both interleaving directions with no double-win or
double-loss, and the chain stays replay-valid with contiguous groups.
"""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_fixture import (  # noqa: E402
    TASK_ID,
    SQLiteEventStore,
    FleetStoreError,
    build_task_chain,
    task_snapshot,
    transition_spec,
)

ROUNDS = 100


def json_state(connection) -> str:
    import json

    row = connection.execute(
        "SELECT state_json FROM objects WHERE object_type='Task'"
    ).fetchone()
    return json.loads(row[0])["state"]


class N19ConcurrentVersionContractTest(unittest.TestCase):
    def _race(self, first_state: str, second_state: str):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        store = SQLiteEventStore(Path(temp.name) / "fleet.db")
        build_task_chain(store, upto_version=4, created_at="2026-10-24T00:00:00Z")
        store.commit_transition(
            "Task", TASK_ID, 4,
            [transition_spec(task_snapshot("submitted"), from_state="running",
                             to_state="submitted", version_before=4)],
            idempotency_key="chain-g9", request_digest="chain-rq9",
            created_at="2026-10-24T00:00:05Z",
        )
        barrier = threading.Barrier(2)
        outcomes: list[tuple[str, object]] = []
        lock = threading.Lock()

        def attempt(state: str, key: str):
            barrier.wait(timeout=10)
            try:
                result = store.commit_transition(
                    "Task", TASK_ID, 5,
                    [transition_spec(task_snapshot(state), from_state="submitted",
                                     to_state=state, version_before=5)],
                    idempotency_key=key, request_digest=f"rq-{key}",
                    created_at="2026-10-24T00:00:06Z",
                )
                outcome = ("ok", state, result)
            except FleetStoreError as exc:
                outcome = (exc.code, state, None)
            with lock:
                outcomes.append(outcome)

        threads = [
            threading.Thread(target=attempt, args=(first_state, "K_x")),
            threading.Thread(target=attempt, args=(second_state, "K_y")),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
            self.assertFalse(thread.is_alive(), "race round deadlocked")
        return store, outcomes

    def test_hundred_rounds_both_directions_exactly_one_winner(self):
        conflicts = 0
        for round_index in range(ROUNDS):
            if round_index % 2 == 0:
                first, second = "validating", "blocked"
            else:
                first, second = "blocked", "validating"
            store, outcomes = self._race(first, second)
            codes = [code for code, _state, _result in outcomes]
            ok_results = [result for code, _state, result in outcomes if code == "ok"]
            self.assertEqual(codes.count("ok"), 1, f"round {round_index}: {codes}")
            self.assertEqual(codes.count("VERSION_CONFLICT"), 1, f"round {round_index}: {codes}")
            winner = ok_results[0]
            self.assertEqual(winner["new_version"], 6)
            self.assertEqual(len(winner["event_ids"]), 1)
            conflicts += codes.count("VERSION_CONFLICT")
            report = store.verify_integrity()
            self.assertTrue(report["valid"])
            self.assertEqual(report["event_count"], 6)
        self.assertEqual(conflicts, ROUNDS)

    def test_loser_reconstructs_at_version_six_and_succeeds(self):
        store, outcomes = self._race("validating", "blocked")
        codes = [code for code, _state, _result in outcomes]
        self.assertEqual(codes.count("ok"), 1)
        # The loser re-reads the committed state (the winner's target) and
        # reconstructs its transition against version 6.
        import sqlite3

        with sqlite3.connect(store.db_path) as connection:
            current_state = json_state(connection)
        reconstructed = store.commit_transition(
            "Task", TASK_ID, 6,
            [transition_spec(task_snapshot("blocked" if current_state == "validating" else "validating"),
                             from_state=current_state,
                             to_state="blocked" if current_state == "validating" else "validating",
                             version_before=6)],
            idempotency_key="K_z", request_digest="rq-K_z",
            created_at="2026-10-24T00:00:07Z",
        )
        self.assertEqual(reconstructed["new_version"], 7)
        report = store.verify_integrity()
        self.assertTrue(report["valid"])
        self.assertEqual(report["event_count"], 7)

    def test_concurrent_operations_keep_contiguous_operation_groups(self):
        store, _outcomes = self._race("validating", "blocked")
        self.assertTrue(store.verify_integrity()["valid"])
        import json
        import sqlite3
        with sqlite3.connect(store.db_path) as connection:
            rows = connection.execute(
                "SELECT payload_json FROM events ORDER BY seq"
            ).fetchall()
        operation_ids = [json.loads(row[0])["operation_id"] for row in rows]
        # Contiguity: each change of operation_id starts a new group, and no
        # operation_id reappears after its group closed.
        seen: set[str] = set()
        current = None
        for operation_id in operation_ids:
            if operation_id != current:
                self.assertNotIn(operation_id, seen)
                seen.add(operation_id)
                current = operation_id
        self.assertEqual(len(seen), 6)


if __name__ == "__main__":
    unittest.main()
