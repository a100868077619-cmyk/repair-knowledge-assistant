"""N07 namespace-takeover evidence generator (S3 DoD artifact).

Runs the FLEET-S3-N07 legs and writes a machine-readable evidence record:

    python test_n07_namespace_takeover.py's sibling: this file
    python evidence_n07_namespace_takeover.py <output.json>

Legs recorded:
  FI  — real user+pid+net namespace via unshare -Urpfn; setsid-detached
        orphans; kill of the forked namespace init; T_obs ≤ 5s survivor
        count (must be 0) with a host-side control process unaffected.
  IT  — a generation-1 CommitRecord submitted for merge after the C-08
        takeover advanced the lease to generation 2 → COMMIT_STALE_GENERATION
        (retryable=no, escalate=yes), no merge.
  CTR — unconfirmable termination (DryRunNamespaceSupervisor) →
        LEASE_UNCONFIRMED and the task forced to recovery_required.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from p2_fixture import RecordingSupervisor, TaskWorld, new_id, static_bundle  # noqa: E402
from s3_fixture import (  # noqa: E402
    NamespaceTree,
    drive_to_validating,
    evaluate,
    predicate_world,
    put_all_gates,
    put_approval,
)
from fleet_control.lease_manager import LeaseManagerError  # noqa: E402
from fleet_control.workspace_manager import DryRunNamespaceSupervisor  # noqa: E402


def fi_leg(workdir: Path) -> dict:
    tree = NamespaceTree(workdir / "ns")
    record: dict = {"leg": "FI-namespace-orphan-kill"}
    try:
        ready = tree.wait_ready(timeout_s=15)
        record["namespace_started"] = ready
        if not ready:
            record["leg_ok"] = False
            return record
        observation = tree.inner_observation()
        record["inner_view"] = observation
        before = tree.tree_pids()
        record["tree_pids_before_kill"] = len(before)
        control = subprocess.Popen(["sleep", "30"])
        tree.kill_init()
        survivors = tree.survivors_within(seconds=5.0)
        record["survivors_within_5s"] = survivors
        record["control_alive_after_ns_kill"] = control.poll() is None
        control.terminate()
        control.wait(timeout=10)
        record["leg_ok"] = (
            not survivors
            and observation.get("uid") == "0"
            and len(observation.get("links", [])) == 1
            and control.poll() is not None
        )
        return record
    finally:
        tree.cleanup()


def it_leg(workdir: Path) -> dict:
    world = predicate_world(workdir / "it")
    handle = drive_to_validating(world)
    put_all_gates(world, handle["task_id"], handle["candidate"])
    put_approval(world, handle["task_id"], handle["candidate"])
    world.taskworld.leases.takeover(
        handle["task_id"], handle["workspace_id"],
        successor_session_id=new_id(),
        supervisor=RecordingSupervisor(confirm_result=True),
        evidence_collector=lambda workspace_id, generation: static_bundle(),
        at=world.at(),
    )
    result = evaluate(world, handle["candidate_id"], commit_shas=(handle["commit_sha"],))
    merged_absent = world.objects_of("Merge") == []
    return {
        "leg": "IT-stale-generation-commit",
        "leg_ok": (result["code"] == "COMMIT_STALE_GENERATION"
                   and result["error"]["retryable"] is False
                   and result["error"]["escalate"] is True
                   and result["detail"]["lease_generation"] == 1
                   and result["detail"]["current_generation"] == 2
                   and merged_absent),
        "rejection_code": result["code"],
        "error_object": result["error"],
        "detail": result["detail"],
        "merge_objects_written": 0 if merged_absent else len(world.objects_of("Merge")),
    }


def contrast_leg(workdir: Path) -> dict:
    world = TaskWorld(workdir / "ctr")
    task_id = world.create_task()
    world.to_ready(task_id)
    workspace_id = world.create_workspace(task_id)
    session_id = new_id()
    world.dispatch(task_id, workspace_id, session_id)
    world.start_lease(workspace_id, session_id)
    world.to_running(task_id, workspace_id, session_id)
    halted = False
    try:
        world.leases.takeover(
            task_id, workspace_id,
            successor_session_id=new_id(),
            supervisor=DryRunNamespaceSupervisor(),
            evidence_collector=lambda workspace_id, generation: static_bundle(),
            at=world.at(),
        )
    except LeaseManagerError as exc:
        halted = exc.code == "LEASE_UNCONFIRMED"
        code = exc.code
    state = world.tasks.current_state(task_id)["state"]
    generations = [entry["snapshot"]["generation"] for entry in world.objects_of("Lease")]
    return {
        "leg": "CTR-unconfirmable-termination",
        "leg_ok": halted and state == "recovery_required" and generations == [1],
        "lease_error_code": code if halted else "NONE",
        "task_state": state,
        "lease_generations": generations,
    }


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    out_path = Path(sys.argv[1])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        legs = [
            fi_leg(Path(td)),
            it_leg(Path(td)),
            contrast_leg(Path(td)),
        ]
    payload = {
        "artifact": "FLEET-S3-N07 namespace-takeover fault-injection evidence",
        "track": "S2-P7/S3",
        "contract": "dev-fleet-orchestration-contracts-v1.0.0.md §C-08/§C-09 ⑤, C-14",
        "design": "fleet-s3-test-design-v0.1.md §2.7",
        "probe_basis": "WSL probe P2 (user+pid+net namespaces, kill-init) — "
                       "reports/fleet/probes/ environment fingerprints",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "legs": legs,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    failures = [leg["leg"] for leg in legs if not leg["leg_ok"]]
    print(f"evidence written: {out_path}; failing legs: {failures or 'none'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
