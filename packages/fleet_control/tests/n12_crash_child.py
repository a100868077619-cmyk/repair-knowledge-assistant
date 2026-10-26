"""N12 crash-injection child: run OP-X once and SIGKILL at the named point.

Spawned by test_contract_n12_crash_injection.py and
evidence_n12_crash_injection.py. A real SIGKILL is mandatory (design
§2.12 ⑤: deleting rows must not simulate crashes).
"""
from __future__ import annotations

import os
import signal
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from fleet_fixture import TASK_ID, submit_operation_specs  # noqa: E402
from fleet_control.event_store import SQLiteEventStore  # noqa: E402


def main() -> int:
    db_path = sys.argv[1]
    crash_point = sys.argv[2]

    def hook(name: str, index: int | None = None) -> None:
        if name == crash_point and (crash_point != "I3" or index == 0):
            os.kill(os.getpid(), signal.SIGKILL)

    # The parent has already prepared the baseline (Task_A at v4, running).
    # The child only executes OP-X once and dies at the named hook point.
    store = SQLiteEventStore(db_path, crash_hook=hook)
    specs, _effect, outbox = submit_operation_specs(task_version=4)
    result = store.commit_transition(
        "Task", TASK_ID, 4, specs,
        idempotency_key="K_X", request_digest="RQ_X",
        outbox_effects=[outbox],
        created_at="2026-10-24T00:01:00Z",
    )
    print("COMMITTED", result["new_version"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
