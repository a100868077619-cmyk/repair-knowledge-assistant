"""Fleet EventStore — frozen contract v1.0.0 §C-10/§C-12 implementation.

S2-P1 deliverable (parallel-track registry, pre-registered row 2026-10-26).
This module replaces the S1-era vertical slice: the public surface is the
frozen ``commit_transition`` / ``replay`` contract, re-derived clause by
clause from ``docs/design/dev-fleet-orchestration-contracts-v1.0.0.md``.
Slice behaviors that are not in the frozen contract were removed instead of
being carried over: the transition-allowlist policy (C-02 belongs to the
Task Controller), single-event operations, and Task-only snapshot support.

Implemented per contract:
  - exact seven-table DDL (C-10) with ``PRAGMA user_version`` migration
  - ``commit_transition``: idempotency lookup before version check, single
    aggregate assertion (P2-6, effect_created exemption), version dry run
    with bidirectional caller pair validation (R4/R5), full-record hash
    chain with genesis initialization and per-event advance (P0-2),
    operation_result only on the terminal event of keyed groups (P0-3),
    Effect outbox snapshots (14 columns, explicit nulls)
  - deterministic replay: transaction-group validation, projection rebuild
    into a fresh temporary database, field-by-field projection comparison,
    atomic replacement of the active store only after every check passes

Interpretation notes (registered in
reports/fleet-s2-p1-event-store-2026-10-26.md; derived from the approved
S3 test design rather than invented):
  - Creation operations: the pseudocode assert "primary object exists AND
    version == expected_version" applies to pre-state for existing objects;
    when the primary does not exist yet, expected_version must equal 1 and
    the events must create the primary (S3 design N11 commits an
    object_created with expected_version=1 on an empty store).
  - ``effect_created`` events are supplied by the caller as a contiguous
    suffix of ``events[]``; ``outbox_effects`` must map 1:1 (S3 design
    N12/N25 write "events=[... + effect_created], outbox_effects 1:1").
  - Operations whose events touch no contract object (span/checkpoint
    batches) take a null primary and cannot be keyed, because
    operation_result.new_version would have no referent.
  - Checkpoint anchoring: checkpoint_hash recomputes per C-12; within a
    trace, prev_checkpoint_hash links to the previous checkpoint_hash when
    one exists (first checkpoint's prev value stays an opaque digest);
    last_seq must anchor an existing span whose span_hash equals
    chain_head (C-01 field semantics + contract vector 3).
  - Replay must run while ordinary dispatch is paused (recovery mode).
    ``replay`` reports ``recovery_mode_required``; resuming normal
    operation requires the C-02 human approval step owned by the control
    plane, which does not exist at S2.

Crash instrumentation: the constructor-only ``crash_hook`` realizes the N12
injection points I1–I6 for subprocess SIGKILL tests. Production callers
leave it unset.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import uuid
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Mapping

EVENTS_GENESIS = hashlib.sha256(b"fleet.events.genesis").hexdigest()

EVENT_TYPES = frozenset({
    "object_created",
    "state_transition",
    "object_changed",
    "effect_created",
    "effect_dispatch_marked",
    "span_recorded",
    "checkpoint_recorded",
})
CREATION_EVENT_TYPES = frozenset({"object_created", "effect_created"})
CHANGE_EVENT_TYPES = frozenset({"state_transition", "object_changed", "effect_dispatch_marked"})
OBJECT_EVENT_TYPES = frozenset(CREATION_EVENT_TYPES | CHANGE_EVENT_TYPES)

ACTOR_VOCABULARY = frozenset({
    "worker", "lead", "judge", "platform_service", "human", "breakglass",
    "control_plane",  # execution alias of platform_service (C-03/C-10)
})

TASK_STATES = frozenset({
    "draft", "ready", "assigned", "running", "submitted", "validating",
    "awaiting_approval", "merge_queued", "completed", "escalated", "blocked",
    "failed", "cancel_requested", "cancelled", "recovery_required", "quarantined",
})
EFFECT_STATES = frozenset({
    "intent", "executed", "confirmed", "reconciled", "retry", "manual_disposition",
})

OUTBOX_COLUMNS = (
    "effect_id", "idempotency_key", "request_digest", "state", "attempts",
    "next_action_at", "payload_json", "created_at", "updated_at",
    "target_system", "target_op", "idempotency_capability",
    "dispatch_started_at", "target_ref",
)

SCHEMA_VERSION = 1

# Exact frozen DDL (C-10). Column text must not drift; migrate_database()
# compares existing schemas against this text (whitespace-normalized).
_CONTRACT_DDL = """
CREATE TABLE objects(
  object_type TEXT NOT NULL, object_id TEXT NOT NULL,
  version INTEGER NOT NULL CHECK(version >= 1),
  state_json TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  PRIMARY KEY(object_type, object_id));
