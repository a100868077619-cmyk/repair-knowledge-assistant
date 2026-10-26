"""Fleet Gate Engine — frozen contract v1.0.0 §C-06 + architecture §4.5.

S2-P5 deliverable (parallel-track registry row claimed 2026-10-26).

Scope (P5 work package):
  - G0–G4 executor orchestration: gates run in contract order, each *real*
    execution produces exactly one GateRecord (§C-06 "仅 GateEngine 真实
    执行后创建"); a timed-out gate produces NO GateRecord (S3 design N03(d):
    the proof of a started-but-timed-out gate is its trace span, not a
    record) and stops the run for CP disposition.
  - GateRecord binding: the five-tuple (candidate_sha, base_sha, pr_head_sha,
    policy_version, executor_version) is stamped by the engine from the
    stored MergeCandidate and the engine's configured versions — the
    executor report can never choose its own binding. ``evidence_digest``
    is mandatory (§C-06).
  - Drift invalidation matrix (architecture §4.5, FLEET-S0-003): records are
    invalidated append-only via ``object_changed`` events (§C-06 v6 note);
    default is "invalidate everything, reuse requires an explicit policy
    declaration". The lease-generation and server-protection matrix rows are
    realized as merge-predicate checks (§C-09 ⑤/⑥) in merge_controller, not
    as GateRecord writes.

Interpretation notes (registered for T1 review in the S2-P5 report):
  - Gate re-runs: for one gate_id several bound records may exist; merge
    evaluation is latest-wins (by objects.updated_at, tie-broken by
    gate_record_id) so a later reject/error supersedes an earlier pass.
  - A gate whose executor raises has really executed (C-14 GATE_ERROR is a
    recorded outcome, N03(c)); its record carries result=error with an
    evidence digest over the failure detail.
  - ApprovalRecords have no invalidated_at column: §C-07 "四元组绑定变化
    自动失效" is realized by evaluation-time binding equality (§C-09 ②), so
    drift auto-invalidation of approvals is a predicate property, not a
    write. GateRecords, which do have invalidated_at, are written.

Fail-closed: every rejection is audited to an append-only auxiliary table;
an audit append failure raises STORE_UNAVAILABLE and discards the result.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

from .event_store import FleetStoreError, SQLiteEventStore, canonical_json

GATE_IDS = ("G0", "G1", "G2", "G3", "G4")
GATE_RESULTS = ("pass", "reject", "escalate", "error")

# Architecture §4.5 候选漂移失效矩阵 — declarative, verbatim rows. The two
# environment rows (lease generation, server protection) are enforced by the
# §C-09 merge predicates (see merge_controller), not by record invalidation.
DRIFT_MATRIX: tuple[dict[str, str], ...] = (
    {
        "drift": "pr_head_sha_change",
        "invalidates": "gate_records_bound_to_candidate",
        "action": "rebuild_candidate; rerun_G0_G4; reapprove",
    },
    {
        "drift": "base_sha_advance",
        "invalidates": "gate_records_bound_to_candidate",
        "action": "rebuild_candidate; rerun_G0_G4; reapprove",
    },
    {
        "drift": "queue_predecessor_change",
        "invalidates": "synthetic_candidate_and_all_bound_records",
        "action": "rebuild_candidate; rerun_G0_G4; reapprove",
    },
    {
        "drift": "policy_version_change",
        "invalidates": "gate_records_bound_to_old_policy_version",
        "action": "rerun_affected_gates; reapprove",
    },
    {
        "drift": "executor_version_change",
        "invalidates": "gate_records_not_declared_compatible",
        "action": "rerun_affected_gates",
    },
    {
        "drift": "lease_generation_advance",
        "invalidates": "integration_eligibility_of_old_generation_commits",
        "action": "integration_entry_rejects",
        "enforced_by": "merge_predicate_COMMIT_STALE_GENERATION",
    },
    {
        "drift": "server_protection_not_enabled",
        "invalidates": "all_merge_eligibility",
        "action": "merge_forbidden_until_restored",
        "enforced_by": "merge_predicate_SERVER_PROTECTION_UNKNOWN",
    },
)


class GateEngineError(RuntimeError):
    """A fail-closed gate-engine rejection with a stable machine-readable code.

    C-14 catalog terms are used where C-14 defines one (GATE_MISSING,
    GATE_STALE_RECORD, EXECUTOR_UNAVAILABLE, STORE_UNAVAILABLE); input
    rejections C-14 does not catalog use stable module-local codes with
    sub-cases in ``subcode`` (the S2-P1/P2 precedent).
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
        detail: Mapping[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.subcode = subcode
        self.retryable = retryable
        self.escalate = escalate
        self.freeze = freeze
        self.detail = dict(detail) if detail else None

    def as_error_object(self) -> dict[str, Any]:
        """§C-14 error object shape {code, retryable, escalate, freeze?, detail?}."""
        obj: dict[str, Any] = {
            "code": self.code,
            "retryable": self.retryable,
            "escalate": self.escalate,
        }
        if self.freeze:
            obj["freeze"] = True
        if self.detail:
            obj["detail"] = self.detail
        return obj


class GateTimeoutError(RuntimeError):
    """Raised by an executor when its gate overrun its budget.

    Per S3 design N03(d) a timed-out gate produces NO GateRecord; the CP
    disposes the run as escalated (人审) and the merge predicate later
    reports GATE_MISSING for the absent record.
    """

    def __init__(self, gate_id: str, message: str | None = None):
        super().__init__(message or f"gate {gate_id} exceeded its timeout")
        self.gate_id = gate_id


class GateExecutor(Protocol):
    """One gate's real executor (dry-run toolset until the WSL probe passes)."""

    def run(self, gate_id: str, task_id: str, candidate: Mapping[str, Any]) -> dict[str, Any]:
        """Return {"result": pass|reject|escalate|error, "evidence_digest": sha64}."""
        raise NotImplementedError


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_ts(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or "T" not in value:
        raise GateEngineError("GATE_INPUT_INVALID", f"{field} must be an ISO-8601 timestamp")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError as exc:
        raise GateEngineError("GATE_INPUT_INVALID", f"{field} must be an ISO-8601 timestamp") from exc


def _validate_uuid4(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise GateEngineError("GATE_INPUT_INVALID", f"{field} must be a UUIDv4 string")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise GateEngineError("GATE_INPUT_INVALID", f"{field} must be a UUIDv4 string") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise GateEngineError("GATE_INPUT_INVALID", f"{field} must be a normalized UUIDv4 string")
    return value


class GateEngine:
    """§C-06 GateRecord lifecycle over the P1 event store.

    Only this engine creates GateRecords, and only after a real executor
    run. Records bind the five-tuple plus ``evidence_digest`` (mandatory);
    invalidation is append-only via ``object_changed`` (never a rewrite).
    """

    def __init__(
        self,
        store: SQLiteEventStore,
        *,
        policy_version: str,
        executor_version: str,
        now_fn: Callable[[], datetime] | None = None,
        aux_path: str | Path | None = None,
    ):
        if not isinstance(policy_version, str) or not policy_version.strip():
            raise ValueError("policy_version must be a non-empty string (fail-closed)")
        if not isinstance(executor_version, str) or not executor_version.strip():
            raise ValueError("executor_version must be a non-empty string (fail-closed)")
        self.store = store
        self.policy_version = policy_version
        self.executor_version = executor_version
        self._now_fn = now_fn or _utc_now
        self.aux_path = str(aux_path) if aux_path is not None else store.db_path + ".gate_aux.sqlite3"
        Path(self.aux_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize_aux()

    # ── storage ──────────────────────────────────────────────────────────

    def _aux(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.aux_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _store_conn(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.store.db_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize_aux(self) -> None:
        ddl = """
        CREATE TABLE IF NOT EXISTS gate_audit(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          action TEXT NOT NULL, task_id TEXT, candidate_id TEXT,
          gate_id TEXT, actor TEXT NOT NULL,
          outcome TEXT NOT NULL CHECK(outcome IN ('accepted','rejected')),
          code TEXT, subcode TEXT, detail_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS gate_audit_append_only_update
          BEFORE UPDATE ON gate_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS gate_audit_append_only_delete
          BEFORE DELETE ON gate_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        """
        with closing(self._aux()) as connection:
            connection.executescript(ddl)

    def _audit(
        self,
        *,
        action: str,
        actor: str,
        outcome: str,
        at: str,
        task_id: str | None = None,
        candidate_id: str | None = None,
        gate_id: str | None = None,
        code: str | None = None,
        subcode: str | None = None,
    ) -> None:
        """Append one auxiliary audit row; an audit failure is STORE_UNAVAILABLE."""
        try:
            with closing(self._aux()) as connection:
                connection.execute(
                    "INSERT INTO gate_audit(at,action,task_id,candidate_id,gate_id,actor,outcome,code,subcode,detail_json) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (at, action, task_id, candidate_id, gate_id, actor, outcome, code, subcode,
                     canonical_json({"via": "gate_engine"})),
                )
        except sqlite3.Error as exc:
            raise GateEngineError(
                "STORE_UNAVAILABLE", "Gate audit append failed; the result is discarded (fail-closed)",
                retryable=True, freeze=True,
            ) from exc

    def audit_entries(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        query = (
            "SELECT seq,at,action,task_id,candidate_id,gate_id,actor,outcome,code,subcode,detail_json "
            "FROM gate_audit ORDER BY seq"
        )
        params: tuple = ()
        if limit is not None:
            query += " LIMIT ?"
            params = (int(limit),)
        with closing(self._aux()) as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    # ── store reads ──────────────────────────────────────────────────────

    def _read_object(self, connection: sqlite3.Connection, object_type: str, object_id: str) -> dict[str, Any] | None:
        row = connection.execute(
            "SELECT version, state_json FROM objects WHERE object_type=? AND object_id=?",
            (object_type, object_id),
        ).fetchone()
        if row is None:
            return None
        return {"version": int(row["version"]), "snapshot": json.loads(row["state_json"])}

    def _find_objects(self, connection: sqlite3.Connection, object_type: str, **filters: Any) -> list[dict[str, Any]]:
        clauses = ["object_type=?"]
        params: list[Any] = [object_type]
        for field, value in filters.items():
            clauses.append(f"json_extract(state_json,'$.{field}')=?")
            params.append(value)
        rows = connection.execute(
            "SELECT object_id, version, updated_at, state_json FROM objects WHERE " + " AND ".join(clauses),
            tuple(params),
        ).fetchall()
        return [
            {
                "object_id": row["object_id"],
                "version": int(row["version"]),
                "updated_at": row["updated_at"],
                "snapshot": json.loads(row["state_json"]),
            }
            for row in rows
        ]

    def require_candidate(self, connection: sqlite3.Connection, candidate_id: str) -> dict[str, Any]:
        _validate_uuid4(candidate_id, "candidate_id")
        candidate = self._read_object(connection, "MergeCandidate", candidate_id)
        if candidate is None:
            raise GateEngineError("OBJECT_NOT_FOUND", f"MergeCandidate {candidate_id} does not exist")
        return candidate

    # ── public: G0–G4 orchestration ──────────────────────────────────────

    def run_gates(
        self,
        task_id: str,
        candidate_id: str,
        *,
        executors: Mapping[str, GateExecutor],
        actor: str = "control_plane",
        at: str | None = None,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        """Run G0–G4 in order against one candidate; one GateRecord per real run.

        Stops at the first non-pass outcome (recorded) or timeout (not
        recorded). The report carries every record id so the CP can drive the
        §C-02 validating dispositions (reject/error → rework, escalate →
        escalated, timeout → escalated without a record).
        """
        _validate_uuid4(task_id, "task_id")
        if trace_id is not None:
            _validate_uuid4(trace_id, "trace_id")
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")
        if actor not in {"control_plane", "platform_service"}:
            error = GateEngineError(
                "GATE_INPUT_INVALID", "gates are orchestrated by the control plane only",
                subcode="ACTOR_NOT_CONTROL_PLANE",
            )
            self._audit(action="run_gates", actor=actor, outcome="rejected", at=moment,
                        task_id=task_id, candidate_id=candidate_id, code=error.code, subcode=error.subcode)
            raise error
        missing = [gate_id for gate_id in GATE_IDS if gate_id not in executors]
        if missing:
            # §C-09 ⑦ "必需执行器可用(fail-closed)"; C-14 EXECUTOR_UNAVAILABLE.
            error = GateEngineError(
                "EXECUTOR_UNAVAILABLE", f"required gate executors not wired: {missing}",
                retryable=True, freeze=True, detail={"gate_ids": missing},
            )
            self._audit(action="run_gates", actor=actor, outcome="rejected", at=moment,
                        task_id=task_id, candidate_id=candidate_id, code=error.code)
            raise error

        connection = self._store_conn()
        try:
            candidate = self.require_candidate(connection, candidate_id)
        except GateEngineError as exc:
            connection.close()
            self._audit(action="run_gates", actor=actor, outcome="rejected", at=moment,
                        task_id=task_id, candidate_id=candidate_id, code=exc.code, subcode=exc.subcode)
            raise
        candidate_snapshot = candidate["snapshot"]
        if candidate_snapshot["task_id"] != task_id:
            connection.close()
            error = GateEngineError(
                "GATE_INPUT_INVALID", "candidate does not belong to this task",
                subcode="CANDIDATE_TASK_MISMATCH",
            )
            self._audit(action="run_gates", actor=actor, outcome="rejected", at=moment,
                        task_id=task_id, candidate_id=candidate_id, code=error.code, subcode=error.subcode)
            raise error
        connection.close()

        records: list[dict[str, Any]] = []
        for gate_id in GATE_IDS:
            started = _iso(self._now_fn())
            executor = executors[gate_id]
            try:
                outcome = executor.run(gate_id, task_id, candidate_snapshot)
            except GateTimeoutError:
                # N03(d): no GateRecord for a timed-out gate; CP → escalated.
                self._audit(action="run_gates", actor=actor, outcome="accepted", at=moment,
                            task_id=task_id, candidate_id=candidate_id, gate_id=gate_id)
                return {
                    "completed": False,
                    "records": records,
                    "stopped_at": {"gate_id": gate_id, "outcome": "timeout"},
                    "at": moment,
                }
            except Exception as exc:  # executor fault is a real run → GATE_ERROR record
                outcome = {
                    "result": "error",
                    "detail": f"executor raised: {type(exc).__name__}",
                }
            result = outcome.get("result")
            if result not in GATE_RESULTS:
                outcome = {"result": "error", "detail": f"executor reported unusable outcome: {result!r}"}
                result = "error"
            evidence_digest = outcome.get("evidence_digest")
            if isinstance(evidence_digest, str) and not (
                len(evidence_digest) == 64 and all(c in "0123456789abcdef" for c in evidence_digest)
            ):
                outcome = {"result": "error", "detail": "executor evidence digest is not a sha256 hex digest"}
                result = "error"
                evidence_digest = None
            if evidence_digest is None:
                # The run happened; its evidence is the outcome payload itself.
                evidence_digest = hashlib.sha256(
                    canonical_json({k: v for k, v in outcome.items() if k != "evidence_digest"}).encode("utf-8")
                ).hexdigest()
            record = {
                "gate_record_id": str(uuid.uuid4()),
                "gate_id": gate_id,
                "task_id": task_id,
                "candidate_sha": candidate_snapshot["candidate_sha"],
                "base_sha": candidate_snapshot["base_sha"],
                "pr_head_sha": candidate_snapshot["pr_head_sha"],
                "policy_version": self.policy_version,
                "executor_version": self.executor_version,
                "result": result,
                "evidence_digest": evidence_digest,
                "started_at": started,
                "finished_at": _iso(self._now_fn()),
                "invalidated_at": None,
            }
            spec = {
                "type": "object_created",
                "object_type": "GateRecord",
                "object_id": record["gate_record_id"],
                "actor": "control_plane",
                "version_before": None,
                "version_after": 1,
                "object_snapshot": record,
            }
            try:
                self.store.commit_transition(
                    "GateRecord", record["gate_record_id"], 1, [spec],
                    trace_id=trace_id, created_at=record["finished_at"],
                )
            except FleetStoreError as exc:
                self._audit(action="run_gates", actor=actor, outcome="rejected", at=moment,
                            task_id=task_id, candidate_id=candidate_id, gate_id=gate_id,
                            code=exc.code, subcode=exc.subcode)
                raise
            records.append(record)
            if result != "pass":
                self._audit(action="run_gates", actor=actor, outcome="accepted", at=moment,
                            task_id=task_id, candidate_id=candidate_id, gate_id=gate_id)
                return {
                    "completed": False,
                    "records": records,
                    "stopped_at": {"gate_id": gate_id, "outcome": result},
                    "at": moment,
                }
        self._audit(action="run_gates", actor=actor, outcome="accepted", at=moment,
                    task_id=task_id, candidate_id=candidate_id)
        return {"completed": True, "records": records, "stopped_at": None, "at": moment}

    # ── public: append-only invalidation ─────────────────────────────────

    def invalidate(
        self,
        gate_record_id: str,
        *,
        reason: str,
        actor: str = "control_plane",
        at: str | None = None,
    ) -> dict[str, Any]:
        """Invalidate one GateRecord (append-only ``object_changed``, §C-06)."""
        _validate_uuid4(gate_record_id, "gate_record_id")
        if not isinstance(reason, str) or not reason.strip():
            error = GateEngineError("GATE_INPUT_INVALID", "invalidation reason is required")
            self._audit(action="invalidate", actor=actor, outcome="rejected", at=at or _iso(self._now_fn()),
                        code=error.code)
            raise error
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")
        connection = self._store_conn()
        try:
            record = self._read_object(connection, "GateRecord", gate_record_id)
            if record is None:
                raise GateEngineError("OBJECT_NOT_FOUND", f"GateRecord {gate_record_id} does not exist")
            snapshot = record["snapshot"]
            if snapshot.get("invalidated_at") is not None:
                raise GateEngineError(
                    "GATE_STALE_RECORD",
                    "GateRecord is already invalidated",
                    detail={"gate_record_id": gate_record_id, "reason": snapshot.get("invalidation_reason")},
                )
            new_snapshot = dict(snapshot)
            new_snapshot["invalidated_at"] = moment
            new_snapshot["invalidation_reason"] = reason
            spec = {
                "type": "object_changed",
                "object_type": "GateRecord",
                "object_id": gate_record_id,
                "actor": actor,
                "version_before": record["version"],
                "version_after": record["version"] + 1,
                "object_snapshot": new_snapshot,
            }
            result = self.store.commit_transition(
                "GateRecord", gate_record_id, record["version"], [spec], created_at=moment,
            )
        except GateEngineError as exc:
            connection.close()
            self._audit(action="invalidate", actor=actor, outcome="rejected", at=moment,
                        code=exc.code, subcode=exc.subcode)
            raise
        except FleetStoreError as exc:
            connection.close()
            self._audit(action="invalidate", actor=actor, outcome="rejected", at=moment,
                        code=exc.code, subcode=exc.subcode)
            raise
        connection.close()
        self._audit(action="invalidate", actor=actor, outcome="accepted", at=moment)
        return {"gate_record_id": gate_record_id, "version": result.get("new_version"), "invalidated_at": moment}

    # ── public: §4.5 drift invalidation matrix ───────────────────────────

    def invalidate_for_drift(
        self,
        *,
        drift: str,
        actor: str = "control_plane",
        at: str | None = None,
        candidate_id: str | None = None,
        old_policy_version: str | None = None,
        new_executor_version: str | None = None,
        compatible_executor_versions: tuple[str, ...] | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Apply one row of the §4.5 matrix to the stored GateRecords.

        Default is total invalidation within the row's scope; reuse across a
        drift requires an explicit policy compatibility declaration (the
        executor-version row is the only one that accepts one, and S1 froze
        "always rerun" until that policy exists).
        """
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")
        row = next((entry for entry in DRIFT_MATRIX if entry["drift"] == drift), None)
        if row is None:
            error = GateEngineError("GATE_INPUT_INVALID", f"unknown drift row: {drift!r}")
            self._audit(action="invalidate_for_drift", actor=actor, outcome="rejected", at=moment,
                        code=error.code)
            raise error
        if drift in ("lease_generation_advance", "server_protection_not_enabled"):
            error = GateEngineError(
                "GATE_INPUT_INVALID",
                "this matrix row is enforced by the §C-09 merge predicate, not by record invalidation",
                subcode="DRIFT_ROW_NOT_RECORD_SCOPED",
            )
            self._audit(action="invalidate_for_drift", actor=actor, outcome="rejected", at=moment,
                        code=error.code, subcode=error.subcode)
            raise error

        default_reasons = {
            "pr_head_sha_change": "drift:pr_head_sha_change (§4.5: 该 PR 全部 GateRecord 失效)",
            "base_sha_advance": "drift:base_sha_advance (§4.5: 保守默认全部失效)",
            "queue_predecessor_change": "drift:queue_predecessor_change (§4.5: 合成候选及其全部绑定记录)",
            "policy_version_change": "drift:policy_version_change (§4.5: 绑定旧版本的全部记录)",
            "executor_version_change": "drift:executor_version_change (§4.5: 未声明兼容即失效)",
        }
        invalidation_reason = reason or default_reasons[drift]

        connection = self._store_conn()
        try:
            if drift in ("pr_head_sha_change", "base_sha_advance", "queue_predecessor_change"):
                if candidate_id is None:
                    raise GateEngineError(
                        "GATE_INPUT_INVALID", f"{drift} requires candidate_id", subcode="SCOPE_MISSING",
                    )
                candidate = self.require_candidate(connection, candidate_id)
                bound = self._find_gate_records(connection, candidate_snapshot=candidate["snapshot"])
            elif drift == "policy_version_change":
                if old_policy_version is None:
                    raise GateEngineError(
                        "GATE_INPUT_INVALID", "policy_version_change requires old_policy_version",
                        subcode="SCOPE_MISSING",
                    )
                bound = self._find_objects(connection, "GateRecord", policy_version=old_policy_version)
            else:  # executor_version_change
                compatible = set(compatible_executor_versions or ())
                if new_executor_version is not None:
                    compatible.add(new_executor_version)
                if not compatible:
                    raise GateEngineError(
                        "GATE_INPUT_INVALID",
                        "executor_version_change requires new_executor_version or an explicit compatibility list",
                        subcode="SCOPE_MISSING",
                    )
                bound = [
                    entry for entry in self._find_objects(connection, "GateRecord")
                    if entry["snapshot"]["executor_version"] not in compatible
                ]
        except GateEngineError as exc:
            connection.close()
            self._audit(action="invalidate_for_drift", actor=actor, outcome="rejected", at=moment,
                        code=exc.code, subcode=exc.subcode)
            raise
        connection.close()

        invalidated: list[dict[str, Any]] = []
        for entry in bound:
            snapshot = entry["snapshot"]
            if snapshot.get("invalidated_at") is not None:
                continue
            invalidated.append(self.invalidate(
                entry["object_id"], reason=invalidation_reason, actor=actor, at=moment,
            ))
        return {
            "drift": drift,
            "matrix_row": row,
            "invalidated": invalidated,
            "approval_note": (
                "ApprovalRecords auto-invalidate by §C-09 ② binding equality; no write is made"
                if drift in ("pr_head_sha_change", "base_sha_advance", "queue_predecessor_change")
                else None
            ),
            "at": moment,
        }

    def _find_gate_records(
        self, connection: sqlite3.Connection, *, candidate_snapshot: Mapping[str, Any]
    ) -> list[dict[str, Any]]:
        """All GateRecords bound to the candidate's identity triple."""
        rows = connection.execute(
            """
            SELECT object_id, version, updated_at, state_json FROM objects
            WHERE object_type='GateRecord'
              AND json_extract(state_json,'$.candidate_sha')=?
              AND json_extract(state_json,'$.base_sha')=?
              AND json_extract(state_json,'$.pr_head_sha')=?
            """,
            (
                candidate_snapshot["candidate_sha"],
                candidate_snapshot["base_sha"],
                candidate_snapshot["pr_head_sha"],
            ),
        ).fetchall()
        return [
            {
                "object_id": row["object_id"],
                "version": int(row["version"]),
                "updated_at": row["updated_at"],
                "snapshot": json.loads(row["state_json"]),
            }
            for row in rows
        ]

    # ── public: evaluation-time record selection (shared with predicates) ─

    def latest_bound_record(
        self,
        connection: sqlite3.Connection,
        *,
        task_id: str,
        gate_id: str,
        candidate_snapshot: Mapping[str, Any],
        policy_version: str,
        executor_version: str,
    ) -> dict[str, Any] | None:
        """Latest-wins GateRecord for one gate bound to the full five-tuple.

        Binding is (candidate_sha, base_sha, pr_head_sha, policy_version,
        executor_version) — §C-09 ①; "latest" is objects.updated_at with the
        record id as a total-order tie-break.
        """
        records = self._find_objects(connection, "GateRecord", task_id=task_id, gate_id=gate_id)
        bound = [
            entry for entry in records
            if entry["snapshot"]["candidate_sha"] == candidate_snapshot["candidate_sha"]
            and entry["snapshot"]["base_sha"] == candidate_snapshot["base_sha"]
            and entry["snapshot"]["pr_head_sha"] == candidate_snapshot["pr_head_sha"]
            and entry["snapshot"]["policy_version"] == policy_version
            and entry["snapshot"]["executor_version"] == executor_version
        ]
        if not bound:
            return None
        bound.sort(key=lambda entry: (entry["updated_at"], entry["object_id"]))
        return bound[-1]
