from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

from .event_store import FleetStoreError, SQLiteEventStore, canonical_json

LEASE_STATES = (
    "issued", "active", "renewal_pending", "revoked", "termination_pending",
    "terminated", "evidence_quarantined", "successor_issued",
)
# A lease in any of these states holds the workspace: a second issuance is
# the N08 single-holder violation. Mid-takeover states additionally reserve
# the successor generation (only takeover step ⑤ may advance the lease).
LIVE_STATES = frozenset({"issued", "active", "renewal_pending"})
MID_TAKEOVER_STATES = frozenset({"revoked", "termination_pending", "terminated", "evidence_quarantined"})

BUNDLE_FIELDS = ("git_diff_snapshot", "untracked_files", "environment_fingerprint")

DEFAULT_HEARTBEAT_INTERVAL_S = 30
DEFAULT_TTL_S = 120

EVIDENCE_BUNDLE_DIGEST_PREFIX = "sha256:"


class LeaseManagerError(RuntimeError):
    """A fail-closed lease rejection with a stable machine-readable code.

    C-14 catalog terms are used where defined: LEASE_REVOKED and
    LEASE_UNCONFIRMED (retryable=否, escalate=否, C-08), PERM_RESOURCE (the
    v1.0.1 C-14 mapping directs the N08 second-lease denial there),
    EXECUTOR_UNAVAILABLE and STORE_UNAVAILABLE (retryable, freeze,
    fail-closed). Lease-side rejections C-14 does not catalog use stable
    module-local LEASE_* codes (the event-store slice precedent).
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
        raise LeaseManagerError("LEASE_INPUT_INVALID", f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError as exc:
        raise LeaseManagerError("LEASE_INPUT_INVALID", f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise LeaseManagerError("LEASE_INPUT_INVALID", f"{field} must include a timezone")
    return parsed


def _validate_uuid4(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise LeaseManagerError("LEASE_INPUT_INVALID", f"{field} must be a UUIDv4 string")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise LeaseManagerError("LEASE_INPUT_INVALID", f"{field} must be a UUIDv4 string") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise LeaseManagerError("LEASE_INPUT_INVALID", f"{field} must be a normalized UUIDv4 string")
    return value


def lease_object_id(workspace_id: str) -> str:
    """The Lease object identity: the workspace itself.

    The frozen P1 event store pins the Lease identity field to
    ``workspace_id`` (C-01; event_store._IDENTITY_FIELD), so a workspace has
    exactly one Lease object. The ``generation`` advances inside that object
    (monotonic, never reused — every version is in the hash-chained event
    history), which makes one-lease-per-workspace structural and keeps
    terminal generations as read-only history.
    """
    return workspace_id


class _NamespaceSupervisor(Protocol):
    """C-08 takeover steps ②–③ executor (real implementation: P4 + T4 probes).

    ``terminate`` kills the task namespace process tree; ``confirm`` answers
    whether termination is confirmable (namespace semantics). Anything but a
    clean confirm is LEASE_UNCONFIRMED (fail-closed, no new lease).
    """

    def terminate(self, workspace_id: str, generation: int) -> None: ...

    def confirm(self, workspace_id: str, generation: int) -> bool: ...


class _EvidenceCollector(Protocol):
    """C-08 takeover step ④ collector (real implementation: P4/VCS adapter).

    Returns {git_diff_snapshot, untracked_files, environment_fingerprint}.
    """

    def __call__(self, workspace_id: str, generation: int) -> dict[str, Any]: ...


class LeaseManager:
    """The §C-08 8-state lease machine over the P1 event store.

    Contract anchors:

    - 8-state machine (§C-01 Lease.state) with every transition committed
      through ``commit_transition`` (状态迁移全经 commit_transition);
    - generation 单调禁复用: the lease object carries the current generation;
      each takeover step ⑤ advances it by exactly one inside the same object
      (one atomic two-event operation), so a generation value can never
      repeat and the full 1→2→… chain is auditable in the event history;
    - 心跳默认 30s, TTL 120s; the watchdog derives consecutive missed
      intervals from expires_at (last heartbeat = expires_at - ttl): one
      missed interval demotes active→renewal_pending, two consecutive
      missed intervals (or hard TTL expiry) revoke with LEASE_REVOKED;
    - 接管五步顺序强制 (§C-08): revoke(gen++) → terminate namespace →
      confirm → evidence bundle → successor lease. Each completed step is
      exactly one lease state, so the state itself is the step ledger and
      skipping is structurally impossible; step ③ failure leaves the lease
      in termination_pending, forces the task to recovery_required and
      permanently halts automatic takeover for that generation
      (LEASE_UNCONFIRMED, 不得签发新租约).

    Lease-state interpretation registered for T1 review (§C-08 does not
    freeze an explicit lease transition table): issued→active (activate),
    active↔renewal_pending (heartbeat miss / grant), {issued, active,
    renewal_pending}→revoked (revoke), revoked→termination_pending→terminated
    (takeover ②③), terminated→evidence_quarantined (④), and step ⑤ as one
    atomic operation on the same object: evidence_quarantined→
    successor_issued (the generation-g lease is recorded as succeeded) then
    successor_issued→issued with the generation+1 snapshot (the successor).
    A revocation transition carries ``revoked_reason`` and a renewal grant
    bumps ``expires_at``: cause-coupled fields of the transition itself;
    unrelated field edits stay in object_changed (heartbeat on an active
    lease is a pure object_changed, per the P2-4 definition).

    Rejected requests change nothing and are audited (append-only auxiliary
    audit; UPDATE/DELETE aborted by trigger). Accepted actions are their own
    audit: the hash-chained event record carries actor and full snapshot.
    """

    def __init__(
        self,
        store: SQLiteEventStore,
        task_controller: Any,
        *,
        supervisor: _NamespaceSupervisor | None = None,
        evidence_collector: _EvidenceCollector | None = None,
        heartbeat_interval_s: int = DEFAULT_HEARTBEAT_INTERVAL_S,
        ttl_s: int = DEFAULT_TTL_S,
        now_fn: Callable[[], datetime] | None = None,
        aux_path: str | Path | None = None,
    ):
        if not isinstance(heartbeat_interval_s, int) or heartbeat_interval_s < 1:
            raise ValueError("heartbeat_interval_s must be a positive integer")
        if not isinstance(ttl_s, int) or ttl_s < 1:
            raise ValueError("ttl_s must be a positive integer")
        self.store = store
        self.task_controller = task_controller
        self.supervisor = supervisor
        self.evidence_collector = evidence_collector
        self.heartbeat_interval_s = heartbeat_interval_s
        self.ttl_s = ttl_s
        self._now_fn = now_fn or _utc_now
        self.aux_path = str(aux_path) if aux_path is not None else store.db_path + ".lease_aux.sqlite3"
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
        CREATE TABLE IF NOT EXISTS lease_audit(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          workspace_id TEXT NOT NULL, generation INTEGER,
          actor TEXT NOT NULL, action TEXT NOT NULL,
          outcome TEXT NOT NULL CHECK(outcome IN ('accepted','rejected')),
          code TEXT, subcode TEXT, detail_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS lease_audit_append_only_update
          BEFORE UPDATE ON lease_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS lease_audit_append_only_delete
          BEFORE DELETE ON lease_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TABLE IF NOT EXISTS evidence_bundles(
          workspace_id TEXT NOT NULL, generation INTEGER NOT NULL,
          digest TEXT NOT NULL, content_json TEXT NOT NULL, created_at TEXT NOT NULL,
          PRIMARY KEY(workspace_id, generation));
        """
        with closing(self._aux()) as connection:
            connection.executescript(ddl)

    def _reject(self, action: str, workspace_id: str, generation: int | None, at: str, exc: Exception) -> None:
        """Audit one rejection (N08 两次判定入审计). Fail-closed on audit failure."""
        code = getattr(exc, "code", type(exc).__name__)
        subcode = getattr(exc, "subcode", None)
        try:
            with closing(self._aux()) as connection:
                connection.execute(
                    "INSERT INTO lease_audit(at,workspace_id,generation,actor,action,outcome,code,subcode,detail_json) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (at, workspace_id, generation, "control_plane", action, "rejected",
                     code, subcode, canonical_json({"message": str(exc)})),
                )
        except sqlite3.Error as audit_exc:
            raise LeaseManagerError(
                "STORE_UNAVAILABLE", "Lease audit append failed; the result is discarded (fail-closed)",
                retryable=True, freeze=True,
            ) from audit_exc

    # ── reads ────────────────────────────────────────────────────────────

    def _workspace(self, connection: sqlite3.Connection, workspace_id: str) -> dict[str, Any]:
        row = connection.execute(
            "SELECT version, state_json FROM objects WHERE object_type='Workspace' AND object_id=?",
            (workspace_id,),
        ).fetchone()
        if row is None:
            raise LeaseManagerError("PERM_RESOURCE", "Workspace does not exist", subcode="WORKSPACE_MISSING")
        return {"version": int(row["version"]), "snapshot": json.loads(row["state_json"])}

    def _current_lease(self, connection: sqlite3.Connection, workspace_id: str) -> dict[str, Any] | None:
        row = connection.execute(
            "SELECT object_id, version, state_json FROM objects WHERE object_type='Lease' AND object_id=?",
            (workspace_id,),
        ).fetchone()
        if row is None:
            return None
        return {"object_id": row["object_id"], "version": int(row["version"]),
                "snapshot": json.loads(row["state_json"])}

    def current_lease(self, workspace_id: str) -> dict[str, Any] | None:
        _validate_uuid4(workspace_id, "workspace_id")
        with closing(self._store_conn()) as connection:
            return self._current_lease(connection, workspace_id)

    def _require_workspace_writable(self, connection: sqlite3.Connection, workspace_id: str) -> None:
        workspace = self._workspace(connection, workspace_id)
        if workspace["snapshot"]["freeze_status"] != "none":
            # C-08: 冻结(freeze_status=quarantined)后拒一切写.
            raise LeaseManagerError(
                "PERM_RESOURCE", "workspace is frozen; 拒一切写", subcode="WORKSPACE_QUARANTINED",
            )

    # ── issue / activate ─────────────────────────────────────────────────

    def issue(
        self,
        workspace_id: str,
        session_id: str,
        *,
        at: str | None = None,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        """Create the (only) lease of a fresh workspace, generation 1.

        Single-holder (N08): an existing lease object — live or mid-takeover
        — denies issuance with PERM_RESOURCE; generation advances only
        through the takeover five steps.
        """
        moment = at or _iso(self._now_fn())
        try:
            return self._issue(workspace_id, session_id, at=moment, trace_id=trace_id)
        except LeaseManagerError as exc:
            self._reject("issue", workspace_id, None, moment, exc)
            raise

    def _issue(self, workspace_id: str, session_id: str, *, at: str, trace_id: str | None) -> dict[str, Any]:
        _validate_uuid4(workspace_id, "workspace_id")
        _validate_uuid4(session_id, "session_id")
        moment_dt = _parse_ts(at, "at")
        connection = self._store_conn()
        try:
            self._require_workspace_writable(connection, workspace_id)
            existing = self._current_lease(connection, workspace_id)
        finally:
            connection.close()
        if existing is not None:
            state = existing["snapshot"]["state"]
            if state in LIVE_STATES:
                raise LeaseManagerError(
                    "PERM_RESOURCE",
                    "workspace already has a live lease (单持租者, N08)",
                    subcode="LEASE_ALREADY_HELD",
                )
            raise LeaseManagerError(
                "PERM_RESOURCE",
                "takeover owns this lease; only the takeover five steps may advance it",
                subcode="LEASE_TAKEOVER_IN_PROGRESS",
            )
        snapshot = {
            "workspace_id": workspace_id,
            "generation": 1,
            "holder_session_id": session_id,
            "issued_at": at,
            "expires_at": _iso(moment_dt + timedelta(seconds=self.ttl_s)),
            "heartbeat_interval_s": self.heartbeat_interval_s,
            "state": "issued",
        }
        spec = {
            "type": "object_created",
            "object_type": "Lease",
            "object_id": lease_object_id(workspace_id),
            "actor": "control_plane",
            "version_before": None,
            "version_after": 1,
            "object_snapshot": snapshot,
        }
        try:
            self.store.commit_transition("Lease", spec["object_id"], 1, [spec], trace_id=trace_id, created_at=at)
        except FleetStoreError as exc:
            # A concurrent issuer created the lease first: the structural
            # single-holder denial (N08 RA leg).
            if exc.code in ("OBJECT_ALREADY_EXISTS", "VERSION_CONFLICT"):
                raise LeaseManagerError(
                    "PERM_RESOURCE",
                    "lease issuance lost a concurrent issuance for this workspace",
                    subcode="LEASE_ALREADY_HELD",
                ) from exc
            raise
        return {"workspace_id": workspace_id, "generation": 1, "state": "issued",
                "holder_session_id": session_id, "expires_at": snapshot["expires_at"]}

    def activate(self, workspace_id: str, session_id: str, *, at: str | None = None) -> dict[str, Any]:
        """issued→active: the dispatched session takes the lease (§C-02 R03)."""
        moment = at or _iso(self._now_fn())
        try:
            _parse_ts(moment, "at")
            _validate_uuid4(workspace_id, "workspace_id")
            _validate_uuid4(session_id, "session_id")
            connection = self._store_conn()
            try:
                self._require_workspace_writable(connection, workspace_id)
                lease = self._current_lease(connection, workspace_id)
            finally:
                connection.close()
            if lease is None:
                raise LeaseManagerError("LEASE_STATE_INVALID", "no lease exists for this workspace")
            if lease["snapshot"]["holder_session_id"] != session_id:
                raise LeaseManagerError("PERM_RESOURCE", "activate holder is not the lease holder")
            if lease["snapshot"]["state"] != "issued":
                raise LeaseManagerError(
                    "LEASE_STATE_INVALID",
                    f"activate requires state issued, not {lease['snapshot']['state']}",
                )
            return self._commit_lease_transition(lease, "issued", "active", None, moment)
        except LeaseManagerError as exc:
            self._reject("activate", workspace_id, None, moment, exc)
            raise

    # ── heartbeat ────────────────────────────────────────────────────────

    def heartbeat(self, workspace_id: str, session_id: str, *, at: str | None = None) -> dict[str, Any]:
        """Holder heartbeat: renew expires_at (TTL) from the current moment.

        - active: pure field renewal → one object_changed event (P2-4: a
          non-state field change is not a state transition);
        - renewal_pending: the missed heartbeat arrived — grant the renewal
          (renewal_pending→active) and renew expires_at;
        - revoked: LEASE_REVOKED; issued: LEASE_STATE_INVALID (never
          activated).
        """
        moment = at or _iso(self._now_fn())
        generation: int | None = None
        try:
            moment_dt = _parse_ts(moment, "at")
            _validate_uuid4(workspace_id, "workspace_id")
            _validate_uuid4(session_id, "session_id")
            connection = self._store_conn()
            try:
                self._require_workspace_writable(connection, workspace_id)
                lease = self._current_lease(connection, workspace_id)
            finally:
                connection.close()
            if lease is None:
                raise LeaseManagerError("LEASE_STATE_INVALID", "no lease exists for this workspace")
            generation = lease["snapshot"]["generation"]
            if lease["snapshot"]["holder_session_id"] != session_id:
                raise LeaseManagerError("PERM_RESOURCE", "heartbeat holder is not the lease holder")
            state = lease["snapshot"]["state"]
            if state == "revoked":
                raise LeaseManagerError("LEASE_REVOKED", "lease is revoked")
            if state not in ("active", "renewal_pending"):
                raise LeaseManagerError("LEASE_STATE_INVALID", f"heartbeat requires an active lease, not {state}")
        except LeaseManagerError as exc:
            self._reject("heartbeat", workspace_id, generation, moment, exc)
            raise
        renewed_expires = _iso(moment_dt + timedelta(seconds=self.ttl_s))
        if state == "active":
            new_snapshot = dict(lease["snapshot"])
            new_snapshot["expires_at"] = renewed_expires
            spec = {
                "type": "object_changed",
                "object_type": "Lease",
                "object_id": lease["object_id"],
                "actor": "control_plane",
                "version_before": lease["version"],
                "version_after": lease["version"] + 1,
                "object_snapshot": new_snapshot,
            }
            self.store.commit_transition("Lease", lease["object_id"], lease["version"], [spec], created_at=moment)
            return {"workspace_id": workspace_id, "generation": generation,
                    "state": "active", "expires_at": renewed_expires}
        new_snapshot = dict(lease["snapshot"])
        new_snapshot["state"] = "active"
        new_snapshot["expires_at"] = renewed_expires
        return self._commit_lease_transition(lease, "renewal_pending", "active", new_snapshot, moment)

    def _commit_lease_transition(
        self,
        lease: dict[str, Any],
        from_state: str,
        to_state: str,
        new_snapshot: dict[str, Any] | None,
        moment: str,
    ) -> dict[str, Any]:
        snapshot = new_snapshot if new_snapshot is not None else dict(lease["snapshot"])
        snapshot["state"] = to_state
        spec = {
            "type": "state_transition",
            "object_type": "Lease",
            "object_id": lease["object_id"],
            "actor": "control_plane",
            "version_before": lease["version"],
            "version_after": lease["version"] + 1,
            "from_state": from_state,
            "to_state": to_state,
            "object_snapshot": snapshot,
        }
        try:
            self.store.commit_transition("Lease", lease["object_id"], lease["version"], [spec], created_at=moment)
        except FleetStoreError as exc:
            if exc.code == "VERSION_CONFLICT":
                raise LeaseManagerError(
                    "VERSION_CONFLICT", "lease changed concurrently; re-read and retry",
                ) from exc
            raise
        return {"workspace_id": snapshot["workspace_id"], "generation": snapshot["generation"],
                "state": to_state, "expires_at": snapshot.get("expires_at")}

    # ── revoke / watchdog ────────────────────────────────────────────────

    def revoke(self, workspace_id: str, *, reason: str, at: str | None = None) -> dict[str, Any]:
        """Explicit revocation (takeover step ①, operator, watchdog path).

        C-08 step ① 吊销旧租约(generation++): the successor generation is
        implicitly reserved because mid-takeover states block every other
        lease mutation path.
        """
        moment = at or _iso(self._now_fn())
        generation: int | None = None
        try:
            _parse_ts(moment, "at")
            _validate_uuid4(workspace_id, "workspace_id")
            if not isinstance(reason, str) or not reason.strip():
                raise LeaseManagerError("LEASE_INPUT_INVALID", "revocation requires a reason")
            connection = self._store_conn()
            try:
                self._require_workspace_writable(connection, workspace_id)
                lease = self._current_lease(connection, workspace_id)
            finally:
                connection.close()
            if lease is None:
                raise LeaseManagerError("LEASE_STATE_INVALID", "no lease exists for this workspace")
            generation = lease["snapshot"]["generation"]
            state = lease["snapshot"]["state"]
            if state not in ("issued", "active", "renewal_pending"):
                raise LeaseManagerError("LEASE_STATE_INVALID", f"cannot revoke a lease in state {state}")
        except LeaseManagerError as exc:
            self._reject("revoke", workspace_id, generation, moment, exc)
            raise
        new_snapshot = dict(lease["snapshot"])
        new_snapshot["state"] = "revoked"
        new_snapshot["revoked_reason"] = reason
        result = self._commit_lease_transition(lease, state, "revoked", new_snapshot, moment)
        return {**result, "revoked_reason": reason}

    def watchdog(self, *, at: str | None = None) -> list[dict[str, Any]]:
        """Heartbeat enforcement: 连续 2 次缺失 → revoked (LEASE_REVOKED).

        last heartbeat = expires_at - ttl; missed intervals = elapsed //
        heartbeat_interval. One missed interval demotes active→
        renewal_pending; two consecutive missed intervals (or hard TTL
        expiry) revoke.
        """
        now_dt = _parse_ts(at, "at") if at is not None else self._now_fn()
        now = _iso(now_dt)
        actions: list[dict[str, Any]] = []
        with closing(self._store_conn()) as connection:
            rows = connection.execute(
                "SELECT state_json FROM objects WHERE object_type='Lease' "
                "AND json_extract(state_json,'$.state') IN ('active','renewal_pending')"
            ).fetchall()
            leases = [{"snapshot": json.loads(row["state_json"])} for row in rows]
        for lease in leases:
            snap = lease["snapshot"]
            expires = _parse_ts(snap["expires_at"], "expires_at")
            last_hb = expires - timedelta(seconds=self.ttl_s)
            missed = int((now_dt - last_hb).total_seconds() // self.heartbeat_interval_s)
            try:
                if now_dt >= expires:
                    result = self.revoke(snap["workspace_id"], reason="ttl_expired", at=now)
                    actions.append({**result, "watchdog": "ttl_expired"})
                elif missed >= 2:
                    result = self.revoke(snap["workspace_id"], reason="heartbeat_missed_2", at=now)
                    actions.append({**result, "watchdog": "heartbeat_missed_2"})
                elif missed >= 1 and snap["state"] == "active":
                    current = self.current_lease(snap["workspace_id"])
                    if current is not None and current["snapshot"]["state"] == "active" \
                            and current["snapshot"]["generation"] == snap["generation"]:
                        result = self._commit_lease_transition(
                            current, "active", "renewal_pending", None, now,
                        )
                        actions.append({**result, "watchdog": "heartbeat_missed_1"})
            except LeaseManagerError as exc:
                if exc.code in ("VERSION_CONFLICT", "LEASE_STATE_INVALID"):
                    # The holder renewed concurrently or the state moved;
                    # re-evaluated on the next pass.
                    continue
                raise
        return actions

    # ── takeover (C-08 five steps, order-forced) ─────────────────────────

    def takeover(
        self,
        task_id: str,
        workspace_id: str,
        *,
        successor_session_id: str,
        supervisor: _NamespaceSupervisor | None = None,
        evidence_collector: _EvidenceCollector | None = None,
        at: str | None = None,
    ) -> dict[str, Any]:
        """Run the C-08 takeover five steps, strictly in order, no skipping.

        The lease state is the step ledger: ① active/issued/renewal_pending
        → revoked, ② revoked → termination_pending (after the supervisor
        actually terminated the namespace), ③ termination_pending →
        terminated on confirmation (failure: LEASE_UNCONFIRMED, the task is
        forced to recovery_required and automatic takeover is permanently
        halted for this generation), ④ terminated → evidence_quarantined
        with the isolated read-only evidence bundle {git diff 快照, untracked
        清单, 环境指纹}, ⑤ one atomic operation: the generation-g lease is
        recorded successor_issued and the same object continues as the
        generation-(g+1) lease issued to the successor session. Resuming a
        partially completed takeover continues from the recorded state, so
        steps already done are never re-run and remaining steps cannot be
        skipped.
        """
        moment = at or _iso(self._now_fn())
        try:
            return self._takeover(
                task_id, workspace_id,
                successor_session_id=successor_session_id,
                supervisor=supervisor, evidence_collector=evidence_collector,
                moment=moment,
            )
        except LeaseManagerError as exc:
            self._reject("takeover", workspace_id, None, moment, exc)
            raise

    def _takeover(
        self,
        task_id: str,
        workspace_id: str,
        *,
        successor_session_id: str,
        supervisor: _NamespaceSupervisor | None,
        evidence_collector: _EvidenceCollector | None,
        moment: str,
    ) -> dict[str, Any]:
        _parse_ts(moment, "at")
        _validate_uuid4(task_id, "task_id")
        _validate_uuid4(workspace_id, "workspace_id")
        _validate_uuid4(successor_session_id, "successor_session_id")
        supervisor = supervisor or self.supervisor
        evidence_collector = evidence_collector or self.evidence_collector
        steps: list[dict[str, Any]] = []
        connection = self._store_conn()
        try:
            self._require_workspace_writable(connection, workspace_id)
            lease = self._current_lease(connection, workspace_id)
        finally:
            connection.close()
        if lease is None:
            raise LeaseManagerError("LEASE_TAKEOVER_INVALID", "no lease to take over")
        generation = lease["snapshot"]["generation"]
        if lease["snapshot"]["state"] == "successor_issued":
            raise LeaseManagerError("LEASE_TAKEOVER_INVALID", "takeover already completed")
        if self._takeover_halted(workspace_id, generation):
            # C-08 step ③: 无法确认 → 冻结升人,不得签发新租约. A prior
            # unconfirmed termination permanently halts automatic takeover
            # for this generation; only human disposal (recovery flow) may
            # proceed.
            raise LeaseManagerError(
                "LEASE_UNCONFIRMED",
                "prior unconfirmed termination; takeover stays halted for human disposal",
                subcode="TAKEOVER_HALTED",
            )

        # ① 吊销旧租约(generation++)
        if lease["snapshot"]["state"] in ("issued", "active", "renewal_pending"):
            result = self.revoke(workspace_id, reason="takeover_step_1_revoke", at=moment)
            steps.append({"step": 1, "action": "revoke", **result})
            lease = self.current_lease(workspace_id)
            if lease is None or lease["snapshot"]["state"] != "revoked":
                raise LeaseManagerError("LEASE_TAKEOVER_INVALID", "step ① did not land on revoked")

        # ② 终止 namespace — the supervisor call happens BEFORE the state
        # move so a failed termination leaves the lease revoked (resumable),
        # never pseudo-confirmed.
        if lease["snapshot"]["state"] == "revoked":
            if supervisor is None:
                raise LeaseManagerError(
                    "EXECUTOR_UNAVAILABLE", "no namespace supervisor configured",
                    retryable=True, freeze=True,
                )
            try:
                supervisor.terminate(workspace_id, generation)
            except Exception as exc:
                raise LeaseManagerError(
                    "EXECUTOR_UNAVAILABLE", f"namespace termination failed: {exc}",
                    retryable=True, freeze=True,
                ) from exc
            result = self._step_transition(lease, "revoked", "termination_pending", moment)
            steps.append({"step": 2, "action": "terminate_namespace", **result})
            lease = self.current_lease(workspace_id)

        # ③ 确认终止 — cannot confirm → LEASE_UNCONFIRMED, task frozen to
        # recovery_required, takeover halted (no new lease, C-08).
        if lease is not None and lease["snapshot"]["state"] == "termination_pending":
            if supervisor is None:
                raise LeaseManagerError(
                    "EXECUTOR_UNAVAILABLE", "no namespace supervisor configured",
                    retryable=True, freeze=True,
                )
            confirm_note: str | None = None
            try:
                confirmed = supervisor.confirm(workspace_id, generation)
            except Exception as exc:
                confirmed = False
                confirm_note = f"confirm raised: {exc}"
            if not confirmed:
                self._record_takeover_halt(workspace_id, generation, moment)
                task_error = self._force_task_recovery(task_id, workspace_id, generation, moment)
                error = LeaseManagerError(
                    "LEASE_UNCONFIRMED",
                    "namespace termination could not be confirmed; task frozen, takeover halted",
                    subcode="TERMINATION_UNCONFIRMED",
                )
                error.task_transition_error = task_error
                error.confirm_note = confirm_note
                raise error
            result = self._step_transition(lease, "termination_pending", "terminated", moment)
            steps.append({"step": 3, "action": "confirm_termination", **result})
            lease = self.current_lease(workspace_id)

        # ④ 未提交变更隔离保存为只读证据束.
        if lease is not None and lease["snapshot"]["state"] == "terminated":
            if evidence_collector is None:
                raise LeaseManagerError(
                    "EXECUTOR_UNAVAILABLE", "no evidence collector configured",
                    retryable=True, freeze=True,
                )
            try:
                bundle = evidence_collector(workspace_id, generation)
            except Exception as exc:
                raise LeaseManagerError(
                    "EXECUTOR_UNAVAILABLE", f"evidence collection failed: {exc}",
                    retryable=True, freeze=True,
                ) from exc
            digest = self._store_evidence_bundle(workspace_id, generation, bundle, moment)
            result = self._step_transition(lease, "terminated", "evidence_quarantined", moment)
            steps.append({"step": 4, "action": "evidence_bundle", "bundle_digest": digest, **result})
            lease = self.current_lease(workspace_id)

        # ⑤ 签发新租约(+新 worktree,同 base_commit——worktree 物体属 P4
        # WorkspaceManager;本包完成租约侧并保留前任分支与证据束只读引用).
        if lease is not None and lease["snapshot"]["state"] == "evidence_quarantined":
            prior = self._evidence_bundle(workspace_id, generation)
            if prior is None:
                raise LeaseManagerError(
                    "LEASE_TAKEOVER_INVALID",
                    "step ④ evidence bundle is missing; step ⑤ refused (不可跳步)",
                )
            result = self._issue_successor_atomic(
                lease, generation, successor_session_id, moment,
            )
            steps.append({
                "step": 5, "action": "issue_successor",
                "predecessor_generation": generation,
                "successor_generation": generation + 1,
                "bundle_digest": prior["digest"],
                "state": result["state"],
            })
            lease = self.current_lease(workspace_id)

        if lease is None or lease["snapshot"]["state"] != "issued" \
                or lease["snapshot"]["generation"] != generation + 1:
            raise LeaseManagerError(
                "LEASE_TAKEOVER_INVALID",
                f"takeover halted at lease state "
                f"{lease['snapshot']['state'] if lease else None}",
            )
        return {
            "workspace_id": workspace_id,
            "predecessor_generation": generation,
            "successor_generation": generation + 1,
            "steps": steps,
        }

    def _step_transition(self, lease: dict[str, Any], from_state: str, to_state: str, moment: str) -> dict[str, Any]:
        result = self._commit_lease_transition(lease, from_state, to_state, None, moment)
        return {"generation": result["generation"], "state": result["state"]}

    def _record_takeover_halt(self, workspace_id: str, generation: int, moment: str) -> None:
        """Persist the C-08 step ③ halt marker (blocks all future successors)."""
        try:
            with closing(self._aux()) as connection:
                connection.execute(
                    "INSERT INTO lease_audit(at,workspace_id,generation,actor,action,outcome,code,subcode,detail_json) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (moment, workspace_id, generation, "control_plane", "takeover_halted", "rejected",
                     "LEASE_UNCONFIRMED", "TERMINATION_UNCONFIRMED",
                     canonical_json({"halted": True, "note": "不得签发新租约 (C-08)"})),
                )
        except sqlite3.Error as exc:
            raise LeaseManagerError(
                "STORE_UNAVAILABLE", "takeover halt marker could not be recorded (fail-closed)",
                retryable=True, freeze=True,
            ) from exc

    def _takeover_halted(self, workspace_id: str, generation: int) -> bool:
        with closing(self._aux()) as connection:
            row = connection.execute(
                "SELECT 1 FROM lease_audit WHERE workspace_id=? AND generation=? "
                "AND action='takeover_halted' LIMIT 1",
                (workspace_id, generation),
            ).fetchone()
        return row is not None

    def _force_task_recovery(self, task_id: str, workspace_id: str, generation: int, moment: str) -> str | None:
        """C-08 step ③ failure branch: task → recovery_required (freeze & escalate).

        Returns None on success, else the task-side error text (audited and
        attached to the raised LEASE_UNCONFIRMED; the lease-side outcome
        stands regardless).
        """
        try:
            current = self.task_controller.current_state(task_id)
            self.task_controller.transition(
                task_id,
                current["version"],
                from_state=current["state"],
                to_state="recovery_required",
                actor="control_plane",
                evidence={
                    "event_record": {
                        "reason": "lease_unconfirmed",
                        "detail": "takeover step ③ could not confirm namespace termination (C-08)",
                    },
                },
                at=moment,
            )
            return None
        except Exception as exc:
            error_text = f"{type(exc).__name__}: {exc}"
            try:
                with closing(self._aux()) as connection:
                    connection.execute(
                        "INSERT INTO lease_audit(at,workspace_id,generation,actor,action,outcome,code,subcode,detail_json) "
                        "VALUES(?,?,?,?,?,?,?,?,?)",
                        (moment, workspace_id, generation, "control_plane", "force_task_recovery", "rejected",
                         "TASK_RECOVERY_FORCED_FAILED", None, canonical_json({"error": error_text})),
                    )
            except sqlite3.Error:
                pass
            return error_text

    def _issue_successor_atomic(
        self,
        lease: dict[str, Any],
        predecessor_generation: int,
        successor_session_id: str,
        moment: str,
    ) -> dict[str, Any]:
        """Step ⑤ in ONE commit_transition on the single lease object.

        The generation-g lease is recorded successor_issued and the same
        object continues as the generation-(g+1) lease issued to the
        successor session. Atomicity matters: split commits would let a
        crash leave a succeeded lease with no successor (or double-issue on
        resume).
        """
        moment_dt = _parse_ts(moment, "at")
        succeeded = dict(lease["snapshot"])
        succeeded["state"] = "successor_issued"
        successor = dict(lease["snapshot"])
        successor.update({
            "generation": predecessor_generation + 1,
            "holder_session_id": successor_session_id,
            "issued_at": moment,
            "expires_at": _iso(moment_dt + timedelta(seconds=self.ttl_s)),
            "state": "issued",
        })
        successor.pop("revoked_reason", None)
        specs = [
            {
                "type": "state_transition",
                "object_type": "Lease",
                "object_id": lease["object_id"],
                "actor": "control_plane",
                "version_before": lease["version"],
                "version_after": lease["version"] + 1,
                "from_state": "evidence_quarantined",
                "to_state": "successor_issued",
                "object_snapshot": succeeded,
            },
            {
                "type": "state_transition",
                "object_type": "Lease",
                "object_id": lease["object_id"],
                "actor": "control_plane",
                "version_before": lease["version"] + 1,
                "version_after": lease["version"] + 2,
                "from_state": "successor_issued",
                "to_state": "issued",
                "object_snapshot": successor,
            },
        ]
        try:
            self.store.commit_transition(
                "Lease", lease["object_id"], lease["version"], specs,
                created_at=moment,
            )
        except FleetStoreError as exc:
            if exc.code == "VERSION_CONFLICT":
                raise LeaseManagerError(
                    "VERSION_CONFLICT", "lease changed concurrently during successor issuance",
                ) from exc
            raise
        return {"state": "issued", "holder_session_id": successor_session_id}

    # ── evidence bundles (C-08 step ④) ───────────────────────────────────

    def _validate_bundle(self, bundle: Any) -> dict[str, Any]:
        if not isinstance(bundle, Mapping) or set(bundle) != set(BUNDLE_FIELDS):
            raise LeaseManagerError(
                "LEASE_INPUT_INVALID",
                f"evidence bundle must have exactly {sorted(BUNDLE_FIELDS)}",
            )
        diff = bundle["git_diff_snapshot"]
        untracked = bundle["untracked_files"]
        fingerprint = bundle["environment_fingerprint"]
        if not isinstance(diff, str):
            raise LeaseManagerError("LEASE_INPUT_INVALID", "git_diff_snapshot must be a string")
        if not isinstance(untracked, list) or not all(isinstance(item, str) for item in untracked):
            raise LeaseManagerError("LEASE_INPUT_INVALID", "untracked_files must be a string list")
        if not isinstance(fingerprint, str) or not fingerprint.strip():
            raise LeaseManagerError("LEASE_INPUT_INVALID", "environment_fingerprint must be a non-empty string")
        return dict(bundle)

    def _store_evidence_bundle(self, workspace_id: str, generation: int, bundle: Any, moment: str) -> str:
        validated = self._validate_bundle(bundle)
        digest = EVIDENCE_BUNDLE_DIGEST_PREFIX + hashlib.sha256(
            canonical_json(validated).encode("utf-8")
        ).hexdigest()
        try:
            with closing(self._aux()) as connection:
                connection.execute(
                    "INSERT INTO evidence_bundles(workspace_id,generation,digest,content_json,created_at) "
                    "VALUES(?,?,?,?,?)",
                    (workspace_id, generation, digest, canonical_json(validated), moment),
                )
        except sqlite3.IntegrityError:
            prior = self._evidence_bundle(workspace_id, generation)
            if prior is not None and prior["digest"] == digest:
                return digest
            raise LeaseManagerError(
                "LEASE_EVIDENCE_CONFLICT",
                "re-collected evidence bundle differs from the stored one",
            )
        except sqlite3.Error as exc:
            raise LeaseManagerError(
                "STORE_UNAVAILABLE", "evidence bundle storage failed",
                retryable=True, freeze=True,
            ) from exc
        return digest

    def _evidence_bundle(self, workspace_id: str, generation: int) -> dict[str, Any] | None:
        with closing(self._aux()) as connection:
            row = connection.execute(
                "SELECT digest, content_json, created_at FROM evidence_bundles "
                "WHERE workspace_id=? AND generation=?",
                (workspace_id, generation),
            ).fetchone()
        if row is None:
            return None
        return {"digest": row["digest"], "content": json.loads(row["content_json"]), "created_at": row["created_at"]}

    def evidence_bundle(self, workspace_id: str, generation: int) -> dict[str, Any] | None:
        """Read back a stored takeover evidence bundle (read-only, 试点期永久保留)."""
        return self._evidence_bundle(workspace_id, int(generation))

    # ── audit read channel ───────────────────────────────────────────────

    def audit_entries(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        query = (
            "SELECT seq,at,workspace_id,generation,actor,action,outcome,code,subcode,detail_json "
            "FROM lease_audit ORDER BY seq"
        )
        params: tuple = ()
        if limit is not None:
            query += " LIMIT ?"
            params = (int(limit),)
        with closing(self._aux()) as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]
