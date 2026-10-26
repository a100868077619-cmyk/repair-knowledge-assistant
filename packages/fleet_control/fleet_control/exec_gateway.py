"""Exec Gateway (§C-04 / §C-08 / §C-14, S2-P4).

The single entry point through which any tool execution for a leased
workspace is validated and dispatched. Contract anchors:

- **先拒后执行**: the whole validation front runs before any process is
  spawned and before any byte is written; a rejected ExecSpec leaves zero
  side effects and zero spawned processes (§C-04 binding rules).
- **注册表载入五步** (§C-04 load algorithm) plus the RC9 supplement
  (single-version invariant, policy–execution version match,
  version–content digest binding, fail-closed loading list). Malformed
  snapshots are rejected at load with EXEC_ARGS_INVALID /
  EXEC_TOOL_UNKNOWN — no default arguments, no unknown-field tolerance,
  no loose coercion.
- **六步前置校验序** (frozen C-04 pre-validation sequence; any failure
  rejects the whole request): ① tool ∈ registry (EXEC_TOOL_UNKNOWN) →
  ② args per param_schema (EXEC_ARGS_INVALID) → ③ session binding: live
  lease of this workspace held by the session with
  generation == fence_generation (EXEC_FENCE_STALE) → ④ path
  realpath/scope (EXEC_PATH_ESCAPE) → ⑤ env key whitelist (PERM_ENV) →
  ⑥ limits against policy caps (EXEC_LIMIT_EXCEEDED). A quarantined
  workspace is unwritable (§C-08) and rejects everything up front
  (PERM_RESOURCE); net=proxy_allowlist stays rejected until probe P4
  passes (PERM_CONDITION, fail-closed 不降级).
- **argv 直派不经 shell**: tools dispatch (in the real adapter) as argv
  tuples; this module only ever produces argv token lists — there is no
  string-command input anywhere in the API.
- **CAS 写守卫** (§C-04 file_edit_local): expected_prev_digest must equal
  the sha256 of the file's current content (empty content for a not-yet-
  existing file) or the write is refused with EXEC_ARGS_INVALID — 防覆盖.
- **dry-run 工具集** (fleet.tools.dryrun.v1): WSL probes P1–P5 have not
  run, so no real process is ever spawned; accepted executions return a
  dry-run result carrying the argv plan that the post-probe sandbox
  adapter would dispatch, plus the CAS verification for file edits.
- **超时/限额判定映射** (§C-14): EXEC_TIMEOUT and EXEC_LIMIT_EXCEEDED are
  retryable(预算内); over-output keeps the first min(declared
  max_output_bytes, 64 KiB) bytes with a declared/retained/dropped
  truncation marker and is a failure — 禁止静默丢弃超限输出后放行
  (v1.0.1 C-14 mapping note; the real-process legs are the N17 [T4]
  tests, gated on probes).

Every request — accepted or rejected — lands in an append-only audit
ledger that records ``spawned=0`` for rejections (N06 zero-derivation
evidence).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from .event_store import SQLiteEventStore, canonical_json

SPEC_VERSION = "fleet.exec.v1"
DEFAULT_REGISTRY_VERSION = "fleet.tools.dryrun.v1"
TOOL_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
FIELD_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
ENV_KEY_PATTERN = re.compile(r"^[A-Z_][A-Z0-9_]*$")
UUID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
SHA40_PATTERN = re.compile(r"^[0-9a-f]{40}$")
SHA64_PATTERN = re.compile(r"^[0-9a-f]{64}$")
PARAM_TYPES = frozenset({"path", "enum", "integer", "boolean", "uuid", "git_object_sha", "content_digest", "text"})
TEXT_TOOL, TEXT_FIELD = "file_edit_local", "content"
TRUNCATION_RETAIN_CAP = 64 * 1024

LIVE_LEASE_STATES = frozenset({"issued", "active", "renewal_pending"})


class ExecGatewayError(RuntimeError):
    """A fail-closed exec rejection with a stable machine-readable code.

    Codes are the C-14 catalog terms (retryable/escalate flags copied from
    the C-14 table): EXEC_TOOL_UNKNOWN / EXEC_ARGS_INVALID /
    EXEC_PATH_ESCAPE / EXEC_FENCE_STALE are not retryable;
    EXEC_TIMEOUT / EXEC_LIMIT_EXCEEDED are retryable(预算内); PERM_ENV and
    PERM_RESOURCE / PERM_CONDITION are not. Subcodes disambiguate the
    trigger without inventing new catalog codes.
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
        self.detail = dict(detail) if detail else {}


def error_object(exc: ExecGatewayError, *, policy_version: str, trace_id: str | None = None) -> dict[str, Any]:
    """The C-14 error object shape {code, retryable, escalate, freeze?, detail?, ...}."""
    payload: dict[str, Any] = {
        "code": exc.code,
        "retryable": exc.retryable,
        "escalate": exc.escalate,
        "policy_version": policy_version,
        "trace_id": trace_id,
    }
    if exc.freeze:
        payload["freeze"] = True
    if exc.subcode or exc.detail:
        payload["detail"] = {**exc.detail, "subcode": exc.subcode} if exc.subcode else dict(exc.detail)
    return payload


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ── tool registry loading (§C-04 five steps + RC9 supplement) ──────────────

