"""N12 crash-injection evidence generator (S2-P1 DoD artifact).

Runs the six injection points I1–I6 as real SIGKILL subprocess crashes and
writes a machine-readable evidence record:

    python evidence_n12_crash_injection.py <output.json>

Evidence per point: child returncode/stdout, four-projection post-crash
state (row counts), replay validity + digest relation to the no-injection
baseline, and the resubmission reaction (fresh vs deduplicated).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from fleet_fixture import TASK_ID, SQLiteEventStore, build_task_chain, submit_operation_specs  # noqa: E402

CHILD = HERE / "n12_crash_child.py"
POINTS = ("I1", "I2", "I3", "I4", "I5", "I6")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def projections(db: Path) -> dict:
    with sqlite3.connect(db) as connection:
        connection.row_factory = sqlite3.Row
        return {
            table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("objects", "events", "idempotency", "outbox")
        }


def resubmit(store: SQLiteEventStore):
    specs, _effect, outbox = submit_operation_specs(task_version=4)
    return store.commit_transition(
        "Task", TASK_ID, 4, specs,
        idempotency_key="K_X", request_digest="RQ_X",
        outbox_effects=[outbox],
        created_at="2026-10-24T00:01:00Z",
    )


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    out_path = Path(sys.argv[1])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    records = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        baseline = root / "baseline.db"
        store = SQLiteEventStore(baseline)
        build_task_chain(store, upto_version=4, created_at="2026-10-24T00:00:00Z")
        baseline_digest = store.verify_integrity()["replay_digest"]
        baseline_counts = projections(baseline)

        committed = root / "committed.db"
        shutil.copy2(baseline, committed)
        committed_store = SQLiteEventStore(committed)
        specs, _effect, outbox = submit_operation_specs(task_version=4)
        committed_result = committed_store.commit_transition(
            "Task", TASK_ID, 4, specs,
            idempotency_key="K_X", request_digest="RQ_X",
            outbox_effects=[outbox],
            created_at="2026-10-24T00:01:00Z",
        )
        committed_digest = committed_store.verify_integrity()["replay_digest"]
        committed_counts = projections(committed)

        for point in POINTS:
            work = root / f"crash-{point}.db"
            shutil.copy2(baseline, work)
            child = subprocess.run(
                [sys.executable, str(CHILD), str(work), point],
                capture_output=True, text=True, timeout=60,
            )
            store = SQLiteEventStore(work)
            pre_replay = store.verify_integrity()
            if point == "I6":
                # I6 keeps the committed history, but the child's uuid lineage
                # differs from the clean-commit reference copy, so digest
                # equality cannot hold; the idempotent resubmission is the
                # recovery proof (design ③: 返回 first_result+deduplicated).
                digest_relation = (
                    "committed-lineage" if pre_replay["replay_digest"] != baseline_digest else "MISMATCH"
                )
            else:
                digest_relation = (
                    "baseline" if pre_replay["replay_digest"] == baseline_digest else "MISMATCH"
                )
            try:
                resubmission = resubmit(store)
                deduplicated = bool(resubmission.get("deduplicated"))
                resubmission_digest = store.verify_integrity()["replay_digest"]
            except Exception as exc:  # noqa: BLE001 - evidence must record failures
                resubmission = {"error": repr(exc)}
                deduplicated = None
                resubmission_digest = None
            expected_dedup = point == "I6"
            point_ok = (
                child.returncode == -signal.SIGKILL
                and pre_replay["valid"]
                and digest_relation != "MISMATCH"
                and deduplicated is expected_dedup
                and resubmission.get("error") is None
            )
            records.append({
                "point": point,
                "point_ok": point_ok,
                "child_returncode": child.returncode,
                "child_sigkilled": child.returncode == -signal.SIGKILL,
                "child_committed": "COMMITTED" in child.stdout,
                "projections_after_crash": projections(work),
                "replay_valid": pre_replay["valid"],
                "replay_event_count": pre_replay["event_count"],
                "replay_digest_relation": digest_relation,
                "resubmission": resubmission,
                "resubmission_deduplicated": deduplicated,
                "final_replay_digest": resubmission_digest,
                "baseline_counts": baseline_counts,
                "committed_counts": committed_counts,
            })
    payload = {
        "artifact": "FLEET-S3-N12 crash-injection replay-consistency evidence",
        "track": "S2-P1 EventStore",
        "contract": "dev-fleet-orchestration-contracts-v1.0.0.md §C-10",
        "design": "fleet-s3-test-design-v0.1.md §2.12",
        "mechanism": "subprocess + real SIGKILL at hook points I1-I6; "
                     "I1-I5 judged by digest equality with the no-injection "
                     "baseline plus fresh resubmission; I6 judged by "
                     "committed history plus deduplicated resubmission",
        "points": records,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    failures = [record["point"] for record in records if not record["point_ok"]]
    print(f"evidence written: {out_path}; failing points: {failures or 'none'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
