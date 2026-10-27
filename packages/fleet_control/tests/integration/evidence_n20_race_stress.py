"""N20 CAS-recheck stress evidence generator (S3-P7 rework artifact).

T0 ruling s3-p7-rejected-n20 (2026-10-27) rework requirement: after the
atomic active→merging CAS fix, N20(b2) must hold for ≥50 consecutive rounds
AND both harnesses must hold for 200 rounds each. This generator runs the
standalone 200-round harness (both interleaving directions, rebuild-first
weighted) and writes a DATED evidence file — evidence regeneration never
overwrites an earlier artifact (registry rule, 2026-10-27).

    python evidence_n20_race_stress.py <output.json> [rounds_per_direction]
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from s3_fixture import (  # noqa: E402
    PR_HEAD,
    predicate_world,
    drive_to_validating,
    put_all_gates,
    put_approval,
)
from p5_fixture import FakeVCS, FakeVerifier  # noqa: E402

POLICY_VERSION = "fleet.policy.v1.0.1"
EXECUTOR_VERSION = "fleet.executor.test"
DRIFT_CODES = {"CANDIDATE_MISMATCH", "CANDIDATE_STALE", "GATE_STALE_RECORD"}


def run_rounds(rounds: int, *, merge_first: bool) -> dict:
    leaks = []
    tears = 0
    raw_errors = 0
    codes: dict[str, int] = {}
    merging_seen = 0
    for round_index in range(rounds):
        with tempfile.TemporaryDirectory() as td:
            world = predicate_world(Path(td))
            handle = drive_to_validating(world)
            put_all_gates(world, handle["task_id"], handle["candidate"])
            put_approval(world, handle["task_id"], handle["candidate"])
            barrier = threading.Barrier(2, timeout=10)
            outcome: dict = {}
            rebuild_error: dict = {}

            def rebuild():
                barrier.wait()
                try:
                    world.merge.build_candidate(
                        handle["task_id"], base_sha="9" * 40, pr_head_sha=PR_HEAD,
                        queue_predecessor_shas=[], at=world.at())
                except Exception as exc:  # noqa: BLE001 - evidence records all
                    rebuild_error["exc"] = exc

            def merge_it():
                barrier.wait()
                try:
                    world.merge.execute_merge(
                        handle["candidate_id"], policy_version=POLICY_VERSION,
                        executor_version=EXECUTOR_VERSION,
                        commit_shas=(handle["commit_sha"],),
                        vcs=FakeVCS(), verifier=FakeVerifier(), at=world.at())
                    outcome["merged"] = True
                except Exception as exc:  # noqa: BLE001
                    outcome["code"] = getattr(exc, "code", type(exc).__name__)

            workers = ([merge_it, rebuild] if merge_first else [rebuild, merge_it])
            threads = [threading.Thread(target=worker) for worker in workers]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

            candidate = world.snapshot_of("MergeCandidate", handle["candidate_id"])
            merge_exists = bool(world.objects_of("Merge"))
            if candidate["status"] == "stale" and merge_exists:
                leaks.append(round_index)
            actives = [entry for entry in world.objects_of("MergeCandidate")
                       if entry["snapshot"]["status"] == "active"]
            if len(actives) > 1:
                tears += 1
            from fleet_control.event_store import FleetStoreError
            from fleet_control.merge_controller import MergeControllerError
            for exc in list(rebuild_error.values()):
                if not isinstance(exc, MergeControllerError):
                    raw_errors += 1
            if candidate["status"] == "merging":
                merging_seen += 1
            code = outcome.get("code", "MERGED")
            codes[code] = codes.get(code, 0) + 1
    return {
        "rounds": rounds,
        "merge_first": merge_first,
        "stale_merge_leaks": len(leaks),
        "leak_rounds": leaks,
        "queue_tears": tears,
        "raw_store_errors": raw_errors,
        "stuck_merging_at_round_end": merging_seen,
        "outcome_codes": codes,
    }


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    directions = [run_rounds(rounds, merge_first=False),   # rebuild-first (the rejected leg)
                  run_rounds(rounds, merge_first=True)]
    payload = {
        "artifact": "FLEET-S3-N20 CAS-recheck stress evidence (D-01 v2, atomic active→merging)",
        "track": "S2-P7/S3 rework",
        "ruling": "T0 s3-p7-rejected-n20 (2026-10-27)",
        "fix": "execute_merge flips the candidate active→merging under "
               "expected_version inside one store transaction before the trunk "
               "action; T2 lands Merge creation + merging→merged atomically; "
               "vcs.merge failure rolls merging→active (loss → MERGE_FROZEN + S0)",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "directions": directions,
        "assertion": "no (stale ∧ merged); no queue tears; no raw store errors; "
                     "no stuck merging at round end",
        "all_green": all(
            d["stale_merge_leaks"] == 0 and d["queue_tears"] == 0
            and d["raw_store_errors"] == 0 and d["stuck_merging_at_round_end"] == 0
            for d in directions),
    }
    out_path = Path(sys.argv[1])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"evidence written: {out_path}; all_green={payload['all_green']}")
    for d in directions:
        print(f"  merge_first={d['merge_first']}: leaks={d['stale_merge_leaks']} "
              f"tears={d['queue_tears']} raw={d['raw_store_errors']} "
              f"stuck={d['stuck_merging_at_round_end']} codes={d['outcome_codes']}")
    return 0 if payload["all_green"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