def _reject_load(message: str, *, unknown_tool: bool = False) -> None:
    raise ExecGatewayError(
        "EXEC_TOOL_UNKNOWN" if unknown_tool else "EXEC_ARGS_INVALID",
        f"tool registry rejected: {message}",
        subcode="REGISTRY_LOAD_REJECTED",
    )


def _validate_param_field(tool: str, name: str, field: Any) -> None:
    if not isinstance(field, dict):
        _reject_load(f"{tool}.{name}: ParamField must be an object")
    allowed = {"type", "enum_values", "minimum", "maximum", "max_length", "required", "description"}
    unknown = set(field) - allowed
    if unknown:
        _reject_load(f"{tool}.{name}: unknown ParamField keys {sorted(unknown)}")
    for required_key in ("type", "required"):
        if required_key not in field:
            _reject_load(f"{tool}.{name}: missing '{required_key}'")
    ftype = field["type"]
    if ftype not in PARAM_TYPES:
        _reject_load(f"{tool}.{name}: unknown param type {ftype!r}")
    if not isinstance(field["required"], bool):
        _reject_load(f"{tool}.{name}: 'required' must be a boolean")
    description = field.get("description")
    if description is not None and (not isinstance(description, str) or len(description) > 512):
        _reject_load(f"{tool}.{name}: description must be a string ≤ 512 chars")

    has_enum = "enum_values" in field
    has_bound = "minimum" in field or "maximum" in field
    has_length = "max_length" in field
    if has_enum:
        values = field["enum_values"]
        if not isinstance(values, list) or len(values) < 1 or not all(isinstance(v, str) and v for v in values):
            _reject_load(f"{tool}.{name}: enum_values must be a non-empty string array")
        if len(set(values)) != len(values):
            _reject_load(f"{tool}.{name}: duplicate enum values")
    if ftype == "enum":
        if not has_enum:
            _reject_load(f"{tool}.{name}: enum requires enum_values")
        if has_bound or has_length:
            _reject_load(f"{tool}.{name}: enum must not carry numeric bounds or max_length")
    else:
        if has_enum:
            _reject_load(f"{tool}.{name}: only enum carries enum_values")
    if ftype == "integer":
        if "minimum" not in field or "maximum" not in field:
            _reject_load(f"{tool}.{name}: integer requires both minimum and maximum")
        for key in ("minimum", "maximum"):
            value = field[key]
            if not isinstance(value, int) or isinstance(value, bool):
                _reject_load(f"{tool}.{name}: {key} must be an integer")
        if field["minimum"] > field["maximum"]:
            _reject_load(f"{tool}.{name}: minimum exceeds maximum")
    elif has_bound:
        _reject_load(f"{tool}.{name}: only integer carries minimum/maximum")
    if ftype == "text":
        max_length = field.get("max_length")
        if not isinstance(max_length, int) or isinstance(max_length, bool) or not 1 <= max_length <= 262144:
            _reject_load(f"{tool}.{name}: text requires max_length in 1..262144")
    elif has_length:
        _reject_load(f"{tool}.{name}: only text carries max_length")
    if ftype == "text" and not (tool == TEXT_TOOL and name == TEXT_FIELD):
        _reject_load(f"{tool}.{name}: text is only allowed on {TEXT_TOOL}.{TEXT_FIELD}", unknown_tool=True)


def _compile_value_validator(tool: str, name: str, field: Mapping[str, Any]) -> Callable[[Any], None]:
    ftype = field["type"]

    def fail(message: str) -> None:
        raise ExecGatewayError(
            "EXEC_ARGS_INVALID", f"args.{name}: {message}", subcode="ARG_VALUE_INVALID",
        )

    def validate(value: Any) -> None:
        if ftype == "integer":
            if not isinstance(value, int) or isinstance(value, bool):
                fail("must be a JSON integer (floats and strings are refused)")
            if not field["minimum"] <= value <= field["maximum"]:
                fail(f"must be within [{field['minimum']}, {field['maximum']}]")
        elif ftype == "boolean":
            if not isinstance(value, bool):
                fail("must be a JSON boolean")
        elif ftype == "enum":
            if not isinstance(value, str) or value not in field["enum_values"]:
                fail(f"must be one of {list(field['enum_values'])}")
        elif ftype == "uuid":
            if not isinstance(value, str) or not UUID_PATTERN.match(value):
                fail("must be a normalized UUIDv4 string")
        elif ftype == "git_object_sha":
            if not isinstance(value, str) or not SHA40_PATTERN.match(value):
                fail("must be a 40-digit lowercase git sha")
        elif ftype == "content_digest":
            if not isinstance(value, str) or not SHA64_PATTERN.match(value):
                fail("must be a 64-digit lowercase hex digest")
        elif ftype in ("path", "text"):
            if not isinstance(value, str):
                fail("must be a string")
            if ftype == "text" and len(value) > field["max_length"]:
                fail(f"exceeds declared max_length {field['max_length']}")
        else:  # pragma: no cover — PARAM_TYPES is closed above
            fail("unsupported type")

    return validate


class LoadedRegistry:
    """An immutable, digest-bound registry snapshot (§C-04 + RC9)."""

    def __init__(self, entries: list[dict[str, Any]], version: str, digest: str):
        self.entries = entries
        self.version = version
        self.digest = digest
        self._tools: dict[str, dict[str, Any]] = {}
        for entry in entries:
            compiled = {
                "tool": entry["tool"],
                "registry_version": entry["registry_version"],
                "net_default": entry["net_default"],
                "allowed_path_scope": list(entry["allowed_path_scope"]),
                "param_schema": {
                    name: {
                        "field": entry["param_schema"][name],
                        "validate": _compile_value_validator(entry["tool"], name, entry["param_schema"][name]),
                    }
                    for name in entry["param_schema"]
                },
            }
            self._tools[entry["tool"]] = compiled

    def tool(self, name: str) -> dict[str, Any] | None:
        return self._tools.get(name)

    @property
    def tool_names(self) -> list[str]:
        return sorted(self._tools)


