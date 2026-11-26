from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages/retriever"))
sys.path.insert(0, str(ROOT / "services/api-query/src"))

import api_query.app as api_module
from api_query.app import create_handler
from api_query.tenant_workspace import (
    DEMO_DIRECTORY,
    DEMO_LICENSES,
    LICENSE_CHANNEL_NOT_LICENSED,
    LICENSE_EXPIRED,
    LICENSE_NOT_RECORDED,
    LICENSE_TENANT_NOT_LICENSED,
    SUBSCRIPTION_ACTIVE,
    SUBSCRIPTION_EXPIRED,
    TenantTaskStore,
    TenantWorkspaceError,
    UsageLedger,
    demo_members_payload,
    evaluate_document_license,
    parse_tenant_assertion,
    resolve_demo_identity,
    validate_demo_handoff_target,
)

LICENSED_KEY = next(
    key for key, record in DEMO_LICENSES.items() if "tenant-a" in record["tenant_ids"] and len(record["channels"]) > 1
)
MIDDLE_PLATFORM_ONLY_KEY = next(
    key for key, record in DEMO_LICENSES.items() if record["channels"] == ["middle_platform"]
)


def assertion_a_boss() -> dict:
    return resolve_demo_identity("member-a1-boss")


def assertion_a_tech() -> dict:
    return resolve_demo_identity("member-a1-tech")


def assertion_a2() -> dict:
    return resolve_demo_identity("member-a2-tech")


def assertion_b1() -> dict:
    return resolve_demo_identity("member-b1-tech")


class TenantAssertionTests(unittest.TestCase):
    def test_demo_identity_resolution_contains_identity_fields(self) -> None:
        context = assertion_a_boss()
        self.assertEqual(context["tenant_id"], "tenant-a")
        self.assertEqual(context["store_id"], "store-a1")
        self.assertEqual(context["member_id"], "member-a1-boss")
        self.assertTrue(context["entitlements"]["knowledge_base"])
        self.assertEqual(context["subscription_state"], SUBSCRIPTION_ACTIVE)
        self.assertIn("owner", context["roles"])

    def test_exited_member_is_rejected_fail_closed(self) -> None:
        with self.assertRaises(TenantWorkspaceError) as ctx:
            resolve_demo_identity("member-a1-exited")
        self.assertEqual(ctx.exception.code, "tenant_member_not_active")

    def test_member_without_entitlement_is_parsed_but_flagged(self) -> None:
        context = resolve_demo_identity("member-no-ent")
        self.assertFalse(context["entitlements"]["knowledge_base"])

    def test_unknown_member_rejected(self) -> None:
        with self.assertRaises(TenantWorkspaceError) as ctx:
            resolve_demo_identity("member-nobody")
        self.assertEqual(ctx.exception.code, "demo_member_unknown")

    def test_parse_rejects_malformed_assertions(self) -> None:
        for bad in [None, "text", {}, {"tenant": {}, "store": {}, "member": {}}]:
            with self.assertRaises(TenantWorkspaceError):
                parse_tenant_assertion(bad)

    def test_parse_rejects_unknown_channel_and_subscription(self) -> None:
        base = {
            "tenant": {"tenant_id": "t", "tenant_name": "n", "subscription_state": "active"},
            "store": {"store_id": "s", "store_name": "n"},
            "member": {"member_id": "m", "member_name": "n", "roles": [], "active": True},
            "entitlements": {"knowledge_base": True},
        }
        with self.assertRaises(TenantWorkspaceError):
            parse_tenant_assertion({**base, "channel": "unknown"})
        with self.assertRaises(TenantWorkspaceError):
            parse_tenant_assertion(
                {**base, "channel": "independent", "tenant": {**base["tenant"], "subscription_state": "trial"}}
            )

    def test_demo_directory_lists_exited_state_for_switcher(self) -> None:
        payload = demo_members_payload()
        by_id = {member["member_id"]: member for member in payload["members"]}
        self.assertFalse(by_id["member-a1-exited"]["active"])
        self.assertTrue(by_id["member-no-ent"]["knowledge_base"] is False)
        self.assertEqual(by_id["member-exp1-tech"]["subscription_state"], SUBSCRIPTION_EXPIRED)


