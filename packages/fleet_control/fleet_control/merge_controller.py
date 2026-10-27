"""Fleet Merge Controller — frozen contract v1.0.0 §C-09 + §C-02 PV matrix.

S2-P5 deliverable (parallel-track registry row claimed 2026-10-26).

Scope (P5 work package):
  - Candidate construction (``build_candidate``): creates the MergeCandidate
    and applies the architecture §4.5 drift rows on rebuild — the replaced
    candidate is marked ``stale`` and its bound GateRecords are invalidated
    through the GateEngine (approvals auto-invalidate by §C-09 ② binding
    equality). After a merge, every *other* active candidate is cascaded to
    stale (queue predecessor changed).
  - The eight merge predicates (§C-09, inline table) evaluated in a fixed
    fail-closed order; ``evaluate_merge`` is the pure read-only preview,
    ``execute_merge`` is the enforcing path.
  - Unique trunk exit: only the merge controller (queue-service identity)
    may call ``merge``/``revert`` on the VCS target; any other caller is
    rejected REJECT_NOT_QUEUED before anything happens (§C-09 operation
    table; S3 N01(e)/N26(b)).
  - Revert compensation is Effect-ized (§C-09 revert row + §C-11): a revert
    request creates one Effect (target vcs/revert, capability unknown —
    dispatch goes through the P6 EffectReconciler, never a direct call) and
    a pending revert Effect freezes the queue (§C-02).
  - PV five-combination disposal (§C-02 PV 处置矩阵) after post_verify.

S2 fail-closed note (P5 prompt): while ``server_protection`` is ``unknown``
— its state for the whole S2 slice until the WSL probe and protection
enablement — real merges MUST be rejected (SERVER_PROTECTION_UNKNOWN,
freeze-flagged); only the read-only preview is allowed. This behavior is
itself a P5 test item.

Interpretation notes (registered for T1 review in the S2-P5 report):
  - Queue model: the serial queue is the set of ``active`` MergeCandidates
    ordered by (created_at, candidate_id); its head is the current actual
    candidate (§C-09 ④). Invalidation of replaced/cascaded candidates
    happens before the new/next candidate becomes evaluable, so there is no
    window with two evaluable candidates; a fully atomic swap is the
    production queue service's concern (S5).
  - Predicate order: identity (④ family) → global freeze (⑧) → server
    protection (⑥) → dependency availability (⑦) → gates (①) → approval
    (②/③) → commits (⑤). Environment-level fail-closed checks precede
    evidence checks, so an unknown protection rejects before evidence is
    even consulted.
  - CANDIDATE_MISMATCH vs CANDIDATE_STALE (S3 OQ-8): a candidate whose
    stored status is ``stale`` reports CANDIDATE_STALE; an ``active``
    candidate that is not the queue head reports CANDIDATE_MISMATCH (the
    rebuild race). Both always reject.
  - Approval authority (§C-09 ② "批准时点具权限") is verified through the
    injected ``approval_authority`` callable; an unwired verifier is
    fail-closed (APPROVAL_AUTHORITY) rather than trusted.
  - Crash between the trunk write and the Merge-object commit is closed by
    the VCS adapter contract: ``merge`` is idempotent per candidate (re-merge
    returns the original merge commit), and execute_merge short-circuits on
    an existing Merge for the candidate before anything runs.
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
from .gate_engine import GATE_IDS, GateEngine

QUEUE_SERVICE_ACTORS = frozenset({"platform_service", "control_plane"})
PROTECTION_TRUSTED = "enabled_and_trusted"
TRUNK_HEALTH = ("green", "red", "unknown")
REVERT_PENDING_STATES = frozenset({"intent", "executed", "retry"})

# §C-02 PV 处置矩阵 — five combinations, verbatim dispositions.
PV_MATRIX: tuple[dict[str, Any], ...] = (
    {"trunk_health": "green", "commit_present": True,
     "disposition": "completed", "s0_alert": False, "freeze": False,
     "note": "且满足严格前置全部条件(C-02 completed 六条件)"},
    {"trunk_health": "green", "commit_present": False,
     "disposition": "recovery_required", "s0_alert": True, "freeze": False,
     "note": "矛盾态 → 防篡改排查"},
    {"trunk_health": "red", "commit_present": True,
     "disposition": "recovery_required", "s0_alert": True, "freeze": False,
     "note": "默认归因本合并(串行队列)→ 先核补偿,不直接 failed"},
    {"trunk_health": "red", "commit_present": False,
     "disposition": "recovery_required", "s0_alert": True, "freeze": True,
     "note": "外部异常 → recovery_required + S0 + 全局冻结"},
    {"trunk_health": "unknown", "commit_present": None,
     "disposition": "recovery_required", "s0_alert": True, "freeze": True,
     "note": "unknown → recovery_required + S0 + 全局冻结"},
)

# §C-02 revert 终态统一映射(与 C-11 唯一权威表)。
REVERT_STATE_MAPPING: tuple[dict[str, str], ...] = (
    {"effect_state": "confirmed", "semantics": "executed_not_compensation_complete",
     "task_side": "stay_recovery_required"},
    {"effect_state": "reconciled", "semantics": "compensation_complete",
     "task_side": "recovery_gate_then_failed_specialized_transition"},
    {"effect_state": "manual_disposition", "semantics": "human_ruling",
     "task_side": "failed_or_escalated_integrity_doubt_quarantined"},
)


class MergeControllerError(RuntimeError):
    """A fail-closed merge rejection with a stable machine-readable code.

    Codes use the C-14 catalog terms (REJECT_NOT_QUEUED, CANDIDATE_STALE,
    CANDIDATE_MISMATCH, COMMIT_NO_RECORD, COMMIT_STALE_GENERATION,
    SERVER_PROTECTION_UNKNOWN, MERGE_FROZEN, GATE_*, APPROVAL_*,
    STORE/POLICY/EXECUTOR_UNAVAILABLE, POST_VERIFY_INCONCLUSIVE,
    PERM_CONDITION); input rejections C-14 does not catalog use stable
    module-local codes with ``subcode`` (S2 precedent). ``checks`` carries
    the per-predicate detail of the evaluation that produced the code.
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
        checks: Mapping[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.subcode = subcode
        self.retryable = retryable
        self.escalate = escalate
        self.freeze = freeze
        self.detail = dict(detail) if detail else None
        self.checks = dict(checks) if checks else None

    def as_error_object(self) -> dict[str, Any]:
        obj: dict[str, Any] = {
            "code": self.code, "retryable": self.retryable, "escalate": self.escalate,
        }
        if self.freeze:
            obj["freeze"] = True
        if self.detail:
            obj["detail"] = self.detail
        return obj


class VCSTarget(Protocol):
    """The trunk adapter behind the unique exit (dry-run toolset at S2).

    ``merge`` must be idempotent per candidate: a re-merge of an already
    merged candidate returns the original merge commit sha (crash window
    between the trunk write and the Merge-object commit).
    """

    def merge(self, candidate: Mapping[str, Any]) -> str:
        raise NotImplementedError

    def revert(self, merge_commit_sha: str) -> str:
        raise NotImplementedError


class MergeVerifier(Protocol):
    """post_verify provider (trusted CI/App identity at production time)."""

    def verify(self, merge: Mapping[str, Any]) -> Mapping[str, Any]:
        raise NotImplementedError


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_ts(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or "T" not in value:
        raise MergeControllerError("MERGE_INPUT_INVALID", f"{field} must be an ISO-8601 timestamp")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError as exc:
        raise MergeControllerError("MERGE_INPUT_INVALID", f"{field} must be an ISO-8601 timestamp") from exc


def _validate_uuid4(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise MergeControllerError("MERGE_INPUT_INVALID", f"{field} must be a UUIDv4 string")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise MergeControllerError("MERGE_INPUT_INVALID", f"{field} must be a UUIDv4 string") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise MergeControllerError("MERGE_INPUT_INVALID", f"{field} must be a normalized UUIDv4 string")
    return value


def _validate_sha40(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) != 40 or any(c not in "0123456789abcdef" for c in value):
        raise MergeControllerError("MERGE_INPUT_INVALID", f"{field} must be a lowercase git object sha")
    return value


def _require_queue_service(actor: str) -> None:
    """§C-09 operation table: merge/revert/build are queue-service operations."""
    if actor not in QUEUE_SERVICE_ACTORS:
        raise MergeControllerError(
            "REJECT_NOT_QUEUED",
            f"merge/revert are merge-queue-service operations; actor {actor!r} is outside the queue channel",
            subcode="CHANNEL_NOT_QUEUE_SERVICE",
        )


class MergeController:
    """The §C-09 merge queue service slice over the P1 event store."""

    def __init__(
        self,
        store: SQLiteEventStore,
        *,
        gate_engine: GateEngine,
        now_fn: Callable[[], datetime] | None = None,
        aux_path: str | Path | None = None,
        freeze_provider: Callable[[], bool] | None = None,
        inspection_provider: Callable[[], str] | None = None,
        protection_provider: Callable[[], str] | None = None,
        availability: Mapping[str, Callable[[], bool]] | None = None,
        approval_authority: Callable[[str, str], bool] | None = None,
    ):
        self.store = store
        self.gates = gate_engine
        self._now_fn = now_fn or _utc_now
        self._freeze_provider = freeze_provider
        self._inspection_provider = inspection_provider
        # Unwired protection provider = no evidence of server-side enforcement
        # = unknown (§4.7: 配置生效前审计标记"未服务端强制") → all real merges
        # reject. This is the S2 fail-closed default.
        self._protection_provider = protection_provider
        self._availability = dict(availability or {})
        self._approval_authority = approval_authority
        self.aux_path = str(aux_path) if aux_path is not None else store.db_path + ".merge_aux.sqlite3"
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
        CREATE TABLE IF NOT EXISTS merge_audit(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          action TEXT NOT NULL, candidate_id TEXT, merge_id TEXT,
          actor TEXT NOT NULL,
          outcome TEXT NOT NULL CHECK(outcome IN ('accepted','rejected')),
          code TEXT, subcode TEXT, detail_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS merge_audit_append_only_update
          BEFORE UPDATE ON merge_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS merge_audit_append_only_delete
          BEFORE DELETE ON merge_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TABLE IF NOT EXISTS cp_state(
          key TEXT PRIMARY KEY, value TEXT NOT NULL, at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS s0_alerts(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          kind TEXT NOT NULL, detail_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS s0_alerts_append_only_update
          BEFORE UPDATE ON s0_alerts BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS s0_alerts_append_only_delete
          BEFORE DELETE ON s0_alerts BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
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
        candidate_id: str | None = None,
        merge_id: str | None = None,
        code: str | None = None,
        subcode: str | None = None,
    ) -> None:
        try:
            with closing(self._aux()) as connection:
                connection.execute(
                    "INSERT INTO merge_audit(at,action,candidate_id,merge_id,actor,outcome,code,subcode,detail_json) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (at, action, candidate_id, merge_id, actor, outcome, code, subcode,
                     canonical_json({"via": "merge_controller"})),
                )
        except sqlite3.Error as exc:
            raise MergeControllerError(
                "STORE_UNAVAILABLE", "Merge audit append failed; the result is discarded (fail-closed)",
                retryable=True, freeze=True,
            ) from exc

    def _s0_alert(self, *, kind: str, detail: Mapping[str, Any], at: str) -> None:
        try:
            with closing(self._aux()) as connection:
                connection.execute(
                    "INSERT INTO s0_alerts(at,kind,detail_json) VALUES(?,?,?)",
                    (at, kind, canonical_json(dict(detail))),
                )
        except sqlite3.Error as exc:
            raise MergeControllerError(
                "STORE_UNAVAILABLE", "S0 alert append failed; the state change is discarded (fail-closed)",
                retryable=True, freeze=True,
            ) from exc

    def _set_state(self, key: str, value: str, at: str) -> None:
        try:
            with closing(self._aux()) as connection:
                connection.execute(
                    "INSERT INTO cp_state(key,value,at) VALUES(?,?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, at=excluded.at",
                    (key, value, at),
                )
        except sqlite3.Error as exc:
            raise MergeControllerError(
                "STORE_UNAVAILABLE", "Control-plane state write failed (fail-closed)",
                retryable=True, freeze=True,
            ) from exc

    def _get_state(self, key: str) -> str | None:
        with closing(self._aux()) as connection:
            row = connection.execute("SELECT value FROM cp_state WHERE key=?", (key,)).fetchone()
        return row["value"] if row is not None else None

    def audit_entries(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        query = (
            "SELECT seq,at,action,candidate_id,merge_id,actor,outcome,code,subcode,detail_json "
            "FROM merge_audit ORDER BY seq"
        )
        params: tuple = ()
        if limit is not None:
            query += " LIMIT ?"
            params = (int(limit),)
        with closing(self._aux()) as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def s0_alerts(self) -> list[dict[str, Any]]:
        with closing(self._aux()) as connection:
            rows = connection.execute("SELECT seq,at,kind,detail_json FROM s0_alerts ORDER BY seq").fetchall()
        return [dict(row) for row in rows]

    # ── store reads ──────────────────────────────────────────────────────

    def _read_object(self, connection: sqlite3.Connection, object_type: str, object_id: str) -> dict[str, Any] | None:
        row = connection.execute(
            "SELECT version, updated_at, state_json FROM objects WHERE object_type=? AND object_id=?",
            (object_type, object_id),
        ).fetchone()
        if row is None:
            return None
        return {
            "object_id": object_id,
            "version": int(row["version"]),
            "updated_at": row["updated_at"],
            "snapshot": json.loads(row["state_json"]),
        }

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

    # ── freeze / inspection control state ────────────────────────────────

    def global_frozen(self, *, at: str | None = None) -> bool:
        """§C-09 ⑧: any unresolved freeze source fails the queue closed."""
        if self._get_state("global_freeze") == "on":
            return True
        if self._freeze_provider is not None and self._freeze_provider():
            return True
        if self._revert_pending():
            return True
        if self._get_state("inspection") in ("red", "unknown"):
            return True
        if self._inspection_provider is not None and self._inspection_provider() != "green":
            return True
        return False

    def _revert_pending(self) -> bool:
        """A revert Effect in a non-terminal state = revert 未决 (§C-02)."""
        with closing(self._store_conn()) as connection:
            rows = connection.execute(
                "SELECT state FROM outbox WHERE target_op='revert'"
            ).fetchall()
        return any(row["state"] in REVERT_PENDING_STATES for row in rows)

    def report_inspection(self, trunk_health: str, *, actor: str, at: str | None = None) -> dict[str, Any]:
        """§C-02 巡检: red/unknown → global freeze (fail-closed) + S0 alert."""
        if trunk_health not in TRUNK_HEALTH:
            raise MergeControllerError("MERGE_INPUT_INVALID", "trunk_health must be green|red|unknown")
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")
        self._set_state("inspection", trunk_health, moment)
        if trunk_health != "green":
            self._set_state("global_freeze", "on", moment)
            self._s0_alert(kind="inspection_" + trunk_health, detail={"by": actor}, at=moment)
        return {"inspection": trunk_health, "frozen": self.global_frozen(at=moment), "at": moment}

    def confirm_unfreeze(self, *, actor: str, by: str, reason: str, at: str | None = None) -> dict[str, Any]:
        """解除 = green + 人确认(§C-02 巡检/recovery_required 规范)。

        ``actor`` is the C-03 subject performing the call (must be human);
        ``by`` is the confirming human identity carried in the audit trail.
        """
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")
        if actor != "human" or not isinstance(by, str) or not by.strip() \
                or not isinstance(reason, str) or not reason.strip():
            error = MergeControllerError(
                "PERM_CONDITION", "unfreeze requires a human confirmer and a reason",
            )
            self._audit(action="confirm_unfreeze", actor=actor, outcome="rejected", at=moment,
                        code=error.code)
            raise error
        last = self._get_state("inspection")
        if last is not None and last != "green":
            error = MergeControllerError(
                "MERGE_FROZEN", f"unfreeze requires a green trunk inspection (last: {last})",
            )
            self._audit(action="confirm_unfreeze", actor=actor, outcome="rejected", at=moment,
                        code=error.code)
            raise error
        self._set_state("global_freeze", "off", moment)
        return {"frozen": self.global_frozen(at=moment), "at": moment}

    # ── public: candidate construction ───────────────────────────────────

    def build_candidate(
        self,
        task_id: str,
        *,
        base_sha: str,
        pr_head_sha: str,
        queue_predecessor_shas: tuple[str, ...] | list[str],
        candidate_id: str | None = None,
        actor: str = "control_plane",
        at: str | None = None,
    ) -> dict[str, Any]:
        """Create the active candidate; §4.5-rebuild invalidates the replaced one.

        The replaced candidate (same task, still active) is marked ``stale``
        and its bound GateRecords are invalidated BEFORE the new candidate is
        created, so no window exists in which both are evaluable.
        """
        _validate_uuid4(task_id, "task_id")
        _validate_sha40(base_sha, "base_sha")
        _validate_sha40(pr_head_sha, "pr_head_sha")
        if not isinstance(queue_predecessor_shas, (list, tuple)):
            raise MergeControllerError("MERGE_INPUT_INVALID", "queue_predecessor_shas must be a list")
        for sha in queue_predecessor_shas:
            _validate_sha40(sha, "queue_predecessor_shas[]")
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")
        try:
            _require_queue_service(actor)
        except MergeControllerError as exc:
            self._audit(action="build_candidate", actor=actor, outcome="rejected", at=moment,
                        code=exc.code, subcode=exc.subcode)
            raise
        candidate_id = _validate_uuid4(candidate_id, "candidate_id") if candidate_id is not None else str(uuid.uuid4())

        # Rebuild drift: replace this task's still-active candidate first.
        replaced: list[dict[str, Any]] = []
        with closing(self._store_conn()) as connection:
            actives = [
                entry for entry in self._find_objects(connection, "MergeCandidate", task_id=task_id)
                if entry["snapshot"]["status"] == "active"
            ]
        for entry in actives:
            self.gates.invalidate_for_drift(
                drift="queue_predecessor_change", candidate_id=entry["object_id"],
                actor=actor, at=moment,
                reason=f"candidate rebuilt ({entry['object_id']} superseded; §4.5 queue_predecessor_change)",
            )
            snapshot = dict(entry["snapshot"])
            snapshot["status"] = "stale"
            spec = {
                "type": "object_changed",
                "object_type": "MergeCandidate",
                "object_id": entry["object_id"],
                "actor": actor,
                "version_before": entry["version"],
                "version_after": entry["version"] + 1,
                "object_snapshot": snapshot,
            }
            try:
                self.store.commit_transition(
                    "MergeCandidate", entry["object_id"], entry["version"], [spec], created_at=moment,
                )
            except FleetStoreError as exc:
                # D-01b (S3, fleet-s3-test-design §2.20): a concurrent execute_merge
                # may have lawfully merged this candidate between our read and
                # this stale-mark. Re-read; only a candidate that is no longer
                # active is skipped (the merge won the race fairly). A conflict
                # on a still-active candidate is a real error and re-raises —
                # a raw store error never escapes as a "successful" rebuild.
                if exc.code != "VERSION_CONFLICT":
                    raise
                with closing(self._store_conn()) as connection:
                    fresh = self._read_object(connection, "MergeCandidate", entry["object_id"])
                if fresh is None or fresh["snapshot"]["status"] != "active":
                    self._audit(action="build_candidate", actor=actor, outcome="accepted",
                                candidate_id=entry["object_id"], at=moment)
                    replaced.append(entry["object_id"])
                    continue
                raise
            replaced.append(entry["object_id"])

        # candidate_sha is a git object sha (40 hex); derive it deterministically
        # from the inputs so rebuilds of identical inputs cannot collide with
        # different content while staying schema-valid.
        snapshot = {
            "candidate_id": candidate_id,
            "task_id": task_id,
            "base_sha": base_sha,
            "pr_head_sha": pr_head_sha,
            "queue_predecessor_shas": list(queue_predecessor_shas),
            "candidate_sha": hashlib.sha256(
                canonical_json({
                    "task_id": task_id, "base_sha": base_sha, "pr_head_sha": pr_head_sha,
                    "queue_predecessor_shas": list(queue_predecessor_shas), "candidate_id": candidate_id,
                }).encode("utf-8")
            ).hexdigest()[:40],
            "created_at": moment,
            "status": "active",
        }
        spec = {
            "type": "object_created",
            "object_type": "MergeCandidate",
            "object_id": candidate_id,
            "actor": actor,
            "version_before": None,
            "version_after": 1,
            "object_snapshot": snapshot,
        }
        try:
            self.store.commit_transition("MergeCandidate", candidate_id, 1, [spec], created_at=moment)
        except FleetStoreError as exc:
            self._audit(action="build_candidate", actor=actor, outcome="rejected", at=moment,
                        candidate_id=candidate_id, code=exc.code, subcode=exc.subcode)
            raise
        self._audit(action="build_candidate", actor=actor, outcome="accepted", at=moment,
                    candidate_id=candidate_id)
        return {"candidate_id": candidate_id, "candidate_sha": snapshot["candidate_sha"],
                "replaced": replaced, "at": moment}

    def current_candidate(self) -> dict[str, Any] | None:
        """Queue head: earliest active candidate by (created_at, candidate_id)."""
        with closing(self._store_conn()) as connection:
            actives = [
                entry for entry in self._find_objects(connection, "MergeCandidate")
                if entry["snapshot"]["status"] == "active"
            ]
        if not actives:
            return None
        actives.sort(key=lambda entry: (entry["snapshot"]["created_at"], entry["object_id"]))
        return actives[0]

    @staticmethod
    def _candidate_status_spec(entry: Mapping[str, Any], new_status: str,
                               actor: str, moment: str) -> dict[str, Any]:
        """D-01 v2 (T0 ruling s3-p7-rejected-n20): the active→merging→merged
        decision ladder rides the store's expected_version CAS (object_changed
        with the full snapshot; version_before/after pin the optimistic check)."""
        snapshot = dict(entry["snapshot"])
        snapshot["status"] = new_status
        return {
            "type": "object_changed",
            "object_type": "MergeCandidate",
            "object_id": entry["object_id"],
            "actor": actor,
            "version_before": entry["version"],
            "version_after": entry["version"] + 1,
            "object_snapshot": snapshot,
        }

    # ── public: §C-09 predicate evaluation (pure, read-only) ─────────────

    def evaluate_merge(
        self,
        candidate_id: str,
        *,
        policy_version: str,
        executor_version: str,
        commit_shas: tuple[str, ...] | list[str] = (),
        submitter_identity: str | None = None,
        at: str | None = None,
        actor: str = "control_plane",
    ) -> dict[str, Any]:
        """Evaluate the eight §C-09 predicates; never writes, never merges.

        This is the dry-run preview: it runs under any protection state and
        returns the full per-predicate verdict. ``execute_merge`` is the only
        path that enforces the verdict onto the trunk.
        """
        _validate_uuid4(candidate_id, "candidate_id")
        if not isinstance(policy_version, str) or not policy_version.strip():
            raise MergeControllerError("MERGE_INPUT_INVALID", "policy_version must be a non-empty string")
        if not isinstance(executor_version, str) or not executor_version.strip():
            raise MergeControllerError("MERGE_INPUT_INVALID", "executor_version must be a non-empty string")
        for sha in commit_shas:
            _validate_sha40(sha, "commit_shas[]")
        moment = at or _iso(self._now_fn())
        now = _parse_ts(moment, "at")

        checks: dict[str, Any] = {}

        def reject(code: str, message: str, **kwargs: Any) -> dict[str, Any]:
            error = MergeControllerError(code, message, checks=checks, **kwargs)
            self._audit(action="evaluate_merge", actor=actor, outcome="rejected", at=moment,
                        candidate_id=candidate_id, code=code, subcode=error.subcode)
            return {
                "allowed": False, "code": code, "subcode": error.subcode,
                "detail": error.detail, "message": message, "checks": checks,
                "error": error.as_error_object(),
            }

        # ── ④ candidate identity (queue membership family) ──────────────
        with closing(self._store_conn()) as connection:
            entry = self._read_object(connection, "MergeCandidate", candidate_id)
            if entry is None:
                return reject(
                    "REJECT_NOT_QUEUED", "candidate does not exist (never enqueued)",
                    detail={"candidate_id": candidate_id},
                )
            candidate = entry["snapshot"]
            status = candidate["status"]
            if status == "stale":
                return reject(
                    "CANDIDATE_STALE", "candidate was invalidated by a §4.5 drift (rebuilt/superseded)",
                    detail={"candidate_id": candidate_id},
                )
            if status == "merging":
                # D-01 v2: an in-flight atomic merge owns this candidate;
                # it is not evaluable until the merge finalizes or rolls back.
                return reject(
                    "REJECT_NOT_QUEUED", "candidate is merging (an atomic merge decision is in flight)",
                    detail={"candidate_id": candidate_id, "status": "merging"},
                )
            if status in ("merged", "reverted", "rejected"):
                return reject(
                    "REJECT_NOT_QUEUED", f"candidate is terminal (status={status})",
                    detail={"candidate_id": candidate_id, "status": status},
                )
            head = self.current_candidate()
            checks["queue_head"] = head["object_id"] if head else None
            if head is None or head["object_id"] != candidate_id:
                return reject(
                    "CANDIDATE_MISMATCH",
                    "candidate_sha differs from the queue's current actual candidate (rebuild race)",
                    detail={
                        "candidate_sha": candidate["candidate_sha"],
                        "queue_candidate_sha": head["snapshot"]["candidate_sha"] if head else None,
                    },
                )
            checks["identity"] = {
                "candidate_sha": candidate["candidate_sha"],
                "base_sha": candidate["base_sha"],
                "pr_head_sha": candidate["pr_head_sha"],
            }

            # ── ⑧ no unresolved global freeze ────────────────────────────
            frozen = self.global_frozen(at=moment)
            checks["freeze"] = {
                "control_state": self._get_state("global_freeze"),
                "revert_pending": self._revert_pending(),
                "inspection": self._get_state("inspection"),
                "provider": bool(self._freeze_provider and self._freeze_provider()),
            }
            if frozen:
                return reject(
                    "MERGE_FROZEN",
                    "global freeze active (revert 未决 / 巡检红或 unknown / 控制面冻结)",
                )

            # ── ⑥ server protection (S2: unknown ⇒ all real merges reject) ──
            status_p = self._protection_provider() if self._protection_provider is not None else "unknown"
            checks["server_protection"] = status_p
            if status_p != PROTECTION_TRUSTED:
                return reject(
                    "SERVER_PROTECTION_UNKNOWN",
                    "server-side enforcement is not enabled_and_trusted; real merge is fail-closed",
                    detail={"status": status_p},
                    freeze=True,
                )

            # ── ⑦ dependency availability (fail-closed) ──────────────────
            availability_codes = {
                "storage": "STORE_UNAVAILABLE",
                "policy": "POLICY_UNAVAILABLE",
                "executors": "EXECUTOR_UNAVAILABLE",
            }
            checks["availability"] = {}
            for probe, code in availability_codes.items():
                provider = self._availability.get(probe)
                ok = True if provider is None else bool(provider())
                checks["availability"][probe] = "unwired" if provider is None else ok
                if not ok:
                    return reject(code, f"dependency unavailable at evaluation time: {probe}",
                                  retryable=True, freeze=True)

            # ── ① G0–G4 pass records bound to the five-tuple, 未失效 ─────
            gate_findings: dict[str, Any] = {}
            for gate_id in GATE_IDS:
                record = self.gates.latest_bound_record(
                    connection, task_id=candidate["task_id"], gate_id=gate_id,
                    candidate_snapshot=candidate, policy_version=policy_version,
                    executor_version=executor_version,
                )
                if record is None:
                    gate_findings[gate_id] = {"ok": False, "reason": "missing"}
                    return reject(
                        "GATE_MISSING", f"no pass GateRecord for {gate_id} bound to the candidate",
                        detail={"gate_id": gate_id},
                    )
                snap = record["snapshot"]
                if snap.get("invalidated_at") is not None:
                    gate_findings[gate_id] = {"ok": False, "reason": "invalidated"}
                    return reject(
                        "GATE_STALE_RECORD",
                        f"{gate_id} GateRecord referenced by the evaluation is invalidated",
                        detail={"gate_id": gate_id, "gate_record_id": record["object_id"],
                                "invalidation_reason": snap.get("invalidation_reason")},
                    )
                if snap["result"] != "pass":
                    gate_findings[gate_id] = {"ok": False, "reason": snap["result"]}
                    code_by_result = {
                        "reject": ("GATE_FAILED", True, False),
                        "escalate": ("GATE_ESCALATED", False, True),
                        "error": ("GATE_ERROR", True, False),
                    }
                    code, retryable, escalate = code_by_result[snap["result"]]
                    return reject(code, f"{gate_id} latest GateRecord is {snap['result']}; 不构成通过",
                                  retryable=retryable, escalate=escalate, detail={"gate_id": gate_id})
                gate_findings[gate_id] = {"ok": True, "gate_record_id": record["object_id"]}
            checks["gates"] = gate_findings

            # ── ②③ approval: bound, valid, human, authorized, not self ───
            approvals = [
                entry for entry in self._find_objects(connection, "ApprovalRecord", task_id=candidate["task_id"])
                if entry["snapshot"]["result"] == "approve"
                and entry["snapshot"]["binding"]["candidate_sha"] == candidate["candidate_sha"]
                and entry["snapshot"]["binding"]["base_sha"] == candidate["base_sha"]
                and entry["snapshot"]["binding"]["pr_head_sha"] == candidate["pr_head_sha"]
                and entry["snapshot"]["binding"]["policy_version"] == policy_version
            ]
            checks["approval"] = {"bound_count": len(approvals)}
            if not approvals:
                return reject(
                    "APPROVAL_MISSING",
                    "no approve ApprovalRecord bound to the candidate four-tuple",
                )
            approvals.sort(key=lambda entry: (entry["updated_at"], entry["object_id"]))
            approval = approvals[-1]["snapshot"]
            if approval.get("revoked_at") is not None:
                return reject("APPROVAL_REVOKED", "the bound approval is revoked")
            if _parse_ts(approval["valid_until"], "valid_until") <= now:
                return reject("APPROVAL_EXPIRED", "the bound approval is expired",
                              detail={"valid_until": approval["valid_until"]})
            if approval["issuer"]["type"] != "human":
                # §C-07: judge conclusions are advisory; pilot-phase approves
                # must be human (免审记录无效).
                return reject(
                    "APPROVAL_AUTHORITY",
                    f"approve issuer type is {approval['issuer']['type']!r}, not human (试点期)",
                )
            if self._approval_authority is None:
                return reject(
                    "APPROVAL_AUTHORITY",
                    "approval authority verifier is not wired; 批准时点具权限 cannot be established (fail-closed)",
                )
            if not self._approval_authority(approval["issuer"]["identity"], approval["authority_ref"]["policy_version"]):
                return reject(
                    "APPROVAL_AUTHORITY",
                    "approver did not hold merge-approval authority at approval time",
                )
            if submitter_identity is not None and approval["issuer"]["identity"] == submitter_identity:
                return reject("APPROVAL_SELF_FORBIDDEN", "self-approval by the candidate submitter is forbidden")
            checks["approval"]["approval_id"] = approvals[-1]["object_id"]

            # ── ⑤ commits registered and current-generation ──────────────
            if not commit_shas:
                return reject(
                    "COMMIT_NO_RECORD",
                    "candidate commits were not declared; 完整性排查 required",
                    escalate=True,
                )
            for sha in commit_shas:
                records = [
                    entry for entry in self._find_objects(connection, "CommitRecord", commit_sha=sha)
                    if entry["snapshot"]["task_id"] == candidate["task_id"]
                ]
                if not records:
                    return reject(
                        "COMMIT_NO_RECORD", f"commit {sha} has no valid CommitRecord for this task",
                        detail={"commit_sha": sha}, escalate=True,
                    )
                record = records[0]["snapshot"]
                leases = self._find_objects(connection, "Lease", workspace_id=record["workspace_id"])
                current_generation = max(
                    (entry["snapshot"]["generation"] for entry in leases), default=0
                )
                if record["lease_generation"] != current_generation:
                    return reject(
                        "COMMIT_STALE_GENERATION",
                        f"commit {sha} was made under generation {record['lease_generation']}, "
                        f"current is {current_generation}",
                        detail={"commit_sha": sha, "lease_generation": record["lease_generation"],
                                "current_generation": current_generation},
                        escalate=True,
                    )
            checks["commits"] = {"count": len(commit_shas), "generation": "current"}

        return {
            "allowed": True, "code": None, "subcode": None, "detail": None,
            "message": "all eight §C-09 predicates hold", "checks": checks,
            "candidate": candidate,
        }

    # ── public: the unique trunk exit ────────────────────────────────────

    def execute_merge(
        self,
        candidate_id: str,
        *,
        policy_version: str,
        executor_version: str,
        commit_shas: tuple[str, ...] | list[str] = (),
        submitter_identity: str | None = None,
        actor: str = "control_plane",
        at: str | None = None,
        vcs: VCSTarget | None = None,
        verifier: MergeVerifier | None = None,
    ) -> dict[str, Any]:
        """Evaluate §C-09, merge through the unique exit, dispose per §C-02 PV."""
        _validate_uuid4(candidate_id, "candidate_id")
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")
        try:
            _require_queue_service(actor)
        except MergeControllerError as exc:
            self._audit(action="execute_merge", actor=actor, outcome="rejected", at=moment,
                        candidate_id=candidate_id, code=exc.code, subcode=exc.subcode)
            raise

        # Crash-safety net: an existing Merge for this candidate short-circuits
        # before any predicate or trunk action (the adapter contract also
        # makes a re-merge idempotent).
        with closing(self._store_conn()) as connection:
            existing = [
                entry for entry in self._find_objects(connection, "Merge", candidate_id=candidate_id)
            ]
        if existing:
            merge_snapshot = existing[0]["snapshot"]
            return {
                "already_merged": True, "merge_id": existing[0]["object_id"],
                "post_verify": merge_snapshot["post_verify"],
                "disposition": self.pv_decision(merge_snapshot["post_verify"])["disposition"],
                "at": moment,
            }

        verdict = self.evaluate_merge(
            candidate_id,
            policy_version=policy_version, executor_version=executor_version,
            commit_shas=commit_shas, submitter_identity=submitter_identity,
            at=moment, actor=actor,
        )
        if not verdict["allowed"]:
            error = MergeControllerError(
                verdict["code"], verdict["message"],
                subcode=verdict["subcode"], detail=verdict["detail"], checks=verdict["checks"],
                freeze=verdict["error"].get("freeze", False),
            )
            self._audit(action="execute_merge", actor=actor, outcome="rejected", at=moment,
                        candidate_id=candidate_id, code=error.code, subcode=error.subcode)
            raise error

        if vcs is None or verifier is None:
            error = MergeControllerError(
                "EXECUTOR_UNAVAILABLE",
                "trunk adapter and post_verify provider are required for a real merge",
                retryable=True, freeze=True,
            )
            self._audit(action="execute_merge", actor=actor, outcome="rejected", at=moment,
                        candidate_id=candidate_id, code=error.code)
            raise error

        # D-01 v2 (S3-P7 rework; T0 ruling s3-p7-rejected-n20, 2026-10-27):
        # the first fix's pre-trunk re-check was still a READ — the §4.5
        # rebuild could land between that read and the trunk action. The
        # decision point is now an ATOMIC CAS: the candidate flips
        # active→merging under expected_version in one BEGIN IMMEDIATE
        # transaction. A rebuild landing before the CAS bumps the version →
        # VERSION_CONFLICT → refuse; landing after → its own stale-mark CAS
        # fails against "merging" and the rebuild skips (D-01b path). No
        # read-then-write window remains on the candidate state.
        with closing(self._store_conn()) as connection:
            recheck = self._read_object(connection, "MergeCandidate", candidate_id)
            head_now = self.current_candidate()
        if recheck is None or recheck["snapshot"]["status"] not in ("active", "merging"):
            self._audit(action="execute_merge", actor=actor, outcome="rejected", at=moment,
                        candidate_id=candidate_id, code="CANDIDATE_STALE")
            raise MergeControllerError(
                "CANDIDATE_STALE",
                "candidate was invalidated between predicate evaluation and the trunk action (§4.5)",
                detail={"candidate_id": candidate_id},
            )
        if head_now is None or head_now["object_id"] != candidate_id:
            self._audit(action="execute_merge", actor=actor, outcome="rejected", at=moment,
                        candidate_id=candidate_id, code="CANDIDATE_MISMATCH")
            raise MergeControllerError(
                "CANDIDATE_MISMATCH",
                "the queue's current candidate changed between predicate evaluation and the trunk action",
                detail={"candidate_id": candidate_id},
            )

        # The atomic decision: keyed so an interrupted run (crash after the
        # flip, before the Merge record) replays deduplicated on re-entry;
        # a DIFFERENT merge request for the same candidate conflicts.
        merge_request_digest = hashlib.sha256(canonical_json({
            "candidate_id": candidate_id,
            "policy_version": policy_version,
            "executor_version": executor_version,
            "commit_shas": list(commit_shas),
        }).encode("utf-8")).hexdigest()
        merge_idempotency_key = f"fleet.merge.candidate.{candidate_id}"
        try:
            cas_result = self.store.commit_transition(
                "MergeCandidate", candidate_id, recheck["version"],
                [self._candidate_status_spec(recheck, "merging", actor, moment)],
                idempotency_key=merge_idempotency_key,
                request_digest=merge_request_digest,
                created_at=moment,
            )
        except FleetStoreError as exc:
            if exc.code == "VERSION_CONFLICT":
                # The §4.5 rebuild won the race before the CAS: refuse here,
                # atomically — nothing was read-then-acted.
                self._audit(action="execute_merge", actor=actor, outcome="rejected", at=moment,
                            candidate_id=candidate_id, code="CANDIDATE_STALE")
                raise MergeControllerError(
                    "CANDIDATE_STALE",
                    "candidate was invalidated concurrently; the merge CAS refused (§4.5)",
                    detail={"candidate_id": candidate_id},
                ) from exc
            self._audit(action="execute_merge", actor=actor, outcome="rejected", at=moment,
                        candidate_id=candidate_id, code=exc.code, subcode=exc.subcode)
            raise
        self._audit(action="merge_cas_merging", actor=actor, outcome="accepted", at=moment,
                    candidate_id=candidate_id)

        candidate = verdict["candidate"]
        try:
            merge_commit_sha = _validate_sha40(vcs.merge(candidate), "vcs.merge() result")
        except Exception:
            # The trunk action failed after the atomic flip: roll the
            # candidate back to active (CAS). If even the rollback is lost to
            # a racer, freeze the queue for a human — never half-merge.
            try:
                with closing(self._store_conn()) as connection:
                    entry_now = self._read_object(connection, "MergeCandidate", candidate_id)
                if entry_now is not None and entry_now["snapshot"]["status"] == "merging":
                    self.store.commit_transition(
                        "MergeCandidate", candidate_id, entry_now["version"],
                        [self._candidate_status_spec(entry_now, "active", actor, moment)],
                        created_at=moment,
                    )
            except FleetStoreError:
                self._s0_alert(kind="merge_cas_stuck_merging",
                               detail={"candidate_id": candidate_id}, at=moment)
                self._set_state("global_freeze", "on", moment)
            raise
        merge_id = str(uuid.uuid4())
        pv_raw = verifier.verify({
            "merge_id": merge_id, "candidate_id": candidate_id,
            "merge_commit_sha": merge_commit_sha, "merged_at": moment,
        })
        if not isinstance(pv_raw, Mapping) or set(pv_raw) != {"trunk_health", "commit_present"}:
            pv = {"trunk_health": "unknown", "commit_present": False}
        else:
            pv = dict(pv_raw)
        if pv["trunk_health"] not in TRUNK_HEALTH or not isinstance(pv["commit_present"], bool):
            # An unusable post_verify verdict can never read as green.
            pv = {"trunk_health": "unknown", "commit_present": False}

        # T2 (D-01 v2): the durable merge record and the candidate's
        # merging→merged transition land in ONE transaction (legal under the
        # single-aggregate assertion: Merge is created, the candidate is the
        # primary under its own expected_version CAS). A rebuild racing this
        # transaction loses either way: before it, the T1 CAS already gated;
        # after it, the version has moved twice.
        merge_snapshot = {
            "merge_id": merge_id,
            "candidate_id": candidate_id,
            "merged_at": moment,
            "merge_commit_sha": merge_commit_sha,
            "post_verify": pv,
        }
        merge_created = {
            "type": "object_created",
            "object_type": "Merge",
            "object_id": merge_id,
            "actor": actor,
            "version_before": None,
            "version_after": 1,
            "object_snapshot": merge_snapshot,
        }
        with closing(self._store_conn()) as connection:
            entry = self._read_object(connection, "MergeCandidate", candidate_id)
        if entry is None or entry["snapshot"]["status"] != "merging":
            self._s0_alert(kind="merge_cas_stuck_merging",
                           detail={"candidate_id": candidate_id,
                                   "observed_status": None if entry is None else entry["snapshot"]["status"]},
                           at=moment)
            self._set_state("global_freeze", "on", moment)
            raise MergeControllerError(
                "MERGE_FROZEN",
                "the in-flight merge state was lost after the trunk action; "
                "queue frozen for human reconciliation (fail-closed)",
                detail={"candidate_id": candidate_id, "merge_id": merge_id},
            )
        merge_finalized = self._candidate_status_spec(entry, "merged", actor, moment)
        try:
            self.store.commit_transition(
                "MergeCandidate", candidate_id, entry["version"],
                [merge_created, merge_finalized], created_at=moment,
            )
        except FleetStoreError as exc:
            self._audit(action="execute_merge", actor=actor, outcome="rejected", at=moment,
                        candidate_id=candidate_id, merge_id=merge_id, code=exc.code, subcode=exc.subcode)
            raise

        # §C-02 PV 处置矩阵 — five-combination disposal.
        decision = self.pv_decision(pv)
        if decision["s0_alert"]:
            self._s0_alert(
                kind="post_verify_" + pv["trunk_health"],
                detail={"merge_id": merge_id, "commit_present": pv["commit_present"],
                        "disposition": decision["disposition"]},
                at=moment,
            )
        if decision["freeze"]:
            self._set_state("global_freeze", "on", moment)

        # §4.5 queue_predecessor_change cascade: every other active candidate
        # just lost its predecessor ordering and must be rebuilt.
        cascade: list[dict[str, Any]] = []
        with closing(self._store_conn()) as connection:
            others = [
                entry for entry in self._find_objects(connection, "MergeCandidate")
                if entry["snapshot"]["status"] == "active" and entry["object_id"] != candidate_id
            ]
        for entry in others:
            self.gates.invalidate_for_drift(
                drift="queue_predecessor_change", candidate_id=entry["object_id"],
                actor=actor, at=moment,
                reason=f"queue predecessor merged ({merge_id}; §4.5 queue_predecessor_change)",
            )
            snapshot = dict(entry["snapshot"])
            snapshot["status"] = "stale"
            changed = {
                "type": "object_changed",
                "object_type": "MergeCandidate",
                "object_id": entry["object_id"],
                "actor": actor,
                "version_before": entry["version"],
                "version_after": entry["version"] + 1,
                "object_snapshot": snapshot,
            }
            self.store.commit_transition(
                "MergeCandidate", entry["object_id"], entry["version"], [changed], created_at=moment,
            )
            cascade.append(entry["object_id"])

        self._audit(action="execute_merge", actor=actor, outcome="accepted", at=moment,
                    candidate_id=candidate_id, merge_id=merge_id)
        return {
            "already_merged": False,
            "merge_id": merge_id,
            "merge_commit_sha": merge_commit_sha,
            "post_verify": pv,
            "disposition": decision["disposition"],
            "pv_note": decision["note"],
            "s0_alerted": decision["s0_alert"],
            "freeze_applied": decision["freeze"],
            "cascade_staled": cascade,
            "at": moment,
        }

    # ── §C-02 PV 处置矩阵 ─────────────────────────────────────────────────

    def pv_decision(self, post_verify: Mapping[str, Any]) -> dict[str, Any]:
        """Pure §C-02 PV five-combination lookup (verdict only; no side effects)."""
        if not isinstance(post_verify, Mapping):
            raise MergeControllerError("MERGE_INPUT_INVALID", "post_verify must be a mapping")
        trunk = post_verify.get("trunk_health")
        present = post_verify.get("commit_present")
        for row in PV_MATRIX:
            if row["trunk_health"] == "unknown":
                continue
            if trunk == row["trunk_health"] and present is row["commit_present"]:
                return dict(row)
        if trunk == "unknown":
            return dict(PV_MATRIX[4])
        raise MergeControllerError(
            "MERGE_INPUT_INVALID", f"post_verify combination not in the §C-02 matrix: {post_verify!r}",
        )

    # ── revert: Effect-ized compensation through the unique exit ─────────

    def request_revert(
        self,
        merge_id: str,
        *,
        actor: str = "control_plane",
        authorization: Mapping[str, Any],
        reason: str,
        at: str | None = None,
    ) -> dict[str, Any]:
        """Turn a revert into one Effect (§C-09 revert row; §C-11 state machine).

        The Effect enters ``intent`` and is dispatched/reconciled by the P6
        EffectReconciler — never by this controller. A pending revert Effect
        freezes the queue (§C-02 "revert 未决 ⇒ 全局冻结").
        """
        _validate_uuid4(merge_id, "merge_id")
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")
        try:
            _require_queue_service(actor)
        except MergeControllerError as exc:
            self._audit(action="request_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=exc.code, subcode=exc.subcode)
            raise
        # Authorization is orthogonal to the channel (§C-09): the queue
        # service holds the channel, the human grant travels as evidence.
        if not isinstance(authorization, Mapping) or not authorization.get("granted_by") \
                or not isinstance(reason, str) or not reason.strip():
            error = MergeControllerError(
                "PERM_CONDITION",
                "revert requires an authorization grant (granted_by) and a reason",
            )
            self._audit(action="request_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=error.code)
            raise error
        with closing(self._store_conn()) as connection:
            merge = self._read_object(connection, "Merge", merge_id)
        if merge is None:
            error = MergeControllerError("OBJECT_NOT_FOUND", f"Merge {merge_id} does not exist")
            self._audit(action="request_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=error.code)
            raise error
        if merge["snapshot"].get("reverted_by") is not None:
            error = MergeControllerError(
                "IDEMPOTENCY_CONFLICT", "merge already carries a revert reference",
            )
            self._audit(action="request_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=error.code)
            raise error

        idempotency_key = f"fleet.revert.{merge_id}"
        with closing(self._store_conn()) as connection:
            pending = [
                entry for entry in self._find_objects(connection, "Effect")
                if entry["snapshot"]["idempotency_key"] == idempotency_key
            ]
        if pending:
            # One revert per merge, ever: the existing Effect is the answer.
            snapshot = pending[0]["snapshot"]
            return {"effect_id": pending[0]["object_id"], "state": snapshot["state"],
                    "deduplicated": True, "merge_id": merge_id, "at": moment}

        payload = {
            "merge_id": merge_id,
            "merge_commit_sha": merge["snapshot"]["merge_commit_sha"],
            "reason": reason,
            "authorization": dict(authorization),
        }
        request_digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
        effect_id = str(uuid.uuid4())
        now_text = moment
        effect_snapshot = {
            "effect_id": effect_id,
            "idempotency_key": idempotency_key,
            "request_digest": request_digest,
            "target": {"system": "vcs", "op": "revert"},
            "idempotency_capability": "unknown",
            "state": "intent",
            "created_at": now_text,
            "updated_at": now_text,
        }
        outbox_snapshot = {
            "effect_id": effect_id,
            "idempotency_key": idempotency_key,
            "request_digest": request_digest,
            "state": "intent",
            "attempts": 0,
            "next_action_at": None,
            "payload_json": canonical_json(payload),
            "created_at": now_text,
            "updated_at": now_text,
            "target_system": "vcs",
            "target_op": "revert",
            "idempotency_capability": "unknown",
            "dispatch_started_at": None,
            "target_ref": None,
        }
        spec = {
            "type": "effect_created",
            "object_type": "Effect",
            "object_id": effect_id,
            "actor": actor,
            "version_before": None,
            "version_after": 1,
            "object_snapshot": effect_snapshot,
            "outbox_snapshot": outbox_snapshot,
        }
        try:
            self.store.commit_transition(
                "Effect", effect_id, 1, [spec], outbox_effects=[outbox_snapshot], created_at=moment,
            )
        except FleetStoreError as exc:
            self._audit(action="request_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=exc.code, subcode=exc.subcode)
            raise
        # revert 未决 ⇒ 全局冻结 (§C-02).
        self._set_state("global_freeze", "on", moment)
        self._s0_alert(kind="revert_pending", detail={"merge_id": merge_id, "effect_id": effect_id}, at=moment)
        self._audit(action="request_revert", actor=actor, outcome="accepted", at=moment,
                    merge_id=merge_id)
        return {"effect_id": effect_id, "state": "intent", "deduplicated": False,
                "merge_id": merge_id, "at": moment}

    def revert_disposition(self, effect_snapshot: Mapping[str, Any]) -> dict[str, Any]:
        """§C-02 revert 终态统一映射: Effect state → task-side consequence."""
        state = effect_snapshot.get("state") if isinstance(effect_snapshot, Mapping) else None
        for row in REVERT_STATE_MAPPING:
            if state == row["effect_state"]:
                return dict(row)
        if state in REVERT_PENDING_STATES:
            return {"effect_state": state, "semantics": "pending",
                    "task_side": "recovery_required_freeze_holds"}
        raise MergeControllerError("MERGE_INPUT_INVALID", f"unknown Effect state for revert mapping: {state!r}")

    # ── revert execution: the unique exit rides the Effect machinery ─────

    def _outbox_row(self, effect_id: str) -> dict[str, Any] | None:
        with closing(self._store_conn()) as connection:
            row = connection.execute("SELECT * FROM outbox WHERE effect_id=?", (effect_id,)).fetchone()
        if row is None:
            return None
        result = dict(row)
        with closing(self._store_conn()) as connection:
            version = connection.execute(
                "SELECT version, state_json FROM objects WHERE object_type='Effect' AND object_id=?",
                (effect_id,),
            ).fetchone()
        if version is None:
            raise MergeControllerError("OBJECT_NOT_FOUND", f"Effect object {effect_id} is missing")
        result["_version"] = int(version["version"])
        result["_effect_snapshot"] = json.loads(version["state_json"])
        return result

    def _effect_snapshots_for_state(
        self, row: dict[str, Any], state: str, at: str, *,
        target_ref: str | None | object = "__keep__",
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        effect = dict(row["_effect_snapshot"])
        effect["state"] = state
        effect["updated_at"] = at
        outbox = {key: value for key, value in row.items() if not key.startswith("_")}
        outbox["state"] = state
        outbox["updated_at"] = at
        if target_ref != "__keep__":
            outbox["target_ref"] = target_ref
            if target_ref is not None:
                effect["target_ref"] = target_ref
        return effect, outbox

    def _write_effect_operation(
        self, effect_id: str, row: dict[str, Any], at: str, *, purpose: str,
        specs: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return self.store.commit_transition(
            "Effect", effect_id, row["_version"], specs,
            idempotency_key=f"fx:{effect_id}:{purpose}:v{row['_version']}",
            request_digest=hashlib.sha256(canonical_json({
                "effect_id": effect_id, "purpose": purpose,
                "version": row["_version"], "at": at,
            }).encode("utf-8")).hexdigest(),
            created_at=at,
        )

    def dispatch_revert(
        self,
        merge_id: str,
        *,
        actor: str = "control_plane",
        at: str | None = None,
        vcs: VCSTarget | None = None,
    ) -> dict[str, Any]:
        """Execute the revert through the unique exit under Effect discipline.

        The dispatch marker (effect_dispatch_marked, state stays intent) is
        persisted BEFORE the trunk call (§C-11); the outcome is then recorded
        intent→executed with the revert commit sha as target_ref. The
        unknown capability is honored: this authorized queue-service path is
        the only first-send channel (the automated reconciler never
        first-sends an unknown-capability effect), and a second dispatch is
        refused (single revert per merge).
        """
        _validate_uuid4(merge_id, "merge_id")
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")
        try:
            _require_queue_service(actor)
        except MergeControllerError as exc:
            self._audit(action="dispatch_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=exc.code, subcode=exc.subcode)
            raise
        if vcs is None:
            error = MergeControllerError(
                "EXECUTOR_UNAVAILABLE", "trunk adapter is required to dispatch a revert",
                retryable=True, freeze=True,
            )
            self._audit(action="dispatch_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=error.code)
            raise error
        effect_id = self._revert_effect_id(merge_id)
        if effect_id is None:
            error = MergeControllerError(
                "OBJECT_NOT_FOUND", f"no revert Effect exists for merge {merge_id}",
            )
            self._audit(action="dispatch_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=error.code)
            raise error
        row = self._outbox_row(effect_id)
        if row["state"] != "intent" or row["dispatch_started_at"] is not None:
            error = MergeControllerError(
                "IDEMPOTENCY_CONFLICT",
                f"revert Effect is {row['state']!r} (dispatch_started_at set: "
                f"{row['dispatch_started_at'] is not None}); single dispatch per merge",
            )
            self._audit(action="dispatch_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=error.code)
            raise error

        with closing(self._store_conn()) as connection:
            merge = self._read_object(connection, "Merge", merge_id)
        merge_commit_sha = merge["snapshot"]["merge_commit_sha"]

        # 1. Dispatch marker BEFORE the outbound call (§C-11), state intent.
        effect_snapshot = dict(row["_effect_snapshot"])
        effect_snapshot["dispatch_started_at"] = moment
        effect_snapshot["updated_at"] = moment
        outbox_snapshot = {k: v for k, v in row.items() if not k.startswith("_")}
        outbox_snapshot["dispatch_started_at"] = moment
        outbox_snapshot["updated_at"] = moment
        mark = {
            "type": "effect_dispatch_marked",
            "object_type": "Effect",
            "object_id": effect_id,
            "actor": actor,
            "version_before": row["_version"],
            "version_after": row["_version"] + 1,
            "from_state": "intent",
            "to_state": "intent",
            "object_snapshot": effect_snapshot,
            "outbox_snapshot": outbox_snapshot,
        }
        self._write_effect_operation(effect_id, row, moment, purpose="mark", specs=[mark])

        # 2. The unique-exit trunk call.
        revert_commit_sha = _validate_sha40(vcs.revert(merge_commit_sha), "vcs.revert() result")

        # 3. Record executed with the revert commit as target_ref.
        row = self._outbox_row(effect_id)
        effect_snapshot, outbox_snapshot = self._effect_snapshots_for_state(
            row, "executed", moment, target_ref=revert_commit_sha,
        )
        outbox_snapshot["attempts"] = row["attempts"] + 1
        executed = {
            "type": "state_transition",
            "object_type": "Effect",
            "object_id": effect_id,
            "actor": actor,
            "version_before": row["_version"],
            "version_after": row["_version"] + 1,
            "from_state": "intent",
            "to_state": "executed",
            "object_snapshot": effect_snapshot,
            "outbox_snapshot": outbox_snapshot,
        }
        self._write_effect_operation(effect_id, row, moment, purpose="executed", specs=[executed])
        self._audit(action="dispatch_revert", actor=actor, outcome="accepted", at=moment,
                    merge_id=merge_id)
        return {"effect_id": effect_id, "merge_id": merge_id,
                "revert_commit_sha": revert_commit_sha, "action": "executed", "at": moment}

    def complete_revert(
        self,
        merge_id: str,
        *,
        effect_id: str,
        trunk_verification: Mapping[str, Any],
        actor: str = "control_plane",
        at: str | None = None,
    ) -> dict[str, Any]:
        """confirmed → reconciled (§C-11) once the revert commit is trunk-verified.

        This is the compensation-complete step of the §C-02 revert mapping;
        it also stamps ``Merge.reverted_by``. Only the queue service may run
        it, and only from a confirmed (target-evidenced) Effect.
        """
        _validate_uuid4(merge_id, "merge_id")
        _validate_uuid4(effect_id, "effect_id")
        moment = at or _iso(self._now_fn())
        _parse_ts(moment, "at")
        try:
            _require_queue_service(actor)
        except MergeControllerError as exc:
            self._audit(action="complete_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=exc.code, subcode=exc.subcode)
            raise
        if not isinstance(trunk_verification, Mapping) or trunk_verification.get("commit_present") is not True:
            error = MergeControllerError(
                "MERGE_INPUT_INVALID",
                "compensation completes only when the revert commit is verified present on the trunk",
            )
            self._audit(action="complete_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=error.code)
            raise error
        row = self._outbox_row(effect_id)
        if row is None or row["_effect_snapshot"]["idempotency_key"] != f"fleet.revert.{merge_id}":
            error = MergeControllerError(
                "OBJECT_NOT_FOUND", f"Effect {effect_id} is not the revert Effect of merge {merge_id}",
            )
            self._audit(action="complete_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=error.code)
            raise error
        if row["state"] != "confirmed":
            error = MergeControllerError(
                "MERGE_INPUT_INVALID",
                f"revert Effect must be confirmed before reconciliation completes (state={row['state']!r})",
            )
            self._audit(action="complete_revert", actor=actor, outcome="rejected", at=moment,
                        merge_id=merge_id, code=error.code)
            raise error
        effect_snapshot, outbox_snapshot = self._effect_snapshots_for_state(row, "reconciled", moment)
        transition = {
            "type": "state_transition",
            "object_type": "Effect",
            "object_id": effect_id,
            "actor": actor,
            "version_before": row["_version"],
            "version_after": row["_version"] + 1,
            "from_state": "confirmed",
            "to_state": "reconciled",
            "object_snapshot": effect_snapshot,
            "outbox_snapshot": outbox_snapshot,
        }
        self._write_effect_operation(effect_id, row, moment, purpose="reconciled", specs=[transition])

        with closing(self._store_conn()) as connection:
            merge = self._read_object(connection, "Merge", merge_id)
        if merge is None:
            raise MergeControllerError("OBJECT_NOT_FOUND", f"Merge {merge_id} does not exist")
        if merge["snapshot"].get("reverted_by") is None:
            snapshot = dict(merge["snapshot"])
            snapshot["reverted_by"] = effect_id
            changed = {
                "type": "object_changed",
                "object_type": "Merge",
                "object_id": merge_id,
                "actor": actor,
                "version_before": merge["version"],
                "version_after": merge["version"] + 1,
                "object_snapshot": snapshot,
            }
            self.store.commit_transition("Merge", merge_id, merge["version"], [changed], created_at=moment)
        self._audit(action="complete_revert", actor=actor, outcome="accepted", at=moment,
                    merge_id=merge_id)
        return {"merge_id": merge_id, "effect_id": effect_id, "state": "reconciled",
                "compensation": "complete", "at": moment}

    def _revert_effect_id(self, merge_id: str) -> str | None:
        with closing(self._store_conn()) as connection:
            pending = [
                entry for entry in self._find_objects(connection, "Effect")
                if entry["snapshot"]["idempotency_key"] == f"fleet.revert.{merge_id}"
            ]
        return pending[0]["object_id"] if pending else None
