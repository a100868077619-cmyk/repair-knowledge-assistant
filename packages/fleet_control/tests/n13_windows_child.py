"""N13/N23 five-window crash child: dispatch once and SIGKILL at the window.

Spawned by test_contract_n13_windows_crash.py and
evidence_n13_five_windows.py. A real SIGKILL is mandatory (design §2.13/§2.23
⑤ — deleting rows must not simulate crashes).

Window semantics (C-11):
  W1  crash before the effect_created transaction commits (store hook I5)
      → no outbox row, no side effect;
  W2  row committed (intent, no dispatch marker), killed before marking;
  W3  dispatch marker durable, killed before the outbound call;
  W4  the call succeeded on the target (logged + fsynced), killed before
      the executed transition is recorded;
  W5  executed durable, killed before confirmation.
"""
from __future__ import annotations

import os
import signal
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from fleet_control.effect_reconciler import EffectReconciler  # noqa: E402
from fleet_control.event_store import SQLiteEventStore  # noqa: E402
from reconciler_fixture import EMPTY_SHA, FileTarget  # noqa: E402

CREATED_AT = "2026-10-24T00:01:00Z"
DISPATCH_AT = "2026-10-24T00:01:30Z"


def main() -> int:
    db_path, target_log, window = sys.argv[1], sys.argv[2], sys.argv[3]
    capability = sys.argv[4] if len(sys.argv) > 4 else "idempotent"
    key = sys.argv[5] if len(sys.argv) > 5 else "EK1"

    def store_hook(name: str, index: int | None = None) -> None:
        if window == "W1" and name == "I5":
            os.kill(os.getpid(), signal.SIGKILL)

    def reconciler_hook(name: str) -> None:
        if name == window:
            os.kill(os.getpid(), signal.SIGKILL)

    store = SQLiteEventStore(db_path, crash_hook=store_hook)
    target = FileTarget(target_log, dedupe=(capability == "idempotent"))
    reconciler = EffectReconciler(store, target, crash_hook=reconciler_hook)
    effect_id = reconciler.submit_effect(
        idempotency_key=key,
        request_digest=EMPTY_SHA,
        target_system="svc_ledger",
        target_op="post_entry",
        capability=capability,
        payload={"idempotency_key": key, "amount": 1, "workspace_id": "payload-ws"},
        created_at=CREATED_AT,
    )
    reconciler.dispatch_effect(effect_id, now=DISPATCH_AT)
    print("DISPATCHED", effect_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
