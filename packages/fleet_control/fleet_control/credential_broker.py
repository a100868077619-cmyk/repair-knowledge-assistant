"""Credential Broker (§C-05, S2-P4).

The only path through which a worker task may reach host-side credentialed
operations — and it never hands out credentials. Contract anchors:

- Registry entries ``{op_id, param_schema, output_schema, scope, ttl_s,
  audit:"required", sanitizers[]}``; every field is frozen per op_id.
- **校验序** (§C-05): op 存在 (BROKER_OP_UNKNOWN) → 任务授权
  (BROKER_NOT_AUTHORIZED) → params 合 Schema (BROKER_PARAMS_INVALID) →
  宿主执行 → 输出脱敏 (secret patterns + structured removal) → 返回.
  A rate limiter guards the whole entry (BROKER_RATE_LIMITED, retryable
  with backoff — RC9 trigger semantics).
- **永不返回原始凭证**: the response carries only sanitized output plus a
  ``digest_confirmation`` (sha256 over the canonical sanitized result)
  and the op's ``expires_at`` (now + ttl_s). The audit row records
  op_id / task / request digest / outcome / result digest — never params,
  never output, never secret material.
- **DEC-002 (结构性不存在)**: the production registry is empty — there is
  no external-credential op to authorize, so the default broker rejects
  every request with BROKER_OP_UNKNOWN. Test instances may register
  ``op_test_*`` ops only (OQ-6, 业务负责人 2026-10-26 会签); the two
  registries are mutually exclusive by construction, so a test op can
  never enter a production configuration.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .event_store import canonical_json

OP_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
TEST_OP_PREFIX = "op_test_"
PARAM_TYPES = frozenset({"string", "integer", "boolean"})
DIGEST_PATTERN = re.compile(r"^[0-9a-f]{64}$")

SECRET_KEY_PATTERN = re.compile(
    r"(?i)(password|passwd|pwd|secret|token|api_?key|apikey|credential|authorization|"
    r"private_?key|access_?key|session_?key)"
)

SECRET_STRING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "assignment",
        re.compile(
            r"(?i)\b(password|passwd|secret|token|api_?key|authorization)\b\s*[:=]\s*\"?[^\s\",;]+"
        ),
    ),
    ("bearer", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+")),
    ("pem_private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("aws_access_key_id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]+\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
)

BUILTIN_SANITIZERS = frozenset({"structured_secret_keys", "secret_patterns"})


class BrokerError(RuntimeError):
    """A fail-closed broker rejection with a stable C-14 code.

    BROKER_OP_UNKNOWN / BROKER_NOT_AUTHORIZED / BROKER_PARAMS_INVALID are
    not retryable; BROKER_RATE_LIMITED is retryable(退避) per RC9;
    EXECUTOR_UNAVAILABLE (host-side execution or output-shape failure) is
    retryable(退避) and fail-closed.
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


def _validate_uuid4(value: Any, field: str) -> str:
    try:
        parsed = uuid.UUID(value)
    except (TypeError, ValueError, AttributeError) as exc:
        raise BrokerError("BROKER_PARAMS_INVALID", f"{field} must be a UUIDv4 string") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise BrokerError("BROKER_PARAMS_INVALID", f"{field} must be a normalized UUIDv4 string")
    return value


# ── sanitizers (§C-05 输出脱敏: secret 模式 + 结构化移除) ──────────────────

def _redact_string(value: str) -> str:
    redacted = value
    for name, pattern in SECRET_STRING_PATTERNS:
        redacted = pattern.sub(f"[REDACTED:{name}]", redacted)
    return redacted


def _sanitize(value: Any, *, structured: bool, patterns: bool) -> Any:
    if isinstance(value, Mapping):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            if structured and isinstance(key, str) and SECRET_KEY_PATTERN.search(key):
                cleaned[key] = "[REDACTED:structured]"
            else:
                cleaned[key] = _sanitize(item, structured=structured, patterns=patterns)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [_sanitize(item, structured=structured, patterns=patterns) for item in value]
    if isinstance(value, str) and patterns:
        return _redact_string(value)
    return value


def apply_sanitizers(result: Any, sanitizers: list[str]) -> Any:
    for name in sanitizers:
        if name == "structured_secret_keys":
            result = _sanitize(result, structured=True, patterns=False)
        elif name == "secret_patterns":
            result = _sanitize(result, structured=False, patterns=True)
        else:  # pragma: no cover — loader rejects unknown names
            raise BrokerError("BROKER_PARAMS_INVALID", f"unknown sanitizer {name!r}")
    return result


# ── registry loading ───────────────────────────────────────────────────────

