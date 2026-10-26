from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .event_store import canonical_json

POLICY_VERSION = "fleet.policy.v1.0.1"
SUBJECTS = ("worker", "lead", "judge", "platform_service", "human", "breakglass")
ALIAS_SUBJECTS = {"control_plane": "platform_service"}
RESOURCES = (
    "worktree", "trunk", "network", "credential", "budget", "task_state",
    "merge_approval", "policy_admin", "audit", "anchor", "data_downgrade",
)
REJECT_CODES = ("PERM_ROLE", "PERM_RESOURCE", "PERM_ENV", "PERM_EXPIRED", "PERM_CONDITION")
UNAVAILABLE_CODES = ("STORE_UNAVAILABLE", "POLICY_UNAVAILABLE")
LANES = ("normal", "fastlane")
MAX_BG_WINDOW = timedelta(hours=4)

_BOOL_FLAGS = {
    "own_worktree", "job_authorized", "squad_member", "freeze_policy_allows",
    "data_responsibility_role", "self_approval", "modifies_own_permissions",
    "relaxes_acceptance",
}
_STR_FLAGS = {"purpose", "egress_target", "phase"}
_NUMBER_FLAGS = {"budget_delta_pct"}
_KNOWN_CONTEXT_FLAGS = _BOOL_FLAGS | _STR_FLAGS | _NUMBER_FLAGS | {"lane", "bg"}
# Flags an explicit rule may require; scope qualifiers of the canonical
# matrix cannot be written as rules (stricter-side conflict rule, §C-03).
_CONDITION_FLAGS = {
    "own_worktree", "job_authorized", "squad_member",
    "freeze_policy_allows", "data_responsibility_role",
}

# Canonical permission matrix, transcribed from the architecture doc §2.2
# (authoritative per §C-03). Cell values: "allow", "deny" (covers both ✗ and
# —), or a scope-condition kind. Absent (subject, resource, operation) cells
# deny. FastLane is a human-lane attribute (§4.6: same queue, same
# predicates, no exemption), not a matrix column of its own.
_MATRIX: dict[tuple[str, str, str], str] = {}


def _set_cell(subjects: tuple[str, ...], resource: str, operation: str, cell: str) -> None:
    for subject in subjects:
        _MATRIX[(subject, resource, operation)] = cell


_AGENTS = ("worker", "lead", "judge", "platform_service")
_HUMAN_READERS = ("human", "breakglass")

# §2.2 写自己 worktree: W✓ L— J— P— H✓ F✓ B✓ (own-worktree scope)
_set_cell(("worker", "human", "breakglass"), "worktree", "write", "own_worktree")
_set_cell(("lead", "judge", "platform_service"), "worktree", "write", "deny")
# §2.2 写主干: W✗ L✗ J✗ P 仅合并队列 H✗ F✗ B✓ 仅 §4.6 条件
_set_cell(("worker", "lead", "judge", "human"), "trunk", "write", "deny")
_set_cell(("platform_service",), "trunk", "write", "merge_queue")
_set_cell(("breakglass",), "trunk", "write", "allow")
# §2.2 网络出口: W 代理白名单 L 白名单 J 模型API P 按job H✓ F✓ B✓
_set_cell(("worker", "lead"), "network", "egress", "proxy_allowlist")
_set_cell(("judge",), "network", "egress", "model_api")
_set_cell(("platform_service",), "network", "egress", "per_job")
_set_cell(("human", "breakglass"), "network", "egress", "allow")
# §2.2 凭证: W✗(经Broker) L✗ J✗ P 按job H✓ F✓ B✓
_set_cell(("worker", "lead", "judge"), "credential", "access_direct", "deny")
_set_cell(("platform_service",), "credential", "access_direct", "per_job")
_set_cell(("human", "breakglass"), "credential", "access_direct", "allow")
# §2.2 预算调整: W 申请 L Squad±20% J✗ P✗ H✓ F✓ B✓
_set_cell(("worker", "judge", "platform_service"), "budget", "adjust", "deny")
_set_cell(("lead",), "budget", "adjust", "budget_squad")
_set_cell(("human", "breakglass"), "budget", "adjust", "allow")
_set_cell(("worker",), "budget", "request_adjustment", "allow")
_set_cell(("lead", "judge", "platform_service", "human", "breakglass"),
          "budget", "request_adjustment", "deny")
