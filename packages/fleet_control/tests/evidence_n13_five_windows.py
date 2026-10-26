"""Five-window SIGKILL evidence generator (S2-P6 DoD).

For each C-11 crash window W1–W5 a child process performs one dispatch
cycle and dies by real SIGKILL; the parent then records the post-crash
state, runs recovery (two full scans), and writes the machine-checkable
evidence JSON to reports/fleet-s2-p6-five-window-crash-evidence.json.

Non-idempotent W3 and unknown-capability W2/W3 legs are included because
the "unknown 不重发" assertion is part of the DoD. Run from the repository
root:

    .venv/bin/python packages/fleet_control/tests/evidence_n13_five_windows.py
"""
from __future__ import annotations

import json
import signal
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from fleet_control.effect_reconciler import EffectReconciler  # noqa: E402
from fleet_control.event_store import SQLiteEventStore  # noqa: E402
from reconciler_fixture import EMPTY_SHA, FileTarget  # noqa: E402

CHILD = HERE / "n13_windows_child.py"
NOW_RECOVER = "2026-10-24T00:02:00Z"
NOW_RESCAN = "2026-10-24T00:02:30Z"

ROOT = HERE.resolve().parents[2]
OUTPUT = ROOT / "reports" / "fleet-s2-p6-five-window-crash-evidence.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_window(window: str, capability: str, key: str, workdir: Path) -> dict:
    directory = workdir / f"{window}-{capability}-{uuid.uuid4().hex}"
    db = directory / "fleet.db"
    target_log = directory / "target.jsonl"
    child = subprocess.run(
        [sys.executable, str(CHILD), str(db), str(target_log), window, capability, key],
        capture_output=True, text=True, timeout=60,
    )
    target = FileTarget(target_log, dedupe=(capability == "idempotent"))
    record: dict = {
        "capability": capability,
        "child_returncode": child.returncode,
        "killed_by_sigkill": child.returncode == -signal.SIGKILL,
        "target_business_calls_after_crash": target.business_executions(key),
        "outbox_rows_after_crash": _outbox_count(db),
        "store_certifiable_after_crash": SQLiteEventStore(db).verify_integrity()["valid"],
    }
    reconciler = EffectReconciler(SQLiteEventStore(db), target)
    first = reconciler.scan(now=NOW_RECOVER)
    second = reconciler.scan(now=NOW_RESCAN)
    record["recovery_first_scan_action"] = first[0]["action"] if first else "no_rows"
    record["recovery_second_scan_action"] = second[0]["action"] if second else "no_rows"
    record["target_business_calls_after_recovery"] = target.business_executions(key)
    row = reconciler._outbox_row(first[0]["effect_id"]) if first else None
    record["final_effect_state"] = row["state"] if row else None
    record["s1_alerts"] = sum(
        1 for entry in reconciler.audit_entries() if entry["action"] == "effect.s1_alert"
    )
    record["replay_valid_after_recovery"] = SQLiteEventStore(db).verify_integrity()["valid"]
    record["verdict"] = _judge(window, capability, record)
    return record


def _outbox_count(db: Path) -> int:
    import sqlite3

    with sqlite3.connect(db) as connection:
        return connection.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]


def _judge(window: str, capability: str, record: dict) -> str:
    if not record["killed_by_sigkill"]:
        return "FAIL: child was not SIGKILLed"
    if not record["replay_valid_after_recovery"]:
        return "FAIL: replay does not certify the recovered store"
    if capability == "unknown":
        # unknown 从严: recovery must dispose WITHOUT any send, alert raised.
        ok = (record["target_business_calls_after_crash"] == 0
              and record["target_business_calls_after_recovery"] == 0
              and record["final_effect_state"] == "manual_disposition"
              and record["s1_alerts"] >= 1)
        return "PASS" if ok else f"FAIL: {record}"
    if window == "W1":
        ok = (record["outbox_rows_after_crash"] == 0
              and record["target_business_calls_after_recovery"] == 0)
    elif window == "W2":
        ok = (record["target_business_calls_after_recovery"] == 1
              and record["final_effect_state"] == "confirmed")
    elif window == "W3" and capability == "idempotent":
        ok = (record["target_business_calls_after_recovery"] == 1
              and record["final_effect_state"] == "confirmed")
    elif window == "W3":
        # non_idempotent / unknown: never re-sent, human disposition.
        ok = (record["target_business_calls_after_crash"]
              == record["target_business_calls_after_recovery"]
              and record["final_effect_state"] == "manual_disposition"
              and record["s1_alerts"] >= 1)
    elif window == "W4":
        ok = (record["target_business_calls_after_crash"] == 1
              and record["target_business_calls_after_recovery"] == 1
              and record["final_effect_state"] == "confirmed")
    else:  # W5
        ok = (record["recovery_second_scan_action"] == "immune"
              and record["target_business_calls_after_recovery"] == 1
              and record["final_effect_state"] == "confirmed")
    return "PASS" if ok else f"FAIL: {record}"


def main() -> int:
    with tempfile.TemporaryDirectory() as name:
        workdir = Path(name)
        evidence = {
            "generated_at": utc_now(),
            "deliverable": "S2-P6 Effect Reconciler — C-11 five crash windows",
            "method": "child-process dispatch with real SIGKILL at each window "
                      "(n13_windows_child.py), fsynced F-TARGET call log as the "
                      "side-effect source of truth, two recovery scans, full "
                      "replay certification after recovery",
            "windows": {
                "W1": run_window("W1", "idempotent", "EK1", workdir),
                "W2": run_window("W2", "idempotent", "EK1", workdir),
                "W3_idempotent": run_window("W3", "idempotent", "EK1", workdir),
                "W3_non_idempotent": run_window("W3", "non_idempotent", "EK2", workdir),
                # unknown has no W3 window (it never marks/dispatches); the
                # strict unknown legs are recovered from the W2 crash state.
                "W2_unknown": run_window("W2", "unknown", "EKW", workdir),
                "W4": run_window("W4", "idempotent", "EK1", workdir),
                "W5": run_window("W5", "idempotent", "EK1", workdir),
            },
        }
    evidence["all_pass"] = all(
        entry["verdict"] == "PASS" for entry in evidence["windows"].values()
    )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({name: entry["verdict"] for name, entry in evidence["windows"].items()},
                     indent=2, sort_keys=True))
    print(f"all_pass={evidence['all_pass']} → {OUTPUT}")
    return 0 if evidence["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
