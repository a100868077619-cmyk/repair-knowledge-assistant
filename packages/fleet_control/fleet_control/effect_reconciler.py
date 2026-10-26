"""Fleet Effect Reconciler — frozen contract v1.0.0 §C-11 + §C-02 implementation.

S2-P6 deliverable (parallel-track registry §1.1, claimed 2026-10-26). Owns
the side-effect half of the control plane on top of the P1 EventStore:

  - dispatch marking: ``dispatch_started_at`` is persisted via a dedicated
    ``effect_dispatch_marked`` event (state stays ``intent``) BEFORE any
    outbound call; the event type is reserved for that first write (C-10).
  - the five crash windows of C-11 and their recovery obligations:
      W1 crash before the effect transaction commits → no row, no side
         effect, nothing to recover;
      W2 ``intent`` without dispatch marker → safe first dispatch under the
         original key;
      W3 marker persisted, call outcome unknown → reconcile first;
      W4 call succeeded but success was never recorded → reconcile first;
      W5 ``executed`` not yet ``confirmed`` → reconcile first.
  - reconciliation decision table: target-key lookup success → ``confirmed``
    (confirmation always requires target-side query evidence, never our own
    send response alone); definite failure → ``retry`` with backoff
    ``next_action_at = now + min(30s × 2^attempts, 1h)``; not-found or
    uncertain → ``manual_disposition`` + S1 alert. ``confirmed`` is immune
    to replay: rescans never touch it again.
  - capability strictness: ``unknown`` capability is handled like
    ``non_idempotent`` — query first, and never send on not-found/unknown;
    ``non_idempotent`` effects with a dispatch marker are likewise never
    re-sent (N23). ``idempotent`` effects in W3/W4 may be recovered by one
    controlled re-dispatch under the original key after reconciliation
    finds nothing (S3 design N23 contrast leg; the target dedupes).
  - attempts/next_action_at are outbox scheduling projection columns: every
    update rides a persisted event carrying the complete 14-column
    ``outbox_snapshot`` (C-10 ③) — the reconciler never writes the outbox
    table directly.
  - restricted recovery (C-02 freeze period): only pre-freeze, explicitly
    authorized compensation effects may be recovered, behind six checks —
    ① target verification ② authorization verification ③ lease/generation
    verification ④ single-flight control ⑤ audit ⑥ reconcile-before-
    dispatch. Ordinary ``scan`` processing is paused in recovery mode.

The dispatcher/reconciler is a control-plane singleton (C-11): in-process
single-flight is enforced here per effect; cross-process exclusivity is the
control plane's deployment obligation. The outbound target is an injected
``TargetAdapter``; no real target ships with this module (DEC-002 keeps the
provider matrix empty — test adapters live in the test fixtures only).

Registered implementation readings (for T1 review, see the S2-P6 report):
  - confirmation rule above (``confirmed`` only from target query evidence);
  - backoff uses the post-increment attempts value, so the first retry waits
    30s × 2^1 = 60s (literal C-10 ③ reading);
  - the retry budget that bounds ``retry`` scheduling is a constructor
    parameter (``max_scheduled_retries``) because C-11 defers the effect
    retry budget to the control plane; exhaustion lands in
    ``manual_disposition`` + S1 alert, never in silent abandonment.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from .event_store import canonical_json

POLICY_VERSION = "fleet.effect.v1"

CAPABILITIES = ("idempotent", "non_idempotent", "unknown")
EFFECT_ACTIVE_STATES = ("intent", "executed", "retry")
EFFECT_TERMINAL_STATES = ("reconciled", "manual_disposition")

BASE_BACKOFF_SECONDS = 30
CAP_BACKOFF_SECONDS = 3600

_WINDOW_OF_STATE = {"intent": "W3", "executed": "W5", "retry": "W3"}
_DISPOSAL_REASON = {
    "not_found": "target has no trace of the effect; re-sending is forbidden for this capability",
    "unknown": "target lookup is inconclusive; human disposition required",
}


class EffectReconcilerError(RuntimeError):
    """Fail-closed reconciler refusal with a stable module-local code.

    Contract-cataloged outcomes (manual_disposition, retry) are state
    transitions, not errors; these codes cover the restricted-recovery
    gate and input validation, which C-14 leaves to the implementation.
    """

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def next_backoff_seconds(attempts: int) -> int:
    """C-11/C-10 ③ backoff: ``min(30s × 2^attempts, 1h)`` for attempts ≥ 0."""
    if attempts < 0:
        raise ValueError("attempts must be non-negative")
    return min(BASE_BACKOFF_SECONDS * (2 ** attempts), CAP_BACKOFF_SECONDS)


def _parse_time(value: str) -> datetime:
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed


def _format_time(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def utc_now() -> str:
    return _format_time(datetime.now(timezone.utc))


class TargetAdapter:
    """Outbound target seam. Subclasses speak for exactly one system/op.

    ``query`` answers "did the effect already happen?" and must return one
    of ``found_success`` / ``not_found`` / ``unknown``; ``execute`` performs
    the side effect and returns ``success`` / ``definite_failure`` /
    ``unknown``. Adapters must never raise for domain outcomes — an
    exception means the outcome could not be learned and is treated as
    unknown (reconcile-first), never retried blindly.
    """

    system: str = ""
    op: str = ""

    def declares(self, system: str, op: str) -> bool:
        return self.system == system and self.op == op

    def query(self, idempotency_key: str, request_digest: str) -> dict[str, Any]:
        raise NotImplementedError

    def execute(self, payload_json: str) -> dict[str, Any]:
        raise NotImplementedError


class EffectReconciler:
    """Drives Effect objects/outbox rows through §C-11 safely."""

    def __init__(
        self,
        store,
        target: TargetAdapter,
        *,
        actor: str = "control_plane",
        policy_version: str = POLICY_VERSION,
        max_scheduled_retries: int = 5,
        alert_sink: Callable[[dict[str, Any]], None] | None = None,
        crash_hook: Callable[[str], None] | None = None,
    ) -> None:
        self.store = store
        self.target = target
        self.actor = actor
        self.policy_version = policy_version
        self.max_scheduled_retries = max_scheduled_retries
        self.alert_sink = alert_sink
        self.crash_hook = crash_hook
        # Single-flight (C-02 check ④) is per (store, effect) for the whole
        # process: every reconciler instance shares one lock registry, so
        # concurrent dispatcher/reconciler objects cannot double-send.
        self._locks_guard = EffectReconciler._locks_guard
        self._locks = EffectReconciler._process_locks

    _locks_guard = threading.Lock()
    _process_locks: dict[tuple[str, str], threading.Lock] = {}

    # ── public workflow ─────────────────────────────────────────────────

    def submit_effect(
        self,
        *,
        effect_id: str | None = None,
        idempotency_key: str,
        request_digest: str,
        target_system: str,
        target_op: str,
        capability: str,
        payload: dict[str, Any],
        created_at: str | None = None,
    ) -> str:
        """Persist a new Effect (state ``intent``) plus its 1:1 outbox row."""
        if capability not in CAPABILITIES:
            raise EffectReconcilerError("EFFECT_INPUT_INVALID", f"capability must be one of {CAPABILITIES}")
        if not isinstance(payload, dict):
            raise EffectReconcilerError("EFFECT_INPUT_INVALID", "payload must be a JSON object")
        effect_id = effect_id or str(uuid.uuid4())
        at = created_at or utc_now()
        effect, outbox = self._initial_snapshots(
            effect_id=effect_id, idempotency_key=idempotency_key, request_digest=request_digest,
            target_system=target_system, target_op=target_op, capability=capability,
            payload_json=canonical_json(payload), at=at,
        )
        spec = {
            "type": "effect_created",
            "object_type": "Effect",
            "object_id": effect_id,
            "actor": self.actor,
            "version_before": None,
            "version_after": 1,
            "object_snapshot": effect,
            "outbox_snapshot": outbox,
        }
        self.store.commit_transition(
            "Effect", effect_id, 1, [spec],
            idempotency_key=f"fx-create:{effect_id}",
            request_digest=self._operation_digest(effect_id, "create", 1, at),
            outbox_effects=[outbox],
            created_at=at,
        )
        self._audit("effect.created", {"effect_id": effect_id, "capability": capability}, at)
        return effect_id

    def dispatch_effect(self, effect_id: str, *, now: str | None = None) -> dict[str, Any]:
        """Advance one effect by exactly one safe step (C-11 windows)."""
        at = now or utc_now()
        with self._flight(effect_id) as acquired:
            if not acquired:
                return {"effect_id": effect_id, "action": "skipped_in_flight"}
            row = self._outbox_row(effect_id)
            if row is None:
                # W1: the effect transaction never committed — no record, no
                # side effect, nothing to recover.
                return {"effect_id": effect_id, "window": "W1", "action": "nothing_to_do"}
            state = row["state"]
            marked = row["dispatch_started_at"] is not None
            capability = row["idempotency_capability"]
            if state in EFFECT_TERMINAL_STATES:
                return {"effect_id": effect_id, "action": "terminal_noop"}
            if state == "confirmed":
                # confirmed 免疫重放: a rescan never re-executes or re-queries.
                return {"effect_id": effect_id, "action": "immune"}
            if state == "intent" and not marked:
                self._hook("W2")
                if capability == "unknown":
                    return self._query_first_strict(effect_id, row, at)
                return self._first_dispatch(effect_id, row, at)
            if state == "intent" and marked:
                return self._reconcile_first(effect_id, row, at)
            if state == "executed":
                return self._reconcile_first(effect_id, row, at)
            # state == retry
            if row["next_action_at"] is None:
                return self._reconcile_first(effect_id, row, at)
            if at < row["next_action_at"]:
                return {"effect_id": effect_id, "action": "not_due",
                        "next_action_at": row["next_action_at"]}
            return self._retry_dispatch(effect_id, row, at)

    def reconcile_effect(self, effect_id: str, *, now: str | None = None) -> dict[str, Any]:
        """Reconcile-first entry point (W3/W4/W5 recovery semantics)."""
        at = now or utc_now()
        with self._flight(effect_id) as acquired:
            if not acquired:
                return {"effect_id": effect_id, "action": "skipped_in_flight"}
            row = self._outbox_row(effect_id)
            if row is None:
                return {"effect_id": effect_id, "window": "W1", "action": "nothing_to_do"}
            if row["state"] == "confirmed":
                return {"effect_id": effect_id, "action": "immune"}
            if row["state"] in EFFECT_TERMINAL_STATES:
                return {"effect_id": effect_id, "action": "terminal_noop"}
            return self._reconcile_first(effect_id, row, at)

    def scan(self, *, now: str | None = None, recovery_mode: bool = False) -> list[dict[str, Any]]:
        """Pump the outbox. In recovery mode ordinary dispatch is paused."""
        at = now or utc_now()
        results = []
        for row in self._outbox_rows():
            effect_id = row["effect_id"]
            state = row["state"]
            if state in EFFECT_TERMINAL_STATES:
                results.append({"effect_id": effect_id, "action": "terminal_noop"})
                continue
            if state == "confirmed":
                results.append({"effect_id": effect_id, "action": "immune"})
                continue
            if recovery_mode:
                results.append({"effect_id": effect_id, "action": "paused_by_recovery_mode"})
                continue
            if state == "retry" and row["next_action_at"] is not None and at < row["next_action_at"]:
                results.append({"effect_id": effect_id, "action": "not_due",
                                "next_action_at": row["next_action_at"]})
                continue
            results.append(self.dispatch_effect(effect_id, now=at))
        return results

    def restricted_recovery(self, effect_id: str, *, authorization: dict[str, Any], now: str | None = None) -> dict[str, Any]:
        """C-02 restricted recovery behind the six checks.

        ``authorization`` must carry non-empty ``approver``/``basis``, the
        ``freeze_started_at`` instant, the ``workspace_id`` and
        ``lease_generation`` the compensation was created under, and list
        the effect id. Checks ①–⑤ gate entry; check ⑥ forces
        reconcile-before-dispatch semantics for the whole restricted path.
        """
        at = now or utc_now()
        row = self._outbox_row(effect_id)
        if row is None:
            raise EffectReconcilerError("RECONCILE_UNKNOWN_EFFECT", f"no outbox row for {effect_id}")
        # ① target verification: the adapter must speak for the declared target.
        if not self.target.declares(row["target_system"], row["target_op"]):
            raise EffectReconcilerError(
                "RECONCILE_TARGET_MISMATCH",
                f"adapter {self.target.system}/{self.target.op} does not declare "
                f"{row['target_system']}/{row['target_op']}",
            )
        # ② authorization verification.
        self._check_authorization(authorization, effect_id, row, at)
        # ③ lease/generation verification (fencing: a stale generation never runs).
        payload = json.loads(row["payload_json"])
        if (
            payload.get("workspace_id") != authorization.get("workspace_id")
            or payload.get("lease_generation") != authorization.get("lease_generation")
        ):
            raise EffectReconcilerError(
                "RECONCILE_GENERATION_STALE",
                "authorization workspace/generation does not match the effect payload",
            )
        # ⑤ audit the gate entry (④ single-flight wraps the whole run below;
        # ⑥ reconcile-before-dispatch is the restricted code path itself).
        self._audit("effect.restricted_recovery_authorized", {
            "effect_id": effect_id,
            "approver": authorization["approver"],
            "workspace_id": authorization["workspace_id"],
            "lease_generation": authorization["lease_generation"],
        }, at)
        with self._flight(effect_id) as acquired:
            if not acquired:
                return {"effect_id": effect_id, "action": "skipped_in_flight"}
            row = self._outbox_row(effect_id)
            if row["state"] == "confirmed":
                return {"effect_id": effect_id, "action": "immune"}
            if row["state"] in EFFECT_TERMINAL_STATES:
                return {"effect_id": effect_id, "action": "terminal_noop"}
            if row["state"] == "intent" and row["dispatch_started_at"] is None:
                # ⑥ nothing was ever dispatched: reconciliation only; the
                # restricted path never performs a first send.
                query = self._call_query(row, at)
                if query["status"] == "found_success":
                    result = self._confirm_from_evidence(effect_id, row, at, query)
                else:
                    result = self._dispose(effect_id, row, at,
                                           reason="restricted recovery never sends an undispatched effect")
            else:
                result = self._reconcile_first(effect_id, row, at)
            self._audit("effect.restricted_recovery_result",
                        {"effect_id": effect_id, "action": result.get("action")}, at)
            return result

    # ── window handlers ─────────────────────────────────────────────────

    def _first_dispatch(self, effect_id: str, row: dict[str, Any], at: str) -> dict[str, Any]:
        # Persist the dispatch marker BEFORE the outbound call; the state
        # stays intent (C-11 dispatch marking).
        self._mark_dispatch(effect_id, row, at)
        row = self._outbox_row(effect_id)  # the marker advanced the version
        self._hook("W3")
        outcome = self._call_execute(row)
        self._hook("W4")
        return self._apply_execute_outcome(effect_id, row, outcome, at)

    def _retry_dispatch(self, effect_id: str, row: dict[str, Any], at: str) -> dict[str, Any]:
        outcome = self._call_execute(row)
        return self._apply_execute_outcome(effect_id, row, outcome, at)

    def _query_first_strict(self, effect_id: str, row: dict[str, Any], at: str) -> dict[str, Any]:
        """unknown capability: query first; never send on not-found/unknown."""
        query = self._call_query(row, at)
        if query["status"] == "found_success":
            return self._confirm_from_evidence(effect_id, row, at, query)
        return self._dispose(
            effect_id, row, at,
            reason="unknown capability: target lookup did not prove success; sending is forbidden",
        )

    def _reconcile_first(self, effect_id: str, row: dict[str, Any], at: str) -> dict[str, Any]:
        """W3/W4/W5 recovery: the target is asked before anything is sent."""
        query = self._call_query(row, at)
        if query["status"] == "found_success":
            return self._confirm_from_evidence(effect_id, row, at, query)
        if query["status"] == "not_found" and row["idempotency_capability"] == "idempotent":
            # Controlled re-dispatch under the original key (N23 contrast
            # leg): the target dedupes, so the business side effect stays 1.
            outcome = self._call_execute(row)
            return self._apply_execute_outcome(effect_id, row, outcome, at)
        return self._dispose(effect_id, row, at, reason=_DISPOSAL_REASON[query["status"]])

    def _apply_execute_outcome(
        self, effect_id: str, row: dict[str, Any], outcome: dict[str, Any], at: str
    ) -> dict[str, Any]:
        if outcome["status"] == "success":
            return self._record_executed(effect_id, row, at, target_ref=outcome.get("target_ref"))
        if outcome["status"] == "definite_failure":
            return self._schedule_retry(effect_id, row, at)
        # Unknown outcome: leave the effect in the reconcile-first lane and
        # never fabricate a result. From retry the attempt is marked
        # indeterminate (next_action_at cleared) so the scanner reconciles.
        if row["state"] == "retry":
            self._write_effect_operation(
                effect_id, row, at, purpose="retry-indeterminate",
                specs=[self._changed_spec(
                    effect_id, row,
                    outbox_changes={"attempts": row["attempts"] + 1, "next_action_at": None}, at=at,
                )],
            )
        return {"effect_id": effect_id, "action": "deferred_to_reconciliation", "window": "W3"}

    # ── state machinery ─────────────────────────────────────────────────

    def _confirm_from_evidence(self, effect_id: str, row: dict[str, Any], at: str, query: dict[str, Any]) -> dict[str, Any]:
        """Target-side evidence proves execution: reach confirmed legally.

        intent → executed → confirmed / retry → executed → confirmed /
        executed → confirmed, in one keyed operation on the single Effect
        aggregate.
        """
        state = row["state"]
        version = row["_version"]
        executed = self._snapshots_for_state(row, "executed", at, attempts=row["attempts"] + 1,
                                             target_ref=query.get("target_ref"))
        confirmed_effect = dict(executed["effect"])
        confirmed_effect["state"] = "confirmed"
        confirmed_effect["updated_at"] = at
        confirmed_effect["reconciliation_notes"] = query.get("detail") or "confirmed by target-side lookup"
        confirmed_outbox = dict(executed["outbox"])
        confirmed_outbox["state"] = "confirmed"
        confirmed_outbox["updated_at"] = at
        specs = []
        if state in ("intent", "retry"):
            specs.append(self._state_spec(effect_id, version, executed["effect"], executed["outbox"],
                                          state, "executed"))
            version += 1
        specs.append(self._state_spec(effect_id, version, confirmed_effect, confirmed_outbox,
                                      "executed", "confirmed"))
        self._write_effect_operation(effect_id, row, at, purpose="confirm", specs=specs)
        self._audit("effect.confirmed", {"effect_id": effect_id, "evidence": query.get("detail")}, at)
        return {"effect_id": effect_id, "action": "confirmed", "window": _WINDOW_OF_STATE.get(state)}

    def _record_executed(self, effect_id: str, row: dict[str, Any], at: str, *, target_ref: str | None) -> dict[str, Any]:
        from_state = row["state"]
        if from_state == "executed":
            # Controlled re-dispatch of an already-executed effect (W5
            # recovery, target had lost the entry): no state migration
            # happened, so the fresh evidence rides object_changed (C-10 ③),
            # never a synthetic executed→executed state_transition.
            spec = self._changed_spec(
                effect_id, row,
                outbox_changes={"attempts": row["attempts"] + 1, "target_ref": target_ref}, at=at,
            )
            specs = [spec]
        else:
            snapshots = self._snapshots_for_state(row, "executed", at, attempts=row["attempts"] + 1,
                                                  target_ref=target_ref)
            specs = [self._state_spec(effect_id, row["_version"], snapshots["effect"], snapshots["outbox"],
                                      from_state, "executed")]
        self._write_effect_operation(effect_id, row, at, purpose="executed", specs=specs)
        self._audit("effect.executed", {"effect_id": effect_id, "target_ref": target_ref}, at)
        # W5 injection point: executed is durable, confirmation has not run.
        self._hook("W5")
        return {"effect_id": effect_id, "action": "executed", "window": "W2"}

    def _schedule_retry(self, effect_id: str, row: dict[str, Any], at: str) -> dict[str, Any]:
        from_state = row["state"]
        version = row["_version"]
        new_attempts = row["attempts"] + 1
        if new_attempts > self.max_scheduled_retries:
            return self._dispose(effect_id, row, at, reason="retry budget exhausted")
        delay = next_backoff_seconds(new_attempts)
        next_action_at = _format_time(_parse_time(at) + timedelta(seconds=delay))
        specs = []
        if from_state == "retry":
            # Legality: record the attempt (retry→executed), then reschedule
            # (executed→retry) — C-11 has no retry→retry edge.
            executed = self._snapshots_for_state(row, "executed", at, attempts=new_attempts)
            rescheduled = self._snapshots_for_state(row, "retry", at, attempts=new_attempts,
                                                    next_action_at=next_action_at)
            specs.append(self._state_spec(effect_id, version, executed["effect"], executed["outbox"],
                                          "retry", "executed"))
            specs.append(self._state_spec(effect_id, version + 1, rescheduled["effect"],
                                          rescheduled["outbox"], "executed", "retry"))
        else:
            snapshots = self._snapshots_for_state(row, "retry", at, attempts=new_attempts,
                                                  next_action_at=next_action_at)
            specs.append(self._state_spec(effect_id, version, snapshots["effect"], snapshots["outbox"],
                                          from_state, "retry"))
        self._write_effect_operation(effect_id, row, at, purpose="retry-schedule", specs=specs)
        self._audit("effect.retry_scheduled", {
            "effect_id": effect_id, "attempts": new_attempts,
            "next_action_at": next_action_at, "backoff_seconds": delay,
        }, at)
        return {"effect_id": effect_id, "action": "retry_scheduled",
                "attempts": new_attempts, "next_action_at": next_action_at,
                "backoff_seconds": delay}

    def _dispose(self, effect_id: str, row: dict[str, Any], at: str, *, reason: str) -> dict[str, Any]:
        from_state = row["state"]
        snapshots = self._snapshots_for_state(row, "manual_disposition", at)
        snapshots["effect"]["reconciliation_notes"] = reason
        specs = [self._state_spec(effect_id, row["_version"], snapshots["effect"], snapshots["outbox"],
                                  from_state, "manual_disposition")]
        self._write_effect_operation(effect_id, row, at, purpose="dispose", specs=specs)
        self._audit("effect.manual_disposition", {"effect_id": effect_id, "reason": reason}, at)
        self._alert(effect_id, reason, at)
        return {"effect_id": effect_id, "action": "manual_disposition", "reason": reason}

    def _mark_dispatch(self, effect_id: str, row: dict[str, Any], at: str) -> None:
        effect_snapshot = self._effect_snapshot(effect_id)
        effect_snapshot["dispatch_started_at"] = at
        effect_snapshot["updated_at"] = at
        outbox_snapshot = self._outbox_snapshot_of(row)
        outbox_snapshot["dispatch_started_at"] = at
        outbox_snapshot["updated_at"] = at
        spec = {
            "type": "effect_dispatch_marked",
            "object_type": "Effect",
            "object_id": effect_id,
            "actor": self.actor,
            "version_before": row["_version"],
            "version_after": row["_version"] + 1,
            "from_state": "intent",
            "to_state": "intent",
            "object_snapshot": effect_snapshot,
            "outbox_snapshot": outbox_snapshot,
        }
        self._write_effect_operation(effect_id, row, at, purpose="mark", specs=[spec])

    # ── snapshot/spec builders ──────────────────────────────────────────

    def _initial_snapshots(self, *, effect_id, idempotency_key, request_digest, target_system,
                           target_op, capability, payload_json, at) -> tuple[dict[str, Any], dict[str, Any]]:
        effect = {
            "effect_id": effect_id,
            "idempotency_key": idempotency_key,
            "request_digest": request_digest,
            "target": {"system": target_system, "op": target_op},
            "idempotency_capability": capability,
            "state": "intent",
            "created_at": at,
            "dispatch_started_at": None,
            "updated_at": at,
            # C-01 Effect.target_ref/reconciliation_notes are non-nullable
            # strings: the keys stay absent until a real value exists.
        }
        outbox = {
            "effect_id": effect_id,
            "idempotency_key": idempotency_key,
            "request_digest": request_digest,
            "state": "intent",
            "attempts": 0,
            "next_action_at": None,
            "payload_json": payload_json,
            "created_at": at,
            "updated_at": at,
            "target_system": target_system,
            "target_op": target_op,
            "idempotency_capability": capability,
            "dispatch_started_at": None,
            "target_ref": None,
        }
        return effect, outbox

    def _snapshots_for_state(
        self, row: dict[str, Any], state: str, at: str, *,
        attempts: int | None = None, next_action_at: Any = "__keep__",
        target_ref: str | None | object = "__keep__",
    ) -> dict[str, Any]:
        effect = self._effect_snapshot(row["effect_id"])
        effect["state"] = state
        effect["updated_at"] = at
        outbox = self._outbox_snapshot_of(row)
        outbox["state"] = state
        outbox["updated_at"] = at
        if attempts is not None:
            outbox["attempts"] = attempts
        if next_action_at != "__keep__":
            outbox["next_action_at"] = next_action_at
        if target_ref != "__keep__":
            outbox["target_ref"] = target_ref
            if target_ref is not None:
                effect["target_ref"] = target_ref
        return {"effect": effect, "outbox": outbox}

    @staticmethod
    def _outbox_snapshot_of(row: dict[str, Any]) -> dict[str, Any]:
        snapshot = dict(row)
        snapshot.pop("_version", None)
        return snapshot

    def _state_spec(self, effect_id: str, version_before: int, effect_snapshot: dict[str, Any],
                    outbox_snapshot: dict[str, Any], from_state: str, to_state: str) -> dict[str, Any]:
        return {
            "type": "state_transition",
            "object_type": "Effect",
            "object_id": effect_id,
            "actor": self.actor,
            "version_before": version_before,
            "version_after": version_before + 1,
            "from_state": from_state,
            "to_state": to_state,
            "object_snapshot": effect_snapshot,
            "outbox_snapshot": outbox_snapshot,
        }

    def _changed_spec(self, effect_id: str, row: dict[str, Any], *, outbox_changes: dict[str, Any], at: str) -> dict[str, Any]:
        effect_snapshot = self._effect_snapshot(effect_id)
        effect_snapshot["updated_at"] = at
        outbox_snapshot = self._outbox_snapshot_of(row)
        outbox_snapshot.update(outbox_changes)
        outbox_snapshot["updated_at"] = at
        version_before = row["_version"]
        return {
            "type": "object_changed",
            "object_type": "Effect",
            "object_id": effect_id,
            "actor": self.actor,
            "version_before": version_before,
            "version_after": version_before + 1,
            "object_snapshot": effect_snapshot,
            "outbox_snapshot": outbox_snapshot,
        }

    def _write_effect_operation(self, effect_id: str, row: dict[str, Any], at: str, *,
                                purpose: str, specs: list[dict[str, Any]]) -> dict[str, Any]:
        expected_version = row["_version"]
        # Multi-spec operations carry sequential version pairs; the store's
        # dry run cross-checks them against the transaction-local chain.
        return self.store.commit_transition(
            "Effect", effect_id, expected_version, specs,
            idempotency_key=f"fx:{effect_id}:{purpose}:v{expected_version}",
            request_digest=self._operation_digest(effect_id, purpose, expected_version, at),
            created_at=at,
        )

    @staticmethod
    def _operation_digest(effect_id: str, purpose: str, version: int, at: str) -> str:
        material = canonical_json({
            "effect_id": effect_id, "purpose": purpose, "version": version, "at": at,
        })
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    # ── store access ────────────────────────────────────────────────────

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.store.db_path, timeout=self.store.busy_timeout_ms / 1000.0)
        connection.row_factory = sqlite3.Row
        return connection

    def _outbox_row(self, effect_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM outbox WHERE effect_id=?", (effect_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["_version"] = self._effect_version(effect_id)
        return result

    def _outbox_rows(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = [dict(row) for row in connection.execute("SELECT * FROM outbox ORDER BY created_at, effect_id")]
        for row in rows:
            row["_version"] = self._effect_version(row["effect_id"])
        return rows

    def _effect_version(self, effect_id: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT version FROM objects WHERE object_type='Effect' AND object_id=?", (effect_id,)
            ).fetchone()
        if row is None:
            raise EffectReconcilerError("RECONCILE_UNKNOWN_EFFECT", f"Effect object {effect_id} is missing")
        return int(row["version"])

    def _effect_snapshot(self, effect_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT state_json FROM objects WHERE object_type='Effect' AND object_id=?", (effect_id,)
            ).fetchone()
        if row is None:
            raise EffectReconcilerError("RECONCILE_UNKNOWN_EFFECT", f"Effect object {effect_id} is missing")
        return json.loads(row["state_json"])

    def _call_query(self, row: dict[str, Any], at: str) -> dict[str, Any]:
        try:
            outcome = self.target.query(row["idempotency_key"], row["request_digest"])
        except Exception as exc:  # noqa: BLE001 — an unreachable target is
            # outcome-unknown by definition; reconciliation stays honest.
            outcome = {"status": "unknown", "target_ref": None, "detail": f"query failed: {exc}"}
        if outcome.get("status") not in ("found_success", "not_found", "unknown"):
            raise EffectReconcilerError("EFFECT_INPUT_INVALID",
                                        f"adapter returned an invalid query status: {outcome!r}")
        self._audit("effect.target_queried",
                    {"effect_id": row["effect_id"], "status": outcome.get("status")}, at)
        return outcome

    def _call_execute(self, row: dict[str, Any]) -> dict[str, Any]:
        try:
            outcome = self.target.execute(row["payload_json"])
        except Exception as exc:  # noqa: BLE001 — see _call_query.
            outcome = {"status": "unknown", "target_ref": None, "detail": f"execute failed: {exc}"}
        if outcome.get("status") not in ("success", "definite_failure", "unknown"):
            raise EffectReconcilerError("EFFECT_INPUT_INVALID",
                                        f"adapter returned an invalid execute status: {outcome!r}")
        return outcome

    # ── gates, audit, alerts ────────────────────────────────────────────

    def _check_authorization(self, authorization: dict[str, Any], effect_id: str, row: dict[str, Any], at: str) -> None:
        def fail(message: str) -> None:
            self._audit("effect.restricted_recovery_denied", {"effect_id": effect_id, "reason": message}, at)
            raise EffectReconcilerError("RECONCILE_NOT_AUTHORIZED", message)

        if not isinstance(authorization, dict):
            fail("authorization must be an object")
        for field in ("approver", "basis", "freeze_started_at", "workspace_id", "lease_generation"):
            value = authorization.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                fail(f"authorization.{field} is required")
        effect_ids = authorization.get("effect_ids")
        if not isinstance(effect_ids, list) or effect_id not in effect_ids:
            fail("effect is not listed in authorization.effect_ids")
        try:
            freeze_started = _parse_time(authorization["freeze_started_at"])
            created = _parse_time(row["created_at"])
        except ValueError as exc:
            fail(f"authorization timestamps are invalid: {exc}")
        if created >= freeze_started:
            fail("only effects persisted before the freeze may be recovered")
        if not isinstance(authorization["lease_generation"], int) or authorization["lease_generation"] < 1:
            fail("authorization.lease_generation must be a positive integer")

    @contextmanager
    def _flight(self, effect_id: str):
        key = (str(Path(self.store.db_path).resolve()), effect_id)
        with self._locks_guard:
            lock = self._locks.setdefault(key, threading.Lock())
        acquired = lock.acquire(blocking=False)
        try:
            yield acquired
        finally:
            if acquired:
                lock.release()

    def _audit(self, action: str, detail: dict[str, Any], at: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO audit_log(at,actor,action,detail_json,policy_version) VALUES(?,?,?,?,?)",
                (at, self.actor, action, canonical_json(detail), self.policy_version),
            )

    def audit_entries(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            return [
                dict(row)
                for row in connection.execute(
                    "SELECT seq,at,actor,action,detail_json,policy_version FROM audit_log ORDER BY seq"
                )
            ]

    def _alert(self, effect_id: str, reason: str, at: str) -> None:
        alert = {"level": "S1", "effect_id": effect_id, "reason": reason, "at": at}
        if self.alert_sink is not None:
            self.alert_sink(alert)
        self._audit("effect.s1_alert", alert, at)

    def _hook(self, name: str) -> None:
        if self.crash_hook is not None:
            self.crash_hook(name)