def _validate_param_spec(op_id: str, name: str, spec: Any) -> None:
    if not isinstance(spec, dict):
        raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}.{name}: param spec must be an object")
    unknown = set(spec) - {"type", "required", "max_length", "minimum", "maximum"}
    if unknown:
        raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}.{name}: unknown spec keys {sorted(unknown)}")
    if spec.get("type") not in PARAM_TYPES:
        raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}.{name}: type must be one of {sorted(PARAM_TYPES)}")
    if not isinstance(spec.get("required"), bool):
        raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}.{name}: 'required' must be a boolean")
    if spec["type"] == "string":
        max_length = spec.get("max_length")
        if not isinstance(max_length, int) or isinstance(max_length, bool) or max_length < 1:
            raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}.{name}: string requires a positive max_length")
    else:
        if "max_length" in spec:
            raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}.{name}: max_length is string-only")
    if spec["type"] == "integer":
        for key in ("minimum", "maximum"):
            if not isinstance(spec.get(key), int) or isinstance(spec[key], bool):
                raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}.{name}: integer requires {key}")
        if spec["minimum"] > spec["maximum"]:
            raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}.{name}: minimum exceeds maximum")
    else:
        if "minimum" in spec or "maximum" in spec:
            raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}.{name}: bounds are integer-only")


def _validate_output_spec(op_id: str, name: str, spec: Any) -> None:
    # Output specs describe the host result envelope: scalar types reuse the
    # param grammar; "object" marks a free-form (still sanitized) sub-object.
    if isinstance(spec, dict) and spec.get("type") == "object":
        unknown = set(spec) - {"type", "required"}
        if unknown:
            raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}.{name}: object spec takes only type/required")
        return
    _validate_param_spec(op_id, name, spec)


def load_broker_registry(entries: Any, *, test_instance: bool) -> dict[str, dict[str, Any]]:
    """Validate registry entries; enforce the OQ-6 production/test split.

    Production instances (``test_instance=False``) refuse ``op_test_*``
    ops; test instances accept nothing else. The registries are disjoint
    by construction, so a test op can never enter a production config.
    """
    if not isinstance(entries, (list, tuple)):
        raise BrokerError("BROKER_PARAMS_INVALID", "registry entries must be an array")
    ops: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise BrokerError("BROKER_PARAMS_INVALID", "registry entry must be an object")
        required = {"op_id", "param_schema", "output_schema", "scope", "ttl_s", "audit", "sanitizers"}
        missing = required - set(entry)
        extra = set(entry) - required
        if missing or extra:
            raise BrokerError(
                "BROKER_PARAMS_INVALID",
                f"registry entry field mismatch; missing={sorted(missing)}, extra={sorted(extra)}",
            )
        op_id = entry["op_id"]
        if not isinstance(op_id, str) or not OP_ID_PATTERN.match(op_id):
            raise BrokerError("BROKER_PARAMS_INVALID", f"op_id {op_id!r} violates the op id pattern")
        if op_id in ops:
            raise BrokerError("BROKER_PARAMS_INVALID", f"duplicate op_id {op_id!r}")
        is_test_op = op_id.startswith(TEST_OP_PREFIX)
        if is_test_op and not test_instance:
            raise BrokerError(
                "BROKER_PARAMS_INVALID",
                f"{op_id}: test ops are confined to test fixtures (OQ-6); not allowed in a production registry",
            )
        if not is_test_op and test_instance:
            raise BrokerError(
                "BROKER_PARAMS_INVALID",
                f"{op_id}: a test instance may only register {TEST_OP_PREFIX}* ops (OQ-6)",
            )
        if entry["audit"] != "required":
            raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}: audit must be 'required'")
        ttl_s = entry["ttl_s"]
        if not isinstance(ttl_s, int) or isinstance(ttl_s, bool) or ttl_s < 1:
            raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}: ttl_s must be a positive integer")
        param_schema, output_schema = entry["param_schema"], entry["output_schema"]
        if not isinstance(param_schema, dict) or not isinstance(output_schema, dict):
            raise BrokerError("BROKER_PARAMS_INVALID", f"{op_id}: param/output schemas must be objects")
        for name, spec in param_schema.items():
            _validate_param_spec(op_id, name, spec)
        for name, spec in output_schema.items():
            _validate_output_spec(op_id, name, spec)
        scope = entry["scope"]
        if (
            not isinstance(scope, dict)
            or set(scope) != {"tasks"}
            or not isinstance(scope["tasks"], list)
            or not scope["tasks"]
            or not all(isinstance(t, str) and t for t in scope["tasks"])
        ):
            raise BrokerError(
                "BROKER_PARAMS_INVALID", f"{op_id}: scope must be {{'tasks': ['*'] | [task_id, ...]}}",
            )
        sanitizers = entry["sanitizers"]
        if not isinstance(sanitizers, list) or not sanitizers or not all(s in BUILTIN_SANITIZERS for s in sanitizers):
            raise BrokerError(
                "BROKER_PARAMS_INVALID",
                f"{op_id}: sanitizers must be a non-empty list over {sorted(BUILTIN_SANITIZERS)}",
            )
        ops[op_id] = dict(entry)
    return ops