def load_tool_registry(
    entries: Any,
    *,
    digest_ledger: dict[str, str] | None = None,
) -> LoadedRegistry:
    """Load and pin a ToolRegistrySnapshot (§C-04 load algorithm 1–5 + RC9).

    Loading is fail-closed: any structural, cross-field, uniqueness,
    single-version or digest-binding violation rejects the snapshot.
    ``digest_ledger`` (version → sha256 of the canonical snapshot) pins
    version–content binding across loads; a loader instance created by
    this function keeps its own ledger when none is supplied.
    """
    if digest_ledger is None:
        digest_ledger = {}
    if not isinstance(entries, list) or len(entries) < 1:
        _reject_load("snapshot must be a non-empty array of ToolRegistryEntry")
    seen_tools: set[str] = set()
    versions: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            _reject_load("entry must be an object")
        required = {"tool", "exec_mode", "param_schema", "allowed_path_scope", "net_default",
                    "produces", "registry_version"}
        missing = required - set(entry)
        extra = set(entry) - required
        if missing or extra:
            _reject_load(f"entry field mismatch; missing={sorted(missing)}, extra={sorted(extra)}")
        tool = entry["tool"]
        if not isinstance(tool, str) or not TOOL_PATTERN.match(tool):
            _reject_load(f"tool name {tool!r} violates the tool pattern", unknown_tool=True)
        if tool in seen_tools:
            _reject_load(f"duplicate tool name {tool!r}", unknown_tool=True)
        seen_tools.add(tool)
        if entry["exec_mode"] != "argv":
            _reject_load(f"{tool}: exec_mode must be 'argv'")
        if entry["net_default"] not in ("none", "proxy_allowlist"):
            _reject_load(f"{tool}: net_default must be none|proxy_allowlist")
        if not isinstance(entry["produces"], list) or not all(isinstance(p, str) for p in entry["produces"]):
            _reject_load(f"{tool}: produces must be a string array")
        if not isinstance(entry["registry_version"], str) or not entry["registry_version"]:
            _reject_load(f"{tool}: registry_version must be a non-empty string")
        versions.add(entry["registry_version"])
        param_schema = entry["param_schema"]
        if not isinstance(param_schema, dict) or len(param_schema) < 1:
            _reject_load(f"{tool}: param_schema must be an object with at least one field")
        for name, field in param_schema.items():
            if not isinstance(name, str) or not FIELD_NAME_PATTERN.match(name):
                _reject_load(f"{tool}: illegal param field name {name!r}")
            _validate_param_field(tool, name, field)
        scope = entry["allowed_path_scope"]
        if not isinstance(scope, list) or len(scope) < 1 or not all(isinstance(s, str) and s for s in scope):
            _reject_load(f"{tool}: allowed_path_scope must be a non-empty string array")
    if len(versions) != 1:
        _reject_load(f"mixed registry_version snapshot: {sorted(versions)} (单一版本不变量)")
    version = next(iter(versions))
    digest = hashlib.sha256(canonical_json(entries).encode("utf-8")).hexdigest()
    pinned = digest_ledger.get(version)
    if pinned is not None and pinned != digest:
        _reject_load(
            f"registry_version {version} content digest changed (registered {pinned}, got {digest}); "
            "bump the registry_version — 同版本内容变更拒绝装载",
        )
    digest_ledger[version] = digest
    return LoadedRegistry(entries, version, digest)


def default_dryrun_registry() -> list[dict[str, Any]]:
    """The four-tool dry-run registry exactly as frozen in §C-04 (P0-3)."""
    return [
        {
            "tool": "git_read",
            "exec_mode": "argv",
            "registry_version": DEFAULT_REGISTRY_VERSION,
            "param_schema": {
                "op": {"type": "enum", "enum_values": ["log", "show", "diff", "status"], "required": True},
                "ref": {"type": "git_object_sha", "required": False},
                "path": {"type": "path", "required": False},
                "max_count": {"type": "integer", "minimum": 1, "maximum": 100, "required": False},
            },
            "allowed_path_scope": ["."],
            "net_default": "none",
            "produces": ["stdout"],
        },
        {
            "tool": "test_run",
            "exec_mode": "argv",
            "registry_version": DEFAULT_REGISTRY_VERSION,
            "param_schema": {
                "suite": {"type": "enum", "enum_values": ["baseline", "catalog", "retriever", "api_query", "all"], "required": True},
                "verbose": {"type": "boolean", "required": False},
            },
            "allowed_path_scope": ["."],
            "net_default": "none",
            "produces": ["stdout", "exit_code"],
        },
        {
            "tool": "lint",
            "exec_mode": "argv",
            "registry_version": DEFAULT_REGISTRY_VERSION,
            "param_schema": {
                "target": {"type": "path", "required": True},
            },
            "allowed_path_scope": ["."],
            "net_default": "none",
            "produces": ["stdout", "exit_code"],
        },
        {
            "tool": "file_edit_local",
            "exec_mode": "argv",
            "registry_version": DEFAULT_REGISTRY_VERSION,
            "param_schema": {
                "file": {"type": "path", "required": True},
                "mode": {"type": "enum", "enum_values": ["create", "append", "replace_block"], "required": True},
                "expected_prev_digest": {
                    "type": "content_digest", "required": True,
                    "description": "CAS 写守卫:现内容摘要不符 → EXEC_ARGS_INVALID,防覆盖",
                },
                "content": {"type": "text", "max_length": 262144, "required": True},
            },
            "allowed_path_scope": ["."],
            "net_default": "none",
            "produces": ["file_written"],
        },
    ]


