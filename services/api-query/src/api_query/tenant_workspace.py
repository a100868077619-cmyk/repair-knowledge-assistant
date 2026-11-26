"""Independent-tenant minimal workspace (维修技术主动到工位 第三阶段).

Scope of this module (2026-11-26):

- Tenant identity is a *per-request assertion* supplied by an entry gateway
  (middle-platform gateway or a future independent-tenant gateway). This
  service never creates, stores, or verifies production identities, passwords,
  billing accounts, or business workorders.
- Temporary repair tasks are task-private evidence workspace state: vehicle
  context + intent + confirmed facts + pending items + reading progress.
  They deliberately have NO workorder lifecycle (no 完工/交车/质检/回访).
- Usage support is an *evidence ledger* of underlying operations with
  idempotency keys so callers can dedupe metering. It is NOT billing.
- Channel licenses: the per-request ``allowed_document_ids`` allowlist of the
  authorized technical-card channel stays the license decision surface. For
  original-page opening this module evaluates an explicit per-document demo
  license table (isolated tests only); everything not recorded is denied
  fail-closed. Real tenant opening additionally requires the gateway
  assertion interface, which does not exist yet, so production-shaped routes
  stay blocked (503) until configured.
"""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

WORKSPACE_DATA_DIRNAME = "tenant-workspace"
TASKS_FILENAME = "tasks.jsonl"
USAGE_FILENAME = "usage-events.jsonl"

ASSERTION_HEADER = "X-RKA-Tenant-Assertion"
CHANNEL_MIDDLE_PLATFORM = "middle_platform"
CHANNEL_INDEPENDENT = "independent"
DEMO_CHANNEL = "independent_demo"

VISIBILITY_TASK_PRIVATE = "task_private"
VISIBILITY_STORE_PRIVATE = "store_private"
VISIBILITY_ENTERPRISE_SHARED = "enterprise_shared"
ALLOWED_VISIBILITIES = {
    VISIBILITY_TASK_PRIVATE,
    VISIBILITY_STORE_PRIVATE,
    VISIBILITY_ENTERPRISE_SHARED,
}

TASK_STATUS_OPEN = "open"
TASK_STATUS_ARCHIVED = "archived"

LICENSE_ACTIVE = "active"
LICENSE_EXPIRED = "license_expired"
LICENSE_CHANNEL_NOT_LICENSED = "license_channel_not_licensed"
LICENSE_TENANT_NOT_LICENSED = "license_tenant_not_licensed"
LICENSE_NOT_RECORDED = "license_not_recorded"

SUBSCRIPTION_ACTIVE = "active"
SUBSCRIPTION_EXPIRED = "expired"