# §2.2 状态迁移: W 提交请求 L Squad内排序 J 提交评审结论 P 按冻结策略 H✓ F✓ B✓
_set_cell(("worker",), "task_state", "transition", "deny")
_set_cell(("worker",), "task_state", "submit_transition_request", "allow")
_set_cell(("lead",), "task_state", "transition", "deny")
_set_cell(("lead",), "task_state", "reorder_squad_queue", "squad_reorder")
_set_cell(("judge",), "task_state", "transition", "deny")
_set_cell(("judge",), "task_state", "submit_review_conclusion", "allow")
_set_cell(("platform_service",), "task_state", "transition", "freeze_policy")
_set_cell(("human", "breakglass"), "task_state", "transition", "allow")
# §2.2 合并批准: W✗ L 建议 J 建议 P 执行冻结策略 H✓ F✓(加急) B 禁自审
_set_cell(("worker", "lead", "judge", "platform_service"),
          "merge_approval", "approve", "deny")
_set_cell(("lead", "judge"), "merge_approval", "suggest", "allow")
_set_cell(("platform_service",), "merge_approval", "execute_frozen_policy", "freeze_policy")
_set_cell(("human", "breakglass"), "merge_approval", "approve", "allow")
# §2.2 数据降级批准(§2.4): 全体智能体✗;human 各档仅数据责任角色(C-03:
# 无该角色的部署环境一律 PERM_ROLE)
_set_cell(_AGENTS, "data_downgrade", "approve", "deny")
_set_cell(("human", "breakglass"), "data_downgrade", "approve", "data_role")
# §2.2 改角色卡/闸门/权限/供应商矩阵: W✗ L 仅PR J✗ P✗ H✓(人审合并) F✓ B 事后核验时
_set_cell(("worker", "judge", "platform_service"), "policy_admin", "modify", "deny")
_set_cell(("worker", "judge", "platform_service"), "policy_admin", "modify_via_pr", "deny")
_set_cell(("lead",), "policy_admin", "modify", "deny")
_set_cell(("lead",), "policy_admin", "modify_via_pr", "allow")
_set_cell(("human",), "policy_admin", "modify", "allow")
_set_cell(("human",), "policy_admin", "modify_via_pr", "allow")
_set_cell(("breakglass",), "policy_admin", "modify", "posthoc")
_set_cell(("breakglass",), "policy_admin", "modify_via_pr", "posthoc")
# §2.2 审计日志/锚点存储: W✗ L✗ J✗ P 追加-only H 读 F 读 B 读
for _resource, _write_op in (("audit", "append"), ("anchor", "write")):
    _set_cell(("worker", "lead", "judge", "human", "breakglass"), _resource, _write_op, "deny")
    _set_cell(("platform_service",), _resource, _write_op, "allow")
    _set_cell(("worker", "lead", "judge", "platform_service"), _resource, "read", "deny")
    _set_cell(_HUMAN_READERS, _resource, "read", "allow")


class PolicyUnavailableError(RuntimeError):
    """Fail-closed unavailability rejection (§C-14 STORE_/POLICY_UNAVAILABLE).

    retryable=True (caller backs off and retries); the freeze flag applies:
    while unavailable, no dispatch or merge may proceed and no allow
    verdict can exist (N12).
    """

    def __init__(self, code: str, message: str):
        if code not in UNAVAILABLE_CODES:
            raise ValueError(f"Unavailable errors use {UNAVAILABLE_CODES}, not {code}")
        super().__init__(message)
        self.code = code
        self.retryable = True
        self.freeze = True


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or "T" not in value:
        raise ValueError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed


def _validate_uuid4(value: Any, field: str) -> None:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a UUIDv4 string")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"{field} must be a UUIDv4 string") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise ValueError(f"{field} must be a normalized UUIDv4 string")


def _is_finite_number(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and value == value
        and value not in (float("inf"), float("-inf"))
    )


