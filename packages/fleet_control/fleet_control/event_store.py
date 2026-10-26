from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping

EVENTS_GENESIS = hashlib.sha256(b"fleet.events.genesis").hexdigest()
_ID_FIELDS = {"Task": "task_id"}
_TASK_STATES = {
    "draft", "ready", "assigned", "running", "submitted", "validating",
    "awaiting_approval", "merge_queued", "completed", "escalated", "blocked",
    "failed", "cancel_requested", "cancelled", "recovery_required", "quarantined",
}
_TASK_REQUIRED_FIELDS = {
    "task_id", "title", "intent", "risk_level", "allowed_paths", "acceptance",
    "budget", "state", "base_commit",
}
_TASK_OPTIONAL_FIELDS = {"deps"}
_OBJECT_EVENT_TYPES = {"object_created", "state_transition", "object_changed"}
_SPAN_REQUIRED_FIELDS = {
    "schema_version", "trace_id", "span_id", "parent_span_id", "seq", "type",
    "started_at", "ended_at", "status", "refs", "evidence_digest", "prev_hash",
}


class FleetStoreError(RuntimeError):
    """A fail-closed event-store rejection with a stable machine-readable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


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
    """Hash a full event record, excluding its own hash and linking the previous hash."""
    normalized = dict(record)
    normalized.pop("hash", None)
    previous = normalized.get("prev_hash")
    if not isinstance(previous, str):
        raise FleetStoreError("TRACE_CHAIN_INVALID", "Event has no previous hash")
    try:
        previous_bytes = previous.encode("ascii")
    except UnicodeEncodeError as exc:
        raise FleetStoreError("TRACE_CHAIN_INVALID", "Previous hash must be ASCII") from exc
    return hashlib.sha256(canonical_json(normalized).encode("utf-8") + previous_bytes).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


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


def _validate_uuid4(value: Any, field: str) -> None:
    if not isinstance(value, str):
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must be a UUIDv4 string")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must be a UUIDv4 string") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"{field} must be a normalized UUIDv4 string")


def _validate_span_payload(span: dict[str, Any]) -> tuple[str, str]:
    missing = _SPAN_REQUIRED_FIELDS - span.keys()
    if missing:
        raise FleetStoreError("SPAN_INVALID", f"span is missing required fields: {sorted(missing)}")
    trace_id = span.get("trace_id")
    span_id = span.get("span_id")
    try:
        _validate_uuid4(trace_id, "span.trace_id")
        _validate_uuid4(span_id, "span.span_id")
        if span.get("parent_span_id") is not None:
            _validate_uuid4(span["parent_span_id"], "span.parent_span_id")
    except FleetStoreError as exc:
        raise FleetStoreError("SPAN_INVALID", str(exc)) from exc
    if isinstance(span.get("seq"), bool) or not isinstance(span.get("seq"), int) or span["seq"] < 1:
        raise FleetStoreError("SPAN_INVALID", "span.seq must be a positive integer")
    if span.get("schema_version") != "fleet.trace.v1":
        raise FleetStoreError("SPAN_INVALID", "span.schema_version must be fleet.trace.v1")
    for field in ("type", "status", "evidence_digest", "prev_hash"):
        if not isinstance(span.get(field), str) or not span[field].strip():
            raise FleetStoreError("SPAN_INVALID", f"span.{field} must be a non-empty string")
    if span["status"] not in {"ok", "error", "timeout", "escalated"}:
        raise FleetStoreError("SPAN_INVALID", "span.status is not in the contract enum")
    if not isinstance(span.get("refs"), dict):
        raise FleetStoreError("SPAN_INVALID", "span.refs must be an object")
    for field in ("evidence_digest", "prev_hash"):
        if re.fullmatch(r"[0-9a-f]{64}", span[field]) is None:
            raise FleetStoreError("SPAN_INVALID", f"span.{field} must be a lowercase SHA-256 hex digest")
    started = _validate_timestamp(span.get("started_at"), "span.started_at", error_code="SPAN_INVALID")
    ended = _validate_timestamp(span.get("ended_at"), "span.ended_at", error_code="SPAN_INVALID")
    if ended < started:
        raise FleetStoreError("SPAN_INVALID", "span.ended_at must not precede started_at")
    return trace_id, span_id


def _validate_task_snapshot(snapshot: dict[str, Any]) -> None:
    keys = set(snapshot)
    missing = _TASK_REQUIRED_FIELDS - keys
    extra = keys - _TASK_REQUIRED_FIELDS - _TASK_OPTIONAL_FIELDS
    if missing or extra:
        raise FleetStoreError(
            "OBJECT_SCHEMA_INVALID",
            f"Task snapshot field mismatch; missing={sorted(missing)}, extra={sorted(extra)}",
        )
    _validate_uuid4(snapshot["task_id"], "task_id")
    if not isinstance(snapshot["title"], str) or len(snapshot["title"]) > 200:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task title must be a string of at most 200 characters")
    if not isinstance(snapshot["intent"], str):
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task intent must be a string")
    if not isinstance(snapshot["risk_level"], str) or snapshot["risk_level"] not in {"low", "medium", "high"}:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task risk_level is not in the contract enum")
    paths = snapshot["allowed_paths"]
    if not isinstance(paths, list) or not paths or any(not isinstance(path, str) for path in paths):
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task allowed_paths must be a non-empty string array")
    acceptance = snapshot["acceptance"]
    if not isinstance(acceptance, dict) or set(acceptance) - {"criteria", "tests"}:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task acceptance has an invalid shape")
    if not isinstance(acceptance.get("criteria"), list) or not acceptance["criteria"]:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task acceptance.criteria must be a non-empty array")
    if "tests" in acceptance and not isinstance(acceptance["tests"], list):
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task acceptance.tests must be an array")
    budget = snapshot["budget"]
    if not isinstance(budget, dict) or set(budget) != {"max_tokens", "max_cost", "max_wall_ms", "max_attempts"}:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task budget has an invalid shape")
    for field, minimum in (("max_tokens", 1), ("max_wall_ms", 1000), ("max_attempts", 1)):
        value = budget[field]
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", f"Task budget.{field} is below its minimum or has the wrong type")
    if budget["max_attempts"] > 10:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task budget.max_attempts must be at most 10")
    money = budget["max_cost"]
    if not isinstance(money, dict) or set(money) != {"amount", "currency"}:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task budget.max_cost has an invalid shape")
    amount = money["amount"]
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount):
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task budget.max_cost.amount must be a finite number")
    if not isinstance(money["currency"], str) or len(money["currency"]) < 3:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task budget.max_cost.currency must have at least three characters")
    if not isinstance(snapshot["state"], str) or snapshot["state"] not in _TASK_STATES:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task state is not in the contract enum")
    if not isinstance(snapshot["base_commit"], str) or re.fullmatch(r"[0-9a-f]{40}", snapshot["base_commit"]) is None:
        raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task base_commit must be a lowercase 40-character Git SHA")
    if "deps" in snapshot:
        if not isinstance(snapshot["deps"], list):
            raise FleetStoreError("OBJECT_SCHEMA_INVALID", "Task deps must be an array")
        for dependency in snapshot["deps"]:
            _validate_uuid4(dependency, "deps item")


class SQLiteEventStore:
    """Small local event-store slice for RC7 Task transitions and trace spans.

    Implemented: validated Task snapshots, append-only event rows, version fencing,
    optional idempotency, event/span hash verification, and projection consistency.
    Effect/outbox dispatch, approvals, merge queue, sandboxing, checkpoints, and
    production orchestration are not implemented; unsupported paths fail closed.
    """

    def __init__(
        self,
        db_path: str | Path,
        *,
        allowed_transitions: Mapping[str, set[tuple[str, str]]] | None = None,
    ) -> None:
        self.db_path = str(db_path)
        if self.db_path == ":memory:":
            raise ValueError("Use a temporary file-backed database so independent connections share state")
        self.allowed_transitions = {
            object_type: frozenset(pairs)
            for object_type, pairs in (allowed_transitions or {}).items()
        }
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize(self) -> None:
        ddl = """
        CREATE TABLE IF NOT EXISTS objects(
          object_type TEXT NOT NULL, object_id TEXT NOT NULL,
          version INTEGER NOT NULL CHECK(version >= 1), state_json TEXT NOT NULL,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
          PRIMARY KEY(object_type, object_id));
        CREATE TABLE IF NOT EXISTS events(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL UNIQUE,
          trace_id TEXT NULL, type TEXT NOT NULL, payload_json TEXT NOT NULL,
          prev_hash TEXT NOT NULL, hash TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS idempotency(
          idempotency_key TEXT NOT NULL PRIMARY KEY, request_digest TEXT NOT NULL,
          first_result_json TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS outbox(
          effect_id TEXT NOT NULL PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
          request_digest TEXT NOT NULL, state TEXT NOT NULL,
          attempts INTEGER NOT NULL DEFAULT 0, next_action_at TEXT,
          payload_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
          target_system TEXT NOT NULL, target_op TEXT NOT NULL,
          idempotency_capability TEXT NOT NULL, dispatch_started_at TEXT, target_ref TEXT);
        CREATE TABLE IF NOT EXISTS trace_spans(
          trace_id TEXT NOT NULL, span_id TEXT NOT NULL, parent_span_id TEXT,
          seq INTEGER NOT NULL, payload_json TEXT NOT NULL, prev_hash TEXT NOT NULL,
          span_hash TEXT NOT NULL, created_at TEXT NOT NULL,
          PRIMARY KEY(trace_id, span_id), UNIQUE(trace_id, seq));
        CREATE TABLE IF NOT EXISTS checkpoints(
          checkpoint_id TEXT NOT NULL PRIMARY KEY, trace_id TEXT NOT NULL,
          last_seq INTEGER NOT NULL, chain_head TEXT NOT NULL,
          prev_checkpoint_hash TEXT NOT NULL, checkpoint_hash TEXT NOT NULL,
          created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit_log(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          actor TEXT NOT NULL, action TEXT NOT NULL, detail_json TEXT NOT NULL,
          policy_version TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS events_append_only_update
          BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'EVENTS_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS events_append_only_delete
          BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'EVENTS_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS audit_log_append_only_update
          BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS audit_log_append_only_delete
          BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        """
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(ddl)

    def _check_idempotency(
        self, connection: sqlite3.Connection, key: str | None, digest: str | None
    ) -> tuple[bool, dict[str, Any] | None]:
        if (key is None) != (digest is None):
            raise FleetStoreError("IDEMPOTENCY_INPUT_INVALID", "Key and request digest must be supplied together")
        if key is None:
            return False, None
        _require_text(key, "idempotency_key")
        _require_text(digest, "request_digest")
        row = connection.execute(
            "SELECT request_digest, first_result_json FROM idempotency WHERE idempotency_key = ?",
            (key,),
        ).fetchone()
        if row is None:
            return False, None
        if row["request_digest"] != digest:
            raise FleetStoreError("IDEMPOTENCY_CONFLICT", "Idempotency key was used with a different request digest")
        return True, json.loads(row["first_result_json"])

    def _append_event(
        self,
        connection: sqlite3.Connection,
        *,
        event_id: str,
        trace_id: str | None,
        event_type: str,
        payload: dict[str, Any],
        created_at: str,
    ) -> tuple[int, str]:
        last = connection.execute("SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        seq = 1 if last is None else int(last["seq"]) + 1
        previous = EVENTS_GENESIS if last is None else str(last["hash"])
        record = {
            "seq": seq,
            "event_id": event_id,
            "trace_id": trace_id,
            "type": event_type,
            "payload": payload,
            "created_at": created_at,
            "prev_hash": previous,
        }
        digest = hash_event_record(record)
        connection.execute(
            "INSERT INTO events(seq,event_id,trace_id,type,payload_json,prev_hash,hash,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (seq, event_id, trace_id, event_type, canonical_json(payload), previous, digest, created_at),
        )
        return seq, digest

    def _validate_identity(self, object_type: str, object_id: str, snapshot: dict[str, Any]) -> None:
        identity_field = _ID_FIELDS.get(object_type)
        if identity_field is None:
            raise FleetStoreError("UNSUPPORTED_OBJECT_TYPE", f"This slice only supports the RC7 Task object, not {object_type}")
        if snapshot.get(identity_field) != object_id:
            raise FleetStoreError("OBJECT_ID_MISMATCH", f"Snapshot {identity_field} must match the primary object ID")
        _validate_task_snapshot(snapshot)

    def _write_object_event(
        self,
        *,
        object_type: str,
        object_id: str,
        snapshot: dict[str, Any],
        actor: str,
        event_type: str,
        expected_version: int | None,
        from_state: str | None,
        to_state: str | None,
        idempotency_key: str | None,
        request_digest: str | None,
        trace_id: str | None,
        created_at: str | None,
    ) -> dict[str, Any]:
        _require_text(object_type, "object_type")
        _require_text(object_id, "object_id")
        _require_text(actor, "actor")
        if not isinstance(snapshot, dict):
            raise FleetStoreError("INVALID_INPUT", "object_snapshot must be an object")
        self._validate_identity(object_type, object_id, snapshot)
        if event_type not in _OBJECT_EVENT_TYPES:
            raise FleetStoreError("UNKNOWN_EVENT_TYPE", f"Unsupported object event type: {event_type}")
        if event_type == "object_created" and expected_version is not None:
            raise FleetStoreError("INVALID_INPUT", "Creation must not specify expected_version")
        if event_type != "object_created" and (not isinstance(expected_version, int) or expected_version < 1):
            raise FleetStoreError("INVALID_INPUT", "Updates require a positive expected_version")
        if trace_id is not None:
            _validate_uuid4(trace_id, "trace_id")
        event_time = created_at or _utc_now()
        _validate_timestamp(event_time, "created_at")

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            duplicate, original_result = self._check_idempotency(connection, idempotency_key, request_digest)
            if duplicate:
                connection.rollback()
                return {"result": original_result, "deduplicated": True}

            current = connection.execute(
                "SELECT version,state_json,created_at FROM objects WHERE object_type=? AND object_id=?",
                (object_type, object_id),
            ).fetchone()
            if event_type == "object_created":
                if current is not None:
                    raise FleetStoreError("OBJECT_ALREADY_EXISTS", "Object creation requires an absent object")
                version_before = None
                version_after = 1
            else:
                if current is None:
                    raise FleetStoreError("OBJECT_NOT_FOUND", "Cannot update an object that does not exist")
                if int(current["version"]) != expected_version:
                    raise FleetStoreError("VERSION_CONFLICT", "Expected object version is stale")
                version_before = int(current["version"])
                version_after = version_before + 1
                current_snapshot = json.loads(current["state_json"])
                if event_type == "state_transition":
                    if not isinstance(from_state, str) or not isinstance(to_state, str):
                        raise FleetStoreError("STATE_TRANSITION_INVALID", "State transitions require from_state and to_state")
                    if current_snapshot.get("state") != from_state or snapshot.get("state") != to_state:
                        raise FleetStoreError("STATE_TRANSITION_INVALID", "State transition does not match the current and target snapshots")
                    allowed = self.allowed_transitions.get(object_type)
                    if allowed is None:
                        raise FleetStoreError("STATE_POLICY_UNCONFIGURED", "No state-transition policy is configured for this object type")
                    if (from_state, to_state) not in allowed:
                        raise FleetStoreError("STATE_TRANSITION_DENIED", "Transition is not in the configured allowlist")
                elif snapshot.get("state") != current_snapshot.get("state"):
                    raise FleetStoreError("STATE_CHANGE_REQUIRES_TRANSITION", "object_changed cannot change the state field")

            operation_id = str(uuid.uuid4())
            event_id = str(uuid.uuid4())
            payload: dict[str, Any] = {
                "operation_id": operation_id,
                "object_type": object_type,
                "object_id": object_id,
                "actor": actor,
                "version_before": version_before,
                "version_after": version_after,
                "object_snapshot": snapshot,
            }
            if event_type == "state_transition":
                payload["from_state"] = from_state
                payload["to_state"] = to_state
            result = {"new_version": version_after, "event_ids": [event_id]}
            if idempotency_key is not None:
                payload["idempotency_key"] = idempotency_key
                payload["request_digest"] = request_digest
                payload["operation_result"] = result
                payload["primary_object_type"] = object_type
                payload["primary_object_id"] = object_id

            self._append_event(
                connection,
                event_id=event_id,
                trace_id=trace_id,
                event_type=event_type,
                payload=payload,
                created_at=event_time,
            )
            if event_type == "object_created":
                connection.execute(
                    "INSERT INTO objects(object_type,object_id,version,state_json,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                    (object_type, object_id, version_after, canonical_json(snapshot), event_time, event_time),
                )
            else:
                connection.execute(
                    "UPDATE objects SET version=?,state_json=?,updated_at=? WHERE object_type=? AND object_id=?",
                    (version_after, canonical_json(snapshot), event_time, object_type, object_id),
                )
            if idempotency_key is not None:
                connection.execute(
                    "INSERT INTO idempotency(idempotency_key,request_digest,first_result_json,created_at) VALUES(?,?,?,?)",
                    (idempotency_key, request_digest, canonical_json(result), event_time),
                )
            connection.commit()
            return {"result": result, "deduplicated": False}
        except FleetStoreError:
            connection.rollback()
            raise
        except sqlite3.IntegrityError as exc:
            connection.rollback()
            raise FleetStoreError("STORE_CONSTRAINT_VIOLATION", "SQLite rejected an event-store constraint") from exc
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create_object(
        self,
        object_type: str,
        object_id: str,
        snapshot: dict[str, Any],
        *,
        actor: str,
        idempotency_key: str | None = None,
        request_digest: str | None = None,
        trace_id: str | None = None,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        return self._write_object_event(
            object_type=object_type, object_id=object_id, snapshot=snapshot, actor=actor,
            event_type="object_created", expected_version=None, from_state=None, to_state=None,
            idempotency_key=idempotency_key, request_digest=request_digest,
            trace_id=trace_id, created_at=created_at,
        )

    def commit_transition(
        self,
        object_type: str,
        object_id: str,
        expected_version: int,
        snapshot: dict[str, Any],
        *,
        actor: str,
        from_state: str,
        to_state: str,
        idempotency_key: str | None = None,
        request_digest: str | None = None,
        trace_id: str | None = None,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        return self._write_object_event(
            object_type=object_type, object_id=object_id, snapshot=snapshot, actor=actor,
            event_type="state_transition", expected_version=expected_version,
            from_state=from_state, to_state=to_state, idempotency_key=idempotency_key,
            request_digest=request_digest, trace_id=trace_id, created_at=created_at,
        )

    def change_object_fields(
        self,
        object_type: str,
        object_id: str,
        expected_version: int,
        snapshot: dict[str, Any],
        *,
        actor: str,
        idempotency_key: str | None = None,
        request_digest: str | None = None,
        trace_id: str | None = None,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        return self._write_object_event(
            object_type=object_type, object_id=object_id, snapshot=snapshot, actor=actor,
            event_type="object_changed", expected_version=expected_version,
            from_state=None, to_state=None, idempotency_key=idempotency_key,
            request_digest=request_digest, trace_id=trace_id, created_at=created_at,
        )

    def record_span(self, span: dict[str, Any], *, created_at: str | None = None) -> dict[str, Any]:
        if not isinstance(span, dict):
            raise FleetStoreError("SPAN_INVALID", "span must be an object")
        trace_id, span_id = _validate_span_payload(span)
        previous = span["prev_hash"]
        event_time = created_at or _utc_now()
        _validate_timestamp(event_time, "created_at")
        operation_id = str(uuid.uuid4())
        span_copy = dict(span)
        supplied_hash = span_copy.pop("span_hash", None)

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            prior = connection.execute(
                "SELECT seq,span_hash FROM trace_spans WHERE trace_id=? ORDER BY seq DESC LIMIT 1",
                (trace_id,),
            ).fetchone()
            expected_seq = 1 if prior is None else int(prior["seq"]) + 1
            if span_copy["seq"] != expected_seq:
                raise FleetStoreError("TRACE_SEQ_CONFLICT", f"Expected span sequence {expected_seq}")
            if prior is not None and span_copy["prev_hash"] != prior["span_hash"]:
                raise FleetStoreError("TRACE_CHAIN_INVALID", "span.prev_hash does not match the previous span")
            span_hash = hashlib.sha256(
                canonical_json(span_copy).encode("utf-8") + span_copy["prev_hash"].encode("ascii")
            ).hexdigest()
            if supplied_hash is not None and supplied_hash != span_hash:
                raise FleetStoreError("TRACE_CHAIN_INVALID", "Provided span_hash does not match the canonical span")
            span_copy["span_hash"] = span_hash
            payload = {"operation_id": operation_id, "span": span_copy}
            event_id = str(uuid.uuid4())
            self._append_event(
                connection, event_id=event_id, trace_id=trace_id,
                event_type="span_recorded", payload=payload, created_at=event_time,
            )
            connection.execute(
                "INSERT INTO trace_spans(trace_id,span_id,parent_span_id,seq,payload_json,prev_hash,span_hash,created_at) VALUES(?,?,?,?,?,?,?,?)",
                (trace_id, span_id, span_copy.get("parent_span_id"), span_copy["seq"],
                 canonical_json(span_copy), span_copy["prev_hash"], span_hash, event_time),
            )
            connection.commit()
            return {"event_id": event_id, "trace_id": trace_id, "seq": span_copy["seq"], "span_hash": span_hash}
        except FleetStoreError:
            connection.rollback()
            raise
        except sqlite3.IntegrityError as exc:
            connection.rollback()
            raise FleetStoreError("TRACE_SEQ_CONFLICT", "Trace span identity or sequence already exists") from exc
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def verify_integrity(self) -> dict[str, Any]:
        """Verify the supported event chain and its object/span projections.

        This is a verifier for the implemented slice, not the full RC7 replay
        algorithm: unsupported event types or non-empty unsupported projections
        cause a fail-closed error rather than being silently ignored.
        """
        with closing(self._connect()) as connection:
            connection.execute("BEGIN")
            try:
                rows = connection.execute("SELECT * FROM events ORDER BY seq").fetchall()
                previous = EVENTS_GENESIS
                expected_seq = 1
                objects: dict[tuple[str, str], dict[str, Any]] = {}
                spans: dict[tuple[str, str], dict[str, Any]] = {}
                span_heads: dict[str, tuple[int, str]] = {}
                seen_operations: set[str] = set()
                idempotency: dict[str, tuple[str, str, str]] = {}

                for row in rows:
                    if int(row["seq"]) != expected_seq or row["prev_hash"] != previous:
                        raise FleetStoreError("TRACE_CHAIN_INVALID", "Event sequence or previous-hash link is broken")
                    _validate_timestamp(row["created_at"], "event.created_at", error_code="TRACE_CHAIN_INVALID")
                    payload = json.loads(row["payload_json"])
                    if canonical_json(payload) != row["payload_json"]:
                        raise FleetStoreError(
                            "TRACE_CHAIN_INVALID",
                            "payload_json is not stored in canonical JCS form (v1.0.0 C-10 round-trip rule)",
                        )
                    record = {
                        "seq": int(row["seq"]), "event_id": row["event_id"],
                        "trace_id": row["trace_id"], "type": row["type"],
                        "payload": payload, "created_at": row["created_at"],
                        "prev_hash": row["prev_hash"],
                    }
                    if hash_event_record(record) != row["hash"]:
                        raise FleetStoreError("TRACE_CHAIN_INVALID", "Event hash does not match the full event record")
                    try:
                        parsed_event_id = uuid.UUID(row["event_id"])
                    except (ValueError, TypeError, AttributeError) as exc:
                        raise FleetStoreError("TRACE_CHAIN_INVALID", "Event ID is not a valid UUIDv4") from exc
                    if parsed_event_id.version != 4 or str(parsed_event_id) != row["event_id"]:
                        raise FleetStoreError("TRACE_CHAIN_INVALID", "Event ID is not a normalized UUIDv4")
                    if row["trace_id"] is not None:
                        try:
                            parsed_trace_id = uuid.UUID(row["trace_id"])
                        except (ValueError, TypeError, AttributeError) as exc:
                            raise FleetStoreError("TRACE_CHAIN_INVALID", "Event trace_id is not a valid UUIDv4") from exc
                        if parsed_trace_id.version != 4 or str(parsed_trace_id) != row["trace_id"]:
                            raise FleetStoreError("TRACE_CHAIN_INVALID", "Event trace_id is not a normalized UUIDv4")
                    operation_id = payload.get("operation_id")
                    try:
                        parsed_operation = uuid.UUID(str(operation_id))
                    except (ValueError, TypeError, AttributeError) as exc:
                        raise FleetStoreError("EVENT_PAYLOAD_INVALID", "Event operation_id is missing or invalid") from exc
                    if parsed_operation.version != 4 or str(parsed_operation) != operation_id or str(parsed_operation) in seen_operations:
                        raise FleetStoreError("EVENT_GROUP_INVALID", "This slice requires a unique UUIDv4 operation_id per event")
                    seen_operations.add(str(parsed_operation))

                    event_type = str(row["type"])
                    if event_type in _OBJECT_EVENT_TYPES:
                        object_type = payload.get("object_type")
                        object_id = payload.get("object_id")
                        snapshot = payload.get("object_snapshot")
                        if not isinstance(object_type, str) or not isinstance(object_id, str) or not isinstance(snapshot, dict):
                            raise FleetStoreError("EVENT_PAYLOAD_INVALID", "Object event lacks a complete object snapshot")
                        self._validate_identity(object_type, object_id, snapshot)
                        key = (object_type, object_id)
                        current = objects.get(key)
                        before = payload.get("version_before")
                        after = payload.get("version_after")
                        if event_type == "object_created":
                            if current is not None or before is not None or after != 1:
                                raise FleetStoreError("REPLAY_PROJECTION_INVALID", "Object creation version/absence invariant failed")
                            objects[key] = {"version": 1, "state_json": canonical_json(snapshot), "created_at": row["created_at"], "updated_at": row["created_at"], "snapshot": snapshot}
                        else:
                            if current is None or before != current["version"] or after != before + 1:
                                raise FleetStoreError("REPLAY_PROJECTION_INVALID", "Object version continuity failed")
                            current_state = current["snapshot"].get("state")
                            next_state = snapshot.get("state")
                            if event_type == "state_transition":
                                from_state, to_state = payload.get("from_state"), payload.get("to_state")
                                if current_state != from_state or next_state != to_state:
                                    raise FleetStoreError("REPLAY_PROJECTION_INVALID", "State transition snapshot does not match its states")
                                allowed = self.allowed_transitions.get(object_type)
                                if allowed is None or (from_state, to_state) not in allowed:
                                    raise FleetStoreError("STATE_TRANSITION_DENIED", "Replay found a transition not allowed by the loaded policy")
                            elif current_state != next_state:
                                raise FleetStoreError("REPLAY_PROJECTION_INVALID", "object_changed altered state without a transition event")
                            objects[key] = {"version": after, "state_json": canonical_json(snapshot), "created_at": current["created_at"], "updated_at": row["created_at"], "snapshot": snapshot}

                        key_value = payload.get("idempotency_key")
                        digest_value = payload.get("request_digest")
                        if (key_value is None) != (digest_value is None):
                            raise FleetStoreError("IDEMPOTENCY_PROJECTION_INVALID", "Event has only one idempotency field")
                        if key_value is not None:
                            result = payload.get("operation_result")
                            if (
                                not isinstance(result, dict)
                                or payload.get("primary_object_type") != object_type
                                or payload.get("primary_object_id") != object_id
                                or result.get("new_version") != after
                                or result.get("event_ids") != [row["event_id"]]
                            ):
                                raise FleetStoreError("IDEMPOTENCY_PROJECTION_INVALID", "Terminal idempotency result is incomplete")
                            if key_value in idempotency:
                                raise FleetStoreError("IDEMPOTENCY_PROJECTION_INVALID", "Duplicate idempotency key in event history")
                            idempotency[key_value] = (digest_value, canonical_json(result), row["created_at"])
                        elif any(name in payload for name in ("operation_result", "primary_object_type", "primary_object_id")):
                            raise FleetStoreError("IDEMPOTENCY_PROJECTION_INVALID", "Non-idempotent event carries an idempotency result")
                    elif event_type == "span_recorded":
                        span = payload.get("span")
                        if not isinstance(span, dict) or span.get("trace_id") != row["trace_id"]:
                            raise FleetStoreError("EVENT_PAYLOAD_INVALID", "Span event trace identity is invalid")
                        try:
                            _validate_span_payload(span)
                        except FleetStoreError as exc:
                            raise FleetStoreError("EVENT_PAYLOAD_INVALID", str(exc)) from exc
                        trace_id = span["trace_id"]
                        span_key = (trace_id, span["span_id"])
                        if span_key in spans:
                            raise FleetStoreError("REPLAY_PROJECTION_INVALID", "Duplicate span ID")
                        last_seq, last_hash = span_heads.get(trace_id, (0, ""))
                        if span["seq"] != last_seq + 1:
                            raise FleetStoreError("TRACE_CHAIN_INVALID", "Span sequence is not continuous")
                        if last_seq and span["prev_hash"] != last_hash:
                            raise FleetStoreError("TRACE_CHAIN_INVALID", "Span previous-hash link is broken")
                        unsigned_span = dict(span)
                        declared_span_hash = unsigned_span.pop("span_hash", None)
                        actual_span_hash = hashlib.sha256(
                            canonical_json(unsigned_span).encode("utf-8") + unsigned_span["prev_hash"].encode("ascii")
                        ).hexdigest()
                        if declared_span_hash != actual_span_hash:
                            raise FleetStoreError("TRACE_CHAIN_INVALID", "Span hash does not match its full record")
                        spans[span_key] = {"trace_id": trace_id, "span_id": span["span_id"], "parent_span_id": span.get("parent_span_id"), "seq": span["seq"], "payload_json": canonical_json(span), "prev_hash": span["prev_hash"], "span_hash": declared_span_hash, "created_at": row["created_at"]}
                        span_heads[trace_id] = (span["seq"], declared_span_hash)
                    else:
                        raise FleetStoreError("UNSUPPORTED_EVENT_TYPE", f"This slice cannot replay event type {event_type}")

                    previous = row["hash"]
                    expected_seq += 1

                actual_objects = connection.execute("SELECT * FROM objects ORDER BY object_type,object_id").fetchall()
                expected_object_keys = set(objects)
                actual_object_keys = {(row["object_type"], row["object_id"]) for row in actual_objects}
                if actual_object_keys != expected_object_keys:
                    raise FleetStoreError("REPLAY_PROJECTION_INVALID", "Object table does not match the event-derived projection")
                for row in actual_objects:
                    expected = objects[(row["object_type"], row["object_id"])]
                    if (row["version"], row["state_json"], row["created_at"], row["updated_at"]) != (
                        expected["version"], expected["state_json"], expected["created_at"], expected["updated_at"]
                    ):
                        raise FleetStoreError("REPLAY_PROJECTION_INVALID", "Object projection differs from event history")

                actual_idempotency = connection.execute("SELECT * FROM idempotency ORDER BY idempotency_key").fetchall()
                if {row["idempotency_key"] for row in actual_idempotency} != set(idempotency):
                    raise FleetStoreError("IDEMPOTENCY_PROJECTION_INVALID", "Idempotency table does not match event history")
                for row in actual_idempotency:
                    expected = idempotency[row["idempotency_key"]]
                    if (row["request_digest"], row["first_result_json"], row["created_at"]) != expected:
                        raise FleetStoreError("IDEMPOTENCY_PROJECTION_INVALID", "Idempotency result differs from event history")

                actual_spans = connection.execute("SELECT * FROM trace_spans ORDER BY trace_id,seq").fetchall()
                if {(row["trace_id"], row["span_id"]) for row in actual_spans} != set(spans):
                    raise FleetStoreError("REPLAY_PROJECTION_INVALID", "Trace-span table does not match event history")
                for row in actual_spans:
                    expected = spans[(row["trace_id"], row["span_id"])]
                    if any(row[field] != expected[field] for field in expected):
                        raise FleetStoreError("REPLAY_PROJECTION_INVALID", "Trace-span projection differs from event history")

                if connection.execute("SELECT 1 FROM outbox LIMIT 1").fetchone() is not None:
                    raise FleetStoreError("UNSUPPORTED_PROJECTION", "Outbox rows exist but effect event replay is not implemented in this slice")
                if connection.execute("SELECT 1 FROM checkpoints LIMIT 1").fetchone() is not None:
                    raise FleetStoreError("UNSUPPORTED_PROJECTION", "Checkpoint replay is not implemented in this slice")
                return {"valid": True, "event_count": len(rows), "chain_head": previous}
            finally:
                connection.rollback()