class LicenseEvaluationTests(unittest.TestCase):
    def test_licensed_document_is_active_for_same_channel_and_tenant(self) -> None:
        decision = evaluate_document_license(
            DEMO_LICENSES[LICENSED_KEY], context=assertion_a_boss(), channel="independent"
        )
        self.assertEqual(decision["state"], "active")

    def test_middle_platform_only_document_denied_on_independent_channel(self) -> None:
        decision = evaluate_document_license(
            DEMO_LICENSES[MIDDLE_PLATFORM_ONLY_KEY], context=assertion_a_boss(), channel="independent"
        )
        self.assertEqual(decision["state"], LICENSE_CHANNEL_NOT_LICENSED)

    def test_other_tenant_with_same_channel_is_active_then_tenant_scoped_denial(self) -> None:
        # 演示许可同时登记 tenant-a/tenant-b：tenant-b 在同渠道可读。
        decision = evaluate_document_license(
            DEMO_LICENSES[LICENSED_KEY], context=assertion_b1(), channel="independent"
        )
        self.assertEqual(decision["state"], "active")
        # 构造仅登记 tenant-a 的记录：tenant-b 按租户维度拒绝（与渠道维度区分）。
        tenant_scoped = {
            "channels": ["independent"],
            "tenant_ids": ["tenant-a"],
            "expires_at": None,
            "label": "tenant scoped demo",
        }
        decision = evaluate_document_license(
            tenant_scoped, context=assertion_b1(), channel="independent"
        )
        self.assertEqual(decision["state"], LICENSE_TENANT_NOT_LICENSED)

    def test_expired_license_is_distinct_from_channel_denial(self) -> None:
        record = {
            "channels": ["independent"],
            "tenant_ids": ["tenant-a"],
            "expires_at": "2020-01-01T00:00:00+00:00",
            "label": "expired demo",
        }
        decision = evaluate_document_license(record, context=assertion_a_boss(), channel="independent")
        self.assertEqual(decision["state"], LICENSE_EXPIRED)

    def test_missing_license_is_not_recorded_fail_closed(self) -> None:
        decision = evaluate_document_license(None, context=assertion_a_boss(), channel="independent")
        self.assertEqual(decision["state"], LICENSE_NOT_RECORDED)


class TenantTaskStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TenantTaskStore(Path(self.tmp.name))
        self.task = self.store.create_task(
            assertion_a_boss(),
            {
                "vehicle": {"brand_id": "aion", "series_id": "aion-y", "display": "埃安 AION Y"},
                "intent_text": "更换制动液",
            },
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_creator_sees_own_task_and_persistence_survives_reload(self) -> None:
        loaded = TenantTaskStore(Path(self.tmp.name)).get_task(assertion_a_boss(), self.task["task_id"])
        self.assertEqual(loaded["vehicle"]["series_id"], "aion-y")
        self.assertEqual(loaded["status"], "open")
        self.assertTrue(loaded["is_creator"])

    def test_cross_tenant_invisible(self) -> None:
        with self.assertRaises(TenantWorkspaceError) as ctx:
            self.store.get_task(assertion_b1(), self.task["task_id"])
        self.assertEqual(ctx.exception.code, "tenant_task_not_visible")

    def test_task_private_invisible_to_same_tenant_other_store_and_same_store_colleague(self) -> None:
        for context in [assertion_a2(), assertion_a_tech()]:
            with self.assertRaises(TenantWorkspaceError):
                self.store.get_task(context, self.task["task_id"])

    def test_explicit_handoff_grants_same_tenant_member_then_visibility(self) -> None:
        handed = self.store.handoff_task(
            assertion_a_boss(),
            self.task["task_id"],
            {"to_member_id": "member-a2-tech"},
        )
        self.assertEqual(handed["shared_with"][0]["member_id"], "member-a2-tech")
        loaded = self.store.get_task(assertion_a2(), self.task["task_id"])
        self.assertFalse(loaded["is_creator"])
        # 交接不转移租户边界：跨租户依然不可见。
        with self.assertRaises(TenantWorkspaceError):
            self.store.get_task(assertion_b1(), self.task["task_id"])

    def test_handoff_is_creator_only_and_same_tenant_only(self) -> None:
        def validate_against_tenant_a(member_id: str):
            return validate_demo_handoff_target(member_id, "tenant-a")

        with self.assertRaises(TenantWorkspaceError) as creator_ctx:
            self.store.handoff_task(
                assertion_a2(),
                self.task["task_id"],
                {"to_member_id": "member-b1-tech"},
                validate_against_tenant_a,
            )
        self.assertIn(creator_ctx.exception.code, {"tenant_task_not_visible", "tenant_handoff_creator_only"})
        with self.assertRaises(TenantWorkspaceError) as cross_ctx:
            self.store.handoff_task(
                assertion_a_boss(),
                self.task["task_id"],
                {"to_member_id": "member-b1-tech"},
                validate_against_tenant_a,
            )
        self.assertEqual(cross_ctx.exception.code, "tenant_handoff_cross_tenant")
        with self.assertRaises(TenantWorkspaceError) as exited_ctx:
            self.store.handoff_task(
                assertion_a_boss(),
                self.task["task_id"],
                {"to_member_id": "member-a1-exited"},
                validate_against_tenant_a,
            )
        self.assertEqual(exited_ctx.exception.code, "tenant_member_not_active")

    def test_store_private_widening_makes_task_visible_to_same_store(self) -> None:
        self.store.share_task(assertion_a_boss(), self.task["task_id"], {"scope": "store_private"})
        loaded = self.store.get_task(assertion_a_tech(), self.task["task_id"])
        self.assertEqual(loaded["visibility"], "store_private")
        # 不同门店仍不可见。
        with self.assertRaises(TenantWorkspaceError):
            self.store.get_task(assertion_a2(), self.task["task_id"])

    def test_enterprise_share_visible_across_stores_but_not_across_tenants(self) -> None:
        self.store.share_task(assertion_a_boss(), self.task["task_id"], {"scope": "store_private"})
        self.store.share_task(assertion_a_boss(), self.task["task_id"], {"scope": "enterprise_shared"})
        self.store.get_task(assertion_a2(), self.task["task_id"])
        with self.assertRaises(TenantWorkspaceError):
            self.store.get_task(assertion_b1(), self.task["task_id"])

    def test_share_requires_creator_and_wider_scope(self) -> None:
        with self.assertRaises(TenantWorkspaceError):
            self.store.share_task(assertion_a_tech(), self.task["task_id"], {"scope": "store_private"})
        with self.assertRaises(TenantWorkspaceError) as ctx:
            self.store.share_task(assertion_a_boss(), self.task["task_id"], {"scope": "task_private"})
        self.assertEqual(ctx.exception.code, "tenant_share_scope_not_wider")

    def test_facts_and_pending_items_track_confirmed_vs_unresolved(self) -> None:
        with_facts = self.store.add_fact(
            assertion_a_boss(),
            self.task["task_id"],
            {"text": "制动液规格 DOT4", "source_ref": "chunk_1 P.31"},
        )
        self.assertEqual(len(with_facts["confirmed_facts"]), 1)
        with_pending = self.store.add_pending_item(
            assertion_a_boss(), self.task["task_id"], {"text": "确认加注量上限"}
        )
        item_id = with_pending["pending_items"][0]["id"]
        self.assertIsNone(with_pending["pending_items"][0]["resolved_at"])
        resolved = self.store.resolve_pending_item(assertion_a_boss(), self.task["task_id"], item_id)
        self.assertIsNotNone(resolved["pending_items"][0]["resolved_at"])

    def test_exited_member_requests_fail_before_any_task_access(self) -> None:
        # 在职成员交接后可见。
        self.store.handoff_task(
            assertion_a_boss(), self.task["task_id"], {"to_member_id": "member-a1-tech"}
        )
        self.store.get_task(assertion_a_tech(), self.task["task_id"])
        # 已退出成员在身份解析处即被拒绝，无法形成任何可用断言或旧链接读取。
        with self.assertRaises(TenantWorkspaceError) as ctx:
            resolve_demo_identity("member-a1-exited")
        self.assertEqual(ctx.exception.code, "tenant_member_not_active")

    def test_version_fencing_rejects_stale_expected_version(self) -> None:
        stale_context = {**assertion_a_boss(), "expected_version": 1}
        self.store.add_fact(stale_context, self.task["task_id"], {"text": "v1 write"})
        with self.assertRaises(TenantWorkspaceError) as ctx:
            self.store.add_fact(stale_context, self.task["task_id"], {"text": "late write"})
        self.assertEqual(ctx.exception.code, "tenant_task_version_stale")

    def test_progress_is_per_task_so_same_model_vehicles_do_not_mix(self) -> None:
        task_b = self.store.create_task(
            assertion_a_boss(),
            {
                "vehicle": {"brand_id": "aion", "series_id": "aion-y", "display": "埃安 AION Y(另一台)"},
                "intent_text": "更换制动液",
            },
        )
        self.store.set_progress(assertion_a_boss(), self.task["task_id"], {"chunk_id": "chunk_A1"})
        self.store.set_progress(assertion_a_boss(), task_b["task_id"], {"chunk_id": "chunk_B7"})
        a = self.store.get_task(assertion_a_boss(), self.task["task_id"])
        b = self.store.get_task(assertion_a_boss(), task_b["task_id"])
        self.assertEqual(a["reading_progress"]["chunk_id"], "chunk_A1")
        self.assertEqual(b["reading_progress"]["chunk_id"], "chunk_B7")

    def test_external_link_requires_confirmation_and_vehicle_match(self) -> None:
        vehicle = {"brand_id": "aion", "series_id": "aion-y"}
        with self.assertRaises(TenantWorkspaceError) as unconfirmed:
            self.store.link_external(
                assertion_a_boss(),
                self.task["task_id"],
                {"channel": "middle_platform", "workorder_ref": "WO-1", "vehicle": vehicle},
            )
        self.assertEqual(unconfirmed.exception.code, "tenant_link_not_confirmed")
        with self.assertRaises(TenantWorkspaceError) as mismatch:
            self.store.link_external(
                assertion_a_boss(),
                self.task["task_id"],
                {
                    "channel": "middle_platform",
                    "workorder_ref": "WO-2",
                    "vehicle": {"brand_id": "byd", "series_id": "qin"},
                    "technician_confirmed": True,
                },
            )
        self.assertEqual(mismatch.exception.code, "tenant_link_vehicle_mismatch")
        linked = self.store.link_external(
            assertion_a_boss(),
            self.task["task_id"],
            {
                "channel": "middle_platform",
                "workorder_ref": "WO-1",
                "vehicle": vehicle,
                "technician_confirmed": True,
            },
        )
        self.assertEqual(len(linked["external_links"]), 1)
        # 幂等：同一工单重复关联不产生重复记录。
        relinked = self.store.link_external(
            assertion_a_boss(),
            self.task["task_id"],
            {
                "channel": "middle_platform",
                "workorder_ref": "WO-1",
                "vehicle": vehicle,
                "technician_confirmed": True,
            },
        )
        self.assertEqual(len(relinked["external_links"]), 1)

    def test_member_without_entitlement_cannot_create_tasks_or_write_facts(self) -> None:
        no_ent = resolve_demo_identity("member-no-ent")
        with self.assertRaises(TenantWorkspaceError) as ctx:
            self.store.create_task(
                no_ent,
                {
                    "vehicle": {"brand_id": "aion", "series_id": "aion-y"},
                    "intent_text": "更换制动液",
                },
            )
        self.assertEqual(ctx.exception.code, "tenant_entitlement_missing")
        self.store.share_task(assertion_a_boss(), self.task["task_id"], {"scope": "enterprise_shared"})
        with self.assertRaises(TenantWorkspaceError):
            self.store.add_fact(no_ent, self.task["task_id"], {"text": "无权益写入"})

    def test_archive_keeps_history_but_marks_status(self) -> None:
        archived = self.store.archive_task(assertion_a_boss(), self.task["task_id"])
        self.assertEqual(archived["status"], "archived")
        # 无工单业务状态字段：不虚构完工/交车/质检/回访。
        for forbidden in ("completed", "delivered", "quality_checked", "follow_up_visit"):
            self.assertNotIn(forbidden, archived)


class UsageLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = UsageLedger(Path(self.tmp.name))
        self.context = assertion_a_boss()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_same_operation_id_rebuilds_deduplicated(self) -> None:
        fingerprint = self.ledger.fingerprint_request({"task_id": "t1", "intent_text": "更换制动液"})
        card, usage = self.ledger.run_deduplicated(
            "op-1", fingerprint, lambda: {"card_status": "ready"}, kind="card_build", context=self.context
        )
        self.assertFalse(usage["deduplicated"])
        again, usage2 = self.ledger.run_deduplicated(
            "op-1", fingerprint, lambda: {"card_status": "different"}, kind="card_build", context=self.context
        )
        self.assertTrue(usage2["deduplicated"])
        self.assertEqual(again, card)  # 返回首次结果，不重复计数。

    def test_operation_id_reuse_with_different_request_conflicts(self) -> None:
        fp1 = self.ledger.fingerprint_request({"task_id": "t1"})
        fp2 = self.ledger.fingerprint_request({"task_id": "t2"})
        self.ledger.run_deduplicated("op-1", fp1, lambda: {}, kind="card_build", context=self.context)
        with self.assertRaises(TenantWorkspaceError) as ctx:
            self.ledger.run_deduplicated("op-1", fp2, lambda: {}, kind="card_build", context=self.context)
        self.assertEqual(ctx.exception.code, "tenant_operation_conflict")

    def test_concurrent_same_operation_runs_build_once(self) -> None:
        fingerprint = self.ledger.fingerprint_request({"task_id": "t1"})
        calls = []
        started = threading.Event()
        release = threading.Event()

        def build() -> dict:
            calls.append(1)
            started.set()
            release.wait(5)
            return {"card_status": "ready"}

        results: list = []

        def worker() -> None:
            results.append(
                self.ledger.run_deduplicated("op-1", fingerprint, build, kind="card_build", context=self.context)
            )

        first = threading.Thread(target=worker)
        first.start()
        started.wait(5)
        second = threading.Thread(target=worker)
        second.start()
        time.sleep(0.05)
        release.set()
        first.join(10)
        second.join(10)
        self.assertEqual(len(calls), 1)  # 并发同操作只执行一次，不重复计量。
        dedup_flags = sorted(usage["deduplicated"] for _, usage in results)
        self.assertEqual(dedup_flags, [False, True])

    def test_trial_start_requires_first_successful_open(self) -> None:
        for outcome in ["failed", "denied", "no_content"]:
            self.ledger.record_event(
                kind="manual_open", outcome=outcome, context=self.context, document_key="doc"
            )
        self.assertEqual(self.ledger.trial_start_candidates("tenant-a"), [])
        self.ledger.record_event(
            kind="manual_open", outcome="success", context=self.context, document_key="doc"
        )
        candidates = self.ledger.trial_start_candidates("tenant-a")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["tenant_id"], "tenant-a")
        # 重试成功（同操作去重）不产生第二个试用起点。
        self.ledger.record_event(
            kind="manual_open", outcome="success", context=self.context,
            document_key="doc", deduplicated=True,
        )
        self.assertEqual(len(self.ledger.trial_start_candidates("tenant-a")), 1)

    def test_trial_candidates_are_tenant_scoped(self) -> None:
        self.ledger.record_event(
            kind="manual_open", outcome="success", context=assertion_b1(), document_key="doc"
        )
        self.assertEqual(self.ledger.trial_start_candidates("tenant-a"), [])
        self.assertEqual(len(self.ledger.trial_start_candidates("tenant-b")), 1)

    def test_summary_is_receipt_only_and_tenant_scoped(self) -> None:
        self.ledger.record_event(kind="card_build", outcome="success", context=self.context)
        self.ledger.record_event(kind="card_build", outcome="success", context=assertion_b1())
        summary = self.ledger.summary(self.context)
        self.assertEqual(summary["event_count"], 1)
        self.assertTrue(summary["receipt_only"])
        self.assertIn("不构成账务结论", summary["note"])