CREATE TABLE events(
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE,
  trace_id TEXT NULL, type TEXT NOT NULL,
  payload_json TEXT NOT NULL, prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE idempotency(
  idempotency_key TEXT NOT NULL PRIMARY KEY,
  request_digest TEXT NOT NULL,
  first_result_json TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE outbox(
  effect_id TEXT NOT NULL PRIMARY KEY,
  idempotency_key TEXT NOT NULL UNIQUE,
  request_digest TEXT NOT NULL,
  state TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  next_action_at TEXT,
  payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  target_system TEXT NOT NULL, target_op TEXT NOT NULL,
  idempotency_capability TEXT NOT NULL,
  dispatch_started_at TEXT, target_ref TEXT);
CREATE TABLE trace_spans(
  trace_id TEXT NOT NULL, span_id TEXT NOT NULL, parent_span_id TEXT,
  seq INTEGER NOT NULL, payload_json TEXT NOT NULL,
  prev_hash TEXT NOT NULL, span_hash TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY(trace_id, span_id),
  UNIQUE(trace_id, seq));
CREATE TABLE checkpoints(
  checkpoint_id TEXT NOT NULL PRIMARY KEY, trace_id TEXT NOT NULL,
  last_seq INTEGER NOT NULL, chain_head TEXT NOT NULL,
  prev_checkpoint_hash TEXT NOT NULL, checkpoint_hash TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE audit_log(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
  actor TEXT NOT NULL, action TEXT NOT NULL,
  detail_json TEXT NOT NULL, policy_version TEXT NOT NULL);
"""

_APPEND_ONLY_TRIGGERS = """
CREATE TRIGGER IF NOT EXISTS events_append_only_update
  BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'EVENTS_APPEND_ONLY'); END;
CREATE TRIGGER IF NOT EXISTS events_append_only_delete
  BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'EVENTS_APPEND_ONLY'); END;
CREATE TRIGGER IF NOT EXISTS audit_log_append_only_update
  BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
CREATE TRIGGER IF NOT EXISTS audit_log_append_only_delete
  BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
"""

_CONTRACT_TABLES = ("objects", "events", "idempotency", "outbox", "trace_spans", "checkpoints", "audit_log")


class FleetStoreError(RuntimeError):
    """A fail-closed event-store rejection with a stable machine-readable code.

    ``code`` uses the C-14 catalog term wherever C-14 defines one
    (VERSION_CONFLICT, IDEMPOTENCY_CONFLICT, AGGREGATE_MISMATCH,
    STORE_UNAVAILABLE, TRACE_CHAIN_INVALID); input-validation rejections use
    stable module-local codes because C-14 does not catalog them. ``subcode``
    carries the C-14 detail.subcode (e.g. TRACE_CHAIN_INVALID subcodes).
    """

    def __init__(self, code: str, message: str, *, subcode: str | None = None):
        super().__init__(message)
        self.code = code
        self.subcode = subcode


# ── JCS canonicalization (RFC 8785 subset; pinned by contract vectors) ─────


def _string_json(value: str) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _number_json(value: int | float) -> str:
    if isinstance(value, bool):
        raise FleetStoreError("CANONICAL_JSON_INVALID", "Boolean is not a JSON number here")
    if isinstance(value, int):
        if abs(value) > (2**53 - 1):
            raise FleetStoreError("CANONICAL_NUMBER_UNSUPPORTED", "Integer exceeds the exact IEEE-754 range")
        return str(value)
    if not math.isfinite(value):
        raise FleetStoreError("CANONICAL_JSON_INVALID", "Non-finite numbers are not valid JSON")
    if value == 0:
        return "0"
    raw = repr(value).lower()
    magnitude = abs(value)
    if 1e-6 <= magnitude < 1e21:
        rendered = format(Decimal(raw), "f")
        if "." in rendered:
            rendered = rendered.rstrip("0").rstrip(".")
        return rendered
    if "e" not in raw:
        return raw
    mantissa, exponent_text = raw.split("e", 1)
    if mantissa.endswith(".0"):
        mantissa = mantissa[:-2]
    exponent = int(exponent_text)
    return f"{mantissa}e{'+' if exponent >= 0 else '-'}{abs(exponent)}"


def canonical_json(value: Any) -> str:
    """Serialize the supported JSON data model using JCS-style canonical ordering."""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return _string_json(value)
    if isinstance(value, (int, float)):
        return _number_json(value)
    if isinstance(value, list):
        return "[" + ",".join(canonical_json(item) for item in value) + "]"
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise FleetStoreError("CANONICAL_JSON_INVALID", "JSON object keys must be strings")
        keys = sorted(value, key=lambda key: key.encode("utf-16-be", "surrogatepass"))
        return "{" + ",".join(_string_json(key) + ":" + canonical_json(value[key]) for key in keys) + "}"
    raise FleetStoreError("CANONICAL_JSON_INVALID", f"Unsupported JSON value type: {type(value).__name__}")


def hash_event_record(record: Mapping[str, Any]) -> str:
    """C-12 event hash over the full record minus its own hash field."""
    normalized = dict(record)
    normalized.pop("hash", None)
    previous = normalized.get("prev_hash")
    if not isinstance(previous, str):
        raise FleetStoreError("TRACE_CHAIN_INVALID", "Event has no previous hash", subcode="BROKEN")
    try:
        previous_bytes = previous.encode("ascii")
    except UnicodeEncodeError as exc:
        raise FleetStoreError("TRACE_CHAIN_INVALID", "Previous hash must be ASCII", subcode="BROKEN") from exc
    return hashlib.sha256(canonical_json(normalized).encode("utf-8") + previous_bytes).hexdigest()


def hash_span(span: Mapping[str, Any]) -> str:
    """C-12 span hash over the full span minus its own span_hash field."""
    unsigned = {key: value for key, value in span.items() if key != "span_hash"}
    previous = unsigned.get("prev_hash")
    if not isinstance(previous, str):
        raise FleetStoreError("TRACE_CHAIN_INVALID", "span has no previous hash", subcode="BROKEN")
    return hashlib.sha256(
        canonical_json(unsigned).encode("utf-8") + previous.encode("ascii")
    ).hexdigest()


def hash_checkpoint(checkpoint: Mapping[str, Any]) -> str:
    """C-12 checkpoint hash over the full checkpoint minus checkpoint_hash."""
    unsigned = {key: value for key, value in checkpoint.items() if key != "checkpoint_hash"}
    previous = unsigned.get("prev_checkpoint_hash")
    if not isinstance(previous, str):
        raise FleetStoreError("TRACE_CHAIN_INVALID", "checkpoint has no previous hash", subcode="BROKEN")
    return hashlib.sha256(
        canonical_json(unsigned).encode("utf-8") + previous.encode("ascii")
    ).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ── primitive field checkers ────────────────────────────────────────────────


def _require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise FleetStoreError("INVALID_INPUT", f"{field} must be a normalized non-empty string")
    return value


def _validate_timestamp(value: Any, field: str, *, error_code: str = "INVALID_TIMESTAMP") -> datetime:
    if not isinstance(value, str) or "T" not in value:
        raise FleetStoreError(error_code, f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError as exc:
        raise FleetStoreError(error_code, f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise FleetStoreError(error_code, f"{field} must include a timezone")
    return parsed


def _validate_uuid4(value: Any, field: str, *, error_code: str = "OBJECT_SCHEMA_INVALID") -> None:
    if not isinstance(value, str):
        raise FleetStoreError(error_code, f"{field} must be a UUIDv4 string")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise FleetStoreError(error_code, f"{field} must be a UUIDv4 string") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise FleetStoreError(error_code, f"{field} must be a normalized UUIDv4 string")


def _validate_digest(value: Any, field: str, length: int, error_code: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{%d}" % length, value) is None:
        raise FleetStoreError(
            error_code, f"{field} must be a lowercase {length}-character hex digest"
        )


# ── declarative C-01 object schemas ────────────────────────────────────────
# Checker tuples: (kind, ...). ``_O`` nests; ``additionalProperties: false``
# is enforced everywhere by comparing exact key sets.

_U = ("uuid",)
_U0 = ("uuidnull",)
_S40 = ("sha40",)
_S64 = ("sha64",)
_DT = ("dt",)
_DT0 = ("dtnull",)
_S = ("str", None)
_S0 = ("strnull",)
_B = ("bool",)
_N = ("num",)
_MONEY = ("money",)
_BRANCH = ("branch",)


def _I(low: int | None = None, high: int | None = None) -> tuple:
    return ("int", low, high)


def _EN(*values: str) -> tuple:
    return ("enum", frozenset(values))


def _L(item: tuple, min_items: int = 0) -> tuple:
    return ("list", item, min_items)


_ANYLIST = ("anylist", 0)


def _O(fields: dict, required: frozenset) -> tuple:
    return ("obj", fields, frozenset(required))


_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
_BRANCH_RE = re.compile(r"^task/" + _UUID_RE.pattern.strip("^$") + r"$")

_TASK_BUDGET = _O(
    {
        "max_tokens": _I(1),
        "max_cost": _MONEY,
        "max_wall_ms": _I(1000),
        "max_attempts": _I(1, 10),
    },
    {"max_tokens", "max_cost", "max_wall_ms", "max_attempts"},
)
_TASK_ACCEPTANCE = _O({"criteria": ("anylist", 1), "tests": _ANYLIST}, {"criteria"})
_SPAN_REFS = _O(
    {"task_id": _U, "session_id": _U, "agent_id": _S, "workspace_id": _U, "lease_generation": _I(1)},
    frozenset(),
)
_SPAN_VERSIONS = _O({"model": _S, "role_card": _S, "executor": _S, "policy": _S}, frozenset())
_SPAN_SHAS = _O(
    {"base": _S40, "pr_head": _S40, "candidate": _S40, "merge_id": _U}, frozenset()
)
_SPAN_CLASSIFICATION = _O(
    {"rule_version": _S, "decision": _EN("allow", "deny"), "reason_code": _S0}, frozenset()
)

OBJECT_SCHEMAS: dict[str, tuple[frozenset, dict]] = {
    "Task": (
        frozenset({
            "task_id", "title", "intent", "risk_level", "allowed_paths",
            "acceptance", "budget", "state", "base_commit",
        }),
        {
            "task_id": _U, "title": ("str", 200), "intent": _S,
            "risk_level": _EN("low", "medium", "high"),
            "allowed_paths": _L(_S, 1), "acceptance": _TASK_ACCEPTANCE,
            "budget": _TASK_BUDGET, "state": _EN(*TASK_STATES),
            "base_commit": _S40, "deps": _L(_U, 0),
        },
    ),
    "Session": (
        frozenset({"session_id", "agent_id", "role_card_version", "model", "started_at", "status"}),
        {
            "session_id": _U, "agent_id": _S, "role_card_version": _S, "model": _S,
            "runtime_version": _S, "started_at": _DT, "ended_at": _DT0,
            "status": _EN("active", "closed", "killed", "failed"),
            "context_pack_digest": _S64, "tokens_in": _I(), "tokens_out": _I(),
            "cost": _MONEY,
        },
    ),
    "Agent": (
        frozenset({"agent_id", "role", "role_card_version", "policy_version", "health"}),
        {
            "agent_id": _S, "role": _EN("worker", "lead", "judge"),
            "role_card_version": _S, "policy_version": _S,
            "health": _EN("ok", "degraded", "suspended"),
        },
    ),
    "Workspace": (
        frozenset({
            "workspace_id", "task_id", "base_commit", "branch", "worktree_path",
            "owner_uid", "freeze_status",
        }),
        {
            "workspace_id": _U, "task_id": _U, "base_commit": _S40, "branch": _BRANCH,
            "worktree_path": _S, "owner_uid": _S,
            "freeze_status": _EN("none", "quarantined", "archived"),
        },
    ),
    "Branch": (
        frozenset({"name", "base_commit"}),
        {"name": _BRANCH, "base_commit": _S40, "head_sha": _S40},
    ),
    "Lease": (
        frozenset({
            "workspace_id", "generation", "holder_session_id", "issued_at",
            "expires_at", "heartbeat_interval_s", "state",
        }),
        {
            "workspace_id": _U, "generation": _I(1), "holder_session_id": _U,
            "issued_at": _DT, "expires_at": _DT, "heartbeat_interval_s": _I(),
            "state": _EN(
                "issued", "active", "renewal_pending", "revoked",
                "termination_pending", "terminated", "evidence_quarantined",
                "successor_issued",
            ),
            "revoked_reason": _S,
        },
    ),
    "CommitRecord": (
        frozenset({
            "record_id", "commit_sha", "parent_shas", "task_id", "workspace_id",
            "lease_generation", "registered_at", "source",
        }),
        {
            "record_id": _U, "commit_sha": _S40, "parent_shas": _L(_S40, 0),
            "task_id": _U, "workspace_id": _U, "lease_generation": _I(1),
            "registered_at": _DT, "source": ("const", "control_plane"),
            "trailer_match": _B,
        },
    ),
    "GateRecord": (
        frozenset({
            "gate_record_id", "gate_id", "task_id", "candidate_sha", "base_sha",
            "pr_head_sha", "policy_version", "executor_version", "result",
            "evidence_digest", "started_at", "finished_at",
        }),
        {
            "gate_record_id": _U, "gate_id": _EN("G0", "G1", "G2", "G3", "G4"),
            "task_id": _U, "candidate_sha": _S40, "base_sha": _S40,
            "pr_head_sha": _S40, "policy_version": _S, "executor_version": _S,
            "result": _EN("pass", "reject", "escalate", "error"),
            "evidence_digest": _S64, "started_at": _DT, "finished_at": _DT,
            "invalidated_at": _DT0, "invalidation_reason": _S,
        },
    ),
    "ApprovalRecord": (
        frozenset({
            "approval_id", "task_id", "issuer", "authority_ref", "result",
            "binding", "issued_at", "valid_until",
        }),
        {
            "approval_id": _U, "task_id": _U,
            "issuer": _O(
                {"identity": _S, "type": _EN("human", "judge", "policy_auto")},
                {"identity", "type"},
            ),
            "authority_ref": _O({"policy_version": _S}, {"policy_version"}),
            "result": _EN("approve", "reject", "escalate"),
            "binding": _O(
                {
                    "candidate_sha": _S40, "base_sha": _S40, "pr_head_sha": _S40,
                    "policy_version": _S,
                },
                {"candidate_sha", "base_sha", "pr_head_sha", "policy_version"},
            ),
            "issued_at": _DT, "valid_until": _DT,
            "revoked_at": _DT0, "revoke_reason": _S, "evidence_digest": _S64,
        },
    ),
    "MergeCandidate": (
        frozenset({
            "candidate_id", "task_id", "base_sha", "pr_head_sha",
            "queue_predecessor_shas", "candidate_sha", "created_at", "status",
        }),
        {
            "candidate_id": _U, "task_id": _U, "base_sha": _S40, "pr_head_sha": _S40,
            "queue_predecessor_shas": _L(_S40, 0), "candidate_sha": _S40,
            "created_at": _DT,
            # "merging" added per T0 ruling s3-p7-rejected-n20 (2026-10-27):
            # the in-flight state of an atomic merge decision (CAS flip);
            # schema evolution to register with T1 (minor).
            "status": _EN("active", "merging", "stale", "merged", "reverted", "rejected"),
        },
    ),
    "Effect": (
        frozenset({
            "effect_id", "idempotency_key", "request_digest", "target",
            "idempotency_capability", "state", "created_at",
        }),
        {
            "effect_id": _U, "idempotency_key": _S, "request_digest": _S64,
            "target": _O({"system": _S, "op": _S}, {"system", "op"}),
            "idempotency_capability": _EN("idempotent", "non_idempotent", "unknown"),
            "state": _EN(*EFFECT_STATES),
            "created_at": _DT, "dispatch_started_at": _DT0,
            "target_ref": _S, "reconciliation_notes": _S, "updated_at": _DT,
        },
    ),
    "Merge": (
        frozenset({"merge_id", "candidate_id", "merged_at", "merge_commit_sha", "post_verify"}),
        {
            "merge_id": _U, "candidate_id": _U, "merged_at": _DT,
            "merge_commit_sha": _S40,
            "post_verify": _O(
                {"trunk_health": _EN("green", "red", "unknown"), "commit_present": _B},
                {"trunk_health", "commit_present"},
            ),
            "reverted_by": _U,
        },
    ),
    "Review": (
        frozenset({"review_id", "task_id", "reviewer", "verdict", "candidate_sha"}),
        {
            "review_id": _U, "task_id": _U,
            "reviewer": _O(
                {"type": _EN("lead", "judge", "human"), "agent_id": _S, "identity": _S},
                {"type"},
            ),
            "verdict": _EN("pass", "reject", "escalate"), "score": _N,
            "findings": _ANYLIST, "candidate_sha": _S40, "evidence_digest": _S64,
        },
    ),
}

TRACE_SPAN_SCHEMA = (
    frozenset({
        "schema_version", "trace_id", "span_id", "parent_span_id", "seq",
        "prev_hash", "span_hash", "type", "refs", "started_at", "ended_at",
        "status", "evidence_digest",
    }),
    {
        "schema_version": ("const", "fleet.trace.v1"),
        "trace_id": _U, "span_id": _U, "parent_span_id": _S0, "seq": _I(1),
        "prev_hash": _S64, "span_hash": _S64,
        "type": _EN("model_call", "tool_exec", "gate_run", "review", "merge_op", "outbox_effect", "state_transition"),
        "refs": _SPAN_REFS, "started_at": _DT, "ended_at": _DT,
        "status": _EN("ok", "error", "timeout", "escalated"),
        "evidence_digest": _S64,
        "versions": _SPAN_VERSIONS, "shas": _SPAN_SHAS, "error": _S0,
        "retry_count": _I(), "tokens_in": _I(), "tokens_out": _I(),
        "cost": _MONEY, "payload_class": _EN("D1", "D2", "D3", "unclassified"),
        "classification": _SPAN_CLASSIFICATION, "artifact_refs": _ANYLIST,
        "outbox_effect_id": _U,
    },
)

CHECKPOINT_SCHEMA = (
    frozenset({
        "checkpoint_id", "trace_id", "last_seq", "chain_head",
        "prev_checkpoint_hash", "checkpoint_hash", "created_at", "store",
    }),
    {
        "checkpoint_id": _U, "trace_id": _U, "last_seq": _I(1),
        "chain_head": _S64, "prev_checkpoint_hash": _S64,
        "checkpoint_hash": _S64, "created_at": _DT, "store": ("const", "anchor"),
    },
)

OUTBOX_SCHEMA_FIELDS = {
    "effect_id": _U, "idempotency_key": _S, "request_digest": _S64,
    "state": _EN(*EFFECT_STATES), "attempts": _I(0), "next_action_at": _DT0,
    "payload_json": _S, "created_at": _DT, "updated_at": _DT,
    "target_system": _S, "target_op": _S,
    "idempotency_capability": _EN("idempotent", "non_idempotent", "unknown"),
    "dispatch_started_at": _DT0, "target_ref": _S0,
}

# Identity field linking a snapshot to its object key (C-01); None for the
# string-keyed types (Agent by agent_id, Branch by branch name).
_IDENTITY_FIELD = {
    "Task": "task_id", "Session": "session_id", "Workspace": "workspace_id",
    "Lease": "workspace_id", "CommitRecord": "record_id", "GateRecord": "gate_record_id",
    "ApprovalRecord": "approval_id", "MergeCandidate": "candidate_id",
    "Effect": "effect_id", "Merge": "merge_id", "Review": "review_id",
}


def _check_value(checker: tuple, value: Any, field: str) -> None:
    kind = checker[0]
    if kind == "uuid":
        _validate_uuid4(value, field)
    elif kind == "uuidnull":
        if value is not None:
            _validate_uuid4(value, field)
    elif kind == "sha40":
        _validate_digest(value, field, 40, "OBJECT_SCHEMA_INVALID")
    elif kind == "sha64":
        _validate_digest(value, field, 64, "OBJECT_SCHEMA_INVALID")
    elif kind == "dt":
        _validate_timestamp(value, field)
    elif kind == "dtnull":
        if value is not None:
            _validate_timestamp(value, field)
    elif kind == "str":
        maximum = checker[1]
        if not isinstance(value, str):
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must be a string")
        if maximum is not None and len(value) > maximum:
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} exceeds {maximum} characters")
    elif kind == "strnull":
        if value is not None and not isinstance(value, str):
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must be a string or null")
    elif kind == "bool":
        if not isinstance(value, bool):
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must be a boolean")
    elif kind == "int":
        low, high = checker[1], checker[2]
        if isinstance(value, bool) or not isinstance(value, int):
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must be an integer")
        if low is not None and value < low:
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} is below its minimum {low}")
        if high is not None and value > high:
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} is above its maximum {high}")
    elif kind == "num":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must be a finite number")
    elif kind == "enum":
        if value not in checker[1]:
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} is not in the contract enum")
    elif kind == "const":
        if value != checker[1]:
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must equal {checker[1]!r}")
    elif kind == "money":
        if not isinstance(value, dict) or set(value) != {"amount", "currency"}:
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must be {{amount, currency}}")
        _check_value(_N, value["amount"], f"{field}.amount")
        currency = value["currency"]
        if not isinstance(currency, str) or len(currency) < 3:
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field}.currency must have at least three characters")
    elif kind == "branch":
        if not isinstance(value, str) or _BRANCH_RE.fullmatch(value) is None:
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must match task/<uuidv4>")
    elif kind == "list":
        item, min_items = checker[1], checker[2]
        if not isinstance(value, list) or len(value) < min_items:
            raise FleetStoreError(
                "OBJECT_SCHEMA_INVALID", f"{field} must be an array of at least {min_items} items"
            )
        for index, element in enumerate(value):
            _check_value(item, element, f"{field}[{index}]")
    elif kind == "anylist":
        min_items = checker[1]
        if not isinstance(value, list) or len(value) < min_items:
            raise FleetStoreError(
                "OBJECT_SCHEMA_INVALID", f"{field} must be an array of at least {min_items} items"
            )
    elif kind == "obj":
        fields, required = checker[1], checker[2]
        if not isinstance(value, dict):
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must be an object")
        keys = set(value)
        missing = required - keys
        extra = keys - set(fields)
        if missing or extra:
            raise FleetStoreError(
                "OBJECT_SCHEMA_INVALID",
                f"{field} field mismatch; missing={sorted(missing)}, extra={sorted(extra)}",
            )
        for name, subvalue in value.items():
            _check_value(fields[name], subvalue, f"{field}.{name}")
    else:  # pragma: no cover - internal table guard
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"Unknown checker kind {kind!r}")


def _validate_object_snapshot(object_type: Any, object_id: Any, snapshot: Any) -> None:
    if not isinstance(object_type, str) or not isinstance(object_id, str):
        raise FleetStoreError("EVENT_PAYLOAD_INVALID", "object_type/object_id must be strings")
    schema = OBJECT_SCHEMAS.get(object_type)
    if schema is None:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"Unknown contract object type: {object_type}")
    required, fields = schema
    if not isinstance(snapshot, dict):
        raise FleetStoreError("EVENT_PAYLOAD_INVALID", "object_snapshot must be an object")
    keys = set(snapshot)
    missing = required - keys
    extra = keys - set(fields)
    if missing or extra:
        raise FleetStoreError(
            "OBJECT_SCHEMA_INVALID",
            f"{object_type} snapshot field mismatch; missing={sorted(missing)}, extra={sorted(extra)}",
        )
    identity_field = _IDENTITY_FIELD.get(object_type)
    if identity_field is not None and snapshot[identity_field] != object_id:
        raise FleetStoreError(
            "OBJECT_ID_MISMATCH", f"Snapshot {identity_field} must match the primary object ID"
        )
    for name, value in snapshot.items():
        _check_value(fields[name], value, f"{object_type}.{name}")


def _validate_outbox_snapshot(snapshot: Any, field: str = "outbox_snapshot") -> None:
    if not isinstance(snapshot, dict):
        raise FleetStoreError("OUTBOX_SNAPSHOT_INVALID", f"{field} must be an object")
    keys = set(snapshot)
    expected = set(OUTBOX_COLUMNS)
    if keys != expected:
        raise FleetStoreError(
            "OUTBOX_SNAPSHOT_INVALID",
            f"{field} must carry exactly the 14 DDL columns; "
            f"missing={sorted(expected - keys)}, extra={sorted(keys - expected)}",
        )
    for name, value in snapshot.items():
        _check_value(OUTBOX_SCHEMA_FIELDS[name], value, f"{field}.{name}")


def _validate_span(span: Any) -> None:
    required, fields = TRACE_SPAN_SCHEMA
    if not isinstance(span, dict):
        raise FleetStoreError("SPAN_INVALID", "span must be an object")
    keys = set(span)
    missing = required - keys
    extra = keys - set(fields)
    if missing or extra:
        raise FleetStoreError(
            "SPAN_INVALID",
            f"TraceSpan field mismatch; missing={sorted(missing)}, extra={sorted(extra)}",
        )
    for name, value in span.items():
        _check_value(fields[name], value, f"span.{name}")


def _validate_checkpoint(checkpoint: Any) -> None:
    required, fields = CHECKPOINT_SCHEMA
    if not isinstance(checkpoint, dict):
        raise FleetStoreError("CHECKPOINT_INVALID", "checkpoint must be an object")
    keys = set(checkpoint)
    missing = required - keys
    extra = keys - set(fields)
    if missing or extra:
        raise FleetStoreError(
            "CHECKPOINT_INVALID",
            f"Checkpoint field mismatch; missing={sorted(missing)}, extra={sorted(extra)}",
        )
    for name, value in checkpoint.items():
        _check_value(fields[name], value, f"checkpoint.{name}")


# ── commit_transition caller-facing event specs ────────────────────────────

_SPEC_BASE = {"type", "object_type", "object_id", "actor", "version_before", "version_after", "object_snapshot"}
# ``outbox_snapshot`` is structurally optional on object-event specs; the
# Effect-only requirement is enforced by _build_object_payload.
_SPEC_FIELDS: dict[str, set[str]] = {
    "object_created": set(_SPEC_BASE) | {"outbox_snapshot"},
    "state_transition": _SPEC_BASE | {"from_state", "to_state", "outbox_snapshot"},
    "object_changed": set(_SPEC_BASE) | {"outbox_snapshot"},
    "effect_created": _SPEC_BASE | {"outbox_snapshot"},
    "effect_dispatch_marked": _SPEC_BASE | {"from_state", "to_state", "outbox_snapshot"},
    "span_recorded": {"type", "span"},
    "checkpoint_recorded": {"type", "checkpoint"},
}
_SPEC_REQUIRED: dict[str, set[str]] = {
    "object_created": set(_SPEC_BASE),
    "state_transition": _SPEC_BASE | {"from_state", "to_state"},
    "object_changed": set(_SPEC_BASE),
    "effect_created": _SPEC_BASE | {"outbox_snapshot"},
    "effect_dispatch_marked": _SPEC_BASE | {"from_state", "to_state", "outbox_snapshot"},
    "span_recorded": {"type", "span"},
    "checkpoint_recorded": {"type", "checkpoint"},
}

_PAYLOAD_BASE = {"operation_id", "object_type", "object_id", "actor", "version_before", "version_after", "object_snapshot"}
_PAYLOAD_SPAN = {"operation_id", "span"}
_PAYLOAD_CHECKPOINT = {"operation_id", "checkpoint"}
_RESULT_FIELDS = {"operation_result", "primary_object_type", "primary_object_id"}
_IDEM_FIELDS = {"idempotency_key", "request_digest"}


class SQLiteEventStore:
    """Frozen-contract fleet event store on SQLite (WAL).

    Parameters
    ----------
    db_path:
        File-backed database path (``:memory:`` is rejected because replay
        and multi-connection concurrency require a shared file).
    crash_hook:
        Test-only instrumentation for the N12 injection points; called as
        ``crash_hook(name, index)`` at I1 (after BEGIN IMMEDIATE, before the
        idempotency lookup), I2 (after the lookup, before the version
        assert), I3 (inside the event INSERT loop, per event index), I4
        (after all event INSERTs, before projection writes), I5 (after
        projection + idempotency writes, before COMMIT) and I6 (after
        COMMIT, before return). Production code leaves it unset.
    busy_timeout_ms:
        SQLite busy timeout. Expiry surfaces as STORE_UNAVAILABLE, never as
        a raw SQLITE_BUSY leak.
    """

    def __init__(
        self,
        db_path: str | Path,
        *,
        crash_hook: Callable[[str, int | None], None] | None = None,
        busy_timeout_ms: int = 5000,
    ) -> None:
        self.db_path = str(db_path)
        if self.db_path == ":memory:":
            raise ValueError("Use a temporary file-backed database so independent connections share state")
        self.crash_hook = crash_hook
        self.busy_timeout_ms = busy_timeout_ms
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        migrate_database(self.db_path)

    # ── connection handling ─────────────────────────────────────────────

    def _connect(self) -> sqlite3.Connection:
        try:
            connection = sqlite3.connect(
                self.db_path, timeout=self.busy_timeout_ms / 1000.0, isolation_level=None
            )
        except sqlite3.Error as exc:
            raise FleetStoreError("STORE_UNAVAILABLE", f"EventStore cannot be opened: {exc}") from exc
        connection.row_factory = sqlite3.Row
        try:
            connection.execute(f"PRAGMA busy_timeout = {int(self.busy_timeout_ms)}")
            connection.execute("PRAGMA foreign_keys = ON")
        except sqlite3.Error as exc:
            connection.close()
            raise FleetStoreError("STORE_UNAVAILABLE", f"EventStore cannot be configured: {exc}") from exc
        return connection

    def _run(self, action: Callable[[sqlite3.Connection], Any]) -> Any:
        try:
            with closing(self._connect()) as connection:
                return action(connection)
        except FleetStoreError:
            raise
        except sqlite3.Error as exc:
            raise FleetStoreError("STORE_UNAVAILABLE", f"EventStore operation failed: {exc}") from exc

    def _hook(self, name: str, index: int | None = None) -> None:
        if self.crash_hook is not None:
            self.crash_hook(name, index)

    # ── public: commit_transition ───────────────────────────────────────

    def commit_transition(
        self,
        primary_object_type: str | None,
        primary_object_id: str | None,
        expected_version: int | None,
        events: list[dict[str, Any]],
        *,
        idempotency_key: str | None = None,
        request_digest: str | None = None,
        outbox_effects: list[dict[str, Any]] | None = None,
        trace_id: str | None = None,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        """Commit one operation group per C-10. Returns, per contract:

        - keyed: the terminal event's ``operation_result``
          (``{new_version, event_ids}``); on a same-key/same-digest hit the
          stored first result with ``deduplicated: true``;
        - keyless: ``{final_version, event_ids}`` (``final_version`` omitted
          for primary-less span/checkpoint groups).
        """
        operation_specs = self._validate_specs(events)
        if (idempotency_key is None) != (request_digest is None):
            raise FleetStoreError(
                "IDEMPOTENCY_INPUT_INVALID", "Key and request digest must be supplied together"
            )
        if idempotency_key is not None:
            _require_text(idempotency_key, "idempotency_key")
            _require_text(request_digest, "request_digest")
        if trace_id is not None:
            _validate_uuid4(trace_id, "trace_id")
        event_time = created_at or _utc_now()
        _validate_timestamp(event_time, "created_at")
        effect_pairs = self._validate_effect_pairing(operation_specs, outbox_effects)
        self._validate_trace_bearing_specs(operation_specs, trace_id)

        def action(connection: sqlite3.Connection) -> dict[str, Any]:
            return self._commit(
                connection,
                primary_object_type,
                primary_object_id,
                expected_version,
                operation_specs,
                effect_pairs,
                idempotency_key=idempotency_key,
                request_digest=request_digest,
                trace_id=trace_id,
                event_time=event_time,
            )

        return self._run(action)

    # ── commit internals (pseudocode order, C-10) ───────────────────────

    def _commit(
        self,
        connection: sqlite3.Connection,
        primary_type: str | None,
        primary_id: str | None,
        expected_version: int | None,
        specs: list[dict[str, Any]],
        effect_pairs: list[tuple[dict[str, Any], dict[str, Any]]],
        *,
        idempotency_key: str | None,
        request_digest: str | None,
        trace_id: str | None,
        event_time: str,
    ) -> dict[str, Any]:
        try:
            connection.execute("BEGIN IMMEDIATE")
            self._hook("I1")
            # Idempotency lookup must precede the version check (C-10; N11).
            if idempotency_key is not None:
                row = connection.execute(
                    "SELECT request_digest, first_result_json FROM idempotency WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if row is not None:
                    if row["request_digest"] == request_digest:
                        connection.rollback()
                        return {"result": json.loads(row["first_result_json"]), "deduplicated": True}
                    connection.rollback()
                    raise FleetStoreError(
                        "IDEMPOTENCY_CONFLICT",
                        "Idempotency key was used with a different request digest",
                    )
            self._hook("I2")

            object_specs = [spec for spec in specs if spec["type"] in OBJECT_EVENT_TYPES]
            primary_key = (primary_type, primary_id) if primary_type is not None else None
            keyed = idempotency_key is not None
            if object_specs:
                if (
                    primary_key is None
                    or not isinstance(expected_version, int)
                    or isinstance(expected_version, bool)
                    or expected_version < 1
                ):
                    raise FleetStoreError(
                        "INVALID_INPUT",
                        "Operations carrying object events require a primary object and a positive expected_version",
                    )
                # Single-aggregate assertion (P2-6): effect_created is exempt;
                # no other event may touch a pre-existing aggregate but the
                # primary. Evaluated before any write (N25).
                for spec in object_specs:
                    if spec["type"] == "effect_created":
                        continue
                    key = (spec["object_type"], spec["object_id"])
                    existing = connection.execute(
                        "SELECT 1 FROM objects WHERE object_type=? AND object_id=?", key
                    ).fetchone()
                    if existing is not None and key != primary_key:
                        raise FleetStoreError(
                            "AGGREGATE_MISMATCH",
                            "Operation would modify a second pre-existing aggregate; split the transaction",
                        )
                primary_row = connection.execute(
                    "SELECT version FROM objects WHERE object_type=? AND object_id=?", primary_key
                ).fetchone()
                if primary_row is None:
                    # Creation operation (registered interpretation): the
                    # primary is created by this transaction, so the caller's
                    # expected_version must be 1 and the first event touching
                    # the primary must create it (S3 design N11).
                    if expected_version != 1:
                        raise FleetStoreError(
                            "VERSION_CONFLICT", "Creation operations require expected_version 1"
                        )
                    first = next(
                        spec for spec in object_specs
                        if (spec["object_type"], spec["object_id"]) == primary_key
                    )
                    if first["type"] not in CREATION_EVENT_TYPES:
                        raise FleetStoreError(
                            "VERSION_CONFLICT", "Absent primary object must be created, not updated"
                        )
                elif int(primary_row["version"]) != expected_version:
                    raise FleetStoreError("VERSION_CONFLICT", "Expected object version is stale")
            else:
                if primary_key is not None or expected_version is not None:
                    raise FleetStoreError(
                        "INVALID_INPUT",
                        "Span/checkpoint-only operations take a null primary object",
                    )
                if keyed:
                    raise FleetStoreError(
                        "INVALID_INPUT",
                        "Keyed operations require an object primary so operation_result.new_version has a referent",
                    )

            operation_id = str(uuid.uuid4())
            event_ids = [str(uuid.uuid4()) for _ in specs]

            # R5: version table initialized from the database; absent objects
            # start as None (they may only appear via creation events).
            version_table: dict[tuple[str, str], int | None] = {}
            for spec in object_specs:
                key = (spec["object_type"], spec["object_id"])
                if key not in version_table:
                    row = connection.execute(
                        "SELECT version FROM objects WHERE object_type=? AND object_id=?", key
                    ).fetchone()
                    version_table[key] = int(row["version"]) if row is not None else None

            # R4 dry run: push versions only; state/schema validation stays
            # in the main write loop.
            for spec in object_specs:
                key = (spec["object_type"], spec["object_id"])
                current = version_table[key]
                if spec["type"] in CREATION_EVENT_TYPES:
                    if current is not None:
                        raise FleetStoreError(
                            "OBJECT_ALREADY_EXISTS", "Duplicate creation of an existing object"
                        )
                    if (spec["version_before"], spec["version_after"]) != (None, 1):
                        raise FleetStoreError(
                            "EVENT_PAYLOAD_INVALID", "Creation events must carry version pair (null, 1)"
                        )
                    version_table[key] = 1
                else:
                    if current is None:
                        raise FleetStoreError(
                            "OBJECT_NOT_FOUND", "Change event on an object that does not exist"
                        )
                    if (spec["version_before"], spec["version_after"]) != (current, current + 1):
                        raise FleetStoreError(
                            "VERSION_CONFLICT",
                            "Caller version pair does not match the transaction-local version chain",
                        )
                    version_table[key] = current + 1
            new_version = version_table[primary_key] if primary_key is not None else None

            # Main write loop.
            chain_head = self._chain_head(connection)
            txn_objects: dict[tuple[str, str], dict[str, Any]] = {}
            txn_span_heads: dict[str, tuple[int, str]] = {}
            txn_checkpoints: dict[str, dict[str, Any]] = {}
            pending_spans: list[dict[str, Any]] = []
            pending_checkpoints: list[dict[str, Any]] = []
            outbox_writes: list[tuple[str, dict[str, Any]]] = []
            written_payloads: list[dict[str, Any]] = []
            for index, spec in enumerate(specs):
                spec_type = spec["type"]
                is_terminal = index == len(specs) - 1
                attach_result = is_terminal and keyed
                if spec_type in OBJECT_EVENT_TYPES:
                    key = (spec["object_type"], spec["object_id"])
                    local = self._seed_local_object(connection, txn_objects, key)
                    payload = self._build_object_payload(
                        spec, local, operation_id,
                        idempotency_key=idempotency_key, request_digest=request_digest,
                    )
                    if attach_result:
                        payload["operation_result"] = {
                            "new_version": new_version, "event_ids": list(event_ids),
                        }
                        payload["primary_object_type"] = primary_type
                        payload["primary_object_id"] = primary_id
                    _validate_payload_shape(spec_type, payload, keyed=keyed, terminal_with_result=attach_result)
                    if payload["object_type"] == "Effect":
                        self._validate_effect_event(connection, spec, payload, local, event_time)
                        outbox_writes.append((spec_type, payload["outbox_snapshot"]))
                elif spec_type == "span_recorded":
                    span = dict(spec["span"])
                    _validate_span(span)
                    span = self._validated_span(connection, txn_span_heads, span)
                    payload = {"operation_id": operation_id, "span": span}
                    if keyed:
                        payload["idempotency_key"] = idempotency_key
                        payload["request_digest"] = request_digest
                    if attach_result:
                        payload["operation_result"] = {
                            "new_version": new_version, "event_ids": list(event_ids),
                        }
                        payload["primary_object_type"] = primary_type
                        payload["primary_object_id"] = primary_id
                    _validate_payload_shape(spec_type, payload, keyed=keyed, terminal_with_result=attach_result)
                    pending_spans.append({"span": span})
                else:
                    checkpoint = dict(spec["checkpoint"])
                    _validate_checkpoint(checkpoint)
                    checkpoint = self._validated_checkpoint(
                        connection, txn_checkpoints, txn_span_heads, checkpoint
                    )
                    payload = {"operation_id": operation_id, "checkpoint": checkpoint}
                    if keyed:
                        payload["idempotency_key"] = idempotency_key
                        payload["request_digest"] = request_digest
                    if attach_result:
                        payload["operation_result"] = {
                            "new_version": new_version, "event_ids": list(event_ids),
                        }
                        payload["primary_object_type"] = primary_type
                        payload["primary_object_id"] = primary_id
                    _validate_payload_shape(spec_type, payload, keyed=keyed, terminal_with_result=attach_result)
                    pending_checkpoints.append(checkpoint)

                chain_head = self._append_event(
                    connection,
                    event_id=event_ids[index],
                    trace_id=trace_id,
                    event_type=spec_type,
                    payload=payload,
                    created_at=event_time,
                    previous_hash=chain_head,
                )
                self._hook("I3", index)
                written_payloads.append(payload)

                if spec_type in OBJECT_EVENT_TYPES:
                    self._apply_object_local(txn_objects, (spec["object_type"], spec["object_id"]), spec["type"], payload, event_time)
                elif spec_type == "span_recorded":
                    txn_span_heads[payload["span"]["trace_id"]] = (
                        payload["span"]["seq"], payload["span"]["span_hash"],
                    )
                else:
                    txn_checkpoints[payload["checkpoint"]["trace_id"]] = dict(payload["checkpoint"])

            # R5 final cross-verification before commit.
            if primary_key is not None:
                for key, dry_version in version_table.items():
                    if txn_objects[key]["version"] != dry_version:
                        raise FleetStoreError(
                            "TRACE_CHAIN_INVALID",
                            "Dry-run and write-path projections disagree",
                            subcode="BROKEN",
                        )
                if version_table[primary_key] != new_version:
                    raise FleetStoreError(
                        "TRACE_CHAIN_INVALID",
                        "Primary final version != precomputed new_version",
                        subcode="BROKEN",
                    )

            if keyed:
                for payload in written_payloads:
                    if (
                        payload.get("idempotency_key") != idempotency_key
                        or payload.get("request_digest") != request_digest
                    ):
                        raise FleetStoreError(
                            "IDEMPOTENCY_INPUT_INVALID", "Key/digest injection drifted", subcode="BROKEN"
                        )
                results = [p for p in written_payloads if "operation_result" in p]
                if len(results) != 1 or "operation_result" not in written_payloads[-1]:
                    raise FleetStoreError(
                        "TRACE_CHAIN_INVALID",
                        "operation_result must appear exactly once, on the terminal event",
                        subcode="BROKEN",
                    )
                if results[0]["operation_result"]["event_ids"] != event_ids:
                    raise FleetStoreError(
                        "TRACE_CHAIN_INVALID", "operation_result.event_ids drifted", subcode="BROKEN"
                    )

            # I4 → projection + idempotency writes → I5.
            self._hook("I4")
            for key, local in txn_objects.items():
                if local["created_in_txn"]:
                    connection.execute(
                        "INSERT INTO objects(object_type,object_id,version,state_json,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                        (key[0], key[1], local["version"], local["state_json"], local["created_at"], local["updated_at"]),
                    )
                else:
                    connection.execute(
                        "UPDATE objects SET version=?,state_json=?,updated_at=? WHERE object_type=? AND object_id=?",
                        (local["version"], local["state_json"], local["updated_at"], key[0], key[1]),
                    )
            for spec_type, outbox_snapshot in outbox_writes:
                if spec_type == "effect_created":
                    connection.execute(
                        "INSERT INTO outbox(%s) VALUES(%s)"
                        % (",".join(OUTBOX_COLUMNS), ",".join("?" * len(OUTBOX_COLUMNS))),
                        tuple(outbox_snapshot[column] for column in OUTBOX_COLUMNS),
                    )
                else:
                    connection.execute(
                        "UPDATE outbox SET %s WHERE effect_id=?"
                        % ",".join(f"{column}=?" for column in OUTBOX_COLUMNS),
                        tuple(outbox_snapshot[column] for column in OUTBOX_COLUMNS)
                        + (outbox_snapshot["effect_id"],),
                    )
            for entry in pending_spans:
                span = entry["span"]
                connection.execute(
                    "INSERT INTO trace_spans(trace_id,span_id,parent_span_id,seq,payload_json,prev_hash,span_hash,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (
                        span["trace_id"], span["span_id"], span["parent_span_id"],
                        span["seq"], canonical_json(span), span["prev_hash"],
                        span["span_hash"], event_time,
                    ),
                )
            for checkpoint in pending_checkpoints:
                connection.execute(
                    "INSERT INTO checkpoints(checkpoint_id,trace_id,last_seq,chain_head,prev_checkpoint_hash,checkpoint_hash,created_at) VALUES(?,?,?,?,?,?,?)",
                    (
                        checkpoint["checkpoint_id"], checkpoint["trace_id"],
                        checkpoint["last_seq"], checkpoint["chain_head"],
                        checkpoint["prev_checkpoint_hash"], checkpoint["checkpoint_hash"],
                        event_time,
                    ),
                )
            if keyed:
                connection.execute(
                    "INSERT INTO idempotency(idempotency_key,request_digest,first_result_json,created_at) VALUES(?,?,?,?)",
                    (
                        idempotency_key, request_digest,
                        canonical_json(written_payloads[-1]["operation_result"]), event_time,
                    ),
                )
            self._hook("I5")
            connection.commit()
            self._hook("I6")
        except FleetStoreError:
            connection.rollback()
            raise
        except sqlite3.IntegrityError as exc:
            connection.rollback()
            raise FleetStoreError(
                "STORE_CONSTRAINT_VIOLATION", "SQLite rejected an event-store constraint"
            ) from exc
        except Exception:
            connection.rollback()
            raise

        if keyed:
            return written_payloads[-1]["operation_result"]
        if primary_key is not None:
            return {"final_version": new_version, "event_ids": list(event_ids)}
        return {"event_ids": list(event_ids)}

    # ── commit helpers ──────────────────────────────────────────────────

    @staticmethod
    def _validate_specs(events: Any) -> list[dict[str, Any]]:
        if not isinstance(events, list) or not events:
            raise FleetStoreError("INVALID_INPUT", "events must be a non-empty list")
        specs: list[dict[str, Any]] = []
        for spec in events:
            if not isinstance(spec, dict) or spec.get("type") not in EVENT_TYPES:
                raise FleetStoreError("UNKNOWN_EVENT_TYPE", f"Unknown event type: {spec!r}")
            allowed = _SPEC_FIELDS[spec["type"]]
            keys = set(spec)
            extra = keys - allowed
            if extra:
                raise FleetStoreError(
                    "EVENT_PAYLOAD_INVALID",
                    f"{spec['type']} spec has unknown fields: {sorted(extra)}",
                )
            missing = set(_SPEC_REQUIRED[spec["type"]]) - keys
            if missing:
                raise FleetStoreError(
                    "EVENT_PAYLOAD_INVALID",
                    f"{spec['type']} spec is missing fields: {sorted(missing)}",
                )
            specs.append(spec)
        return specs

    @staticmethod
    def _validate_effect_pairing(
        specs: list[dict[str, Any]], outbox_effects: list[dict[str, Any]] | None
    ) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        creation_specs = [spec for spec in specs if spec["type"] == "effect_created"]
        creation_indexes = [i for i, spec in enumerate(specs) if spec["type"] == "effect_created"]
        effects = list(outbox_effects or [])
        if not creation_specs:
            if effects:
                raise FleetStoreError(
                    "EVENT_PAYLOAD_INVALID", "outbox_effects supplied without effect_created events"
                )
            return []
        if creation_indexes != list(range(len(specs) - len(creation_specs), len(specs))):
            raise FleetStoreError(
                "EVENT_PAYLOAD_INVALID",
                "effect_created events must form a contiguous suffix of events[]",
            )
        if len(creation_specs) != len(effects):
            raise FleetStoreError(
                "EVENT_PAYLOAD_INVALID",
                "outbox_effects must map 1:1 to effect_created events",
            )
        pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for spec, effect in zip(creation_specs, effects):
            if not isinstance(effect, dict):
                raise FleetStoreError("OUTBOX_SNAPSHOT_INVALID", "outbox_effects entries must be objects")
            if canonical_json(spec.get("outbox_snapshot")) != canonical_json(effect):
                raise FleetStoreError(
                    "OUTBOX_SNAPSHOT_INVALID",
                    "outbox_effects entry does not match its effect_created outbox_snapshot",
                )
            pairs.append((spec, effect))
        return pairs

    @staticmethod
    def _validate_trace_bearing_specs(specs: list[dict[str, Any]], trace_id: str | None) -> None:
        for spec in specs:
            if spec["type"] == "span_recorded":
                span = spec.get("span")
                if not isinstance(span, dict) or span.get("trace_id") is None:
                    raise FleetStoreError("SPAN_INVALID", "span_recorded requires a span with trace_id")
                if trace_id is None:
                    raise FleetStoreError(
                        "SPAN_INVALID", "span_recorded operations must set the operation trace_id"
                    )
                if span["trace_id"] != trace_id:
                    raise FleetStoreError(
                        "EVENT_PAYLOAD_INVALID", "span.trace_id must equal the operation trace_id"
                    )
            elif spec["type"] == "checkpoint_recorded":
                checkpoint = spec.get("checkpoint")
                if not isinstance(checkpoint, dict) or checkpoint.get("trace_id") is None:
                    raise FleetStoreError(
                        "CHECKPOINT_INVALID", "checkpoint_recorded requires a checkpoint with trace_id"
                    )
                if trace_id is None:
                    raise FleetStoreError(
                        "CHECKPOINT_INVALID", "checkpoint_recorded operations must set the operation trace_id"
                    )
                if checkpoint["trace_id"] != trace_id:
                    raise FleetStoreError(
                        "EVENT_PAYLOAD_INVALID", "checkpoint.trace_id must equal the operation trace_id"
                    )

    @staticmethod
    def _chain_head(connection: sqlite3.Connection) -> str:
        row = connection.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        return EVENTS_GENESIS if row is None else str(row["hash"])

    @staticmethod
    def _append_event(
        connection: sqlite3.Connection,
        *,
        event_id: str,
        trace_id: str | None,
        event_type: str,
        payload: dict[str, Any],
        created_at: str,
        previous_hash: str,
    ) -> str:
        last = connection.execute("SELECT seq FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        seq = 1 if last is None else int(last["seq"]) + 1
        record = {
            "seq": seq, "event_id": event_id, "trace_id": trace_id, "type": event_type,
            "payload": payload, "created_at": created_at, "prev_hash": previous_hash,
        }
        digest = hash_event_record(record)
        connection.execute(
            "INSERT INTO events(seq,event_id,trace_id,type,payload_json,prev_hash,hash,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (seq, event_id, trace_id, event_type, canonical_json(payload), previous_hash, digest, created_at),
        )
        return digest

    @staticmethod
    def _seed_local_object(
        connection: sqlite3.Connection,
        txn_objects: dict[tuple[str, str], dict[str, Any]],
        key: tuple[str, str],
    ) -> dict[str, Any]:
        if key in txn_objects:
            return txn_objects[key]
        row = connection.execute(
            "SELECT version, state_json, created_at FROM objects WHERE object_type=? AND object_id=?", key
        ).fetchone()
        if row is None:
            local = {
                "exists": False, "created_in_txn": False, "version": None,
                "state_json": None, "snapshot": None, "state": None,
                "created_at": None, "updated_at": None,
            }
        else:
            snapshot = json.loads(row["state_json"])
            local = {
                "exists": True, "created_in_txn": False,
                "version": int(row["version"]), "state_json": row["state_json"],
                "snapshot": snapshot, "state": snapshot.get("state"),
                "created_at": row["created_at"], "updated_at": row["created_at"],
            }
        txn_objects[key] = local
        return local

    @staticmethod
    def _build_object_payload(
        spec: dict[str, Any],
        local: dict[str, Any],
        operation_id: str,
        *,
        idempotency_key: str | None,
        request_digest: str | None,
    ) -> dict[str, Any]:
        spec_type = spec["type"]
        object_type = spec["object_type"]
        object_id = spec["object_id"]
        actor = spec["actor"]
        _require_text(object_type, "object_type")
        _require_text(object_id, "object_id")
        if actor not in ACTOR_VOCABULARY:
            raise FleetStoreError("ACTOR_INVALID", f"actor {actor!r} is outside the C-03 vocabulary")
        snapshot = spec["object_snapshot"]
        _validate_object_snapshot(object_type, object_id, snapshot)
        if spec_type == "object_created" and object_type == "Effect":
            raise FleetStoreError(
                "EVENT_PAYLOAD_INVALID", "Effect objects are created only via effect_created"
            )
        if spec_type == "effect_created" and object_type != "Effect":
            raise FleetStoreError(
                "EVENT_PAYLOAD_INVALID", "effect_created must target an Effect object"
            )
        if object_type == "Effect" and "outbox_snapshot" not in spec:
            raise FleetStoreError(
                "OUTBOX_SNAPSHOT_INVALID", "Effect events require a complete outbox_snapshot"
            )
        version_before = spec["version_before"]
        version_after = spec["version_after"]
        for pair_value in (version_before, version_after):
            if pair_value is not None and (isinstance(pair_value, bool) or not isinstance(pair_value, int)):
                raise FleetStoreError("EVENT_PAYLOAD_INVALID", "Version pair must be integers or null")
        if spec_type in CREATION_EVENT_TYPES:
            if local["exists"]:
                raise FleetStoreError("OBJECT_ALREADY_EXISTS", "Duplicate creation of an existing object")
            if (version_before, version_after) != (None, 1):
                raise FleetStoreError(
                    "EVENT_PAYLOAD_INVALID", "Creation events must carry version pair (null, 1)"
                )
        else:
            if not local["exists"]:
                raise FleetStoreError("OBJECT_NOT_FOUND", "Change event on an object that does not exist")
            if (version_before, version_after) != (local["version"], local["version"] + 1):
                raise FleetStoreError(
                    "VERSION_CONFLICT",
                    "Caller version pair does not match the transaction-local version chain",
                )
            if spec_type == "state_transition":
                from_state = spec.get("from_state")
                to_state = spec.get("to_state")
                if not isinstance(from_state, str) or not isinstance(to_state, str):
                    raise FleetStoreError(
                        "EVENT_PAYLOAD_INVALID", "state_transition requires from_state and to_state"
                    )
                if local["state"] is None:
                    raise FleetStoreError(
                        "EVENT_PAYLOAD_INVALID", f"{object_type} has no state property; use object_changed"
                    )
                if local["state"] != from_state:
                    raise FleetStoreError(
                        "EVENT_PAYLOAD_INVALID", "from_state does not match the current snapshot state"
                    )
                if snapshot.get("state") != to_state:
                    raise FleetStoreError(
                        "EVENT_PAYLOAD_INVALID", "object_snapshot.state must equal to_state"
                    )
            elif "state" in local["snapshot"] and local["snapshot"]["state"] != snapshot.get("state"):
                raise FleetStoreError(
                    "EVENT_PAYLOAD_INVALID",
                    "object_changed cannot change the state field; use state_transition",
                )
        payload: dict[str, Any] = {
            "operation_id": operation_id,
            "object_type": object_type,
            "object_id": object_id,
            "actor": actor,
            "version_before": version_before,
            "version_after": version_after,
            "object_snapshot": snapshot,
        }
        if spec_type == "state_transition":
            payload["from_state"] = spec["from_state"]
            payload["to_state"] = spec["to_state"]
        if object_type == "Effect":
            payload["outbox_snapshot"] = spec["outbox_snapshot"]
        if idempotency_key is not None:
            payload["idempotency_key"] = idempotency_key
            payload["request_digest"] = request_digest
        return payload

    def _validate_effect_event(
        self,
        connection: sqlite3.Connection,
        spec: dict[str, Any],
        payload: dict[str, Any],
        local: dict[str, Any],
        event_time: str,
    ) -> None:
        snapshot = payload["object_snapshot"]
        outbox = payload["outbox_snapshot"]
        _validate_outbox_snapshot(outbox)
        if outbox["effect_id"] != snapshot["effect_id"] or payload["object_id"] != snapshot["effect_id"]:
            raise FleetStoreError("OUTBOX_SNAPSHOT_INVALID", "effect_id binding mismatch")
        if outbox["idempotency_key"] != snapshot["idempotency_key"]:
            raise FleetStoreError("OUTBOX_SNAPSHOT_INVALID", "Effect/outbox idempotency_key mismatch")
        if outbox["request_digest"] != snapshot["request_digest"]:
            raise FleetStoreError("OUTBOX_SNAPSHOT_INVALID", "Effect/outbox request_digest mismatch")
        if (
            outbox["target_system"] != snapshot["target"]["system"]
            or outbox["target_op"] != snapshot["target"]["op"]
        ):
            raise FleetStoreError("OUTBOX_SNAPSHOT_INVALID", "Effect/outbox target binding mismatch")
        if outbox["state"] != snapshot["state"]:
            raise FleetStoreError("OUTBOX_SNAPSHOT_INVALID", "Effect/outbox state mismatch")
        spec_type = spec["type"]
        if spec_type == "effect_created":
            if snapshot["state"] != "intent":
                raise FleetStoreError(
                    "EVENT_PAYLOAD_INVALID", "Effect creation must start in state intent"
                )
        else:
            if not local["exists"]:
                raise FleetStoreError("OBJECT_NOT_FOUND", "Effect update on an absent Effect")
            row = connection.execute(
                "SELECT created_at FROM outbox WHERE effect_id=?", (snapshot["effect_id"],)
            ).fetchone()
            if row is None:
                if not local["created_in_txn"]:
                    raise FleetStoreError("OBJECT_NOT_FOUND", "Outbox row missing for Effect update")
                first_created_at = local["created_at"]
            else:
                first_created_at = str(row["created_at"])
            if outbox["created_at"] != first_created_at:
                raise FleetStoreError(
                    "OUTBOX_SNAPSHOT_INVALID", "outbox created_at must keep the first creation value"
                )
            if outbox["updated_at"] != event_time:
                raise FleetStoreError(
                    "OUTBOX_SNAPSHOT_INVALID", "outbox updated_at must equal the event time"
                )
            if spec_type == "effect_dispatch_marked":
                if local["state"] != "intent" or snapshot["state"] != "intent":
                    raise FleetStoreError(
                        "EVENT_PAYLOAD_INVALID", "effect_dispatch_marked applies only while state is intent"
                    )
                previous = local["snapshot"].get("dispatch_started_at")
                if previous is not None or snapshot.get("dispatch_started_at") is None:
                    raise FleetStoreError(
                        "EVENT_PAYLOAD_INVALID",
                        "effect_dispatch_marked is reserved for the first dispatch_started_at write",
                    )

    def _validated_span(
        self,
        connection: sqlite3.Connection,
        txn_span_heads: dict[str, tuple[int, str]],
        span: dict[str, Any],
    ) -> dict[str, Any]:
        trace_id = span["trace_id"]
        row = connection.execute(
            "SELECT seq, span_hash FROM trace_spans WHERE trace_id=? ORDER BY seq DESC LIMIT 1",
            (trace_id,),
        ).fetchone()
        last_seq, last_hash = (int(row["seq"]), str(row["span_hash"])) if row is not None else (0, None)
        if trace_id in txn_span_heads:
            last_seq, last_hash = txn_span_heads[trace_id]
        if span["seq"] != last_seq + 1:
            raise FleetStoreError("TRACE_SEQ_CONFLICT", f"Expected span sequence {last_seq + 1}")
        if last_hash is not None and span["prev_hash"] != last_hash:
            raise FleetStoreError(
                "TRACE_CHAIN_INVALID", "span.prev_hash does not extend the span chain", subcode="BROKEN"
            )
        if span["span_hash"] != hash_span(span):
            raise FleetStoreError(
                "TRACE_CHAIN_INVALID", "span_hash does not match the canonical span", subcode="BROKEN"
            )
        return span

    def _validated_checkpoint(
        self,
        connection: sqlite3.Connection,
        txn_checkpoints: dict[str, dict[str, Any]],
        txn_span_heads: dict[str, tuple[int, str]],
        checkpoint: dict[str, Any],
    ) -> dict[str, Any]:
        trace_id = checkpoint["trace_id"]
        row = connection.execute(
            "SELECT checkpoint_hash FROM checkpoints WHERE trace_id=? ORDER BY rowid DESC LIMIT 1",
            (trace_id,),
        ).fetchone()
        previous_hash = str(row["checkpoint_hash"]) if row is not None else None
        if trace_id in txn_checkpoints:
            previous_hash = txn_checkpoints[trace_id]["checkpoint_hash"]
        if previous_hash is not None and checkpoint["prev_checkpoint_hash"] != previous_hash:
            raise FleetStoreError(
                "TRACE_CHAIN_INVALID",
                "checkpoint prev_checkpoint_hash does not extend the checkpoint chain",
                subcode="BROKEN",
            )
        if checkpoint["checkpoint_hash"] != hash_checkpoint(checkpoint):
            raise FleetStoreError(
                "TRACE_CHAIN_INVALID", "checkpoint_hash does not match the canonical checkpoint",
                subcode="BROKEN",
            )
        # Anchor validation: last_seq must reference a span of the trace whose
        # span_hash equals chain_head (C-01 semantics; contract vector 3).
        anchor_hash = None
        span_row = connection.execute(
            "SELECT span_hash FROM trace_spans WHERE trace_id=? AND seq=?",
            (trace_id, checkpoint["last_seq"]),
        ).fetchone()
        if span_row is not None:
            anchor_hash = str(span_row["span_hash"])
        if trace_id in txn_span_heads and txn_span_heads[trace_id][0] == checkpoint["last_seq"]:
            anchor_hash = txn_span_heads[trace_id][1]
        if anchor_hash is None or anchor_hash != checkpoint["chain_head"]:
            raise FleetStoreError(
                "CHECKPOINT_INVALID", "checkpoint chain_head does not anchor the span at last_seq"
            )
        return checkpoint

    @staticmethod
    def _apply_object_local(
        txn_objects: dict[tuple[str, str], dict[str, Any]],
        key: tuple[str, str],
        spec_type: str,
        payload: dict[str, Any],
        event_time: str,
    ) -> None:
        local = txn_objects[key]
        snapshot = payload["object_snapshot"]
        if spec_type in CREATION_EVENT_TYPES:
            local["created_in_txn"] = True
            local["exists"] = True
            local["created_at"] = event_time
        local["version"] = payload["version_after"]
        local["state_json"] = canonical_json(snapshot)
        local["snapshot"] = snapshot
        local["state"] = snapshot.get("state")
        local["updated_at"] = event_time


def _validate_payload_shape(
    event_type: str, payload: dict[str, Any], *, keyed: bool, terminal_with_result: bool
) -> None:
    if event_type in OBJECT_EVENT_TYPES:
        allowed = set(_PAYLOAD_BASE)
        if event_type == "state_transition":
            allowed |= {"from_state", "to_state"}
        if payload.get("object_type") == "Effect":
            allowed |= {"outbox_snapshot"}
    elif event_type == "span_recorded":
        allowed = set(_PAYLOAD_SPAN)
    else:
        allowed = set(_PAYLOAD_CHECKPOINT)
    if keyed:
        allowed |= _IDEM_FIELDS
        if terminal_with_result:
            allowed |= _RESULT_FIELDS
    keys = set(payload)
    if keys != allowed:
        raise FleetStoreError(
            "EVENT_PAYLOAD_INVALID",
            f"{event_type} payload field mismatch; missing={sorted(allowed - keys)}, "
            f"extra={sorted(keys - allowed)}",
        )
    _validate_uuid4(payload["operation_id"], "payload.operation_id", error_code="EVENT_PAYLOAD_INVALID")
    if keyed:
        if (payload.get("idempotency_key") is None) != (payload.get("request_digest") is None):
            raise FleetStoreError(
                "EVENT_PAYLOAD_INVALID", "payload idempotency fields must be present together"
            )
    if not terminal_with_result and _RESULT_FIELDS & keys:
        raise FleetStoreError(
            "EVENT_PAYLOAD_INVALID", "operation_result is only allowed on the terminal event of a keyed group"
        )


# ── migration ───────────────────────────────────────────────────────────────


def _normalize_ddl(sql: str) -> str:
    text = sql.replace("IF NOT EXISTS", " ")
    return " ".join(text.split())


def migrate_database(db_path: str | Path) -> dict[str, Any]:
    """Bring a database to the frozen seven-table schema (idempotent).

    Fresh databases receive the exact contract DDL. Existing databases are
    accepted only when their table definitions match the frozen DDL
    (whitespace-normalized comparison); anything else fails closed.
    """
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        connection = sqlite3.connect(str(path), timeout=5.0, isolation_level=None)
    except sqlite3.Error as exc:
        raise FleetStoreError("STORE_UNAVAILABLE", f"EventStore cannot be opened: {exc}") from exc
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if version == SCHEMA_VERSION:
            return {"applied": False, "schema_version": version}
        if version > SCHEMA_VERSION:
            raise FleetStoreError(
                "STORE_SCHEMA_INVALID",
                f"Database schema version {version} is newer than supported {SCHEMA_VERSION}",
            )
        existing = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        statements = [block.strip() for block in _CONTRACT_DDL.split(";") if block.strip()]
        if existing and existing != set(_CONTRACT_TABLES):
            raise FleetStoreError(
                "STORE_SCHEMA_INVALID", f"Unrecognized tables present: {sorted(existing)}"
            )
        if existing:
            # Slice-era database: identical seven tables must already exist.
            for table in _CONTRACT_TABLES:
                found = connection.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
                ).fetchone()[0]
                expected = next(
                    statement for statement in statements
                    if _normalize_ddl(statement).startswith(f"CREATE TABLE {table}(")
                )
                if _normalize_ddl(found) != _normalize_ddl(expected):
                    raise FleetStoreError(
                        "STORE_SCHEMA_INVALID", f"Table {table} does not match the frozen DDL"
                    )
            connection.executescript(
                "BEGIN IMMEDIATE;\n" + _APPEND_ONLY_TRIGGERS
                + f"\nPRAGMA user_version = {SCHEMA_VERSION};\nCOMMIT;"
            )
            return {"applied": True, "schema_version": SCHEMA_VERSION, "upgraded_from_slice": True}
        connection.executescript(
            "BEGIN IMMEDIATE;\n" + _CONTRACT_DDL + "\n" + _APPEND_ONLY_TRIGGERS
            + f"\nPRAGMA user_version = {SCHEMA_VERSION};\nCOMMIT;"
        )
        return {"applied": True, "schema_version": SCHEMA_VERSION}
    except FleetStoreError:
        raise
    except sqlite3.Error as exc:
        raise FleetStoreError("STORE_UNAVAILABLE", f"Migration failed: {exc}") from exc
    finally:
        connection.close()


# ── replay ──────────────────────────────────────────────────────────────────

_RESULT_FORBIDDEN_KEYLESS = _IDEM_FIELDS | _RESULT_FIELDS


def _validate_replayed_event(row: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    payload_json = row["payload_json"]
    try:
        payload = json.loads(payload_json)
    except json.JSONDecodeError as exc:
        raise FleetStoreError(
            "TRACE_CHAIN_INVALID", "payload_json is not valid JSON (storage corruption)",
            subcode="BROKEN",
        ) from exc
    if canonical_json(payload) != payload_json:
        raise FleetStoreError(
            "TRACE_CHAIN_INVALID",
            "payload_json is not stored in canonical JCS form (storage corruption)",
            subcode="BROKEN",
        )
    record = {
        "seq": int(row["seq"]), "event_id": row["event_id"], "trace_id": row["trace_id"],
        "type": row["type"], "payload": payload, "created_at": row["created_at"],
        "prev_hash": row["prev_hash"],
    }
    digest = hash_event_record(record)
    if digest != row["hash"]:
        raise FleetStoreError(
            "TRACE_CHAIN_INVALID", "Event hash does not match the full event record", subcode="BROKEN"
        )
    return record, payload


def _replay_projection_rows(events: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Rebuild every persistent projection from events, per the C-10 replay algorithm."""
    objects: dict[tuple[str, str], dict[str, Any]] = {}
    idempotency: dict[str, dict[str, Any]] = {}
    outbox: dict[str, dict[str, Any]] = {}
    trace_spans: list[dict[str, Any]] = []
    span_heads: dict[str, tuple[int, str]] = {}
    checkpoints: dict[str, dict[str, Any]] = {}
    checkpoint_order: list[str] = []
    seen_operations: set[str] = set()
    closed_operations: set[str] = set()
    current_group: list[dict[str, Any]] = []

    def close_group(group: list[dict[str, Any]]) -> None:
        if not group:
            return
        operation_id = group[0]["payload"]["operation_id"]
        if operation_id in closed_operations:
            raise FleetStoreError(
                "EVENT_GROUP_INVALID", "operation_id closed and reused", subcode="BROKEN"
            )
        closed_operations.add(operation_id)
        keyed = _IDEM_FIELDS <= set(group[0]["payload"])
        if keyed:
            key = group[0]["payload"]["idempotency_key"]
            digest_value = group[0]["payload"]["request_digest"]
            for event in group:
                payload = event["payload"]
                if payload.get("idempotency_key") != key or payload.get("request_digest") != digest_value:
                    raise FleetStoreError(
                        "IDEMPOTENCY_PROJECTION_INVALID",
                        "key/digest must be present and identical on every group event",
                    )
            results = [event for event in group if "operation_result" in event["payload"]]
            if len(results) != 1 or "operation_result" not in group[-1]["payload"]:
                raise FleetStoreError(
                    "IDEMPOTENCY_PROJECTION_INVALID",
                    "operation_result must appear exactly once, on the terminal event",
                )
            terminal = group[-1]["payload"]
            result = terminal["operation_result"]
            group_ids = [event["event_id"] for event in group]
            if result.get("event_ids") != group_ids:
                raise FleetStoreError(
                    "IDEMPOTENCY_PROJECTION_INVALID",
                    "operation_result.event_ids must equal the complete ordered group IDs",
                )
            primary_key = (terminal.get("primary_object_type"), terminal.get("primary_object_id"))
            projected = objects.get(primary_key)
            if projected is None or projected["version"] != result.get("new_version"):
                raise FleetStoreError(
                    "IDEMPOTENCY_PROJECTION_INVALID",
                    "operation_result.new_version != final projected primary-object version",
                )
            if key in idempotency:
                raise FleetStoreError(
                    "IDEMPOTENCY_PROJECTION_INVALID", "Duplicate idempotency key in event history"
                )
            idempotency[key] = {
                "idempotency_key": key, "request_digest": digest_value,
                "first_result_json": canonical_json(result),
                "created_at": group[-1]["created_at"],
            }
        else:
            for event in group:
                if _RESULT_FORBIDDEN_KEYLESS & set(event["payload"]):
                    raise FleetStoreError(
                        "IDEMPOTENCY_PROJECTION_INVALID",
                        "Keyless group carries idempotency/result fields",
                    )

    expected_seq = 1
    previous = EVENTS_GENESIS
    for row in events:
        if int(row["seq"]) != expected_seq:
            raise FleetStoreError(
                "TRACE_CHAIN_INVALID",
                f"Event seq {row['seq']} breaks continuity at {expected_seq}", subcode="BROKEN",
            )
        expected_seq += 1
        if row["prev_hash"] != previous:
            raise FleetStoreError("TRACE_CHAIN_INVALID", "Event prev_hash link is broken", subcode="BROKEN")
        record, payload = _validate_replayed_event(row)
        event_type = row["type"]
        if event_type not in EVENT_TYPES:
            raise FleetStoreError("UNKNOWN_EVENT_TYPE", f"Unknown event type in history: {event_type}")
        _validate_uuid4(row["event_id"], "event_id", error_code="TRACE_CHAIN_INVALID")
        if row["trace_id"] is not None:
            _validate_uuid4(row["trace_id"], "trace_id", error_code="TRACE_CHAIN_INVALID")
        operation_id = payload.get("operation_id")
        _validate_uuid4(operation_id, "payload.operation_id", error_code="EVENT_PAYLOAD_INVALID")
        if current_group and current_group[0]["payload"]["operation_id"] != operation_id:
            close_group(current_group)
            current_group = []
        if not current_group:
            if operation_id in seen_operations:
                raise FleetStoreError(
                    "EVENT_GROUP_INVALID", "operation_id reused after its group closed", subcode="BROKEN"
                )
            seen_operations.add(operation_id)
        current_group.append(record)
        keyed = _IDEM_FIELDS <= set(payload)

        if event_type in OBJECT_EVENT_TYPES:
            object_type = payload.get("object_type")
            object_id = payload.get("object_id")
            snapshot = payload.get("object_snapshot")
            if not isinstance(object_type, str) or not isinstance(object_id, str):
                raise FleetStoreError("EVENT_PAYLOAD_INVALID", "Object event lacks identity fields")
            _validate_object_snapshot(object_type, object_id, snapshot)
            allowed = set(_PAYLOAD_BASE)
            if event_type == "state_transition":
                allowed |= {"from_state", "to_state"}
            if object_type == "Effect":
                allowed |= {"outbox_snapshot"}
            if keyed:
                allowed |= _IDEM_FIELDS | _RESULT_FIELDS
            keys = set(payload)
            required_here = allowed - _RESULT_FIELDS  # terminality is enforced at group close
            if keys - allowed or required_here - keys:
                raise FleetStoreError(
                    "EVENT_PAYLOAD_INVALID",
                    f"Object event payload field mismatch; missing={sorted(required_here - keys)}, "
                    f"extra={sorted(keys - allowed)}",
                )
            key = (object_type, object_id)
            current = objects.get(key)
            version_before = payload.get("version_before")
            version_after = payload.get("version_after")
            creation = event_type in CREATION_EVENT_TYPES
            if creation:
                if current is not None or version_before is not None or version_after != 1:
                    raise FleetStoreError(
                        "REPLAY_PROJECTION_INVALID", "Object creation version/absence invariant failed"
                    )
                projected = {
                    "object_type": object_type, "object_id": object_id, "version": 1,
                    "state_json": canonical_json(snapshot),
                    "created_at": row["created_at"], "updated_at": row["created_at"],
                    "snapshot": snapshot,
                }
            else:
                if current is None:
                    raise FleetStoreError(
                        "REPLAY_PROJECTION_INVALID", "Change event on an object absent from the projection"
                    )
                if version_before != current["version"] or version_after != version_before + 1:
                    raise FleetStoreError(
                        "REPLAY_PROJECTION_INVALID", "Object version continuity failed"
                    )
                if event_type == "state_transition":
                    if "state" not in current["snapshot"]:
                        raise FleetStoreError(
                            "REPLAY_PROJECTION_INVALID",
                            "state_transition on an object without a state property",
                        )
                    if (
                        current["snapshot"].get("state") != payload.get("from_state")
                        or snapshot.get("state") != payload.get("to_state")
                    ):
                        raise FleetStoreError(
                            "REPLAY_PROJECTION_INVALID", "State transition does not match snapshot states"
                        )
                elif "state" in current["snapshot"] and current["snapshot"]["state"] != snapshot.get("state"):
                    raise FleetStoreError(
                        "REPLAY_PROJECTION_INVALID", "object_changed altered the state field"
                    )
                projected = {
                    "object_type": object_type, "object_id": object_id,
                    "version": version_after, "state_json": canonical_json(snapshot),
                    "created_at": current["created_at"], "updated_at": row["created_at"],
                    "snapshot": snapshot,
                }
            objects[key] = projected
            if object_type == "Effect":
                outbox_snapshot = payload.get("outbox_snapshot")
                _validate_outbox_snapshot(outbox_snapshot)
                if (
                    outbox_snapshot["effect_id"] != snapshot["effect_id"]
                    or outbox_snapshot["idempotency_key"] != snapshot["idempotency_key"]
                    or outbox_snapshot["request_digest"] != snapshot["request_digest"]
                    or outbox_snapshot["state"] != snapshot["state"]
                ):
                    raise FleetStoreError(
                        "REPLAY_PROJECTION_INVALID", "Effect/outbox snapshot binding mismatch"
                    )
                if creation:
                    if outbox_snapshot["state"] != "intent":
                        raise FleetStoreError(
                            "REPLAY_PROJECTION_INVALID", "Effect creation must start in state intent"
                        )
                    outbox[outbox_snapshot["effect_id"]] = dict(outbox_snapshot)
                else:
                    existing = outbox.get(outbox_snapshot["effect_id"])
                    if existing is None:
                        raise FleetStoreError(
                            "REPLAY_PROJECTION_INVALID", "Outbox row missing for Effect update"
                        )
                    if outbox_snapshot["created_at"] != existing["created_at"]:
                        raise FleetStoreError(
                            "REPLAY_PROJECTION_INVALID", "outbox created_at was not preserved"
                        )
                    outbox[outbox_snapshot["effect_id"]] = dict(outbox_snapshot)
        elif event_type == "span_recorded":
            span = payload.get("span")
            _validate_span(span)
            if row["trace_id"] is None or span["trace_id"] != row["trace_id"]:
                raise FleetStoreError(
                    "EVENT_PAYLOAD_INVALID", "span.trace_id must equal the event trace_id"
                )
            last_seq, last_hash = span_heads.get(span["trace_id"], (0, None))
            if span["seq"] != last_seq + 1:
                raise FleetStoreError(
                    "TRACE_CHAIN_INVALID", "Span sequence is not continuous", subcode="DUP_SEQ"
                )
            if last_hash is not None and span["prev_hash"] != last_hash:
                raise FleetStoreError(
                    "TRACE_CHAIN_INVALID", "Span previous-hash link is broken", subcode="BROKEN"
                )
            if span["span_hash"] != hash_span(span):
                raise FleetStoreError(
                    "TRACE_CHAIN_INVALID", "Span hash does not match its full record", subcode="BROKEN"
                )
            span_heads[span["trace_id"]] = (span["seq"], span["span_hash"])
            trace_spans.append({
                "trace_id": span["trace_id"], "span_id": span["span_id"],
                "parent_span_id": span["parent_span_id"], "seq": span["seq"],
                "payload_json": canonical_json(span), "prev_hash": span["prev_hash"],
                "span_hash": span["span_hash"], "created_at": row["created_at"],
            })
        else:
            checkpoint = payload.get("checkpoint")
            _validate_checkpoint(checkpoint)
            if row["trace_id"] is None or checkpoint["trace_id"] != row["trace_id"]:
                raise FleetStoreError(
                    "EVENT_PAYLOAD_INVALID", "checkpoint.trace_id must equal the event trace_id"
                )
            previous_checkpoint = checkpoints.get(checkpoint["trace_id"])
            if (
                previous_checkpoint is not None
                and checkpoint["prev_checkpoint_hash"] != previous_checkpoint["checkpoint_hash"]
            ):
                raise FleetStoreError(
                    "TRACE_CHAIN_INVALID", "Checkpoint chain link is broken", subcode="BROKEN"
                )
            if checkpoint["checkpoint_hash"] != hash_checkpoint(checkpoint):
                raise FleetStoreError(
                    "TRACE_CHAIN_INVALID", "Checkpoint hash does not match its record", subcode="BROKEN"
                )
            anchor = next(
                (
                    span for span in trace_spans
                    if span["trace_id"] == checkpoint["trace_id"] and span["seq"] == checkpoint["last_seq"]
                ),
                None,
            )
            if anchor is None or anchor["span_hash"] != checkpoint["chain_head"]:
                raise FleetStoreError(
                    "CHECKPOINT_INVALID", "checkpoint chain_head does not anchor the span at last_seq"
                )
            if checkpoint["trace_id"] not in checkpoints:
                checkpoint_order.append(checkpoint["trace_id"])
            checkpoints[checkpoint["trace_id"]] = checkpoint

        previous = row["hash"]

    close_group(current_group)

    return {
        "objects": [objects[key] for key in sorted(objects)],
        "idempotency": [idempotency[key] for key in sorted(idempotency)],
        "outbox": [outbox[key] for key in sorted(outbox)],
        "trace_spans": trace_spans,
        "checkpoints": [checkpoints[key] for key in checkpoint_order],
    }


_REPLAY_TABLE_ORDERS = (
    ("objects", "object_type, object_id"),
    ("idempotency", "idempotency_key"),
    ("outbox", "effect_id"),
    ("trace_spans", "trace_id, seq"),
    ("checkpoints", "trace_id, rowid"),
)


class ReplayRejected(FleetStoreError):
    """Replay refused to certify the store; the active file is untouched."""


class _ReplayEngine:
    """Replay the event log into a fresh temporary database and compare."""

    def __init__(self, store_path: str, *, busy_timeout_ms: int = 5000) -> None:
        self.store_path = str(store_path)
        self.busy_timeout_ms = busy_timeout_ms

    def run(self, *, replace: bool) -> dict[str, Any]:
        tmp_path = f"{self.store_path}.replay-{os.getpid()}-{uuid.uuid4().hex}.tmp"
        tmp_wal = f"{tmp_path}-wal"
        tmp_shm = f"{tmp_path}-shm"
        source_connection: sqlite3.Connection | None = None
        tmp_connection: sqlite3.Connection | None = None
        try:
            source_connection = sqlite3.connect(
                self.store_path, timeout=self.busy_timeout_ms / 1000.0, isolation_level=None
            )
            source_connection.row_factory = sqlite3.Row
            source_connection.execute(f"PRAGMA busy_timeout = {int(self.busy_timeout_ms)}")
            event_rows = _rows_as_dicts(source_connection, "events", "seq")
            rebuilt = _replay_projection_rows(event_rows)

            tmp_connection = sqlite3.connect(tmp_path, isolation_level=None)
            tmp_connection.row_factory = sqlite3.Row
            tmp_connection.execute("PRAGMA journal_mode = WAL")
            tmp_connection.executescript(
                "BEGIN IMMEDIATE;\n" + _CONTRACT_DDL + "\n" + _APPEND_ONLY_TRIGGERS
                + f"\nPRAGMA user_version = {SCHEMA_VERSION};\nCOMMIT;"
            )
            # Verbatim copy of the append-only log and the independent audit
            # table (audit_log is not rebuilt from events per C-10).
            tmp_connection.execute("ATTACH DATABASE ? AS src", (self.store_path,))
            tmp_connection.execute("BEGIN IMMEDIATE")
            tmp_connection.execute(
                "INSERT INTO events(seq,event_id,trace_id,type,payload_json,prev_hash,hash,created_at) "
                "SELECT seq,event_id,trace_id,type,payload_json,prev_hash,hash,created_at FROM src.events ORDER BY seq"
            )
            tmp_connection.execute(
                "INSERT INTO audit_log(seq,at,actor,action,detail_json,policy_version) "
                "SELECT seq,at,actor,action,detail_json,policy_version FROM src.audit_log ORDER BY seq"
            )
            tmp_connection.executemany(
                "INSERT INTO objects(object_type,object_id,version,state_json,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                [
                    (row["object_type"], row["object_id"], row["version"], row["state_json"], row["created_at"], row["updated_at"])
                    for row in rebuilt["objects"]
                ],
            )
            tmp_connection.executemany(
                "INSERT INTO idempotency(idempotency_key,request_digest,first_result_json,created_at) VALUES(?,?,?,?)",
                [
                    (row["idempotency_key"], row["request_digest"], row["first_result_json"], row["created_at"])
                    for row in rebuilt["idempotency"]
                ],
            )
            tmp_connection.executemany(
                "INSERT INTO outbox(%s) VALUES(%s)"
                % (",".join(OUTBOX_COLUMNS), ",".join("?" * len(OUTBOX_COLUMNS))),
                [tuple(row[column] for column in OUTBOX_COLUMNS) for row in rebuilt["outbox"]],
            )
            tmp_connection.executemany(
                "INSERT INTO trace_spans(trace_id,span_id,parent_span_id,seq,payload_json,prev_hash,span_hash,created_at) VALUES(?,?,?,?,?,?,?,?)",
                [
                    (row["trace_id"], row["span_id"], row["parent_span_id"], row["seq"], row["payload_json"], row["prev_hash"], row["span_hash"], row["created_at"])
                    for row in rebuilt["trace_spans"]
                ],
            )
            tmp_connection.executemany(
                "INSERT INTO checkpoints(checkpoint_id,trace_id,last_seq,chain_head,prev_checkpoint_hash,checkpoint_hash,created_at) VALUES(?,?,?,?,?,?,?)",
                [
                    (row["checkpoint_id"], row["trace_id"], row["last_seq"], row["chain_head"], row["prev_checkpoint_hash"], row["checkpoint_hash"], row["created_at"])
                    for row in rebuilt["checkpoints"]
                ],
            )
            tmp_connection.execute("COMMIT")
            tmp_connection.execute("DETACH DATABASE src")

            # Field-by-field projection comparison against the active store.
            for table, order in _REPLAY_TABLE_ORDERS:
                live = _rows_as_dicts(source_connection, table, order)
                fresh = _rows_as_dicts(tmp_connection, table, order)
                if _canonical_dump(live) != _canonical_dump(fresh):
                    raise FleetStoreError(
                        "REPLAY_PROJECTION_INVALID",
                        f"Projection {table} does not match the event-derived replay",
                    )

            digest = self._replay_digest(tmp_connection, event_rows)

            replaced = False
            if replace:
                source_connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                source_connection.close()
                source_connection = None
                tmp_connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                tmp_connection.close()
                tmp_connection = None
                for suffix in ("-wal", "-shm"):
                    stale = self.store_path + suffix
                    if os.path.exists(stale):
                        os.remove(stale)
                os.replace(tmp_path, self.store_path)
                replaced = True
            return {
                "valid": True,
                "event_count": len(event_rows),
                "chain_head": event_rows[-1]["hash"] if event_rows else EVENTS_GENESIS,
                "replay_digest": digest,
                "replaced": replaced,
                "recovery_mode_required": True,
            }
        except FleetStoreError:
            self._abort(tmp_connection, tmp_path, tmp_wal, tmp_shm)
            raise
        except (sqlite3.Error, OSError, ValueError, TypeError) as exc:
            self._abort(tmp_connection, tmp_path, tmp_wal, tmp_shm)
            raise ReplayRejected(
                "REPLAY_PROJECTION_INVALID", f"Replay could not certify the store: {exc}"
            ) from exc
        finally:
            if source_connection is not None:
                source_connection.close()
            if tmp_connection is not None:
                tmp_connection.close()

    def _replay_digest(self, tmp_connection: sqlite3.Connection, event_rows: list[dict[str, Any]]) -> str:
        sections: dict[str, Any] = {
            "chain_head": event_rows[-1]["hash"] if event_rows else EVENTS_GENESIS,
            "events": event_rows,
        }
        for table, order in _REPLAY_TABLE_ORDERS:
            sections[table] = _rows_as_dicts(tmp_connection, table, order)
        return hashlib.sha256(canonical_json(sections).encode("utf-8")).hexdigest()

    @staticmethod
    def _abort(
        tmp_connection: sqlite3.Connection | None,
        tmp_path: str,
        tmp_wal: str,
        tmp_shm: str,
    ) -> None:
        if tmp_connection is not None:
            try:
                tmp_connection.rollback()
            except sqlite3.Error:
                pass
            tmp_connection.close()
        for path in (tmp_path, tmp_wal, tmp_shm):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass


def _rows_as_dicts(connection: sqlite3.Connection, table: str, order: str) -> list[dict[str, Any]]:
    return [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY {order}")]


def _canonical_dump(rows: list[dict[str, Any]]) -> str:
    return canonical_json(rows)


# Store-level API surface -----------------------------------------------------


def _store_replay(self: SQLiteEventStore, *, replace: bool) -> dict[str, Any]:
    return _ReplayEngine(self.db_path, busy_timeout_ms=self.busy_timeout_ms).run(replace=replace)


def replay(self: SQLiteEventStore) -> dict[str, Any]:
    """Deterministic C-10 replay: validate everything, then atomically swap.

    Must be run while ordinary dispatch/merge/side effects are paused
    (recovery mode); the returned ``recovery_mode_required`` flag reports
    that resuming normal operation still requires the C-02 human approval
    step, which the control plane owns.
    """
    return _store_replay(self, replace=True)


def verify_integrity(self: SQLiteEventStore) -> dict[str, Any]:
    """Run the full replay validation without replacing the active file."""
    return _store_replay(self, replace=False)


def dump_projections(self: SQLiteEventStore) -> str:
    """Canonical dump of all persistent tables (test/evidence helper)."""
    with closing(self._connect()) as connection:
        sections = {"events": _rows_as_dicts(connection, "events", "seq")}
        for table, order in _REPLAY_TABLE_ORDERS:
            sections[table] = _rows_as_dicts(connection, table, order)
        sections["audit_log"] = _rows_as_dicts(connection, "audit_log", "seq")
        return canonical_json(sections)


SQLiteEventStore.replay = replay  # type: ignore[attr-defined]
SQLiteEventStore.verify_integrity = verify_integrity  # type: ignore[attr-defined]
SQLiteEventStore.dump_projections = dump_projections  # type: ignore[attr-defined]


def _main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in {"migrate", "verify"}:
        print("usage: python -m fleet_control.event_store {migrate|verify} <db-path>", file=sys.stderr)
        return 2
    if argv[1] == "migrate":
        report = migrate_database(argv[2])
        print(canonical_json(report))
        return 0
    report = _ReplayEngine(argv[2]).run(replace=False)
    print(canonical_json(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv))
