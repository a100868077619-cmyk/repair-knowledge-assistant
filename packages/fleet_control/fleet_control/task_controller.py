from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .event_store import FleetStoreError, SQLiteEventStore, canonical_json

TASK_STATES = (
    "draft", "ready", "assigned", "running", "submitted", "validating",
    "awaiting_approval", "merge_queued", "completed", "escalated", "blocked",
    "failed", "cancel_requested", "cancelled", "recovery_required", "quarantined",
)
TERMINAL_STATES = frozenset({"completed", "failed", "cancelled", "quarantined"})

# C-03 initiator vocabulary: CP is the execution alias of platform_service;
# MC (merge controller) is a platform_service role, so it shares the CP set.
_CP = frozenset({"platform_service", "control_plane"})
_INITIATORS = {
    "L": frozenset({"lead"}),
    "W": frozenset({"worker"}),
    "H": frozenset({"human"}),
    "CP": _CP,
    "MC": _CP,
    "H/L": frozenset({"human", "lead"}),
    "CP/H": _CP | frozenset({"human"}),
}

REJECTION_CODES = (
    "TASK_TRANSITION_ILLEGAL", "TASK_STATE_MISMATCH", "TASK_INITIATOR_INVALID",
    "TASK_EVIDENCE_MISSING", "TASK_EVIDENCE_INVALID", "TASK_PRECONDITION_FAILED",
)