# ── rate limiter (§C-05 RC9: BROKER_RATE_LIMITED) ──────────────────────────

class FixedWindowRateLimiter:
    """Per-task fixed-window counter; over-frequency requests are refused."""

    def __init__(self, *, max_requests: int, window_s: int, now_fn: Callable[[], datetime]):
        if not isinstance(max_requests, int) or max_requests < 1:
            raise ValueError("max_requests must be a positive integer")
        if not isinstance(window_s, int) or window_s < 1:
            raise ValueError("window_s must be a positive integer")
        self.max_requests = max_requests
        self.window_s = window_s
        self._now_fn = now_fn
        self._buckets: dict[tuple[str, int], int] = {}

    def allow(self, task_id: str, moment: datetime) -> bool:
        bucket = (task_id, int(moment.timestamp()) // self.window_s)
        used = self._buckets.get(bucket, 0)
        if used >= self.max_requests:
            return False
        self._buckets[bucket] = used + 1
        return True


# ── the broker ─────────────────────────────────────────────────────────────

class CredentialBroker:
    """§C-05 broker: op registry → authorize → validate → host exec → sanitize."""

    def __init__(
        self,
        *,
        entries: Any = (),
        test_instance: bool = False,
        executor: Callable[[Mapping[str, Any], Mapping[str, Any], str], Any] | None = None,
        rate_limit: Mapping[str, int] | None = None,
        now_fn: Callable[[], datetime] | None = None,
        aux_path: str | Path | None = None,
    ):
        self.ops = load_broker_registry(entries, test_instance=test_instance)
        self.test_instance = test_instance
        self.executor = executor
        config = {"max_requests": 10, "window_s": 60, **(dict(rate_limit) if rate_limit else {})}
        self._now_fn = now_fn or _utc_now
        self.rate_limiter = FixedWindowRateLimiter(
            max_requests=config["max_requests"], window_s=config["window_s"], now_fn=self._now_fn,
        )
        if aux_path is None:
            raise ValueError("aux_path is required (append-only broker audit storage)")
        self.aux_path = str(aux_path)
        Path(self.aux_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize_aux()

    # ── storage ──────────────────────────────────────────────────────────

    def _aux(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.aux_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize_aux(self) -> None:
        ddl = """
        CREATE TABLE IF NOT EXISTS broker_audit(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          op_id TEXT, task_id TEXT, request_digest TEXT,
          outcome TEXT NOT NULL CHECK(outcome IN ('accepted','rejected')),
          code TEXT, subcode TEXT, result_digest TEXT, detail_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS broker_audit_append_only_update
          BEFORE UPDATE ON broker_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS broker_audit_append_only_delete
          BEFORE DELETE ON broker_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        """
        with closing(self._aux()) as connection:
            connection.executescript(ddl)

    def _audit(
        self,
        *,
        at: str,
        op_id: str | None,
        task_id: str | None,
        request_digest: str | None,
        outcome: str,
        code: str | None = None,
        subcode: str | None = None,
        result_digest: str | None = None,
        detail: str = "",
    ) -> None:
        # No params, no output, no secret material — op_id/task/digest only (§C-05).
        with closing(self._aux()) as connection:
            connection.execute(
                "INSERT INTO broker_audit(at,op_id,task_id,request_digest,outcome,code,subcode,"
                "result_digest,detail_json) VALUES(?,?,?,?,?,?,?,?,?)",
                (at, op_id, task_id, request_digest, outcome, code, subcode, result_digest,
                 canonical_json({"message": detail})),
            )

    def audit_entries(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        query = ("SELECT seq, at, op_id, task_id, request_digest, outcome, code, subcode, result_digest, "
                 "detail_json FROM broker_audit ORDER BY seq")
        if limit is not None:
            query += f" LIMIT {int(limit)}"
        with closing(self._aux()) as connection:
            rows = connection.execute(query).fetchall()
        return [
            {
                "seq": row["seq"], "at": row["at"], "op_id": row["op_id"], "task_id": row["task_id"],
                "request_digest": row["request_digest"], "outcome": row["outcome"], "code": row["code"],
                "subcode": row["subcode"], "result_digest": row["result_digest"],
                "detail": json.loads(row["detail_json"]),
            }
            for row in rows
        ]

    # ── the §C-05 validation order ───────────────────────────────────────

    def request_op(
        self,
        op_id: str,
        task_id: str,
        params: Mapping[str, Any],
        request_digest: str,
    ) -> dict[str, Any]:
        """op 存在 → 任务授权 → params 合 Schema → 宿主执行 → 输出脱敏 → 返回.

        Returns ``{result, digest_confirmation, expires_at}`` where the
        result is the sanitized host output and ``digest_confirmation``
        binds it (sha256 over the canonical sanitized result). The original
        credential material never leaves the host side.
        """
        moment = self._now_fn()
        at = _iso(moment)
        # Availability guard first: an over-frequency caller is refused
        # before touching the registry (RC9 BROKER_RATE_LIMITED).
        if not self.rate_limiter.allow(str(task_id), moment):
            self._audit(at=at, op_id=op_id, task_id=task_id, request_digest=None,
                        outcome="rejected", code="BROKER_RATE_LIMITED",
                        detail="request_op over frequency; back off and retry")
            raise BrokerError(
                "BROKER_RATE_LIMITED",
                "request_op exceeded the per-task rate window; back off and retry",
                retryable=True,
            )
        entry = self.ops.get(op_id) if isinstance(op_id, str) else None
        if entry is None:
            self._audit(at=at, op_id=op_id if isinstance(op_id, str) else None, task_id=task_id,
                        request_digest=None, outcome="rejected", code="BROKER_OP_UNKNOWN",
                        detail="op_id not in the registry (production registry is empty, DEC-002)")
            raise BrokerError("BROKER_OP_UNKNOWN", f"op_id {op_id!r} is not registered")
        _validate_uuid4(task_id, "task_id")
        scope_tasks = entry["scope"]["tasks"]
        if "*" not in scope_tasks and task_id not in scope_tasks:
            self._audit(at=at, op_id=op_id, task_id=task_id, request_digest=None,
                        outcome="rejected", code="BROKER_NOT_AUTHORIZED",
                        detail="task outside the op scope")
            raise BrokerError("BROKER_NOT_AUTHORIZED", f"task {task_id} is outside the scope of {op_id}")
        if not isinstance(request_digest, str) or not DIGEST_PATTERN.match(request_digest):
            self._audit(at=at, op_id=op_id, task_id=task_id, request_digest=None,
                        outcome="rejected", code="BROKER_PARAMS_INVALID", detail="request_digest malformed")
            raise BrokerError("BROKER_PARAMS_INVALID", "request_digest must be a 64-digit lowercase hex digest")
        clean_params = self._validate_params(op_id, entry, params, at=at, task_id=task_id,
                                             request_digest=request_digest)
        result = self._host_exec(entry, clean_params, task_id, at=at, task_label=task_id,
                                 request_digest=request_digest)
        sanitized = apply_sanitizers(result, entry["sanitizers"])
        result_digest = hashlib.sha256(canonical_json(sanitized).encode("utf-8")).hexdigest()
        expires_at = _iso(moment + timedelta(seconds=entry["ttl_s"]))
        self._audit(at=at, op_id=op_id, task_id=task_id, request_digest=request_digest,
                    outcome="accepted", result_digest=result_digest, detail="sanitized output returned")
        return {"result": sanitized, "digest_confirmation": result_digest, "expires_at": expires_at}

    def _validate_params(
        self, op_id: str, entry: Mapping[str, Any], params: Any, *, at: str, task_id: str,
        request_digest: str,
    ) -> dict[str, Any]:
        def reject(message: str, subcode: str) -> None:
            self._audit(at=at, op_id=op_id, task_id=task_id, request_digest=request_digest,
                        outcome="rejected", code="BROKER_PARAMS_INVALID", subcode=subcode, detail=message)
            raise BrokerError("BROKER_PARAMS_INVALID", message, subcode=subcode)

        if not isinstance(params, dict):
            reject("params must be an object", "PARAMS_SHAPE_INVALID")
        param_schema = entry["param_schema"]
        unknown = set(params) - set(param_schema)
        if unknown:
            reject(f"unknown param fields {sorted(unknown)}", "PARAM_UNKNOWN_FIELD")
        missing = sorted(
            name for name, spec in param_schema.items() if spec["required"] and name not in params
        )
        if missing:
            reject(f"missing required params {missing}", "PARAM_REQUIRED_MISSING")
        for name, value in params.items():
            spec = param_schema[name]
            if spec["type"] == "string":
                if not isinstance(value, str):
                    reject(f"params.{name} must be a string", "PARAM_TYPE_INVALID")
                if len(value) > spec["max_length"]:
                    reject(f"params.{name} exceeds max_length {spec['max_length']}", "PARAM_TYPE_INVALID")
            elif spec["type"] == "integer":
                if not isinstance(value, int) or isinstance(value, bool):
                    reject(f"params.{name} must be an integer", "PARAM_TYPE_INVALID")
                if not spec["minimum"] <= value <= spec["maximum"]:
                    reject(f"params.{name} outside [{spec['minimum']}, {spec['maximum']}]", "PARAM_TYPE_INVALID")
            elif spec["type"] == "boolean":
                if not isinstance(value, bool):
                    reject(f"params.{name} must be a boolean", "PARAM_TYPE_INVALID")
        return dict(params)

    def _host_exec(
        self, entry: Mapping[str, Any], params: Mapping[str, Any], task_id: str, *,
        at: str, task_label: str, request_digest: str,
    ) -> Any:
        if self.executor is None:
            self._audit(at=at, op_id=entry["op_id"], task_id=task_label, request_digest=request_digest,
                        outcome="rejected", code="BROKER_NOT_AUTHORIZED",
                        detail="no host executor bound (DEC-002: no op is executable)")
            raise BrokerError(
                "BROKER_NOT_AUTHORIZED", "no host executor is bound to this broker instance",
            )
        try:
            result = self.executor(entry, params, task_id)
        except BrokerError:
            raise
        except Exception as exc:
            self._audit(at=at, op_id=entry["op_id"], task_id=task_label, request_digest=request_digest,
                        outcome="rejected", code="EXECUTOR_UNAVAILABLE",
                        detail=f"host execution failed: {type(exc).__name__}")
            raise BrokerError(
                "EXECUTOR_UNAVAILABLE", "host execution failed", retryable=True, freeze=True,
            ) from exc
        self._validate_output_shape(entry, result, at=at, task_label=task_label,
                                    request_digest=request_digest)
        return result

    def _validate_output_shape(
        self, entry: Mapping[str, Any], result: Any, *, at: str, task_label: str, request_digest: str,
    ) -> None:
        output_schema = entry["output_schema"]
        if not isinstance(result, dict):
            self._audit(at=at, op_id=entry["op_id"], task_id=task_label, request_digest=request_digest,
                        outcome="rejected", code="EXECUTOR_UNAVAILABLE",
                        detail="host output must be an object")
            raise BrokerError("EXECUTOR_UNAVAILABLE", "host output must be an object", retryable=True, freeze=True)
        unknown = set(result) - set(output_schema)
        if unknown:
            self._audit(at=at, op_id=entry["op_id"], task_id=task_label, request_digest=request_digest,
                        outcome="rejected", code="EXECUTOR_UNAVAILABLE",
                        detail=f"host output has fields outside the frozen output_schema: {sorted(unknown)}")
            raise BrokerError(
                "EXECUTOR_UNAVAILABLE", "host output violates the frozen output_schema",
                retryable=True, freeze=True,
            )
        for name, spec in output_schema.items():
            if name not in result:
                continue  # optional unless declared required — param grammar reuses 'required'
            value = result[name]
            if spec["type"] == "object":
                if not isinstance(value, dict):
                    self._output_shape_reject(entry, at=at, task_label=task_label, request_digest=request_digest,
                                              message=f"host output.{name} must be an object")
                continue
            if spec["type"] == "string" and not isinstance(value, str):
                self._output_shape_reject(entry, at=at, task_label=task_label, request_digest=request_digest,
                                          message=f"host output.{name} must be a string")
            if spec["type"] == "integer" and (not isinstance(value, int) or isinstance(value, bool)):
                self._output_shape_reject(entry, at=at, task_label=task_label, request_digest=request_digest,
                                          message=f"host output.{name} must be an integer")
            if spec["type"] == "boolean" and not isinstance(value, bool):
                self._output_shape_reject(entry, at=at, task_label=task_label, request_digest=request_digest,
                                          message=f"host output.{name} must be a boolean")

    def _output_shape_reject(self, entry: Mapping[str, Any], *, at: str, task_label: str,
                             request_digest: str, message: str) -> None:
        self._audit(at=at, op_id=entry["op_id"], task_id=task_label, request_digest=request_digest,
                    outcome="rejected", code="EXECUTOR_UNAVAILABLE", detail=message)
        raise BrokerError("EXECUTOR_UNAVAILABLE", message, retryable=True, freeze=True)