class PolicyEngine:
    """Default-deny policy judgments with full-decision audit (§C-03).

    Evaluation order (默认拒绝求值序):
      1. store/policy availability — STORE_UNAVAILABLE / POLICY_UNAVAILABLE
         fail closed (retryable, freeze; N12);
      2. request validation — unknown subject PERM_ROLE, unknown resource
         PERM_RESOURCE, malformed operation/context PERM_CONDITION;
      3. hard prohibitions (§2.2) — no self-approval, no self-permission or
         role-card edits, no acceptance relaxation, no FastLane predicate
         bypass, no BreakGlass self-review; PERM_CONDITION + alert, these
         override every rule and grant;
      4. BreakGlass identity gate (N11, §4.6) — enabled → window (≤4h,
         clamped, unexpired) → mandatory reason; alerts on every failure;
      5. explicit deny rules — deny > allow > default deny;
      6. allow candidates — the canonical matrix cell first, then allow
         rules by rule_id; an allow rule whose canonical cell is ✗/— is a
         conflict, resolved to the stricter side (deny) and registered;
      7. default deny — PERM_ROLE, or PERM_EXPIRED when the only matching
         allow candidate was an expired rule.

    Every judgment (allow and deny) appends exactly one append-only audit
    record in the same transaction; a verdict that cannot be audited raises
    STORE_UNAVAILABLE instead of being returned (全判定审计, fail-closed).
    A POLICY_UNAVAILABLE judgment is itself audited before the error is
    raised; when the store is down nothing can be recorded.
    """

    POLICY_VERSION = POLICY_VERSION
    SUBJECTS = SUBJECTS
    RESOURCES = RESOURCES
    REJECT_CODES = REJECT_CODES

    def __init__(
        self,
        db_path: str | Path,
        *,
        proxy_allowlist: tuple[str, ...] = (),
        model_egress_enabled: bool = False,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self.db_path = str(db_path)
        if self.db_path == ":memory:":
            raise ValueError("Use a temporary file-backed database so independent connections share state")
        self._proxy_allowlist = frozenset(proxy_allowlist)
        self._model_egress_enabled = bool(model_egress_enabled)
        self._now_fn = now_fn or _utc_now
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    # ── storage ───────────────────────────────────────────────────────────

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize(self) -> None:
        ddl = """
        CREATE TABLE IF NOT EXISTS policy_meta(
          key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS policy_rules(
          rule_id TEXT NOT NULL PRIMARY KEY,
          policy_version TEXT NOT NULL,
          subject TEXT NOT NULL, resource TEXT NOT NULL, operation TEXT NOT NULL,
          effect TEXT NOT NULL CHECK(effect IN ('allow','deny')),
          conditions_json TEXT NOT NULL,
          reason_code TEXT,
          valid_until TEXT,
          created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS policy_audit(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          actor TEXT NOT NULL, action TEXT NOT NULL, detail_json TEXT NOT NULL,
          policy_version TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS policy_audit_append_only_update
          BEFORE UPDATE ON policy_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS policy_audit_append_only_delete
          BEFORE DELETE ON policy_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        """
        with closing(self._connect()) as connection:
            connection.executescript(ddl)

    def _load_policy(self, connection: sqlite3.Connection) -> list[dict[str, Any]]:
        """Load and fully revalidate the active policy on every judgment.

        No cache: each judgment evaluates the policy snapshot visible to its
        own transaction, so a rule installed between two calls is seen by
        the second (no torn reads, §C-14 N21 semantics).
        """
        row = connection.execute(
            "SELECT value FROM policy_meta WHERE key='active_policy_version'"
        ).fetchone()
        if row is None:
            raise PolicyUnavailableError("POLICY_UNAVAILABLE", "No active policy version is installed")
        if row["value"] != POLICY_VERSION:
            raise PolicyUnavailableError(
                "POLICY_UNAVAILABLE",
                f"Active policy {row['value']} is not supported by this engine ({POLICY_VERSION})",
            )
        rules = []
        for row in connection.execute("SELECT * FROM policy_rules ORDER BY rule_id"):
            try:
                conditions = json.loads(row["conditions_json"])
            except ValueError as exc:
                raise PolicyUnavailableError(
                    "POLICY_UNAVAILABLE", f"Rule {row['rule_id']} conditions are unreadable"
                ) from exc
            try:
                rules.append(self._validated_rule({
                    "rule_id": row["rule_id"],
                    "policy_version": row["policy_version"],
                    "subject": row["subject"],
                    "resource": row["resource"],
                    "operation": row["operation"],
                    "effect": row["effect"],
                    "conditions": conditions,
                    "reason_code": row["reason_code"],
                    "valid_until": row["valid_until"],
                }))
            except ValueError as exc:
                raise PolicyUnavailableError(
                    "POLICY_UNAVAILABLE", f"Rule {row['rule_id']} is invalid: {exc}"
                ) from exc
        return rules

    # ── policy administration ─────────────────────────────────────────────

    def _validated_rule(self, rule: Mapping[str, Any]) -> dict[str, Any]:
        rule_id = rule.get("rule_id")
        if not isinstance(rule_id, str) or not rule_id.strip() or rule_id != rule_id.strip():
            raise ValueError("rule_id must be a non-empty string")
        if rule.get("policy_version") != POLICY_VERSION:
            raise ValueError(f"policy_version must be {POLICY_VERSION}")
        if rule.get("subject") not in SUBJECTS:
            raise ValueError(f"rule subject must be one of {SUBJECTS}")
        if rule.get("resource") not in RESOURCES:
            raise ValueError(f"rule resource must be one of {RESOURCES}")
        operation = rule.get("operation")
        if not isinstance(operation, str) or not operation.strip() or operation != operation.strip():
            raise ValueError("rule operation must be a non-empty string")
        if rule.get("effect") not in ("allow", "deny"):
            raise ValueError("rule effect must be allow or deny")
        conditions = rule.get("conditions", [])
        if not isinstance(conditions, list):
            raise ValueError("rule conditions must be an array")
        for condition in conditions:
            if (
                not isinstance(condition, dict)
                or set(condition) != {"context_flag"}
                or condition["context_flag"] not in _CONDITION_FLAGS
            ):
                raise ValueError(
                    f"rule conditions must be context_flag entries from {sorted(_CONDITION_FLAGS)}"
                )
        reason_code = rule.get("reason_code")
        if reason_code is not None:
            if rule["effect"] != "deny":
                raise ValueError("only deny rules may carry a reason_code")
            if reason_code not in REJECT_CODES:
                raise ValueError(f"reason_code must be one of {REJECT_CODES}")
        valid_until = rule.get("valid_until")
        if valid_until is not None:
            _parse_timestamp(valid_until, "valid_until")
        return {
            "rule_id": rule_id,
            "policy_version": rule["policy_version"],
            "subject": rule["subject"],
            "resource": rule["resource"],
            "operation": operation,
            "effect": rule["effect"],
            "conditions": list(conditions),
            "reason_code": reason_code,
            "valid_until": valid_until,
        }

    def install_policy(
        self, rules: list[Mapping[str, Any]], *, actor: str, at: str | None = None
    ) -> dict[str, Any]:
        """Replace the whole rule set and pin the active policy version.

        Validation failures raise ValueError and change nothing; the write
        is transactional so a storage failure cannot leave a mixed policy.
        """
        if not isinstance(rules, list):
            raise ValueError("rules must be an array")
        validated = [self._validated_rule(rule) for rule in rules]
        seen: set[str] = set()
        for rule in validated:
            if rule["rule_id"] in seen:
                raise ValueError(f"duplicate rule_id {rule['rule_id']}")
            seen.add(rule["rule_id"])
        moment = at or _iso(self._now_fn())
        _parse_timestamp(moment, "at")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM policy_rules")
            for rule in validated:
                connection.execute(
                    "INSERT INTO policy_rules(rule_id,policy_version,subject,resource,operation,"
                    "effect,conditions_json,reason_code,valid_until,created_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (
                        rule["rule_id"], rule["policy_version"], rule["subject"],
                        rule["resource"], rule["operation"], rule["effect"],
                        canonical_json(rule["conditions"]), rule["reason_code"],
                        rule["valid_until"], moment,
                    ),
                )
            connection.execute(
                "INSERT INTO policy_meta(key,value) VALUES('active_policy_version',?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (POLICY_VERSION,),
            )
            self._append_audit(
                connection,
                at=moment,
                actor=actor,
                action="policy.install",
                detail={"rule_count": len(validated), "rule_ids": sorted(seen)},
            )
            connection.commit()
            return {"policy_version": POLICY_VERSION, "rule_count": len(validated)}
        except PolicyUnavailableError:
            connection.rollback()
            raise
        except sqlite3.Error as exc:
            connection.rollback()
            raise PolicyUnavailableError("STORE_UNAVAILABLE", "Policy installation failed") from exc
        finally:
            connection.close()

    # ── judgment ──────────────────────────────────────────────────────────

    def evaluate(
        self,
        subject: str,
        resource: str,
        operation: str,
        context: Mapping[str, Any] | None = None,
        *,
        trace_id: str | None = None,
        at: str | None = None,
    ) -> dict[str, Any]:
        """Judge one (subject, resource, operation) request; default deny.

        Returns a decision object for allow/deny verdicts and raises
        PolicyUnavailableError when the store or the policy cannot support a
        verdict (N12 fail-closed). The audit append shares the judgment
        transaction; an unauditable verdict is never returned.
        """
        moment_text = at or _iso(self._now_fn())
        _parse_timestamp(moment_text, "at")
        if trace_id is not None:
            _validate_uuid4(trace_id, "trace_id")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            try:
                rules = self._load_policy(connection)
            except PolicyUnavailableError as exc:
                if exc.code == "POLICY_UNAVAILABLE":
                    # The rejection itself is audited (store is up; only the
                    # policy layer is unusable).
                    self._append_audit(
                        connection,
                        at=moment_text,
                        actor=str(subject),
                        action="policy.unavailable",
                        detail={
                            "subject": subject, "resource": resource,
                            "operation": operation, "code": exc.code,
                        },
                        policy_version="unknown",
                    )
                    connection.commit()
                raise
            verdict = self._judge(subject, resource, operation, context or {}, rules, moment_text, trace_id)
            self._append_audit(
                connection,
                at=moment_text,
                actor=verdict.pop("_actor"),
                action="policy.decide",
                detail=verdict["detail"],
            )
            connection.commit()
            return {"at": moment_text, **verdict}
        except PolicyUnavailableError:
            try:
                connection.rollback()
            except sqlite3.Error:
                pass
            raise
        except sqlite3.Error as exc:
            try:
                connection.rollback()
            except sqlite3.Error:
                pass
            raise PolicyUnavailableError(
                "STORE_UNAVAILABLE", "Policy store could not complete the judgment"
            ) from exc
        finally:
            connection.close()

    def _judge(
        self,
        subject: str,
        resource: str,
        operation: str,
        context: Mapping[str, Any],
        rules: list[dict[str, Any]],
        moment_text: str,
        trace_id: str | None,
    ) -> dict[str, Any]:
        now = _parse_timestamp(moment_text, "at")
        resolved = ALIAS_SUBJECTS.get(subject, subject)
        alerts: list[str] = []
        detail: dict[str, Any] = {
            "subject": subject,
            "subject_resolved": resolved,
            "resource": resource,
            "operation": operation,
            "lane": None,
            "rule_id": None,
            "alerts": alerts,
            "decision": None,
            "code": None,
        }
        if trace_id is not None:
            detail["trace_id"] = trace_id

        def finish(decision: str, code: str | None, rule_id: str | None = None) -> dict[str, Any]:
            if rule_id is not None:
                detail["rule_id"] = rule_id
            detail["decision"] = decision
            detail["code"] = code
            return {
                "_actor": subject,
                "policy_version": POLICY_VERSION,
                "detail": detail,
                "decision": decision,
                "code": code,
            }

        def deny(code: str) -> dict[str, Any]:
            return finish("deny", code)

        # 2. request validation (availability was checked by the caller)
        if subject not in SUBJECTS and subject not in ALIAS_SUBJECTS:
            return deny("PERM_ROLE")
        if resource not in RESOURCES:
            return deny("PERM_RESOURCE")
        if not isinstance(operation, str) or not operation.strip() or operation != operation.strip():
            return deny("PERM_CONDITION")
        lane = context.get("lane", "normal")
        if lane not in LANES:
            return deny("PERM_CONDITION")
        if set(context) - _KNOWN_CONTEXT_FLAGS:
            return deny("PERM_CONDITION")
        for flag in _BOOL_FLAGS:
            if flag in context and not isinstance(context[flag], bool):
                return deny("PERM_CONDITION")
        for flag in _STR_FLAGS:
            if flag in context and not isinstance(context[flag], str):
                return deny("PERM_CONDITION")
        if "budget_delta_pct" in context and not _is_finite_number(context["budget_delta_pct"]):
            return deny("PERM_CONDITION")
        if "bg" in context and not isinstance(context["bg"], dict):
            return deny("PERM_CONDITION")
        if resolved != "human" and lane == "fastlane":
            # FastLane is a human-lane property; the marking grants other
            # subjects nothing (§2.2 has no fastlane agent columns).
            lane = "normal"
        detail["lane"] = lane

        # 3. hard prohibitions (§2.2): override every rule and grant
        if resource == "merge_approval" and operation == "approve" and context.get("self_approval") is True:
            alerts.append("SELF_APPROVAL_FORBIDDEN")
            return deny("PERM_CONDITION")
        if resource == "policy_admin" and operation in ("modify", "modify_via_pr"):
            if context.get("modifies_own_permissions") is True:
                alerts.append("SELF_PERMISSION_EDIT_FORBIDDEN")
                return deny("PERM_CONDITION")
            if context.get("relaxes_acceptance") is True:
                alerts.append("ACCEPTANCE_RELAXATION_FORBIDDEN")
                return deny("PERM_CONDITION")
        if (
            resource == "merge_approval"
            and operation == "bypass_predicates"
            and resolved == "human"
            and lane == "fastlane"
        ):
            # N11 / §4.6: FastLane walks the same queue and the same
            # predicates; expediting grants no exemption.
            alerts.append("FASTLANE_NO_PREDICATE_BYPASS")
            return deny("PERM_CONDITION")
        if resolved == "breakglass" and context.get("bg", {}).get("self_review") is True:
            alerts.append("BG_SELF_REVIEW_FORBIDDEN")
            return deny("PERM_CONDITION")

        # 4. BreakGlass identity gate (N11, §4.6): the BG identity is only
        # valid inside an enabled, reasoned, unexpired single-use window
        # (≤4h; longer declarations are clamped, stricter side).
        if resolved == "breakglass":
            bg = context.get("bg")
            if not isinstance(bg, dict):
                alerts.append("BG_CONTEXT_MISSING")
                return deny("PERM_CONDITION")
            if bg.get("enabled") is not True:
                alerts.append("BG_DISABLED")
                return deny("PERM_ENV")
            try:
                started = _parse_timestamp(bg.get("started_at"), "bg.started_at")
                ends = _parse_timestamp(bg.get("ends_at"), "bg.ends_at")
            except ValueError:
                alerts.append("BG_WINDOW_MALFORMED")
                return deny("PERM_CONDITION")
            if ends <= started:
                alerts.append("BG_WINDOW_MALFORMED")
                return deny("PERM_CONDITION")
            clamped_end = min(ends, started + MAX_BG_WINDOW)
            if clamped_end != ends:
                alerts.append("BG_WINDOW_CLAMPED_TO_4H")
            if now >= clamped_end:
                alerts.append("BG_WINDOW_EXPIRED")
                return deny("PERM_EXPIRED")
            reason = bg.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                alerts.append("BG_REASON_MISSING")
                return deny("PERM_CONDITION")

        # 5. explicit deny rules beat every allow (deny > allow > default)
        for rule in rules:
            if rule["effect"] != "deny":
                continue
            if not self._rule_matches(rule, resolved, resource, operation):
                continue
            if rule["valid_until"] is not None and _parse_timestamp(rule["valid_until"], "valid_until") <= now:
                continue
            if not self._rule_conditions_hold(rule, context):
                continue
            return finish("deny", rule["reason_code"] or "PERM_ROLE", rule["rule_id"])

        # 6. allow candidates: matrix cell first, then allow rules
        failures: list[tuple[str, str | None]] = []
        cell = _MATRIX.get((resolved, resource, operation))
        if cell is not None and cell != "deny":
            ok, code = self._cell_holds(cell, context)
            if ok:
                if resource == "merge_approval" and operation == "approve" and lane == "fastlane":
                    detail["expedited"] = True
                return finish("allow", None, "matrix")
            # Allow rules cannot relax a canonical scope qualifier
            # (冲突从严), so a failed matrix candidate decides the verdict.
            failures.append((code, None))
        else:
            # No canonical grant: any matching allow rule sits on a ✗/—
            # cell and is a policy-authoring conflict — resolve to the
            # stricter side and register it (§C-03).
            for rule in rules:
                if rule["effect"] != "allow":
                    continue
                if not self._rule_matches(rule, resolved, resource, operation):
                    continue
                if rule["valid_until"] is not None and _parse_timestamp(rule["valid_until"], "valid_until") <= now:
                    failures.append(("PERM_EXPIRED", rule["rule_id"]))
                elif not self._rule_conditions_hold(rule, context):
                    failures.append(("PERM_CONDITION", rule["rule_id"]))
                else:
                    alerts.append("RULE_MATRIX_CONFLICT_RESOLVED_DENY")
                    detail["conflict"] = True
                    failures.append(("PERM_ROLE", rule["rule_id"]))

        # 7. default deny; an expired matching allow rule is reported as
        # PERM_EXPIRED (more precise than a bare PERM_ROLE default).
        if failures:
            code, rule_id = failures[0]
            return finish("deny", code, rule_id)
        return deny("PERM_ROLE")

    @staticmethod
    def _rule_matches(rule: dict[str, Any], subject: str, resource: str, operation: str) -> bool:
        return (
            rule["subject"] == subject
            and rule["resource"] == resource
            and rule["operation"] == operation
        )

    @staticmethod
    def _rule_conditions_hold(rule: dict[str, Any], context: Mapping[str, Any]) -> bool:
        return all(context.get(condition["context_flag"]) is True for condition in rule["conditions"])

    def _cell_holds(self, cell: str, context: Mapping[str, Any]) -> tuple[bool, str]:
        if cell == "allow":
            return True, ""
        if cell == "own_worktree":
            return (True, "") if context.get("own_worktree") is True else (False, "PERM_RESOURCE")
        if cell == "merge_queue":
            return (True, "") if context.get("purpose") == "merge_queue" else (False, "PERM_RESOURCE")
        if cell == "proxy_allowlist":
            target = context.get("egress_target")
            if isinstance(target, str) and target in self._proxy_allowlist:
                return True, ""
            return False, "PERM_ENV"
        if cell == "model_api":
            return (True, "") if self._model_egress_enabled else (False, "PERM_ENV")
        if cell == "per_job":
            return (True, "") if context.get("job_authorized") is True else (False, "PERM_RESOURCE")
        if cell == "budget_squad":
            delta = context.get("budget_delta_pct")
            if (
                context.get("squad_member") is True
                and _is_finite_number(delta)
                and abs(delta) <= 20
            ):
                return True, ""
            return False, "PERM_RESOURCE"
        if cell == "squad_reorder":
            return (True, "") if context.get("squad_member") is True else (False, "PERM_RESOURCE")
        if cell == "freeze_policy":
            return (True, "") if context.get("freeze_policy_allows") is True else (False, "PERM_ENV")
        if cell == "data_role":
            return (True, "") if context.get("data_responsibility_role") is True else (False, "PERM_ROLE")
        if cell == "posthoc":
            return (True, "") if context.get("phase") == "post_incident_review" else (False, "PERM_CONDITION")
        return False, "PERM_ROLE"

    # ── audit ─────────────────────────────────────────────────────────────

    def _append_audit(
        self,
        connection: sqlite3.Connection,
        *,
        at: str,
        actor: str,
        action: str,
        detail: Mapping[str, Any],
        policy_version: str = POLICY_VERSION,
    ) -> None:
        try:
            connection.execute(
                "INSERT INTO policy_audit(at,actor,action,detail_json,policy_version) VALUES(?,?,?,?,?)",
                (at, actor, action, canonical_json(dict(detail)), policy_version),
            )
        except sqlite3.Error as exc:
            raise PolicyUnavailableError(
                "STORE_UNAVAILABLE", "Audit append failed; the verdict is discarded (fail-closed)"
            ) from exc

    def audit_entries(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        """Read back audit records (human/test read channel; append-only)."""
        query = "SELECT seq,at,actor,action,detail_json,policy_version FROM policy_audit ORDER BY seq"
        params: tuple = ()
        if limit is not None:
            query += " LIMIT ?"
            params = (int(limit),)
        with closing(self._connect()) as connection:
            rows = connection.execute(query, params).fetchall()
        return [
            {
                "seq": row["seq"],
                "at": row["at"],
                "actor": row["actor"],
                "action": row["action"],
                "detail": json.loads(row["detail_json"]),
                "policy_version": row["policy_version"],
            }
            for row in rows
        ]