class TaskControllerError(RuntimeError):
    """A fail-closed task-state rejection with a stable machine-readable code.

    ``code`` uses the C-14 catalog term wherever C-14 defines one (the
    GATE_*/APPROVAL_*/COMMIT_*/BUDGET_*/MERGE_FROZEN/POST_VERIFY_INCONCLUSIVE
    family); the task-side rejections C-14 does not catalog use stable
    module-local ``TASK_*`` codes (the event-store slice precedent), with
    sub-cases carried in ``subcode`` per the C-14 detail.subcode style.
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        subcode: str | None = None,
        retryable: bool = False,
        escalate: bool = False,
        freeze: bool = False,
    ):
        super().__init__(message)
        self.code = code
        self.subcode = subcode
        self.retryable = retryable
        self.escalate = escalate
        self.freeze = freeze


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_ts(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or "T" not in value:
        raise TaskControllerError("TASK_EVIDENCE_INVALID", f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError as exc:
        raise TaskControllerError("TASK_EVIDENCE_INVALID", f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise TaskControllerError("TASK_EVIDENCE_INVALID", f"{field} must include a timezone")
    return parsed


def _validate_uuid4(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise TaskControllerError("TASK_EVIDENCE_INVALID", f"{field} must be a UUIDv4 string")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise TaskControllerError("TASK_EVIDENCE_INVALID", f"{field} must be a UUIDv4 string") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise TaskControllerError("TASK_EVIDENCE_INVALID", f"{field} must be a normalized UUIDv4 string")
    return value


def _require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TaskControllerError("TASK_EVIDENCE_INVALID", f"{field} must be a non-empty string")
    return value


def _require_mapping(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or not value:
        raise TaskControllerError("TASK_EVIDENCE_MISSING", f"{field} is required and must be a non-empty mapping")
    return value


def _paths_overlap(left: str, right: str) -> bool:
    left = left.strip().strip("/")
    right = right.strip().strip("/")
    return bool(left) and bool(right) and (
        left == right or left.startswith(right + "/") or right.startswith(left + "/")
    )


class _Row:
    """One row of the frozen §C-02 transition table."""

    def __init__(
        self,
        row_id: str,
        sources: frozenset[str] | str,
        targets: frozenset[str],
        initiator: str,
        *,
        validator: str,
        requires_human: bool = False,
        retryable: bool | None = None,
        timeout: str | None = None,
        basis: str = "",
    ):
        self.row_id = row_id
        self.sources = sources
        self.targets = frozenset(targets)
        self.initiator_key = initiator
        self.initiators = _INITIATORS[initiator]
        self.validator = validator
        self.requires_human = requires_human
        self.retryable = retryable
        self.timeout = timeout
        self.basis = basis

    def matches(self, from_state: str, to_state: str) -> bool:
        if self.sources == "any_non_terminal":
            return from_state not in TERMINAL_STATES and to_state in self.targets
        return from_state in self.sources and to_state in self.targets


_NON_TERMINAL = "any_non_terminal"

# The frozen §C-02 table, row by row, in contract order. Dedicated rows are
# resolved before the generic (任意) rows, so a (from, to) pair always maps
# to exactly one row: first match wins.
TRANSITION_ROWS: tuple[_Row, ...] = (
    _Row("R01", frozenset({"draft"}), {"ready"}, "L", validator="draft_ready",
         basis="规格/验收/预算/allowed_paths 齐;base 冻结"),
    _Row("R02", frozenset({"ready"}), {"assigned"}, "CP", validator="ready_assigned",
         retryable=True, basis="WIP 未满;所有权无冲突;可签租"),
    _Row("R03", frozenset({"assigned"}), {"running"}, "CP", validator="assigned_running",
         basis="Lease active 且代次当前"),
    _Row("R04", frozenset({"running"}), {"submitted"}, "W", validator="running_submitted",
         timeout="max_wall_ms", basis="有 CommitRecord;证据束齐"),
    _Row("R05", frozenset({"submitted"}), {"validating"}, "CP", validator="submitted_validating",
         timeout="gate", basis="候选已构建"),
    _Row("R06", frozenset({"validating"}), {"awaiting_approval"}, "CP", validator="validating_awaiting",
         basis="G0–G4 全 pass 绑定候选"),
    _Row("R07", frozenset({"validating"}), {"running"}, "CP", validator="validating_running",
         retryable=True, basis="reject 或 error(retryable);≤ max_attempts;尽→failed"),
    _Row("R08", frozenset({"validating"}), {"escalated"}, "CP", validator="validating_escalated",
         requires_human=True, basis="escalate / 判官超时分歧"),
    _Row("R09", frozenset({"escalated"}), {"running", "failed", "quarantined"}, "H",
         validator="escalated_disposition", requires_human=True, basis="处置结论"),
    _Row("R10", frozenset({"awaiting_approval"}), {"merge_queued"}, "CP", validator="awaiting_merge_queued",
         requires_human=True, timeout="approval_expiry", basis="有效 approve(C-07)"),
    _Row("R11", frozenset({"awaiting_approval"}), {"validating"}, "CP/H", validator="awaiting_validating",
         requires_human=True, basis="审批撤销(P2-9,非过期;撤销者=人)或审批过期(超时列,CP)"),
    _Row("R12", frozenset({"merge_queued"}), {"completed"}, "MC", validator="merge_queued_completed",
         basis="严格前置六条件"),
    _Row("R13", frozenset({"merge_queued"}), {"recovery_required"}, "MC", validator="merge_queued_recovery",
         requires_human=True, basis="PV 矩阵四行 / revert 未决;S0 告警"),
    _Row("R14", frozenset({"recovery_required"}), {"failed"}, "MC", validator="recovery_failed",
         requires_human=True, basis="专用转换:revert=reconciled ∧ 恢复闸门四要素 ∧ 无未决 Effect"),
    _Row("R15", frozenset({"running"}), {"recovery_required"}, "CP", validator="running_recovery",
         basis="租约未确认/崩溃;接管按 C-08"),
    _Row("R16", frozenset({"recovery_required"}), {"merge_queued", "escalated", "completed", "quarantined"},
         "H", validator="recovery_exit", requires_human=True, basis="四要素解除;completed 另需合并存在且 green"),
    _Row("R17", frozenset({"quarantined"}), {"merge_queued", "failed", "escalated"}, "H",
         validator="quarantine_exit", requires_human=True, basis="误隔离澄清(P2-9):排查结论 + 人批准"),
    # Generic rows (任意). First match wins, so the dedicated rows above own
    # their pairs (e.g. escalated→quarantined resolves to R09, not R18).
    _Row("R18", _NON_TERMINAL, {"quarantined"}, "CP", validator="quarantine_generic",
         requires_human=True, basis="任意活跃→quarantined:完整性违规/旧代次/安全发现 + 证据束"),
    _Row("R19", _NON_TERMINAL, {"cancel_requested"}, "H/L", validator="cancel_requested",
         requires_human=True, basis="无未对账副作用;running 需 H"),
    _Row("R20", frozenset({"cancel_requested"}), {"cancelled"}, "CP", validator="cancel_completed",
         basis="副作用已对账/未发生"),
    _Row("R21", _NON_TERMINAL, {"blocked"}, "H", validator="block", requires_human=True,
         basis="任意↔blocked:理由必填(挂起)"),
    _Row("R22", frozenset({"blocked"}), set(TASK_STATES) - TERMINAL_STATES - {"blocked"}, "H",
         validator="unblock", requires_human=True, basis="任意↔blocked:恢复记录"),
    _Row("R23", _NON_TERMINAL, {"failed"}, "CP", validator="generic_failed",
         basis="任意→failed:预算尽/不可恢复;终态"),
)

_ROW_BY_ID = {row.row_id: row for row in TRANSITION_ROWS}

# The C-02 任意→quarantined row reads 任意活跃; terminal states have no
# outgoing rows at all, and quarantined→quarantined is not a transition.
_GENERIC_SOURCES = frozenset(set(TASK_STATES) - TERMINAL_STATES)


def resolve_row(from_state: str, to_state: str) -> _Row | None:
    """Resolve the single table row that governs a (from, to) pair.

    Self-transitions are never rows: every state change in §C-02 moves.
    """
    if from_state == to_state:
        return None
    for row in TRANSITION_ROWS:
        if row.matches(from_state, to_state):
            return row
    return None


def legal_targets(from_state: str) -> frozenset[str]:
    return frozenset(
        target
        for target in TASK_STATES
        if target != from_state and resolve_row(from_state, target) is not None
    )


class TaskController:
    """The §C-02 Task FSM over the P1 event store.

    Contract anchors, enforced here row by row:

    - 唯一写入路径 commit_transition (§C-02): every accepted transition is
      one ``state_transition`` event group committed through
      ``SQLiteEventStore.commit_transition``; nothing else writes Task state.
    - 状态迁移定义 (P2-4): a state transition is a change of the object's
      ``state`` attribute and nothing else — the controller builds the new
      snapshot itself from the stored snapshot, so callers cannot smuggle
      field edits through a transition; non-state field changes belong in
      ``object_changed`` (which the store forbids from touching state).
    - expected_version optimistic concurrency (§C-02/§C-10): the caller's
      expected version is passed straight through; a stale writer loses with
      VERSION_CONFLICT and the loss is audited.
    - 证据校验 (§C-02 证据 column): each row's evidence is validated before
      the commit; cross-object records (GateRecord/ApprovalRecord/
      MergeCandidate/CommitRecord/Merge) are read from the store, not taken
      on trust from the caller.

    Rejected attempts change nothing and are audited (append-only auxiliary
    audit; UPDATE/DELETE aborted by trigger). Accepted transitions are their
    own audit: the hash-chained event record carries actor, from_state,
    to_state and the full snapshot.
    """

    def __init__(
        self,
        store: SQLiteEventStore,
        *,
        wip_limit: int,
        now_fn: Callable[[], datetime] | None = None,
        freeze_provider: Callable[[], bool] | None = None,
        aux_path: str | Path | None = None,
    ):
        if not isinstance(wip_limit, int) or isinstance(wip_limit, bool) or wip_limit < 1:
            raise ValueError("wip_limit must be a positive integer (fail-closed: no implicit limit)")
        self.store = store
        self.wip_limit = wip_limit
        self._now_fn = now_fn or _utc_now
        self._freeze_provider = freeze_provider
        self.aux_path = str(aux_path) if aux_path is not None else store.db_path + ".task_aux.sqlite3"
        Path(self.aux_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize_aux()

    # ── storage ──────────────────────────────────────────────────────────

    def _aux(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.aux_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _store(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.store.db_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize_aux(self) -> None:
        ddl = """
        CREATE TABLE IF NOT EXISTS task_audit(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          task_id TEXT NOT NULL, from_state TEXT, to_state TEXT,
          actor TEXT NOT NULL, outcome TEXT NOT NULL CHECK(outcome IN ('accepted','rejected')),
          code TEXT, subcode TEXT, detail_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS task_audit_append_only_update
          BEFORE UPDATE ON task_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS task_audit_append_only_delete
          BEFORE DELETE ON task_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TABLE IF NOT EXISTS dispatch_records(
          id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          task_id TEXT NOT NULL, workspace_id TEXT NOT NULL,
          session_id TEXT NOT NULL, claimed_paths_json TEXT NOT NULL);
        """
        with closing(self._aux()) as connection:
            connection.executescript(ddl)

    # ── store reads ──────────────────────────────────────────────────────

    def _read_object(self, connection: sqlite3.Connection, object_type: str, object_id: str) -> dict[str, Any] | None:
        row = connection.execute(
            "SELECT version, state_json FROM objects WHERE object_type=? AND object_id=?",
            (object_type, object_id),
        ).fetchone()
        if row is None:
            return None
        return {"version": int(row["version"]), "snapshot": json.loads(row["state_json"])}

    def _require_task(self, connection: sqlite3.Connection, task_id: str) -> dict[str, Any]:
        task = self._read_object(connection, "Task", task_id)
        if task is None:
            raise TaskControllerError("OBJECT_NOT_FOUND", f"Task {task_id} does not exist")
        return task

    def _find_objects(self, connection: sqlite3.Connection, object_type: str, **filters: str) -> list[dict[str, Any]]:
        clauses = ["object_type=?"]
        params: list[Any] = [object_type]
        for field, value in filters.items():
            clauses.append(f"json_extract(state_json,'$.{field}')=?")
            params.append(value)
        rows = connection.execute(
            "SELECT object_id, version, state_json FROM objects WHERE " + " AND ".join(clauses),
            tuple(params),
        ).fetchall()
        return [
            {"object_id": row["object_id"], "version": int(row["version"]), "snapshot": json.loads(row["state_json"])}
            for row in rows
        ]

    def _task_events(self, connection: sqlite3.Connection, task_id: str) -> list[dict[str, Any]]:
        rows = connection.execute(
            "SELECT seq, type, created_at, payload_json FROM events "
            "WHERE json_extract(payload_json,'$.object_type')='Task' "
            "AND json_extract(payload_json,'$.object_id')=? ORDER BY seq",
            (task_id,),
        ).fetchall()
        return [
            {
                "seq": int(row["seq"]), "type": row["type"], "created_at": row["created_at"],
                "payload": json.loads(row["payload_json"]),
            }
            for row in rows
        ]

    def _last_entry(self, events: list[dict[str, Any]], to_state: str) -> dict[str, Any] | None:
        for event in reversed(events):
            if event["type"] == "state_transition" and event["payload"].get("to_state") == to_state:
                return event
        return None

    def _transition_count(self, events: list[dict[str, Any]], from_state: str, to_state: str) -> int:
        return sum(
            1 for event in events
            if event["type"] == "state_transition"
            and event["payload"].get("from_state") == from_state
            and event["payload"].get("to_state") == to_state
        )

    def _recovery_outstanding(self, events: list[dict[str, Any]]) -> int:
        enters = sum(1 for e in events if e["type"] == "state_transition" and e["payload"].get("to_state") == "recovery_required")
        exits = sum(1 for e in events if e["type"] == "state_transition" and e["payload"].get("from_state") == "recovery_required")
        return enters - exits

    def _wip_count(self, connection: sqlite3.Connection) -> int:
        row = connection.execute(
            "SELECT COUNT(*) AS n FROM objects WHERE object_type='Task' AND ("
            "json_extract(state_json,'$.state')='assigned' OR json_extract(state_json,'$.state')='running')"
        ).fetchone()
        return int(row["n"])

    def _latest_dispatch(self, task_id: str) -> dict[str, Any] | None:
        with closing(self._aux()) as connection:
            row = connection.execute(
                "SELECT * FROM dispatch_records WHERE task_id=? ORDER BY id DESC LIMIT 1", (task_id,)
            ).fetchone()
        if row is None:
            return None
        return {
            "workspace_id": row["workspace_id"], "session_id": row["session_id"],
            "claimed_paths": json.loads(row["claimed_paths_json"]), "at": row["at"],
        }

    def _current_lease(self, connection: sqlite3.Connection, workspace_id: str) -> dict[str, Any] | None:
        rows = connection.execute(
            "SELECT object_id, version, state_json FROM objects WHERE object_type='Lease' "
            "AND json_extract(state_json,'$.workspace_id')=?",
            (workspace_id,),
        ).fetchall()
        if not rows:
            return None
        best = max(rows, key=lambda row: json.loads(row["state_json"])["generation"])
        snapshot = json.loads(best["state_json"])
        return {"object_id": best["object_id"], "version": int(best["version"]), "snapshot": snapshot}

    def _global_frozen(self) -> bool:
        return bool(self._freeze_provider()) if self._freeze_provider is not None else False

    # ── public: introspection ────────────────────────────────────────────

    def current_state(self, task_id: str) -> dict[str, Any]:
        """Read the current Task projection (state, version, snapshot)."""
        _validate_uuid4(task_id, "task_id")
        with closing(self._store()) as connection:
            task = self._require_task(connection, task_id)
        return {"state": task["snapshot"]["state"], "version": task["version"], "snapshot": task["snapshot"]}

    # ── public: creation ─────────────────────────────────────────────────

    def create_task(
        self,
        task: Mapping[str, Any],
        *,
        at: str | None = None,
        idempotency_key: str | None = None,
        request_digest: str | None = None,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a Task object in its initial ``draft`` state (§C-01 Schema).

        The full C-01 Task schema is enforced by the event store's frozen
        object validation; creation only in draft keeps the FSM total.
        """
        if not isinstance(task, Mapping):
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "task must be a mapping")
        if task.get("state") != "draft":
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "Tasks are created in draft state only")
        _validate_uuid4(task.get("task_id"), "task_id")
        moment = at or _iso(self._now_fn())
        spec = {
            "type": "object_created",
            "object_type": "Task",
            "object_id": task["task_id"],
            "actor": "control_plane",
            "version_before": None,
            "version_after": 1,
            "object_snapshot": dict(task),
        }
        return self.store.commit_transition(
            "Task", task["task_id"], 1, [spec],
            idempotency_key=idempotency_key, request_digest=request_digest,
            trace_id=trace_id, created_at=moment,
        )

    # ── public: transition ───────────────────────────────────────────────

    def transition(
        self,
        task_id: str,
        expected_version: int,
        *,
        from_state: str,
        to_state: str,
        actor: str,
        evidence: Mapping[str, Any] | None = None,
        at: str | None = None,
        idempotency_key: str | None = None,
        request_digest: str | None = None,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        """Apply one row of the §C-02 table; fail closed on anything else.

        The full validation order runs before any write: row legality on the
        declared from-state, initiator vocabulary, then the row's evidence
        and precondition checks. Only then is the single state_transition
        event committed with the caller's expected_version.
        """
        _validate_uuid4(task_id, "task_id")
        if from_state not in TASK_STATES or to_state not in TASK_STATES:
            raise TaskControllerError("TASK_TRANSITION_ILLEGAL", "Unknown task state")
        if not isinstance(expected_version, int) or isinstance(expected_version, bool) or expected_version < 1:
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "expected_version must be a positive integer")
        if evidence is not None and not isinstance(evidence, Mapping):
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "evidence must be a mapping")
        if (idempotency_key is None) != (request_digest is None):
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "idempotency key and digest must be supplied together")
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")

        connection = self._store()
        try:
            # Keyed replay (N11): the idempotency answer precedes every other
            # check, so a same-key/same-digest retry returns the stored first
            # result even though the task has since moved. Same key with a
            # different digest is IDEMPOTENCY_CONFLICT.
            if idempotency_key is not None:
                prior = self._idempotency_lookup(idempotency_key, request_digest)
                if prior is not None:
                    connection.close()
                    return {"row": None, "from_state": from_state, "to_state": to_state,
                            "version": None,
                            "store_result": {"result": prior, "deduplicated": True}}
            task = self._require_task(connection, task_id)
            snapshot = task["snapshot"]
            version = task["version"]
            actual_state = snapshot["state"]
            stale = expected_version != version
            if not stale and from_state != actual_state:
                raise TaskControllerError(
                    "TASK_STATE_MISMATCH",
                    f"Declared from_state {from_state!r} != current state {actual_state!r}",
                )
            row = resolve_row(actual_state, to_state)
            if row is None:
                raise TaskControllerError(
                    "TASK_TRANSITION_ILLEGAL",
                    f"No §C-02 row allows {actual_state} → {to_state}",
                )
            if stale:
                # The writer's view is behind: the optimistic-concurrency
                # answer (VERSION_CONFLICT, §C-14) precedes request
                # validation — a doomed write gets the concurrency verdict,
                # not an evidence detail. The spec is built from the stored
                # snapshot so the store's version check is what fires.
                snapshot_from = actual_state
            else:
                if actor not in row.initiators:
                    raise TaskControllerError(
                        "TASK_INITIATOR_INVALID",
                        f"Row {row.row_id} initiators are {sorted(row.initiators)}, not {actor!r}",
                    )
                post_commit = self._validate_row(
                    row, connection, task_id, snapshot, actor, evidence or {}, moment, to_state,
                )
                snapshot_from = from_state
        except TaskControllerError as exc:
            connection.close()
            self._audit(task_id, from_state, to_state, actor, "rejected", exc.code, exc.subcode, moment)
            raise
        except sqlite3.Error as exc:
            connection.close()
            error = TaskControllerError("STORE_UNAVAILABLE", "Task store read failed", retryable=True, freeze=True)
            self._audit(task_id, from_state, to_state, actor, "rejected", error.code, None, moment)
            raise error from exc
        connection.close()

        new_snapshot = dict(snapshot)
        new_snapshot["state"] = to_state
        spec = {
            "type": "state_transition",
            "object_type": "Task",
            "object_id": task_id,
            "actor": actor,
            "version_before": version,
            "version_after": version + 1,
            "from_state": snapshot_from,
            "to_state": to_state,
            "object_snapshot": new_snapshot,
        }
        try:
            result = self.store.commit_transition(
                "Task", task_id, expected_version, [spec],
                idempotency_key=idempotency_key, request_digest=request_digest,
                trace_id=trace_id, created_at=moment,
            )
        except FleetStoreError as exc:
            self._audit(task_id, from_state, to_state, actor, "rejected", exc.code, exc.subcode, moment)
            raise
        if not stale and post_commit is not None:
            post_commit()
        return {"row": row.row_id, "from_state": snapshot_from, "to_state": to_state,
                "version": version + 1, "store_result": result}

    def _idempotency_lookup(self, idempotency_key: str, request_digest: str) -> dict[str, Any] | None:
        with closing(self._store()) as connection:
            row = connection.execute(
                "SELECT request_digest, first_result_json FROM idempotency WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
        if row is None:
            return None
        if row["request_digest"] != request_digest:
            raise FleetStoreError(
                "IDEMPOTENCY_CONFLICT",
                "Idempotency key was used with a different request digest",
            )
        return json.loads(row["first_result_json"])

    # ── row validation dispatch ──────────────────────────────────────────

    def _validate_row(
        self,
        row: _Row,
        connection: sqlite3.Connection,
        task_id: str,
        snapshot: dict[str, Any],
        actor: str,
        evidence: Mapping[str, Any],
        moment: str,
        to_state: str,
    ) -> Callable[[], None] | None:
        """Run the row's evidence/precondition checks.

        Returns an optional post-commit side effect (only R02's dispatch
        record, which must not be written when the transition itself fails).
        """
        validator = getattr(self, f"_ev_{row.validator}")
        return validator(row, connection, task_id, snapshot, actor, evidence, moment, to_state)

    def _ev_draft_ready(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        card = _require_mapping(evidence.get("task_card"), "evidence.task_card")
        if card.get("base_frozen") is not True:
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "task_card.base_frozen must be true (base 冻结)")
        if card.get("base_commit") != snapshot["base_commit"]:
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "task_card.base_commit does not match the task")

    def _ev_ready_assigned(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        dispatch = _require_mapping(evidence.get("dispatch"), "evidence.dispatch")
        workspace_id = _validate_uuid4(dispatch.get("workspace_id"), "dispatch.workspace_id")
        session_id = _validate_uuid4(dispatch.get("session_id"), "dispatch.session_id")
        claimed = dispatch.get("claimed_paths")
        if not isinstance(claimed, list) or not claimed or not all(isinstance(p, str) and p.strip() for p in claimed):
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "dispatch.claimed_paths must be a non-empty string list")
        allowed = snapshot["allowed_paths"]
        for path in claimed:
            if not any(_paths_overlap(path, scope) for scope in allowed):
                raise TaskControllerError(
                    "TASK_EVIDENCE_INVALID",
                    f"claimed path {path!r} is outside the task's allowed_paths",
                )
        if self._global_frozen():
            raise TaskControllerError(
                "TASK_PRECONDITION_FAILED", "全局冻结期间禁止普通新派发",
                subcode="GLOBAL_FREEZE",
            )
        if self._wip_count(connection) >= self.wip_limit:
            raise TaskControllerError("TASK_PRECONDITION_FAILED", "WIP 未满 precondition failed", subcode="WIP_FULL")
        for other in self._find_objects(connection, "Task"):
            if other["object_id"] == task_id:
                continue
            if other["snapshot"]["state"] not in ("assigned", "running"):
                continue
            for path in claimed:
                for scope in other["snapshot"]["allowed_paths"]:
                    if _paths_overlap(path, scope):
                        raise TaskControllerError(
                            "TASK_PRECONDITION_FAILED",
                            f"path {path!r} overlaps active task {other['object_id']}",
                            subcode="OWNERSHIP_CONFLICT",
                        )
        workspace = self._read_object(connection, "Workspace", workspace_id)
        if workspace is None:
            raise TaskControllerError("TASK_PRECONDITION_FAILED", "Workspace does not exist", subcode="WORKSPACE_MISSING")
        if workspace["snapshot"]["freeze_status"] != "none":
            raise TaskControllerError("TASK_PRECONDITION_FAILED", "Workspace is frozen", subcode="WORKSPACE_QUARANTINED")
        lease = self._current_lease(connection, workspace_id)
        if lease is not None:
            # One lease object per workspace (P1 identity rule): any existing
            # lease — live or mid-takeover — means the workspace is not
            # issuable for a fresh dispatch.
            raise TaskControllerError(
                "TASK_PRECONDITION_FAILED", "workspace 租约不可签(单持租者/接管进行中)",
                subcode="LEASE_NOT_ISSUABLE",
            )

        def record_dispatch() -> None:
            with closing(self._aux()) as aux:
                aux.execute(
                    "INSERT INTO dispatch_records(at,task_id,workspace_id,session_id,claimed_paths_json) "
                    "VALUES(?,?,?,?,?)",
                    (moment, task_id, workspace_id, session_id, canonical_json(list(claimed))),
                )

        return record_dispatch

    def _ev_assigned_running(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        lease_record = _require_mapping(evidence.get("lease_record"), "evidence.lease_record")
        workspace_id = _validate_uuid4(lease_record.get("workspace_id"), "lease_record.workspace_id")
        dispatch = self._latest_dispatch(task_id)
        if dispatch is None or dispatch["workspace_id"] != workspace_id:
            raise TaskControllerError(
                "TASK_EVIDENCE_INVALID", "no dispatch record for this workspace (派工记录缺失)",
            )
        lease = self._current_lease(connection, workspace_id)
        if lease is None or lease["snapshot"]["state"] != "active":
            raise TaskControllerError(
                "TASK_PRECONDITION_FAILED", "Lease active 且代次当前 precondition failed",
                subcode="LEASE_NOT_ACTIVE",
            )
        if lease["snapshot"]["holder_session_id"] != dispatch["session_id"]:
            raise TaskControllerError(
                "TASK_PRECONDITION_FAILED", "lease holder is not the dispatched session",
                subcode="LEASE_NOT_CURRENT",
            )

    def _ev_running_submitted(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        _require_mapping(evidence.get("bundle"), "evidence.bundle (证据束)")
        dispatch = self._latest_dispatch(task_id)
        commits = self._find_objects(connection, "CommitRecord", task_id=task_id)
        if not commits:
            raise TaskControllerError("COMMIT_NO_RECORD", "no CommitRecord registered for this task")
        lease = None
        if dispatch is not None:
            lease = self._current_lease(connection, dispatch["workspace_id"])
        current_generation = lease["snapshot"]["generation"] if lease else None
        if current_generation is None or commits[-1]["snapshot"]["lease_generation"] != current_generation:
            raise TaskControllerError(
                "COMMIT_STALE_GENERATION",
                "CommitRecord lease_generation is not the current lease generation",
                escalate=True,
            )

        entered = self._last_entry(self._task_events(connection, task_id), "running")
        if entered is not None:
            started = _parse_ts(entered["created_at"], "running.entered_at")
            elapsed_ms = (_parse_ts(moment, "at") - started).total_seconds() * 1000.0
            if elapsed_ms > snapshot["budget"]["max_wall_ms"]:
                raise TaskControllerError(
                    "BUDGET_EXHAUSTED",
                    f"running→submitted exceeded max_wall_ms ({elapsed_ms:.0f}ms)",
                    subcode="WALL_MS",
                )

    def _ev_submitted_validating(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        candidate_id = evidence.get("candidate_id")
        _validate_uuid4(candidate_id, "evidence.candidate_id")
        candidate = self._read_object(connection, "MergeCandidate", candidate_id)
        if candidate is None:
            raise TaskControllerError("TASK_EVIDENCE_MISSING", "MergeCandidate does not exist")
        if candidate["snapshot"]["task_id"] != task_id or candidate["snapshot"]["status"] != "active":
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "candidate is not an active candidate for this task")

    def _ev_validating_awaiting(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        candidate = self._candidate_for_gates(connection, task_id, evidence)
        self._require_pass_gates(connection, task_id, candidate)

    def _candidate_for_gates(self, connection, task_id, evidence) -> dict[str, Any]:
        candidate_id = evidence.get("candidate_id")
        _validate_uuid4(candidate_id, "evidence.candidate_id")
        candidate = self._read_object(connection, "MergeCandidate", candidate_id)
        if candidate is None or candidate["snapshot"]["task_id"] != task_id:
            raise TaskControllerError("TASK_EVIDENCE_MISSING", "candidate does not exist for this task")
        return candidate

    def _require_pass_gates(self, connection, task_id, candidate) -> None:
        gates: dict[str, dict[str, Any]] = {}
        for record in self._find_objects(connection, "GateRecord", task_id=task_id):
            gates.setdefault(record["snapshot"]["gate_id"], record)
        snap = candidate["snapshot"]
        for gate_id in ("G0", "G1", "G2", "G3", "G4"):
            record = gates.get(gate_id)
            if record is None:
                raise TaskControllerError("GATE_MISSING", f"no pass GateRecord for {gate_id} bound to the candidate")
            snap_g = record["snapshot"]
            if snap_g["result"] != "pass":
                raise TaskControllerError("GATE_MISSING", f"{gate_id} has no pass GateRecord")
            if snap_g.get("invalidated_at") is not None:
                raise TaskControllerError("GATE_STALE_RECORD", f"{gate_id} GateRecord is invalidated")
            if (
                snap_g["candidate_sha"] != snap["candidate_sha"]
                or snap_g["base_sha"] != snap["base_sha"]
                or snap_g["pr_head_sha"] != snap["pr_head_sha"]
            ):
                raise TaskControllerError("GATE_MISSING", f"{gate_id} GateRecord is not bound to this candidate")

    def _ev_validating_running(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        gate_record_id = evidence.get("gate_record_id")
        _validate_uuid4(gate_record_id, "evidence.gate_record_id")
        record = self._read_object(connection, "GateRecord", gate_record_id)
        if record is None or record["snapshot"]["task_id"] != task_id:
            raise TaskControllerError("TASK_EVIDENCE_MISSING", "GateRecord does not exist for this task")
        if record["snapshot"]["result"] not in ("reject", "error"):
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "retry requires a reject or (retryable) error GateRecord")
        attempts = self._transition_count(self._task_events(connection, task_id), "validating", "running")
        if attempts + 1 > snapshot["budget"]["max_attempts"]:
            raise TaskControllerError(
                "BUDGET_EXHAUSTED",
                f"validating→running retries exhausted max_attempts ({snapshot['budget']['max_attempts']}); 尽→failed",
                subcode="ATTEMPTS",
            )

    def _ev_validating_escalated(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        gate_record_id = evidence.get("gate_record_id")
        divergence = evidence.get("judge_divergence")
        if gate_record_id is not None:
            _validate_uuid4(gate_record_id, "evidence.gate_record_id")
            record = self._read_object(connection, "GateRecord", gate_record_id)
            if record is None or record["snapshot"]["task_id"] != task_id:
                raise TaskControllerError("TASK_EVIDENCE_MISSING", "GateRecord does not exist for this task")
            if record["snapshot"]["result"] != "escalate":
                raise TaskControllerError("TASK_EVIDENCE_INVALID", "escalation requires an escalate GateRecord")
            return
        _require_mapping(divergence, "evidence.judge_divergence (判官超时分歧)")

    def _ev_escalated_disposition(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        disposition = _require_mapping(evidence.get("disposition"), "evidence.disposition (处置记录)")
        _require_text(disposition.get("conclusion"), "disposition.conclusion")

    def _bound_approval(self, connection, task_id, candidate, evidence) -> dict[str, Any] | None:
        """Find ApprovalRecords whose binding four-tuple matches the candidate.

        The candidate object carries no approval reference (§C-01
        additionalProperties:false), so the binding equality IS the link
        (C-07); an evidence-supplied approval_id may narrow the search but
        never relaxes the binding check.
        """
        cand = candidate["snapshot"]
        approval_id = evidence.get("approval_id")
        if approval_id is not None:
            _validate_uuid4(approval_id, "evidence.approval_id")
        matches = []
        for record in self._find_objects(connection, "ApprovalRecord", task_id=task_id):
            snap = record["snapshot"]
            if approval_id is not None and record["object_id"] != approval_id:
                continue
            binding = snap["binding"]
            if (
                binding["candidate_sha"] == cand["candidate_sha"]
                and binding["base_sha"] == cand["base_sha"]
                and binding["pr_head_sha"] == cand["pr_head_sha"]
            ):
                matches.append(record)
        return matches[0] if matches else None

    def _require_valid_approval(self, connection, task_id, candidate, evidence, moment) -> dict[str, Any]:
        record = self._bound_approval(connection, task_id, candidate, evidence)
        if record is None:
            raise TaskControllerError(
                "APPROVAL_MISSING", "no ApprovalRecord bound to this candidate (绑定四元组不匹配)",
            )
        snap = record["snapshot"]
        if snap["result"] != "approve":
            raise TaskControllerError("APPROVAL_MISSING", "ApprovalRecord is not an approve")
        if snap["issuer"]["type"] != "human":
            # C-07: judge conclusions are advisory only; pilot-phase approves
            # must be human (免审记录无效).
            raise TaskControllerError("APPROVAL_AUTHORITY", "approve issuer is not human (judge 结论仅建议)")
        if snap.get("revoked_at") is not None:
            raise TaskControllerError("APPROVAL_REVOKED", "ApprovalRecord is revoked")
        if _parse_ts(snap["valid_until"], "valid_until") <= _parse_ts(moment, "at"):
            raise TaskControllerError("APPROVAL_EXPIRED", "ApprovalRecord is expired")
        return record

    def _ev_awaiting_merge_queued(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        candidate = self._candidate_for_gates(connection, task_id, evidence)
        self._require_valid_approval(connection, task_id, candidate, evidence, moment)

    def _ev_awaiting_validating(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        candidate = self._candidate_for_gates(connection, task_id, evidence)
        record = self._bound_approval(connection, task_id, candidate, evidence)
        if record is None:
            raise TaskControllerError(
                "TASK_PRECONDITION_FAILED", "no bound ApprovalRecord to revoke or expire",
                subcode="APPROVAL_NOT_BOUND",
            )
        snap = record["snapshot"]
        if actor == "human":
            # 审批撤销(P2-9,非过期): 撤销者=人.
            if snap.get("revoked_at") is None:
                raise TaskControllerError(
                    "TASK_PRECONDITION_FAILED", "revocation requires a revoked ApprovalRecord",
                    subcode="APPROVAL_NOT_REVOKED",
                )
            return
        # CP leg: 超时列「过期→回 validating」.
        if snap.get("revoked_at") is not None:
            raise TaskControllerError("APPROVAL_REVOKED", "approval was revoked; revocation 是人撤销")
        if _parse_ts(snap["valid_until"], "valid_until") > _parse_ts(moment, "at"):
            raise TaskControllerError(
                "TASK_PRECONDITION_FAILED",
                "approval not expired; revocation must be performed by a human",
                subcode="APPROVAL_NOT_EXPIRED",
            )

    def _effect_snapshot(self, evidence) -> list[dict[str, Any]]:
        snapshot = evidence.get("effect_snapshot")
        if not isinstance(snapshot, list):
            raise TaskControllerError("TASK_EVIDENCE_MISSING", "evidence.effect_snapshot is required")
        for entry in snapshot:
            if not isinstance(entry, Mapping) or not isinstance(entry.get("effect_id"), str) \
                    or not isinstance(entry.get("state"), str):
                raise TaskControllerError("TASK_EVIDENCE_INVALID", "effect_snapshot entries need effect_id and state")
        return snapshot

    @staticmethod
    def _revert_effects(snapshot: list[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
        return [entry for entry in snapshot if entry.get("op") == "revert"]

    def _require_merge(self, connection, task_id, evidence) -> dict[str, Any]:
        merge_id = evidence.get("merge_id")
        _validate_uuid4(merge_id, "evidence.merge_id")
        merge = self._read_object(connection, "Merge", merge_id)
        if merge is None:
            raise TaskControllerError("TASK_EVIDENCE_MISSING", "Merge object does not exist")
        candidate = self._read_object(connection, "MergeCandidate", merge["snapshot"]["candidate_id"])
        if candidate is None or candidate["snapshot"]["task_id"] != task_id:
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "Merge is not for this task's candidate")
        return merge

    def _ev_merge_queued_completed(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        # ① predicates: gates bound to the candidate + valid human approval.
        candidate = self._candidate_for_gates(connection, task_id, evidence)
        self._require_pass_gates(connection, task_id, candidate)
        self._require_valid_approval(connection, task_id, candidate, evidence, moment)
        # ②③ Merge + post_verify green ∧ commit_present.
        merge = self._require_merge(connection, task_id, evidence)
        post = merge["snapshot"]["post_verify"]
        if post["trunk_health"] == "unknown":
            raise TaskControllerError("POST_VERIFY_INCONCLUSIVE", "post_verify trunk_health is unknown", escalate=True, freeze=True)
        if post["trunk_health"] != "green" or post["commit_present"] is not True:
            raise TaskControllerError(
                "TASK_PRECONDITION_FAILED",
                f"PV matrix cell (green/true) not met: {post}; route per §C-02 PV 处置矩阵",
                subcode="PV_NOT_COMPLETED_ELIGIBLE",
            )
        # ④ no unreconciled revert Effect.
        effects = self._effect_snapshot(evidence)
        for entry in self._revert_effects(effects):
            if entry["state"] != "reconciled":
                raise TaskControllerError(
                    "TASK_EVIDENCE_INVALID", f"revert Effect {entry['effect_id']} is not reconciled",
                )
        # ⑤ no active global freeze.
        if self._global_frozen():
            raise TaskControllerError("MERGE_FROZEN", "global freeze is active; 等待解冻(人批准)")
        # ⑥ no unresolved recovery episode.
        if self._recovery_outstanding(self._task_events(connection, task_id)) > 0:
            raise TaskControllerError(
                "TASK_PRECONDITION_FAILED", "unresolved recovery episode for this task",
                subcode="RECOVERY_PENDING",
            )

    def _ev_merge_queued_recovery(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        merge = self._require_merge(connection, task_id, evidence)
        post = merge["snapshot"]["post_verify"]
        effects = self._effect_snapshot(evidence)
        revert_pending = any(entry["state"] != "reconciled" for entry in self._revert_effects(effects))
        eligible = (
            post["trunk_health"] != "green"
            or post["commit_present"] is not True
            or revert_pending
        )
        if not eligible:
            raise TaskControllerError(
                "TASK_PRECONDITION_FAILED",
                "PV matrix green/true with no pending revert is completed-eligible, not recovery",
                subcode="PV_NOT_RECOVERY_ELIGIBLE",
            )
        _require_mapping(evidence.get("verification_record"), "evidence.verification_record (核验记录)")
        _require_mapping(evidence.get("s0_alert"), "evidence.s0_alert (S0 告警)")

    def _recovery_gate(self, evidence) -> None:
        """恢复闸门四要素: 根因文档化 + Effect 全对账/经批准人工处置 + trunk green + 收件箱批准."""
        _require_text(evidence.get("root_cause"), "evidence.root_cause (根因记录)")
        effects = self._effect_snapshot(evidence)
        for entry in effects:
            if entry["state"] not in ("reconciled", "manual_disposition"):
                raise TaskControllerError(
                    "TASK_EVIDENCE_INVALID",
                    f"Effect {entry['effect_id']} is still pending (state={entry['state']})",
                )
        verdict = evidence.get("trunk_verdict")
        if not isinstance(verdict, Mapping) or verdict.get("trunk_health") != "green":
            raise TaskControllerError("TASK_EVIDENCE_INVALID", "trunk_verdict.trunk_health must be green")
        approval = evidence.get("human_approval")
        if not isinstance(approval, Mapping) or not _require_text(approval.get("by"), "human_approval.by"):
            raise TaskControllerError("TASK_EVIDENCE_MISSING", "evidence.human_approval (收件箱批准) is required")

    def _ev_recovery_failed(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        # 专用转换: H 批准 + MC 执行; revert Effect 必须 reconciled 且主干核验存在.
        effects = self._effect_snapshot(evidence)
        reverts = self._revert_effects(effects)
        if not reverts:
            raise TaskControllerError("TASK_EVIDENCE_MISSING", "revert Effect reconciliation record is required")
        for entry in reverts:
            if entry["state"] != "reconciled":
                raise TaskControllerError(
                    "TASK_EVIDENCE_INVALID", f"revert Effect {entry['effect_id']} must be reconciled (对账完成)",
                )
        verification = evidence.get("revert_trunk_verification")
        if not isinstance(verification, Mapping) or verification.get("commit_present") is not True:
            raise TaskControllerError(
                "TASK_EVIDENCE_INVALID", "revert 提交在主干核验存在 (revert_trunk_verification.commit_present)",
            )
        self._recovery_gate(evidence)

    def _ev_running_recovery(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        event_record = _require_mapping(evidence.get("event_record"), "evidence.event_record (事件记录)")
        _require_text(event_record.get("reason"), "event_record.reason")

    def _ev_recovery_exit(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        disposition = _require_mapping(evidence.get("disposition"), "evidence.disposition (处置结论)")
        _require_text(disposition.get("conclusion"), "disposition.conclusion")
        self._recovery_gate(evidence)
        if to_state == "completed":
            merge = self._require_merge(connection, task_id, evidence)
            post = merge["snapshot"]["post_verify"]
            if post["trunk_health"] != "green" or post["commit_present"] is not True:
                raise TaskControllerError(
                    "TASK_EVIDENCE_INVALID",
                    "recovery→completed 仅当证据确认合并存在且 green",
                )

    def _ev_quarantine_exit(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        investigation = _require_mapping(evidence.get("investigation"), "evidence.investigation (排查记录)")
        _require_text(investigation.get("conclusion"), "investigation.conclusion")

    def _ev_quarantine_generic(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        cause = evidence.get("cause")
        if cause not in ("integrity_violation", "stale_generation", "security_finding"):
            raise TaskControllerError(
                "TASK_EVIDENCE_INVALID",
                "cause must be integrity_violation | stale_generation | security_finding",
            )
        _require_mapping(evidence.get("bundle"), "evidence.bundle (证据束)")
        decision = evidence.get("human_decision")
        if not isinstance(decision, Mapping) or not _require_text(decision.get("by"), "human_decision.by"):
            raise TaskControllerError("TASK_EVIDENCE_MISSING", "human_decision is required (需人=是)")

    def _ev_cancel_requested(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        if snapshot["state"] == "running" and actor != "human":
            raise TaskControllerError(
                "TASK_INITIATOR_INVALID", "cancel from running 需 H (human)",
            )
        audit = _require_mapping(evidence.get("cancel_audit"), "evidence.cancel_audit (取消审计)")
        _require_text(audit.get("reason"), "cancel_audit.reason")
        effects = self._effect_snapshot(evidence)
        for entry in effects:
            if entry["state"] not in ("reconciled", "manual_disposition"):
                raise TaskControllerError(
                    "TASK_PRECONDITION_FAILED",
                    f"Effect {entry['effect_id']} is unreconciled; cancel 前置「无未对账副作用」",
                    subcode="EFFECTS_UNRECONCILED",
                )

    def _ev_cancel_completed(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        record = _require_mapping(evidence.get("reconciliation_record"), "evidence.reconciliation_record (对账记录)")
        if record.get("not_occurred") is not True:
            effects = self._effect_snapshot(record)
            for entry in effects:
                if entry["state"] not in ("reconciled", "manual_disposition"):
                    raise TaskControllerError(
                        "TASK_EVIDENCE_INVALID",
                        f"Effect {entry['effect_id']} not reconciled at cancel completion",
                    )

    def _ev_block(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        record = _require_mapping(evidence.get("suspend_record"), "evidence.suspend_record (挂起记录)")
        _require_text(record.get("reason"), "suspend_record.reason (理由必填)")

    def _ev_unblock(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        record = _require_mapping(evidence.get("resume_record"), "evidence.resume_record (恢复记录)")
        _require_text(record.get("reason"), "resume_record.reason")

    def _ev_generic_failed(self, row, connection, task_id, snapshot, actor, evidence, moment, to_state):
        record = _require_mapping(evidence.get("failure_record"), "evidence.failure_record (失败记录)")
        reason = _require_text(record.get("reason"), "failure_record.reason")
        if record.get("cause") not in ("budget_exhausted", "unrecoverable"):
            raise TaskControllerError(
                "TASK_EVIDENCE_INVALID", "failure_record.cause must be budget_exhausted | unrecoverable (预算尽/不可恢复)",
            )

    # ── audit ────────────────────────────────────────────────────────────

    def _audit(
        self,
        task_id: str,
        from_state: str | None,
        to_state: str | None,
        actor: str,
        outcome: str,
        code: str | None,
        subcode: str | None,
        at: str,
    ) -> None:
        """Append one auxiliary audit row.

        Rejections are audited here because they change no event; accepted
        transitions are audited by the hash-chained event itself. An audit
        failure never masks a rejection as success: it raises
        STORE_UNAVAILABLE (fail-closed, §C-14).
        """
        try:
            with closing(self._aux()) as connection:
                connection.execute(
                    "INSERT INTO task_audit(at,task_id,from_state,to_state,actor,outcome,code,subcode,detail_json) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (at, task_id, from_state, to_state, actor, outcome, code, subcode,
                     canonical_json({"via": "task_controller"})),
                )
        except sqlite3.Error as exc:
            raise TaskControllerError(
                "STORE_UNAVAILABLE", "Task audit append failed; the result is discarded (fail-closed)",
                retryable=True, freeze=True,
            ) from exc

    def audit_entries(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        query = (
            "SELECT seq,at,task_id,from_state,to_state,actor,outcome,code,subcode,detail_json "
            "FROM task_audit ORDER BY seq"
        )
        params: tuple = ()
        if limit is not None:
            query += " LIMIT ?"
            params = (int(limit),)
        with closing(self._aux()) as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def dispatches(self, task_id: str) -> list[dict[str, Any]]:
        with closing(self._aux()) as connection:
            rows = connection.execute(
                "SELECT at,task_id,workspace_id,session_id,claimed_paths_json "
                "FROM dispatch_records WHERE task_id=? ORDER BY id",
                (task_id,),
            ).fetchall()
        return [
            {
                "at": row["at"], "task_id": row["task_id"], "workspace_id": row["workspace_id"],
                "session_id": row["session_id"], "claimed_paths": json.loads(row["claimed_paths_json"]),
            }
            for row in rows
        ]