class TenantWorkspaceError(Exception):
    """Fail-closed tenant workspace rejection with a stable error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso_now() -> str:
    return _utc_now().isoformat()


def _require_non_empty_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise TenantWorkspaceError(
            "tenant_assertion_invalid",
            f"tenant assertion field {field} must be non-empty trimmed text",
        )
    return value


def parse_tenant_assertion(raw: Any) -> dict[str, Any]:
    """Parse and validate a gateway tenant assertion. Fail-closed.

    The assertion is a JSON object carried by the gateway on every request.
    It is *asserted membership*, not an authenticated session: in production
    the gateway must authenticate the member and sign/pin this assertion to
    the internal token channel. That interface does not exist yet, which is
    exactly why production-shaped routes stay fail-closed.
    """
    if not isinstance(raw, dict):
        raise TenantWorkspaceError("tenant_assertion_invalid", "tenant assertion must be a JSON object")
    tenant = raw.get("tenant")
    store = raw.get("store")
    member = raw.get("member")
    entitlements = raw.get("entitlements")
    if not isinstance(tenant, dict) or not isinstance(store, dict) or not isinstance(member, dict):
        raise TenantWorkspaceError(
            "tenant_assertion_invalid", "tenant assertion requires tenant/store/member objects"
        )
    channel = raw.get("channel")
    if channel not in {CHANNEL_MIDDLE_PLATFORM, CHANNEL_INDEPENDENT, DEMO_CHANNEL}:
        raise TenantWorkspaceError("tenant_assertion_invalid", "tenant assertion channel is unknown")
    subscription_state = tenant.get("subscription_state")
    if subscription_state not in {SUBSCRIPTION_ACTIVE, SUBSCRIPTION_EXPIRED}:
        raise TenantWorkspaceError(
            "tenant_assertion_invalid", "tenant subscription_state must be active or expired"
        )
    roles = member.get("roles")
    if roles is None:
        roles = []
    if not isinstance(roles, list) or any(not isinstance(role, str) for role in roles):
        raise TenantWorkspaceError("tenant_assertion_invalid", "member roles must be a list of strings")
    if entitlements is not None and not isinstance(entitlements, dict):
        raise TenantWorkspaceError("tenant_assertion_invalid", "entitlements must be an object")
    parsed = {
        "tenant_id": _require_non_empty_text(tenant.get("tenant_id"), "tenant.tenant_id"),
        "tenant_name": _require_non_empty_text(tenant.get("tenant_name"), "tenant.tenant_name"),
        "subscription_state": subscription_state,
        "store_id": _require_non_empty_text(store.get("store_id"), "store.store_id"),
        "store_name": _require_non_empty_text(store.get("store_name"), "store.store_name"),
        "member_id": _require_non_empty_text(member.get("member_id"), "member.member_id"),
        "member_name": _require_non_empty_text(member.get("member_name"), "member.member_name"),
        "roles": [str(role) for role in roles],
        "channel": channel,
        "entitlements": {
            "knowledge_base": bool(entitlements.get("knowledge_base")) if entitlements else False,
        },
    }
    if member.get("active") is False:
        raise TenantWorkspaceError("tenant_member_not_active", "asserted member is not active")
    return parsed


def has_knowledge_entitlement(context: dict[str, Any]) -> bool:
    return bool(context.get("entitlements", {}).get("knowledge_base"))


# ---------------------------------------------------------------------------
# Isolated demo identity directory (TEST/DEMO ONLY - never production).
# 隔离模拟身份：仅在回环 demo 门禁开启时可用；不是生产身份接口。
# ---------------------------------------------------------------------------

DEMO_DIRECTORY: dict[str, Any] = {
    "tenants": {
        "tenant-a": {"tenant_name": "演示租户A", "subscription_state": SUBSCRIPTION_ACTIVE},
        "tenant-b": {"tenant_name": "演示租户B", "subscription_state": SUBSCRIPTION_ACTIVE},
        "tenant-expired": {
            "tenant_name": "演示租户C-订阅到期",
            "subscription_state": SUBSCRIPTION_EXPIRED,
        },
    },
    "stores": {
        "store-a1": {"tenant_id": "tenant-a", "store_name": "A店一"},
        "store-a2": {"tenant_id": "tenant-a", "store_name": "A店二"},
        "store-b1": {"tenant_id": "tenant-b", "store_name": "B店一"},
        "store-exp1": {"tenant_id": "tenant-expired", "store_name": "C店一"},
    },
    "members": {
        "member-a1-boss": {
            "store_id": "store-a1",
            "member_name": "老板甲（兼技师）",
            "roles": ["owner", "technician"],
            "knowledge_base": True,
            "active": True,
        },
        "member-a1-tech": {
            "store_id": "store-a1",
            "member_name": "技师甲二",
            "roles": ["technician"],
            "knowledge_base": True,
            "active": True,
        },
        "member-a1-exited": {
            "store_id": "store-a1",
            "member_name": "已退出成员",
            "roles": ["technician"],
            "knowledge_base": True,
            "active": False,
        },
        "member-a2-tech": {
            "store_id": "store-a2",
            "member_name": "技师A店二",
            "roles": ["technician"],
            "knowledge_base": True,
            "active": True,
        },
        "member-b1-tech": {
            "store_id": "store-b1",
            "member_name": "技师乙一",
            "roles": ["technician"],
            "knowledge_base": True,
            "active": True,
        },
        "member-exp1-tech": {
            "store_id": "store-exp1",
            "member_name": "技师C一",
            "roles": ["technician"],
            "knowledge_base": True,
            "active": True,
        },
        "member-no-ent": {
            "store_id": "store-a1",
            "member_name": "无知识库权益成员",
            "roles": ["technician"],
            "knowledge_base": False,
            "active": True,
        },
    },
}


def resolve_demo_identity(member_id: str) -> dict[str, Any]:
    """Build a tenant assertion from the isolated demo directory (demo only)."""
    if not isinstance(member_id, str) or not member_id.strip():
        raise TenantWorkspaceError("demo_member_required", "demo_member is required in demo mode")
    member = DEMO_DIRECTORY["members"].get(member_id.strip())
    if member is None:
        raise TenantWorkspaceError("demo_member_unknown", "unknown demo member")
    if member.get("active") is False:
        raise TenantWorkspaceError("tenant_member_not_active", "demo member is not active (已退出)")
    store = DEMO_DIRECTORY["stores"].get(member["store_id"])
    tenant = DEMO_DIRECTORY["tenants"].get(store["tenant_id"])
    return parse_tenant_assertion(
        {
            "tenant": {
                "tenant_id": store["tenant_id"],
                "tenant_name": tenant["tenant_name"],
                "subscription_state": tenant["subscription_state"],
            },
            "store": {"store_id": member["store_id"], "store_name": store["store_name"]},
            "member": {
                "member_id": member_id.strip(),
                "member_name": member["member_name"],
                "roles": member["roles"],
                "active": member["active"],
            },
            "entitlements": {"knowledge_base": bool(member.get("knowledge_base"))},
            "channel": DEMO_CHANNEL,
        }
    )


def demo_members_payload() -> dict[str, Any]:
    """Directory listing for the demo identity switcher (demo only)."""
    members = []
    for member_id, member in sorted(DEMO_DIRECTORY["members"].items()):
        store = DEMO_DIRECTORY["stores"][member["store_id"]]
        tenant = DEMO_DIRECTORY["tenants"][store["tenant_id"]]
        members.append(
            {
                "member_id": member_id,
                "member_name": member["member_name"],
                "store_id": member["store_id"],
                "store_name": store["store_name"],
                "tenant_id": store["tenant_id"],
                "tenant_name": tenant["tenant_name"],
                "roles": member["roles"],
                "knowledge_base": bool(member.get("knowledge_base")),
                "active": member.get("active", True),
                "subscription_state": tenant["subscription_state"],
            }
        )
    return {"demo_only": True, "members": members}


def validate_demo_handoff_target(member_id: str, tenant_id: str) -> dict[str, Any]:
    """Demo-mode target validation: same tenant, still active. Production
    handoff validation is a gateway responsibility (the service keeps no
    member directory), so app.py only wires this validator in demo mode."""
    member = DEMO_DIRECTORY["members"].get(member_id)
    if member is None:
        raise TenantWorkspaceError("tenant_handoff_member_unknown", "handoff target is unknown")
    if member.get("active") is False:
        raise TenantWorkspaceError("tenant_member_not_active", "handoff target is not active")
    store = DEMO_DIRECTORY["stores"][member["store_id"]]
    if store["tenant_id"] != tenant_id:
        raise TenantWorkspaceError(
            "tenant_handoff_cross_tenant", "handoff target must be in the same tenant"
        )
    return member


# ---------------------------------------------------------------------------
# Isolated demo license table (TEST/DEMO ONLY). Keys are real raw-doc oss_keys
# from data/raw-docs/index.jsonl so local browser checks exercise real files.
# Everything not listed here is license_not_recorded -> denied fail-closed.
# ---------------------------------------------------------------------------

DEMO_LICENSES: dict[str, dict[str, Any]] = {
    (
        "raw/brand/aion/series/aion-v/year/2020/system/whole-vehicle/"
        "doc_type/repair_manual/保养操作/维护保养/减速器齿轮油.html"
    ): {
        "label": "AION V 减速器齿轮油（演示许可：双渠道）",
        "channels": [CHANNEL_MIDDLE_PLATFORM, CHANNEL_INDEPENDENT],
        "tenant_ids": ["tenant-a", "tenant-b"],
        "expires_at": None,
    },
    (
        "raw/brand/aion/series/aion-v/year/2020/system/whole-vehicle/"
        "doc_type/repair_manual/保养操作/维护保养/A18售后专用件总成.html"
    ): {
        "label": "AION V A18售后专用件总成（演示许可：仅中台渠道）",
        "channels": [CHANNEL_MIDDLE_PLATFORM],
        "tenant_ids": ["tenant-a"],
        "expires_at": None,
    },
}


def evaluate_document_license(
    license_record: dict[str, Any] | None,
    *,
    context: dict[str, Any],
    channel: str,
    now: Callable[[], datetime] = _utc_now,
) -> dict[str, Any]:
    """Evaluate one per-document license against the asserted tenant/channel.

    Returns a decision dict with ``state`` (one of the LICENSE_* constants)
    plus the fields the client needs to distinguish 订阅到期 vs 资料许可到期.
    Missing record -> license_not_recorded (fail-closed).
    """
    tenant_id = context["tenant_id"]
    if not isinstance(license_record, dict):
        return {"state": LICENSE_NOT_RECORDED, "expires_at": None, "label": ""}
    expires_at = license_record.get("expires_at")
    channels = license_record.get("channels")
    tenant_ids = license_record.get("tenant_ids")
    base = {
        "state": LICENSE_ACTIVE,
        "expires_at": expires_at,
        "label": str(license_record.get("label") or ""),
    }
    if isinstance(channels, list) and channel not in channels:
        return {**base, "state": LICENSE_CHANNEL_NOT_LICENSED}
    if isinstance(tenant_ids, list) and tenant_id not in tenant_ids:
        return {**base, "state": LICENSE_TENANT_NOT_LICENSED}
    if isinstance(expires_at, str) and expires_at.strip():
        try:
            expiry = datetime.fromisoformat(expires_at.strip())
        except ValueError:
            return {**base, "state": LICENSE_NOT_RECORDED, "label": ""}
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if now() >= expiry:
            return {**base, "state": LICENSE_EXPIRED}
    return base


# ---------------------------------------------------------------------------
# Temporary repair task store (JSONL persistence, tenant-scoped visibility)
# ---------------------------------------------------------------------------

def _task_visible_to(
    task: dict[str, Any], context: dict[str, Any], *, include_widened: bool = True
) -> bool:
    """Visibility rules: task_private -> creator + explicit share recipients;
    store_private -> same store; enterprise_shared -> same tenant."""
    if task["tenant_id"] != context["tenant_id"]:
        return False
    member_id = context["member_id"]
    if task["created_by"] == member_id:
        return True
    shared = task.get("shared_with") or []
    if any(entry.get("member_id") == member_id for entry in shared):
        return True
    if not include_widened:
        return False
    visibility = task.get("visibility")
    if visibility == VISIBILITY_ENTERPRISE_SHARED:
        return True
    if visibility == VISIBILITY_STORE_PRIVATE and task["store_id"] == context["store_id"]:
        return True
    return False


def _public_task_view(task: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    return {
        "task_id": task["task_id"],
        "tenant_id": task["tenant_id"],
        "store_id": task["store_id"],
        "created_by": task["created_by"],
        "created_at": task["created_at"],
        "updated_at": task["updated_at"],
        "version": task["version"],
        "status": task["status"],
        "visibility": task["visibility"],
        "is_creator": task["created_by"] == context["member_id"],
        "vehicle": task["vehicle"],
        "intent_text": task["intent_text"],
        "confirmed_facts": task["confirmed_facts"],
        "pending_items": task["pending_items"],
        "reading_progress": task.get("reading_progress") or None,
        "shared_with": task["shared_with"],
        "external_links": task.get("external_links") or [],
    }


class TenantTaskStore:
    """JSONL-backed temp repair task store. Deliberately NOT a workorder
    system: no customer, no plate, no invoice, no completion/QC states."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)
        self.tasks_path = self.base_dir / TASKS_FILENAME
        self._lock = threading.RLock()

    def _load_all(self) -> list[dict[str, Any]]:
        if not self.tasks_path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with self.tasks_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                rows.append(json.loads(line))
        return rows

    def _persist(self, rows: list[dict[str, Any]]) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self.tasks_path.with_suffix(".tmp")
        with tmp_path.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        tmp_path.replace(self.tasks_path)

    def _mutate(
        self, task_id: str, context: dict[str, Any], mutator: Callable[[dict[str, Any]], None]
    ) -> dict[str, Any]:
        with self._lock:
            rows = self._load_all()
            task = self._find(rows, task_id, context)
            expected_version = context.get("expected_version")
            if expected_version is not None and int(expected_version) != task["version"]:
                raise TenantWorkspaceError(
                    "tenant_task_version_stale",
                    "task was updated by another request; reload and retry",
                )
            mutator(task)
            task["version"] = int(task.get("version", 0)) + 1
            task["updated_at"] = _iso_now()
            self._persist(rows)
            return json.loads(json.dumps(task, ensure_ascii=False))

    def _find(self, rows: list[dict[str, Any]], task_id: str, context: dict[str, Any]) -> dict[str, Any]:
        for row in rows:
            if row.get("task_id") == task_id:
                if not _task_visible_to(row, context):
                    raise TenantWorkspaceError(
                        "tenant_task_not_visible", "task does not exist for this member"
                    )
                return row
        raise TenantWorkspaceError("tenant_task_not_found", "task does not exist for this member")

    # -- commands ----------------------------------------------------------

    def create_task(self, context: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        self._require_entitlement(context)
        vehicle = payload.get("vehicle")
        if not isinstance(vehicle, dict):
            raise TenantWorkspaceError("tenant_task_vehicle_required", "vehicle context is required")
        brand_id = _require_non_empty_text(vehicle.get("brand_id"), "vehicle.brand_id")
        series_id = _require_non_empty_text(vehicle.get("series_id"), "vehicle.series_id")
        intent_text = _require_non_empty_text(payload.get("intent_text"), "intent_text")
        visibility = payload.get("visibility") or VISIBILITY_TASK_PRIVATE
        if visibility not in ALLOWED_VISIBILITIES:
            raise TenantWorkspaceError("tenant_task_visibility_invalid", "unknown visibility scope")
        now_text = _iso_now()
        task = {
            "task_id": f"twt_{uuid.uuid4().hex}",
            "tenant_id": context["tenant_id"],
            "store_id": context["store_id"],
            "created_by": context["member_id"],
            "created_at": now_text,
            "updated_at": now_text,
            "version": 1,
            "status": TASK_STATUS_OPEN,
            "visibility": visibility,
            "vehicle": {
                "brand_id": brand_id,
                "series_id": series_id,
                "display": str(vehicle.get("display") or ""),
            },
            "intent_text": intent_text,
            "confirmed_facts": [],
            "pending_items": [],
            "reading_progress": None,
            "shared_with": [],
            "external_links": [],
        }
        with self._lock:
            rows = self._load_all()
            rows.append(task)
            self._persist(rows)
        return _public_task_view(task, context)

    def list_tasks(self, context: dict[str, Any]) -> dict[str, Any]:
        self._require_entitlement(context)
        rows = self._load_all()
        visible = [row for row in rows if _task_visible_to(row, context)]
        visible.sort(key=lambda row: row.get("updated_at", ""), reverse=True)
        return {"tasks": [_public_task_view(row, context) for row in visible]}

    def get_task(self, context: dict[str, Any], task_id: str) -> dict[str, Any]:
        self._require_entitlement(context)
        with self._lock:
            task = self._find(self._load_all(), task_id, context)
        return _public_task_view(task, context)

    def add_fact(self, context: dict[str, Any], task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_entitlement(context)
        text = _require_non_empty_text(payload.get("text"), "text")

        def mutate(task: dict[str, Any]) -> None:
            task["confirmed_facts"].append(
                {
                    "id": f"fact_{uuid.uuid4().hex[:12]}",
                    "text": text,
                    "source_ref": str(payload.get("source_ref") or ""),
                    "confirmed_by": context["member_id"],
                    "confirmed_at": _iso_now(),
                }
            )

        return _public_task_view(self._mutate(task_id, context, mutate), context)

    def add_pending_item(self, context: dict[str, Any], task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_entitlement(context)
        text = _require_non_empty_text(payload.get("text"), "text")

        def mutate(task: dict[str, Any]) -> None:
            task["pending_items"].append(
                {
                    "id": f"pend_{uuid.uuid4().hex[:12]}",
                    "text": text,
                    "created_at": _iso_now(),
                    "resolved_at": None,
                }
            )

        return _public_task_view(self._mutate(task_id, context, mutate), context)

    def resolve_pending_item(
        self, context: dict[str, Any], task_id: str, item_id: str
    ) -> dict[str, Any]:
        self._require_entitlement(context)

        def mutate(task: dict[str, Any]) -> None:
            for item in task["pending_items"]:
                if item["id"] == item_id:
                    item["resolved_at"] = _iso_now()
                    return
            raise TenantWorkspaceError("tenant_task_pending_not_found", "pending item not found")

        return _public_task_view(self._mutate(task_id, context, mutate), context)

    def set_progress(self, context: dict[str, Any], task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_entitlement(context)
        chunk_id = _require_non_empty_text(payload.get("chunk_id"), "chunk_id")

        def mutate(task: dict[str, Any]) -> None:
            task["reading_progress"] = {"chunk_id": chunk_id, "updated_at": _iso_now()}

        return _public_task_view(self._mutate(task_id, context, mutate), context)

    def handoff_task(
        self,
        context: dict[str, Any],
        task_id: str,
        payload: dict[str, Any],
        validate_target: Callable[[str], Any] | None = None,
    ) -> dict[str, Any]:
        """主动交接给同租户有权限成员。授权不随任务转移：接手人之后每一次
        读取受限内容仍需自己的断言与当次许可判定。``validate_target`` 由调用
        方注入（demo=目录校验；生产=网关名册校验），本服务不保存成员名册。"""
        self._require_entitlement(context)
        to_member = payload.get("to_member_id")
        if not isinstance(to_member, str) or not to_member.strip():
            raise TenantWorkspaceError("tenant_handoff_member_required", "to_member_id is required")
        to_member = to_member.strip()
        if to_member == context["member_id"]:
            raise TenantWorkspaceError(
                "tenant_handoff_self", "handoff target is the current member"
            )

        def mutate(task: dict[str, Any]) -> None:
            if task["created_by"] != context["member_id"]:
                raise TenantWorkspaceError(
                    "tenant_handoff_creator_only", "only the creator can hand off a task"
                )
            if validate_target is not None:
                validate_target(to_member)
            if any(entry.get("member_id") == to_member for entry in task["shared_with"]):
                return
            task["shared_with"].append(
                {
                    "member_id": to_member,
                    "granted_by": context["member_id"],
                    "granted_at": _iso_now(),
                }
            )

        return _public_task_view(self._mutate(task_id, context, mutate), context)

    def share_task(self, context: dict[str, Any], task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """企业明确共享 / 门店私有：只能放宽给更明确的范围，需 creator 操作。"""
        self._require_entitlement(context)
        scope = payload.get("scope")
        if scope not in ALLOWED_VISIBILITIES:
            raise TenantWorkspaceError(
                "tenant_share_scope_invalid", "share scope must be store_private or enterprise_shared"
            )

        def mutate(task: dict[str, Any]) -> None:
            if task["created_by"] != context["member_id"]:
                raise TenantWorkspaceError(
                    "tenant_share_creator_only", "only the creator can widen sharing"
                )
            order = {
                VISIBILITY_TASK_PRIVATE: 0,
                VISIBILITY_STORE_PRIVATE: 1,
                VISIBILITY_ENTERPRISE_SHARED: 2,
            }
            if order[scope] <= order[task["visibility"]]:
                raise TenantWorkspaceError(
                    "tenant_share_scope_not_wider", "new scope must be wider than current scope"
                )
            task["visibility"] = scope

        return _public_task_view(self._mutate(task_id, context, mutate), context)

    def archive_task(self, context: dict[str, Any], task_id: str) -> dict[str, Any]:
        self._require_entitlement(context)

        def mutate(task: dict[str, Any]) -> None:
            if task["created_by"] != context["member_id"]:
                raise TenantWorkspaceError(
                    "tenant_archive_creator_only", "only the creator can archive a task"
                )
            task["status"] = TASK_STATUS_ARCHIVED

        return _public_task_view(self._mutate(task_id, context, mutate), context)

    def link_external(
        self, context: dict[str, Any], task_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """正式工单关联临时任务的记录面。只有当前权限与车辆身份足够匹配且
        技师确认后才能记录；本服务不产生工单，也不验证工单号真伪。"""
        self._require_entitlement(context)
        channel = payload.get("channel")
        workorder_ref = _require_non_empty_text(payload.get("workorder_ref"), "workorder_ref")
        if channel not in {CHANNEL_MIDDLE_PLATFORM}:
            raise TenantWorkspaceError(
                "tenant_link_channel_unknown", "external link channel must be middle_platform"
            )
        linked_vehicle = payload.get("vehicle")
        if not isinstance(linked_vehicle, dict):
            raise TenantWorkspaceError(
                "tenant_link_vehicle_required", "workorder vehicle identity is required for matching"
            )

        def mutate(task: dict[str, Any]) -> None:
            if payload.get("technician_confirmed") is not True:
                raise TenantWorkspaceError(
                    "tenant_link_not_confirmed",
                    "technician confirmation is required before linking",
                )
            if task["vehicle"].get("brand_id") != linked_vehicle.get("brand_id") or task[
                "vehicle"
            ].get("series_id") != linked_vehicle.get("series_id"):
                raise TenantWorkspaceError(
                    "tenant_link_vehicle_mismatch",
                    "workorder vehicle does not match the task vehicle; not linking",
                )
            if any(
                link.get("channel") == channel and link.get("workorder_ref") == workorder_ref
                for link in task["external_links"]
            ):
                return
            task["external_links"].append(
                {
                    "channel": channel,
                    "workorder_ref": workorder_ref,
                    "linked_by": context["member_id"],
                    "linked_at": _iso_now(),
                }
            )

        return _public_task_view(self._mutate(task_id, context, mutate), context)

    # -- helpers -----------------------------------------------------------

    @staticmethod
    def _require_entitlement(context: dict[str, Any]) -> None:
        if not has_knowledge_entitlement(context):
            raise TenantWorkspaceError(
                "tenant_entitlement_missing", "knowledge-base entitlement is required"
            )


# ---------------------------------------------------------------------------
# Usage evidence ledger (NOT billing): idempotent underlying-operation receipts
# ---------------------------------------------------------------------------

class UsageLedger:
    """Append-only usage receipts with operation-id dedup.

    - Same ``operation_id`` + same request fingerprint -> the first receipt is
      authoritative; repeat/concurrent/retry calls are marked deduplicated.
    - Same ``operation_id`` with a DIFFERENT fingerprint is a hard conflict
      (caller bug or reuse), never silently counted again.
    - ``trial_start_candidates`` reuses the middle-platform semantics read-only:
      the first *successful* manual open per tenant; failed / denied /
      no-content attempts never start a trial.
    """

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)
        self.events_path = self.base_dir / USAGE_FILENAME
        self._lock = threading.Lock()
        self._fingerprints: dict[str, str] = {}
        self._done: dict[str, dict[str, Any]] = {}
        self._inflight: dict[str, threading.Event] = {}

    def _append(self, event: dict[str, Any]) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        with self._lock:
            with self.events_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")

    def load_events(self) -> list[dict[str, Any]]:
        if not self.events_path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with self.events_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def fingerprint_request(self, payload: dict[str, Any]) -> str:
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def check_operation(self, operation_id: str, fingerprint: str) -> None:
        """Raise when the operation id was already used with another request."""
        with self._lock:
            existing = self._fingerprints.get(operation_id)
            if existing is not None and existing != fingerprint:
                raise TenantWorkspaceError(
                    "tenant_operation_conflict",
                    "operation_id was already used with a different request",
                )

    def wait_for_inflight(self, operation_id: str, timeout: float = 120.0) -> dict[str, Any] | None:
        event = self._inflight.get(operation_id)
        if event is None:
            return None
        event.wait(timeout)
        with self._lock:
            return self._done.get(operation_id)

    def run_deduplicated(
        self,
        operation_id: str,
        fingerprint: str,
        build: Callable[[], dict[str, Any]],
        *,
        kind: str,
        context: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Run ``build`` once per operation id; concurrent callers wait for the
        first result instead of double-counting the underlying operation."""
        self.check_operation(operation_id, fingerprint)
        with self._lock:
            prior = self._done.get(operation_id)
            if prior is not None:
                return prior, {
                    "operation_id": operation_id,
                    "deduplicated": True,
                    "kind": kind,
                }
            inflight = self._inflight.get(operation_id)
            if inflight is None:
                inflight = threading.Event()
                self._inflight[operation_id] = inflight
                owner = True
            else:
                owner = False
        if not owner:
            prior = self.wait_for_inflight(operation_id)
            if prior is not None:
                return prior, {
                    "operation_id": operation_id,
                    "deduplicated": True,
                    "kind": kind,
                }
            raise TenantWorkspaceError(
                "tenant_operation_retry_needed",
                "the first attempt for this operation failed; retry with the same operation_id",
            )
        try:
            result = build()
        except Exception:
            with self._lock:
                failed_event = self._inflight.pop(operation_id, None)
            if failed_event is not None:
                failed_event.set()
            raise
        usage = {
            "operation_id": operation_id,
            "deduplicated": False,
            "kind": kind,
        }
        with self._lock:
            self._done[operation_id] = result
            self._fingerprints[operation_id] = fingerprint
            finished_event = self._inflight.pop(operation_id, None)
        if finished_event is not None:
            finished_event.set()
        return result, usage

    def record_event(
        self,
        *,
        kind: str,
        outcome: str,
        context: dict[str, Any],
        operation_id: str = "",
        task_id: str = "",
        document_key: str = "",
        deduplicated: bool = False,
        detail: str = "",
    ) -> dict[str, Any]:
        event = {
            "event_id": f"use_{uuid.uuid4().hex}",
            "kind": kind,
            "outcome": outcome,
            "at": _iso_now(),
            "tenant_id": context["tenant_id"],
            "store_id": context["store_id"],
            "member_id": context["member_id"],
            "channel": context["channel"],
            "operation_id": operation_id,
            "task_id": task_id,
            "document_key": document_key,
            "deduplicated": deduplicated,
            "detail": detail,
        }
        self._append(event)
        return event

    def trial_start_candidates(self, tenant_id: str | None = None) -> list[dict[str, Any]]:
        """Read-only derivation: first SUCCESSFUL manual open per tenant.
        失败/拒绝/无内容不触发；与中台“首次成功打开手册”语义对齐。"""
        first_by_tenant: dict[str, dict[str, Any]] = {}
        for event in self.load_events():
            if event.get("kind") != "manual_open" or event.get("outcome") != "success":
                continue
            if event.get("deduplicated"):
                continue
            tid = event.get("tenant_id")
            if tenant_id is not None and tid != tenant_id:
                continue
            current = first_by_tenant.get(tid)
            if current is None or event.get("at", "") < current.get("at", ""):
                first_by_tenant[tid] = event
        return [
            {
                "tenant_id": tid,
                "event_id": event["event_id"],
                "at": event["at"],
                "member_id": event.get("member_id"),
                "document_key": event.get("document_key"),
            }
            for tid, event in sorted(first_by_tenant.items())
        ]

    def summary(self, context: dict[str, Any]) -> dict[str, Any]:
        events = [row for row in self.load_events() if row.get("tenant_id") == context["tenant_id"]]
        deduped = [row for row in events if row.get("deduplicated")]
        return {
            "tenant_id": context["tenant_id"],
            "event_count": len(events),
            "deduplicated_count": len(deduped),
            "trial_start_candidates": self.trial_start_candidates(context["tenant_id"]),
            "receipt_only": True,
            "note": "本清单只是底层操作回执，不构成账务结论；账务验收需调用方出具可核对回执。",
        }