def _aion_y_series_id() -> str:
    from api_query.app import _catalog_tree_brand

    detail = _catalog_tree_brand("brand.aion")
    return next(item["series_id"] for item in detail["series"] if item["name_cn"] == "Y")


class TenantWorkspaceRouteTests(unittest.TestCase):
    """HTTP-level proof for the independent-tenant demo surface: identity,
    task isolation, vehicle binding, license denial and usage receipts."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {
            "TENANT_WORKSPACE_DATA_DIR": str(Path(self.tmp.name) / "workspace"),
            "TENANT_WORKSPACE_DEMO_MODE": "1",
        }
        self._previous_env = {key: os.environ.get(key) for key in self.env}
        os.environ.update(self.env)
        chunks = Path(self.tmp.name) / "chunks.jsonl"
        chunks.write_text("", encoding="utf-8")
        handler = create_handler(chunks)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        for key, value in self._previous_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def request(self, method: str, path: str, payload: dict | None = None):
        from http.client import HTTPConnection

        connection = HTTPConnection(*self.server.server_address, timeout=30)
        try:
            body = None if payload is None else json.dumps(payload).encode()
            connection.request(method, path, body, {"Content-Type": "application/json"})
            response = connection.getresponse()
            raw = response.read()
            try:
                parsed = json.loads(raw)
            except ValueError:
                parsed = {"_raw_bytes": len(raw), "_content_type": response.getheader("Content-Type")}
            return response.status, parsed
        finally:
            connection.close()

    def workspace(self, route: str, payload: dict | None = None, member: str = "member-a1-boss"):
        body = {"demo_member": member, **(payload or {})}
        return self.request("POST", f"/tenant/workspace/demo/{route}", body)

    def _create_task(self, member: str = "member-a1-boss") -> dict:
        status, task = self.workspace(
            "tasks/create",
            {
                "vehicle": {
                    "brand_id": "brand.aion",
                    "series_id": _aion_y_series_id(),
                    "display": "埃安 AION Y",
                },
                "intent_text": "更换制动液",
            },
            member=member,
        )
        self.assertEqual(status, 200, task)
        return task

    def test_demo_gate_without_env_is_fail_closed(self) -> None:
        with patch.dict(os.environ, {"TENANT_WORKSPACE_DEMO_MODE": ""}):
            status, result = self.request("GET", "/tenant/workspace/demo/directory")
        self.assertEqual(status, 503)
        self.assertEqual(result["error"], "tenant_workspace_demo_mode_disabled")

    def test_identity_and_directory(self) -> None:
        status, directory = self.request("GET", "/tenant/workspace/demo/directory")
        self.assertEqual(status, 200)
        self.assertTrue(directory["demo_only"])
        status, identity = self.workspace("identity")
        self.assertEqual(status, 200, identity)
        self.assertEqual(identity["tenant"]["tenant_id"], "tenant-a")
        self.assertTrue(identity["entitlements"]["knowledge_base"])
        self.assertTrue(identity["demo_mode"])
        self.assertIn("演示身份", identity["notices"][0])
        status, denied = self.workspace("identity", member="member-a1-exited")
        self.assertEqual(status, 403)
        self.assertEqual(denied["error"], "tenant_member_not_active")

    def test_task_isolation_and_handoff_over_http(self) -> None:
        task = self._create_task()
        status, invisible = self.workspace("tasks/get", {"task_id": task["task_id"]}, member="member-b1-tech")
        self.assertEqual(status, 404)
        status, handed = self.workspace(
            "tasks/handoff", {"task_id": task["task_id"], "to_member_id": "member-a2-tech"}
        )
        self.assertEqual(status, 200, handed)
        status, visible = self.workspace("tasks/get", {"task_id": task["task_id"]}, member="member-a2-tech")
        self.assertEqual(status, 200)
        self.assertFalse(visible["is_creator"])
        status, cross = self.workspace(
            "tasks/handoff", {"task_id": task["task_id"], "to_member_id": "member-b1-tech"}
        )
        self.assertEqual(status, 400)
        self.assertEqual(cross["error"], "tenant_handoff_cross_tenant")

    def test_card_vehicle_binding_and_usage_dedup(self) -> None:
        task = self._create_task()
        status, conflict = self.workspace(
            "card",
            {
                "task_id": task["task_id"],
                "brand_id": "brand.byd",
                "series_id": "series.qin-plus",
                "intent_text": "更换制动液",
            },
        )
        self.assertEqual(status, 409)
        self.assertEqual(conflict["error"], "tenant_task_vehicle_mismatch")
        card_payload = {
            "task_id": task["task_id"],
            "brand_id": "brand.aion",
            "series_id": _aion_y_series_id(),
            "intent_text": "更换制动液",
            "operation_id": "op-route-1",
        }
        status, first = self.workspace("card", card_payload)
        self.assertEqual(status, 200, first)
        self.assertFalse(first["usage"]["deduplicated"])
        self.assertEqual(first["source_license_state"], "not_recorded")
        status, second = self.workspace("card", card_payload)
        self.assertEqual(status, 200, second)
        self.assertTrue(second["usage"]["deduplicated"])
        self.assertEqual(second["card_status"], first["card_status"])

    def test_subscription_and_entitlement_gates_block_card(self) -> None:
        task_expired_tenant = self.workspace(
            "tasks/create",
            {
                "vehicle": {
                    "brand_id": "brand.aion",
                    "series_id": _aion_y_series_id(),
                    "display": "埃安 AION Y",
                },
                "intent_text": "更换制动液",
            },
            member="member-exp1-tech",
        )
        self.assertEqual(task_expired_tenant[0], 200)
        status, denied = self.workspace(
            "card",
            {
                "task_id": task_expired_tenant[1]["task_id"],
                "brand_id": "brand.aion",
                "series_id": _aion_y_series_id(),
                "intent_text": "更换制动液",
            },
            member="member-exp1-tech",
        )
        self.assertEqual(status, 403)
        self.assertEqual(denied["error"], "tenant_subscription_expired")
        # 同租户无权益成员不能读取任务数据，也不能建卡。
        status, missing_ent = self.workspace("tasks/list", member="member-no-ent")
        self.assertEqual(status, 403)
        self.assertEqual(missing_ent["error"], "tenant_entitlement_missing")

    def test_open_original_license_states_and_usage_receipts(self) -> None:
        task = self._create_task()
        # 未登记许可：fail-closed 拒绝 + denied 回执。
        status, denied = self.workspace(
            "open-original",
            {"task_id": task["task_id"], "oss_key": "raw/brand/aion/series/aion-v/year/2020/system/whole-vehicle/doc_type/repair_manual/保养操作/未登记.html"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(denied["error"], "license_not_recorded")
        # 仅中台渠道许可：独立端不能读取（矩阵 A）。
        middle_only_key = next(
            key for key, record in DEMO_LICENSES.items() if record["channels"] == ["middle_platform"]
        )
        status, channel_denied = self.workspace(
            "open-original", {"task_id": task["task_id"], "oss_key": middle_only_key}
        )
        self.assertEqual(status, 403)
        self.assertEqual(channel_denied["error"], "license_channel_not_licensed")
        # 已登记许可：需要本地缓存（测试写入），成功后产生 success 回执。
        import hashlib

        licensed_key = LICENSED_KEY
        cache_dir = Path(self.tmp.name) / "raw-cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{hashlib.sha1(licensed_key.encode()).hexdigest()}.html"
        cache_file.write_text("<html><body>制动液更换</body></html>", encoding="utf-8")
        with patch.object(api_module, "RAW_DOCS_CACHE_DIR", cache_dir):
            status, _raw = self.workspace(
                "open-original", {"task_id": task["task_id"], "oss_key": licensed_key}
            )
        self.assertEqual(status, 200)
        status, summary = self.workspace("usage-summary")
        self.assertEqual(status, 200)
        # 试用起点只由首次成功打开触发；denied/no_content 不触发。
        self.assertEqual(len(summary["trial_start_candidates"]), 1)
        self.assertEqual(summary["trial_start_candidates"][0]["tenant_id"], "tenant-a")

    def test_open_original_get_form_denies_old_links_after_exit(self) -> None:
        from urllib.parse import urlencode

        task = self._create_task()
        # 在职成员：许可未登记 -> 403 JSON 错误态（不是崩溃也不是静默放行）。
        query = urlencode(
            {
                "demo_member": "member-a1-boss",
                "task_id": task["task_id"],
                "oss_key": "raw/brand/aion/series/aion-v/year/2020/system/whole-vehicle/doc_type/repair_manual/保养操作/未登记.html",
            }
        )
        status, result = self.request("GET", f"/tenant/workspace/demo/open-original?{query}")
        self.assertEqual(status, 403)
        self.assertEqual(result["error"], "license_not_recorded")
        # 已退出成员的旧链接：身份解析即拒绝。
        query = urlencode({"demo_member": "member-a1-exited", "oss_key": LICENSED_KEY})
        status, result = self.request("GET", f"/tenant/workspace/demo/open-original?{query}")
        self.assertEqual(status, 403)
        self.assertEqual(result["error"], "tenant_member_not_active")

    def test_production_shape_routes_stay_blocked_without_gateway(self) -> None:
        with patch.dict(os.environ, {"TENANT_WORKSPACE_INTERNAL_TOKEN": ""}):
            status, result = self.request(
                "POST",
                "/tenant/workspace/tasks/list",
                {},
            )
        self.assertEqual(status, 503)
        self.assertEqual(result["error"], "tenant_workspace_auth_unconfigured")

    def test_retry_with_same_operation_after_failure_is_not_double_counted(self) -> None:
        task = self._create_task()
        card_payload = {
            "task_id": task["task_id"],
            "brand_id": "brand.aion",
            "series_id": _aion_y_series_id(),
            "intent_text": "更换制动液",
            "operation_id": "op-retry-1",
        }
        status, first = self.workspace("card", card_payload)
        self.assertEqual(status, 200, first)
        # 网络重试：同一 operation_id 的重复请求是去重回执，不是新操作。
        status, retry = self.workspace("card", card_payload)
        self.assertEqual(status, 200)
        self.assertTrue(retry["usage"]["deduplicated"])
        status, summary = self.workspace("usage-summary")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(summary["deduplicated_count"], 1)


class ServerRouteGateTests(unittest.TestCase):
    """Route-level gating without binding a socket: exercise the handler-level
    gates through the module functions and environment flags."""

    def test_workspace_auth_unconfigured_blocks_production_routes(self) -> None:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TENANT_WORKSPACE_INTERNAL_TOKEN", None)
            from api_query.app import _tenant_workspace_internal_auth_error

            status, code = _tenant_workspace_internal_auth_error("Bearer whatever")
            self.assertEqual(status.value, 503)
            self.assertEqual(code, "tenant_workspace_auth_unconfigured")

    def test_workspace_auth_rejects_wrong_token(self) -> None:
        with patch.dict(os.environ, {"TENANT_WORKSPACE_INTERNAL_TOKEN": "secret-1"}):
            from api_query.app import _tenant_workspace_internal_auth_error

            status, code = _tenant_workspace_internal_auth_error("Bearer wrong")
            self.assertEqual(status.value, 401)
            self.assertIsNone(_tenant_workspace_internal_auth_error("Bearer secret-1"))

    def test_demo_gate_disabled_without_env(self) -> None:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TENANT_WORKSPACE_DEMO_MODE", None)
            from api_query.app import _tenant_workspace_demo_gate

            class FakeServer:
                server_address = ("127.0.0.1", 8080)

            class FakeHandler:
                client_address = ("127.0.0.1", 5555)
                server = FakeServer()

            status, code = _tenant_workspace_demo_gate(FakeHandler())
            self.assertEqual(status.value, 503)
            self.assertEqual(code, "tenant_workspace_demo_mode_disabled")

    def test_demo_gate_rejects_non_loopback_client(self) -> None:
        with patch.dict(os.environ, {"TENANT_WORKSPACE_DEMO_MODE": "1"}):
            from api_query.app import _tenant_workspace_demo_gate

            class FakeServer:
                server_address = ("127.0.0.1", 8080)

            class FakeHandler:
                client_address = ("192.168.1.50", 5555)
                server = FakeServer()

            status, code = _tenant_workspace_demo_gate(FakeHandler())
            self.assertEqual(status.value, 403)
            self.assertEqual(code, "tenant_workspace_demo_loopback_only")


if __name__ == "__main__":
    unittest.main()
