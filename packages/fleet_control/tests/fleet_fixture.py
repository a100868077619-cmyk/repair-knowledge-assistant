"""Shared synthetic fixtures for fleet_control S2-P1 tests.

All data is synthetic; identifiers reuse the contract's fixed test-vector
namespace (v1.0.0 §C-12) so vector assertions stay in one place.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_control.event_store import (  # noqa: E402,F401
    SQLiteEventStore,
    FleetStoreError,
    canonical_json,
    hash_checkpoint,
    hash_span,
)

TASK_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c10"
TASK_B = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c11"
# Contract vector 1 (C-12) uses this task_id inside span.refs.
SPAN_REFS_TASK = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02"
TRACE_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01"
SPAN_ID_1 = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c03"
SPAN_ID_2 = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c04"
EFFECT_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c20"
WORKSPACE_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c30"
BASE_COMMIT = "0" * 40
EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SPAN_VECTOR_PREV = "c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588"
SPAN_VECTOR_HASH = "7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91"

T0 = "2026-10-24T00:00:00Z"


def task_snapshot(state="draft", *, task_id=TASK_ID, title="Synthetic task"):
    return {
        "task_id": task_id,
        "title": title,
        "intent": "Synthetic S2-P1 contract test task",
        "risk_level": "low",
        "allowed_paths": ["docs/design"],
        "acceptance": {"criteria": ["transition committed"]},
        "budget": {
            "max_tokens": 1000,
            "max_cost": {"amount": 0, "currency": "USD"},
            "max_wall_ms": 1000,
            "max_attempts": 1,
        },
        "state": state,
        "base_commit": BASE_COMMIT,
    }


def created_spec(snapshot, *, object_type="Task", object_id=None, actor="control_plane"):
    return {
        "type": "object_created",
        "object_type": object_type,
        "object_id": object_id or snapshot["task_id"],
        "actor": actor,
        "version_before": None,
        "version_after": 1,
        "object_snapshot": snapshot,
    }


def transition_spec(snapshot, *, from_state, to_state, version_before, object_type="Task",
                    object_id=None, actor="control_plane"):
    return {
        "type": "state_transition",
        "object_type": object_type,
        "object_id": object_id or snapshot.get("task_id"),
        "actor": actor,
        "version_before": version_before,
        "version_after": version_before + 1,
        "from_state": from_state,
        "to_state": to_state,
        "object_snapshot": snapshot,
    }


def changed_spec(snapshot, *, version_before, object_type="Task", object_id=None, actor="control_plane"):
    return {
        "type": "object_changed",
        "object_type": object_type,
        "object_id": object_id or snapshot.get("task_id"),
        "actor": actor,
        "version_before": version_before,
        "version_after": version_before + 1,
        "object_snapshot": snapshot,
    }


def effect_bundle(*, effect_id=EFFECT_ID, key="EK-1", state="intent", created_at=T0,
                  dispatch_started_at=None, target=("svc_ledger", "post_entry"),
                  capability="idempotent", attempts=0, next_action_at=None,
                  target_ref=None, updated_at=None):
    digest = EMPTY_SHA
    effect = {
        "effect_id": effect_id,
        "idempotency_key": key,
        "request_digest": digest,
        "target": {"system": target[0], "op": target[1]},
        "idempotency_capability": capability,
        "state": state,
        "created_at": created_at,
        "dispatch_started_at": dispatch_started_at,
        "updated_at": updated_at or created_at,
    }
    outbox = {
        "effect_id": effect_id,
        "idempotency_key": key,
        "request_digest": digest,
        "state": state,
        "attempts": attempts,
        "next_action_at": next_action_at,
        "payload_json": "{}",
        "created_at": created_at,
        "updated_at": updated_at or created_at,
        "target_system": target[0],
        "target_op": target[1],
        "idempotency_capability": capability,
        "dispatch_started_at": dispatch_started_at,
        "target_ref": target_ref,
    }
    return effect, outbox


def effect_created_spec(effect, outbox, *, actor="control_plane"):
    return {
        "type": "effect_created",
        "object_type": "Effect",
        "object_id": effect["effect_id"],
        "actor": actor,
        "version_before": None,
        "version_after": 1,
        "object_snapshot": effect,
        "outbox_snapshot": outbox,
    }


def effect_changed_spec(effect, outbox, *, version_before, event_type="state_transition",
                        from_state="intent", to_state="intent", actor="control_plane"):
    return {
        "type": event_type,
        "object_type": "Effect",
        "object_id": effect["effect_id"],
        "actor": actor,
        "version_before": version_before,
        "version_after": version_before + 1,
        "from_state": from_state,
        "to_state": to_state,
        "object_snapshot": effect,
        "outbox_snapshot": outbox,
    }


def span(seq, *, prev_hash=SPAN_VECTOR_PREV, span_id=SPAN_ID_1, trace_id=TRACE_ID):
    value = {
        "schema_version": "fleet.trace.v1",
        "trace_id": trace_id,
        "span_id": span_id,
        "parent_span_id": None,
        "seq": seq,
        "type": "gate_run",
        "started_at": "2026-10-24T00:00:00Z",
        "ended_at": "2026-10-24T00:00:01Z",
        "status": "ok",
        "refs": {"task_id": SPAN_REFS_TASK, "lease_generation": 1},
        "evidence_digest": EMPTY_SHA,
        "prev_hash": prev_hash,
    }
    value["span_hash"] = hash_span(value)
    return value


def checkpoint(*, last_seq, chain_head, prev_checkpoint_hash, checkpoint_id="3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c12",
               trace_id=TRACE_ID, created_at="2026-10-24T00:00:02Z"):
    value = {
        "checkpoint_id": checkpoint_id,
        "trace_id": trace_id,
        "last_seq": last_seq,
        "chain_head": chain_head,
        "prev_checkpoint_hash": prev_checkpoint_hash,
        "checkpoint_hash": "",
        "created_at": created_at,
        "store": "anchor",
    }
    value["checkpoint_hash"] = hash_checkpoint(value)
    return value


def build_task_chain(store: SQLiteEventStore, *, upto_version=4, created_at=T0):
    """Drive Task_A draft→ready→assigned→running (one operation per transition)."""
    states = ["draft", "ready", "assigned", "running"]
    store.commit_transition(
        "Task", TASK_ID, 1, [created_spec(task_snapshot("draft"))],
        idempotency_key="chain-g1", request_digest="chain-rq1",
        trace_id=TRACE_ID, created_at=created_at,
    )
    version = 1
    for index in range(1, min(upto_version, 4)):
        store.commit_transition(
            "Task", TASK_ID, version,
            [transition_spec(task_snapshot(states[index]), from_state=states[index - 1],
                             to_state=states[index], version_before=version)],
            created_at=created_at,
        )
        version += 1
    return version


def submit_operation_specs(*, task_version=4):
    """N12 OP-X: Task v4→v5 running→submitted plus a 1:1 effect_created."""
    effect, outbox = effect_bundle(key="EK-X")
    return [
        transition_spec(task_snapshot("submitted"), from_state="running",
                        to_state="submitted", version_before=task_version),
        effect_created_spec(effect, outbox),
    ], effect, outbox