# ── limit policy (step ⑥) ──────────────────────────────────────────────────

class LimitPolicy:
    """Policy caps applied on top of the ExecSpec schema bounds (step ⑥)."""

    def __init__(
        self,
        *,
        max_pids: int = 64,
        max_memory_mb: int = 2048,
        max_output_bytes: int = 1024 * 1024,
        timeout_max_ms: int = 600000,
    ):
        for name, value in (("max_pids", max_pids), ("max_memory_mb", max_memory_mb),
                            ("max_output_bytes", max_output_bytes), ("timeout_max_ms", timeout_max_ms)):
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ValueError(f"LimitPolicy.{name} must be a positive integer")
        self.max_pids = max_pids
        self.max_memory_mb = max_memory_mb
        self.max_output_bytes = max_output_bytes
        self.timeout_max_ms = timeout_max_ms


def enforce_output_limit(output: bytes, declared_max_output_bytes: int) -> dict[str, Any]:
    """§C-14 v1.0.1 mapping note (N17c): over-output is a failure, never a pass.

    Retains the first min(declared max_output_bytes, 64 KiB) bytes and
    attaches the declared/retained/dropped marker; 超限输出不得静默丢弃后
    放行.
    """
    if not isinstance(output, bytes):
        raise TypeError("output must be bytes")
    if not isinstance(declared_max_output_bytes, int) or declared_max_output_bytes < 1:
        raise ValueError("declared_max_output_bytes must be a positive integer")
    if len(output) <= declared_max_output_bytes:
        return {"status": "ok", "output": output, "truncation": None}
    retained = output[: min(declared_max_output_bytes, TRUNCATION_RETAIN_CAP)]
    return {
        "status": "limit_exceeded",
        "output": retained,
        "truncation": {
            "declared": declared_max_output_bytes,
            "retained": len(retained),
            "dropped": len(output) - len(retained),
        },
    }


def map_run_outcome(outcome: Mapping[str, Any], *, declared_max_output_bytes: int) -> dict[str, Any]:
    """Map a sandbox-adapter run outcome to the C-14 result/error surface.

    Pure function so the EXEC_TIMEOUT / EXEC_LIMIT_EXCEEDED paths are
    contract-tested now; the real sandbox adapter that *produces* these
    outcomes is the N17 [T4] leg, gated on the WSL probes. An outcome is
    never upgraded to pass: timeout/limit map to a retryable(预算内)
    error object with the status recorded.
    """
    status = outcome.get("status")
    result: dict[str, Any] = {"status": status, "error": None, "truncation": None, "output": b""}
    if status == "timeout":
        result["error"] = {
            "code": "EXEC_TIMEOUT", "retryable": True, "escalate": False,
            "detail": {"subcode": "NAMESPACE_TERMINATED"},
        }
        return result
    limited = outcome.get("limit")  # "memory" | "pids" | None
    if status == "limit_exceeded" or limited:
        result["error"] = {
            "code": "EXEC_LIMIT_EXCEEDED", "retryable": True, "escalate": False,
            "detail": {"subcode": f"CGROUP_{str(limited or 'memory').upper()}"},
        }
        return result
    if status != "ok":
        raise ValueError(f"unknown run outcome status: {status!r}")
    bounded = enforce_output_limit(outcome.get("output", b""), declared_max_output_bytes)
    result["output"] = bounded["output"]
    result["truncation"] = bounded["truncation"]
    if bounded["status"] == "limit_exceeded":
        result["status"] = "limit_exceeded"
        result["error"] = {
            "code": "EXEC_LIMIT_EXCEEDED", "retryable": True, "escalate": False,
            "detail": {"subcode": "OUTPUT_OVER_LIMIT", **{"truncation": bounded["truncation"]}},
        }
    return result


# ── the gateway ────────────────────────────────────────────────────────────

class ExecGateway:
    """Six-step pre-validation + dry-run dispatch over a pinned registry."""

    def __init__(
        self,
        store: SQLiteEventStore,
        registry: LoadedRegistry,
        *,
        policy_registry_version: str,
        env_whitelist: Iterable[str] = (),
        limits: LimitPolicy | None = None,
        proxy_enabled: bool = False,
        now_fn: Callable[[], datetime] | None = None,
        aux_path: str | Path | None = None,
    ):
        if not isinstance(policy_registry_version, str) or not policy_registry_version:
            raise ValueError("policy_registry_version must be a non-empty string")
        self.store = store
        self.registry = registry
        self.policy_registry_version = policy_registry_version
        self.env_whitelist = frozenset(env_whitelist)
        self.limits = limits or LimitPolicy()
        # Probe P4 gates proxy execution; until it passes the gateway is
        # structurally unable to honor net="proxy_allowlist" (fail-closed).
        self.proxy_enabled = proxy_enabled
        self._now_fn = now_fn or _utc_now
        self.aux_path = str(aux_path) if aux_path is not None else store.db_path + ".exec_aux.sqlite3"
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
        CREATE TABLE IF NOT EXISTS exec_audit(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
          tool TEXT NOT NULL, session_id TEXT, workspace_id TEXT,
          spec_digest TEXT NOT NULL, outcome TEXT NOT NULL CHECK(outcome IN ('accepted','rejected')),
          code TEXT, subcode TEXT, execution TEXT, spawned INTEGER NOT NULL DEFAULT 0,
          argv_json TEXT, detail_json TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS exec_audit_append_only_update
          BEFORE UPDATE ON exec_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        CREATE TRIGGER IF NOT EXISTS exec_audit_append_only_delete
          BEFORE DELETE ON exec_audit BEGIN SELECT RAISE(ABORT, 'AUDIT_APPEND_ONLY'); END;
        """
        with closing(self._aux()) as connection:
            connection.executescript(ddl)

    def _audit(
        self,
        *,
        at: str,
        spec_digest: str,
        tool: str,
        session_id: str | None,
        workspace_id: str | None,
        outcome: str,
        code: str | None = None,
        subcode: str | None = None,
        execution: str | None = None,
        argv: list[str] | None = None,
        detail: Mapping[str, Any] | None = None,
    ) -> None:
        with closing(self._aux()) as connection:
            connection.execute(
                "INSERT INTO exec_audit(at,tool,session_id,workspace_id,spec_digest,outcome,code,subcode,"
                "execution,spawned,argv_json,detail_json) VALUES(?,?,?,?,?,?,?,?,?,0,?,?)",
                (at, tool, session_id, workspace_id, spec_digest, outcome, code, subcode, execution,
                 canonical_json(argv) if argv is not None else None,
                 canonical_json(dict(detail) if detail else {})),
            )

    def audit_entries(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        query = ("SELECT seq, at, tool, session_id, workspace_id, spec_digest, outcome, code, subcode, "
                 "execution, spawned, argv_json, detail_json FROM exec_audit ORDER BY seq")
        if limit is not None:
            query += f" LIMIT {int(limit)}"
        with closing(self._aux()) as connection:
            rows = connection.execute(query).fetchall()
        return [
            {
                "seq": row["seq"], "at": row["at"], "tool": row["tool"], "session_id": row["session_id"],
                "workspace_id": row["workspace_id"], "spec_digest": row["spec_digest"],
                "outcome": row["outcome"], "code": row["code"], "subcode": row["subcode"],
                "execution": row["execution"], "spawned": int(row["spawned"]),
                "argv": json.loads(row["argv_json"]) if row["argv_json"] else None,
                "detail": json.loads(row["detail_json"]),
            }
            for row in rows
        ]

    # ── helpers ──────────────────────────────────────────────────────────

    def _reject(self, exc: ExecGatewayError, *, at: str, spec_digest: str, tool: str,
                session_id: str | None, workspace_id: str | None) -> None:
        self._audit(at=at, spec_digest=spec_digest, tool=tool, session_id=session_id,
                    workspace_id=workspace_id, outcome="rejected", code=exc.code,
                    subcode=exc.subcode, detail={"message": str(exc), **exc.detail})
        raise exc

    def _workspace(self, workspace_id: str) -> dict[str, Any]:
        with closing(self._store_conn()) as connection:
            row = connection.execute(
                "SELECT version, state_json FROM objects WHERE object_type='Workspace' AND object_id=?",
                (workspace_id,),
            ).fetchone()
        if row is None:
            raise ExecGatewayError("PERM_RESOURCE", "Workspace does not exist", subcode="WORKSPACE_MISSING")
        return {"version": int(row["version"]), "snapshot": json.loads(row["state_json"])}

    def _store_conn(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.store.db_path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    # ── validation steps (§C-04 frozen order; any failure = whole reject) ─

    SPEC_KEYS = frozenset({
        "spec_version", "session_id", "tool", "args", "cwd", "env", "net",
        "timeout_ms", "limits", "fence_generation",
    })

    def _step0_request_shape(self, spec: Mapping[str, Any]) -> str:
        if not isinstance(spec, Mapping):
            raise ExecGatewayError("EXEC_ARGS_INVALID", "ExecSpec must be an object", subcode="EXEC_SPEC_MALFORMED")
        missing = self.SPEC_KEYS - set(spec)
        extra = set(spec) - self.SPEC_KEYS
        if missing or extra:
            raise ExecGatewayError(
                "EXEC_ARGS_INVALID",
                f"ExecSpec field mismatch; missing={sorted(missing)}, extra={sorted(extra)}",
                subcode="EXEC_SPEC_MALFORMED",
            )
        if spec["spec_version"] != SPEC_VERSION:
            raise ExecGatewayError(
                "EXEC_ARGS_INVALID", f"spec_version must be {SPEC_VERSION!r}", subcode="EXEC_SPEC_MALFORMED",
            )
        session_id = spec["session_id"]
        if not isinstance(session_id, str) or not UUID_PATTERN.match(session_id):
            raise ExecGatewayError(
                "EXEC_ARGS_INVALID", "session_id must be a normalized UUIDv4", subcode="EXEC_SPEC_SESSION_INVALID",
            )
        return session_id

    def _step1_tool(self, spec: Mapping[str, Any]) -> dict[str, Any]:
        tool = spec.get("tool")
        if not isinstance(tool, str) or not TOOL_PATTERN.match(tool):
            raise ExecGatewayError(
                "EXEC_TOOL_UNKNOWN", f"tool name {tool!r} violates the tool pattern", subcode="TOOL_NAME_INVALID",
            )
        if self.registry.version != self.policy_registry_version:
            raise ExecGatewayError(
                "EXEC_TOOL_UNKNOWN",
                f"policy fixed registry_version {self.policy_registry_version!r} but the loaded snapshot is "
                f"{self.registry.version!r} (策略-执行版本一致,派发前拦截)",
                subcode="REGISTRY_VERSION_MISMATCH",
            )
        entry = self.registry.tool(tool)
        if entry is None:
            raise ExecGatewayError(
                "EXEC_TOOL_UNKNOWN", f"tool {tool!r} is not in registry {self.registry.version}",
                subcode="TOOL_UNREGISTERED",
            )
        return entry

    def _step2_args(self, spec: Mapping[str, Any], entry: Mapping[str, Any]) -> dict[str, Any]:
        args = spec.get("args")
        if not isinstance(args, dict):
            raise ExecGatewayError("EXEC_ARGS_INVALID", "args must be an object", subcode="ARG_SHAPE_INVALID")
        param_schema = entry["param_schema"]
        unknown = set(args) - set(param_schema)
        if unknown:
            raise ExecGatewayError(
                "EXEC_ARGS_INVALID", f"unknown arg fields {sorted(unknown)}", subcode="ARG_UNKNOWN_FIELD",
            )
        missing = sorted(
            name for name, compiled in param_schema.items()
            if compiled["field"]["required"] and name not in args
        )
        if missing:
            raise ExecGatewayError(
                "EXEC_ARGS_INVALID", f"missing required args {missing}", subcode="ARG_REQUIRED_MISSING",
            )
        for name, value in args.items():
            param_schema[name]["validate"](value)
        return args

    def _step3(self, session_id: str, fence_generation: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        """Resolve the session's lease and enforce the fencing generation.

        The ExecSpec carries no workspace field (additionalProperties:false),
        so the workspace is the one whose live lease the session holds; the
        cwd/path checks then pin execution inside that workspace.
        """
        if not isinstance(fence_generation, int) or isinstance(fence_generation, bool) or fence_generation < 1:
            raise ExecGatewayError(
                "EXEC_FENCE_STALE", "fence_generation must be a positive integer",
                subcode="FENCE_GENERATION_INVALID",
            )
        candidates = []
        with closing(self._store_conn()) as connection:
            rows = connection.execute(
                "SELECT object_id, state_json FROM objects WHERE object_type='Lease'",
            ).fetchall()
        for row in rows:
            snapshot = json.loads(row["state_json"])
            if snapshot.get("holder_session_id") == session_id and snapshot.get("state") in LIVE_LEASE_STATES:
                candidates.append({"workspace_id": row["object_id"], "snapshot": snapshot})
        if len(candidates) == 0:
            raise ExecGatewayError(
                "EXEC_FENCE_STALE", "session holds no live lease", subcode="FENCE_NO_LEASE",
            )
        if len(candidates) > 1:
            raise ExecGatewayError(
                "PERM_RESOURCE", "session holds several live leases; binding is ambiguous",
                subcode="FENCE_AMBIGUOUS_LEASE",
            )
        workspace = self._workspace(candidates[0]["workspace_id"])
        freeze_status = workspace["snapshot"]["freeze_status"]
        if freeze_status != "none":
            # §C-08: 冻结后拒一切写 — a frozen workspace admits no execution,
            # checked before the generation comparison (从严).
            raise ExecGatewayError(
                "PERM_RESOURCE", f"workspace freeze_status={freeze_status}; 拒一切写",
                subcode="WORKSPACE_QUARANTINED" if freeze_status == "quarantined" else "WORKSPACE_ARCHIVED",
            )
        lease = candidates[0]["snapshot"]
        if lease["generation"] != fence_generation:
            raise ExecGatewayError(
                "EXEC_FENCE_STALE",
                f"fence_generation {fence_generation} != current lease generation {lease['generation']}",
                subcode="FENCE_GENERATION_MISMATCH",
            )
        return workspace, lease

    def _step4_paths(self, spec: Mapping[str, Any], entry: Mapping[str, Any],
                     args: Mapping[str, Any], workspace: Mapping[str, Any]) -> None:
        worktree = workspace["snapshot"]["worktree_path"]
        try:
            worktree_real = os.path.realpath(worktree)
        except OSError as exc:  # pragma: no cover — defensive
            raise ExecGatewayError(
                "EXEC_PATH_ESCAPE", f"worktree path unresolvable: {exc}", subcode="WORKTREE_UNRESOLVABLE",
            ) from exc
        cwd = spec.get("cwd")
        if not isinstance(cwd, str) or not cwd:
            raise ExecGatewayError("EXEC_PATH_ESCAPE", "cwd must be a non-empty string", subcode="CWD_INVALID")
        if os.path.realpath(cwd) != worktree_real:
            raise ExecGatewayError(
                "EXEC_PATH_ESCAPE", "cwd must be the leased workspace worktree", subcode="CWD_OUTSIDE_WORKSPACE",
            )
        scope_roots = [
            os.path.realpath(os.path.join(worktree, scope)) for scope in entry["allowed_path_scope"]
        ]
        for name, value in args.items():
            if entry["param_schema"][name]["field"]["type"] != "path":
                continue
            self._check_path_arg(name, value, worktree_real, scope_roots)

    @staticmethod
    def _check_path_arg(name: str, value: str, worktree_real: str, scope_roots: list[str]) -> None:
        if os.path.isabs(value):
            raise ExecGatewayError(
                "EXEC_PATH_ESCAPE", f"args.{name}: absolute paths are refused", subcode="ABSOLUTE_PATH",
            )
        parts = Path(value).parts
        if ".." in parts:
            raise ExecGatewayError(
                "EXEC_PATH_ESCAPE", f"args.{name}: '..' components are refused", subcode="DOTDOT_COMPONENT",
            )
        if not parts:
            raise ExecGatewayError("EXEC_PATH_ESCAPE", f"args.{name}: empty path", subcode="EMPTY_PATH")
        resolved = os.path.realpath(os.path.join(worktree_real, value))
        inside_worktree = resolved == worktree_real or resolved.startswith(worktree_real + os.sep)
        if not inside_worktree:
            raise ExecGatewayError(
                "EXEC_PATH_ESCAPE", f"args.{name}: realpath escapes the worktree", subcode="SYMLINK_ESCAPE",
            )
        if not any(resolved == root or resolved.startswith(root + os.sep) for root in scope_roots):
            raise ExecGatewayError(
                "EXEC_PATH_ESCAPE", f"args.{name}: outside allowed_path_scope", subcode="OUT_OF_SCOPE",
            )

    def _step5_env(self, spec: Mapping[str, Any]) -> None:
        env = spec.get("env")
        if not isinstance(env, dict):
            raise ExecGatewayError("EXEC_ARGS_INVALID", "env must be an object", subcode="ENV_SHAPE_INVALID")
        for key, value in env.items():
            if not isinstance(key, str) or not ENV_KEY_PATTERN.match(key):
                raise ExecGatewayError(
                    "PERM_ENV", f"env key {key!r} violates the key pattern", subcode="ENV_KEY_INVALID",
                )
            if key not in self.env_whitelist:
                raise ExecGatewayError(
                    "PERM_ENV", f"env key {key!r} is not whitelisted by policy", subcode="ENV_KEY_NOT_WHITELISTED",
                )
            if value != "provided":
                raise ExecGatewayError(
                    "PERM_ENV", f"env value for {key!r} must be exactly 'provided'",
                    subcode="ENV_VALUE_NOT_PROVIDED",
                )

    def _step6_limits_and_net(self, spec: Mapping[str, Any]) -> None:
        limits = spec.get("limits")
        if not isinstance(limits, dict) or set(limits) != {"max_pids", "max_memory_mb", "max_output_bytes"}:
            raise ExecGatewayError(
                "EXEC_ARGS_INVALID",
                "limits must carry exactly {max_pids, max_memory_mb, max_output_bytes}",
                subcode="LIMITS_SHAPE_INVALID",
            )
        schema_minimums = (("max_pids", 1), ("max_memory_mb", 64), ("max_output_bytes", 1024))
        for name, floor in schema_minimums:
            declared = limits[name]
            if not isinstance(declared, int) or isinstance(declared, bool):
                raise ExecGatewayError(
                    "EXEC_ARGS_INVALID", f"limits.{name} must be an integer", subcode="LIMITS_SHAPE_INVALID",
                )
            if declared < floor:
                raise ExecGatewayError(
                    "EXEC_ARGS_INVALID", f"limits.{name}={declared} is below the schema minimum {floor}",
                    subcode="LIMITS_SHAPE_INVALID",
                )
        caps = (
            ("max_pids", limits["max_pids"], self.limits.max_pids, "PIDS_OVER_POLICY"),
            ("max_memory_mb", limits["max_memory_mb"], self.limits.max_memory_mb, "MEMORY_OVER_POLICY"),
            ("max_output_bytes", limits["max_output_bytes"], self.limits.max_output_bytes, "OUTPUT_OVER_POLICY"),
        )
        for name, declared, cap, subcode in caps:
            if declared > cap:
                raise ExecGatewayError(
                    "EXEC_LIMIT_EXCEEDED",
                    f"declared limits.{name}={declared} exceeds the policy cap {cap}",
                    subcode=subcode, retryable=True,
                )
        timeout_ms = spec.get("timeout_ms")
        if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool):
            raise ExecGatewayError(
                "EXEC_ARGS_INVALID", "timeout_ms must be an integer", subcode="TIMEOUT_SHAPE_INVALID",
            )
        if not 1000 <= timeout_ms <= 600000:
            raise ExecGatewayError(
                "EXEC_ARGS_INVALID", "timeout_ms must be within [1000, 600000] (ExecSpec schema)",
                subcode="TIMEOUT_SHAPE_INVALID",
            )
        if timeout_ms > self.limits.timeout_max_ms:
            raise ExecGatewayError(
                "EXEC_LIMIT_EXCEEDED",
                f"declared timeout_ms={timeout_ms} exceeds the policy window {self.limits.timeout_max_ms}",
                subcode="TIMEOUT_OVER_POLICY", retryable=True,
            )
        net = spec.get("net")
        if net not in ("none", "proxy_allowlist"):
            raise ExecGatewayError(
                "EXEC_ARGS_INVALID", "net must be 'none' or 'proxy_allowlist'", subcode="NET_INVALID",
            )
        if net == "proxy_allowlist" and not self.proxy_enabled:
            raise ExecGatewayError(
                "PERM_CONDITION",
                "net=proxy_allowlist requires WSL probe P4; the proxy path is BLOCKED (不降级)",
                subcode="NET_PROXY_UNAVAILABLE",
            )

    # ── execution (dry-run backend until probes pass) ────────────────────

    def exec_spec(self, spec: Mapping[str, Any]) -> dict[str, Any]:
        """Validate and (dry-run) dispatch one ExecSpec. 先拒后执行.

        Rejection raises :class:`ExecGatewayError` after appending the
        rejection to the audit ledger — with zero spawned processes and
        zero writes. Acceptance returns the dry-run result: the argv plan
        the post-probe adapter would dispatch (never a shell string) and,
        for file_edit_local, the verified CAS digest; dry-run writes
        nothing.
        """
        at = _iso(self._now_fn())
        spec_digest = hashlib.sha256(canonical_json(dict(spec)).encode("utf-8")).hexdigest()
        tool_name = spec.get("tool") if isinstance(spec, Mapping) else None
        tool_label = tool_name if isinstance(tool_name, str) else "<none>"
        session_label = spec.get("session_id") if isinstance(spec, Mapping) else None
        session_label = session_label if isinstance(session_label, str) else None
        workspace_id: str | None = None
        try:
            session_id = self._step0_request_shape(spec)
            entry = self._step1_tool(spec)
            args = self._step2_args(spec, entry)
            workspace, lease = self._step3(session_id, spec["fence_generation"])
            workspace_id = workspace["snapshot"]["workspace_id"]
            self._step4_paths(spec, entry, args, workspace)
            self._step5_env(spec)
            self._step6_limits_and_net(spec)
            cas = None
            if spec["tool"] == "file_edit_local":
                # §C-04 CAS 写守卫: last pre-write check, still zero-spawn
                # zero-write; a mismatch is a rejection (EXEC_ARGS_INVALID).
                cas = self._cas_check(args, workspace["snapshot"]["worktree_path"])
        except ExecGatewayError as exc:
            self._reject(exc, at=at, spec_digest=spec_digest, tool=tool_label,
                         session_id=session_label, workspace_id=workspace_id)
            raise  # unreachable; _reject raises

        argv = self._argv_plan(spec["tool"], args, workspace["snapshot"]["worktree_path"])
        detail: dict[str, Any] = {"execution": "dry_run", "cas": cas}
        self._audit(at=at, spec_digest=spec_digest, tool=spec["tool"], session_id=session_label,
                    workspace_id=workspace_id, outcome="accepted", execution="dry_run",
                    argv=argv, detail={"message": "dry-run dispatch; no process spawned", **detail})
        return {
            "status": "ok",
            "execution": "dry_run",
            "tool": spec["tool"],
            "argv": argv,
            "workspace_id": workspace_id,
            "lease_generation": lease["generation"],
            "cas": detail["cas"],
            "spawned": 0,
            "note": "dry-run toolset (fleet.tools.dryrun.v1); WSL probes P1–P5 pending",
        }

    @staticmethod
    def _cas_check(args: Mapping[str, Any], worktree: str) -> dict[str, Any]:
        """§C-04 CAS 写守卫 — digest match is verified, dry-run writes nothing."""
        target = Path(worktree) / args["file"]
        current = target.read_bytes() if target.is_file() else b""
        actual = hashlib.sha256(current).hexdigest()
        if actual != args["expected_prev_digest"]:
            raise ExecGatewayError(
                "EXEC_ARGS_INVALID",
                f"CAS 写守卫: current content digest {actual} != expected_prev_digest "
                f"{args['expected_prev_digest']} (防覆盖)",
                subcode="CAS_DIGEST_MISMATCH",
            )
        return {
            "verified": True,
            "current_digest": actual,
            "mode": args["mode"],
            "would_write_bytes": len(args["content"].encode("utf-8")),
            "wrote": False,
        }

    @staticmethod
    def _argv_plan(tool: str, args: Mapping[str, Any], worktree: str) -> list[str]:
        """The argv tuple the post-probe adapter would dispatch (no shell).

        Only argv token lists are producible; the adapter passes them to
        subprocess with shell=False. git_read maps 1:1 onto git; test_run
        and lint carry operator-replaceable prefixes (frozen here as the
        dry-run defaults; exact dispatch belongs to the S3 adapter).
        file_edit_local is a gateway-local write, not a process: the plan
        records the op tokens for the audit trail.
        """
        if tool == "git_read":
            argv = ["git", args["op"]]
            if args.get("max_count") is not None:
                argv.append(f"--max-count={args['max_count']}")
            if args.get("ref") is not None:
                argv.append(args["ref"])
            if args.get("path") is not None:
                argv.extend(["--", args["path"]])
            return argv
        if tool == "test_run":
            argv = ["python", "-m", "unittest", "discover"]
            if args.get("suite") not in (None, "all"):
                argv.extend(["-s", f"tests/{args['suite']}"])
            if args.get("verbose"):
                argv.append("-v")
            return argv
        if tool == "lint":
            return ["python", "-m", "py_compile", args["target"]]
        if tool == "file_edit_local":
            return ["file_edit_local", args["mode"], args["file"]]
        raise ValueError(f"no argv plan for tool {tool!r}")  # pragma: no cover

    # ── read channel for N06-style flow tests ────────────────────────────

    def rejection_count(self) -> int:
        with closing(self._aux()) as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n FROM exec_audit WHERE outcome='rejected'",
            ).fetchone()
        return int(row["n"])
