from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import sys
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

from retriever import LocalRetriever, RetrievalResult

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "packages" / "verification"))
sys.path.insert(0, str(ROOT / "packages" / "observability"))
sys.path.insert(0, str(ROOT / "packages" / "catalog"))

from catalog import load_catalog, load_doc_type_catalog, load_repair_catalog, match_repair_intent, parse_query_intent
from api_query.tenant_workspace import (
    ASSERTION_HEADER,
    CHANNEL_INDEPENDENT,
    CHANNEL_MIDDLE_PLATFORM,
    DEMO_CHANNEL,
    DEMO_LICENSES,
    TenantTaskStore,
    TenantWorkspaceError,
    UsageLedger,
    WORKSPACE_DATA_DIRNAME,
    demo_members_payload,
    evaluate_document_license,
    has_knowledge_entitlement,
    parse_tenant_assertion,
    resolve_demo_identity,
    validate_demo_handoff_target,
)

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
SUPPORTED_UPLOAD_SUFFIXES = {
    ".pdf",
    ".txt",
    ".md",
    ".docx",
    ".csv",
    ".tsv",
    ".xlsx",
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
}
DEFAULT_UPLOAD_TIMEOUT_SECONDS = 180
VEHICLE_CATALOG_PATH = ROOT / "config" / "catalog" / "vehicle_catalog.cn.nev.seed.json"
FULL_VEHICLE_CATALOG_PATH = ROOT / "config" / "catalog" / "vehicle_catalog.cn.full.seed.json"
DOC_TYPES_PATH = ROOT / "config" / "catalog" / "doc_types.cn.json"
RAW_DOCS_INDEX_PATH = ROOT / "data" / "raw-docs" / "index.jsonl"
RAW_DOCS_CACHE_DIR = ROOT / "data" / "raw-docs-cache"
REPAIR_CATALOG_PATH = ROOT / "config" / "catalog" / "repair_system_tree.cn.json"
REPAIR_ENTITY_SYNONYMS_PATH = ROOT / "config" / "catalog" / "repair_entity_synonyms.cn.json"
DOCUMENT_REGISTRY_PATH = ROOT / "data" / "registry" / "document_registry.jsonl"
OSS_CATALOG_CACHE_DIR = ROOT / "data" / "catalog-cache"
UPLOAD_GENERAL_SYSTEM_OPTION = {
    "label": "通用资料/整车资料",
    "value": "general_material",
    "slug": "general_material",
}
UPLOAD_OTHER_SYSTEM_OPTION = {
    "label": "其他/未定系统",
    "value": "other_system",
    "slug": "other_system",
}


def create_handler(chunks_path: Path):
    from observability import build_query_trace, write_query_trace
    from verification import verify_evidence

    material_mappings_path = _material_mappings_path_for_chunks(chunks_path)
    document_registry = _load_document_registry(_document_registry_path())
    repair_entity_registry = _load_repair_entity_registry(_repair_entity_synonyms_path())
    retriever_holder = {
        "retriever": _load_retriever_with_registry(chunks_path, document_registry),
        "chunk_index": _load_chunk_index(chunks_path),
        "material_index": _load_material_mapping_index(material_mappings_path),
        "document_registry": document_registry,
        "repair_entity_registry": repair_entity_registry,
    }
    root = chunks_path.resolve().parents[2] if "data" in chunks_path.parts else Path.cwd()

    # Independent-tenant workspace (phase 3): assertion-gated temp repair
    # tasks + usage receipts. Demo identities are loopback-gated; the
    # production-shaped assertion channel stays fail-closed until a real
    # gateway interface exists.
    workspace_base_override = os.environ.get("TENANT_WORKSPACE_DATA_DIR", "").strip()
    tenant_workspace_dir = (
        Path(workspace_base_override)
        if workspace_base_override
        else root / "data" / WORKSPACE_DATA_DIRNAME
    )
    tenant_tasks = TenantTaskStore(tenant_workspace_dir)
    tenant_usage = UsageLedger(tenant_workspace_dir)

    class QueryHandler(BaseHTTPRequestHandler):
        server_version = "RepairQueryAPI/0.1"

        def do_OPTIONS(self) -> None:
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors_headers()
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if _technical_card_is_local_demo_content_path(parsed.path):
                access_error = _technical_card_demo_access_error_for_handler(self)
                if access_error is not None:
                    status, error_code = access_error
                    self._send_json(status, {"error": error_code})
                    return
            if parsed.path == "/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "chunks_path": str(chunks_path),
                        "chunk_count": len(retriever_holder["retriever"].chunks),
                    },
                )
                return

            if parsed.path == "/mini/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "chunk_count": len(retriever_holder["retriever"].chunks),
                        "mode": "mini",
                    },
                )
                return

            if parsed.path == "/manuals/outline":
                outline_source = (parse_qs(parsed.query).get("source_file") or [""])[0]
                try:
                    self._send_json(
                        HTTPStatus.OK,
                        _manual_outline(
                            outline_source,
                            retriever_holder["retriever"],
                        ),
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except LookupError:
                    self._send_json(
                        HTTPStatus.NOT_FOUND,
                        {"error": f"no chunks found for source_file: {outline_source}"},
                    )
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Load manual outline failed: {exc}"},
                    )
                return

            if parsed.path.startswith("/chunks/"):
                outline_chunk_id = unquote(parsed.path[len("/chunks/"):]).strip("/")
                try:
                    self._send_json(
                        HTTPStatus.OK,
                        _chunk_detail(
                            outline_chunk_id,
                            retriever_holder["retriever"],
                            retriever_holder["document_registry"],
                            retriever_holder["material_index"],
                            root,
                        ),
                    )
                except LookupError:
                    self._send_json(
                        HTTPStatus.NOT_FOUND,
                        {"error": f"chunk not found: {outline_chunk_id}"},
                    )
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Load chunk detail failed: {exc}"},
                    )
                return

            if parsed.path == "/raw-docs/search":
                raw_params = parse_qs(parsed.query)
                raw_query = (raw_params.get("q") or [""])[0]
                try:
                    scope = {key: values[0] for key, values in raw_params.items() if key in {"brand_id", "series_id", "doc_type"}}
                    rows = _raw_doc_scope_rows(_load_raw_docs_index(), scope)
                    self._send_json(HTTPStatus.OK, _raw_doc_search(raw_query, rows=rows))
                except (LookupError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Raw doc search failed: {exc}"},
                    )
                return

            if parsed.path == "/raw-docs/open":
                open_query = parse_qs(parsed.query)
                open_key = (open_query.get("key") or [""])[0]
                try:
                    open_base = _validate_asset_base((open_query.get("base") or [""])[0])
                    self._serve_raw_doc(open_key, open_base)
                except LookupError:
                    self._send_json(
                        HTTPStatus.NOT_FOUND,
                        {"error": f"raw doc not found: {open_key[:120]}"},
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Open raw doc failed: {exc}"},
                    )
                return

            if parsed.path == "/raw-docs/asset":
                asset_query = parse_qs(parsed.query)
                asset_key = (asset_query.get("key") or [""])[0]
                asset_src = (asset_query.get("src") or [""])[0]
                try:
                    self._serve_raw_doc_asset(asset_key, asset_src)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Serve asset failed: {exc}"},
                    )
                return

            if parsed.path == "/tasks":
                try:
                    self._send_json(HTTPStatus.OK, {"tasks": _list_tasks()})
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"List tasks failed: {exc}"},
                )
                return

            if parsed.path == "/catalog/vehicles":
                try:
                    self._send_json(HTTPStatus.OK, _vehicle_catalog_summary())
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Load vehicle catalog failed: {exc}"},
                    )
                return

            if parsed.path == "/catalog/tree":
                try:
                    self._send_json(HTTPStatus.OK, _catalog_tree_brands())
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Load catalog tree failed: {exc}"},
                    )
                return

            if parsed.path.startswith("/catalog/tree/"):
                tree_brand_id = parsed.path[len("/catalog/tree/"):].strip("/")
                try:
                    self._send_json(HTTPStatus.OK, _catalog_tree_brand(tree_brand_id))
                except LookupError:
                    self._send_json(
                        HTTPStatus.NOT_FOUND,
                        {"error": f"brand not found: {tree_brand_id}"},
                    )
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Load brand tree failed: {exc}"},
                    )
                return

            if parsed.path == "/catalog/source-status":
                try:
                    self._send_json(HTTPStatus.OK, _catalog_source_status())
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Load catalog source status failed: {exc}"},
                    )
                return

            if parsed.path == "/catalog/upload-schema":
                try:
                    self._send_json(HTTPStatus.OK, _upload_schema())
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Load upload schema failed: {exc}"},
                    )
                return

            if parsed.path == "/documents":
                try:
                    self._send_json(HTTPStatus.OK, _document_library_payload())
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Load document library failed: {exc}"},
                    )
                return

            if parsed.path.startswith("/page-images/"):
                self._serve_page_image(parsed.path, root)
                return

            if parsed.path.startswith("/manual-viewer/"):
                self._serve_manual_viewer(parsed.path, root, parsed.query)
                return

            if parsed.path.startswith("/manual-open/"):
                self._serve_manual_open(parsed.path, root)
                return

            if parsed.path.startswith("/manuals/"):
                self._serve_manual(parsed.path, root, parsed.query)
                return

            if parsed.path.startswith("/documents/"):
                self._serve_document(parsed.path, root)
                return

            if parsed.path.startswith("/tasks/"):
                task_id = parsed.path.rsplit("/", 1)[-1].strip()
                if not task_id:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Task id is required."})
                    return
                try:
                    detail = _load_task_detail(task_id)
                    self._send_json(HTTPStatus.OK, detail)
                except FileNotFoundError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Load task detail failed: {exc}"},
                    )
                return

            if parsed.path == "/tenant/workspace/demo/directory":
                access_error = _tenant_workspace_demo_gate(self)
                if access_error is not None:
                    status, error_code = access_error
                    self._send_json(status, {"error": error_code})
                    return
                self._send_json(HTTPStatus.OK, demo_members_payload())
                return

            if parsed.path == "/tenant/workspace/demo/open-original":
                # GET 形态供手机端 window.open 直开原页；许可拒绝时返回
                # JSON 错误态（与 POST 相同的许可判定与用量回执）。
                access_error = _tenant_workspace_demo_gate(self)
                if access_error is not None:
                    status, error_code = access_error
                    self._send_json(status, {"error": error_code})
                    return
                query = parse_qs(parsed.query)
                payload = {
                    "demo_member": (query.get("demo_member") or [""])[0],
                    "task_id": (query.get("task_id") or [""])[0],
                    "oss_key": (query.get("oss_key") or [""])[0],
                    "base": (query.get("base") or [""])[0],
                }
                try:
                    context = resolve_demo_identity(payload["demo_member"])
                except TenantWorkspaceError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": exc.code, "message": exc.message})
                    return
                try:
                    self._tenant_workspace_open_original(context, payload, payload["task_id"])
                except TenantWorkspaceError as exc:
                    self._send_json(
                        _tenant_workspace_error_status(exc.code),
                        {"error": exc.code, "message": exc.message},
                    )
                except LookupError:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "tenant_workspace_content_missing"})
                except Exception:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": "tenant_workspace_request_failed"},
                    )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if _technical_card_is_local_demo_content_path(parsed.path):
                access_error = _technical_card_demo_access_error_for_handler(self)
                if access_error is not None:
                    status, error_code = access_error
                    self._send_json(status, {"error": error_code})
                    return
            if parsed.path == "/sync":
                self._handle_sync()
                return

            if parsed.path == "/parse-latest":
                self._handle_parse_latest()
                return

            if parsed.path == "/upload":
                self._handle_upload()
                return

            if parsed.path == "/upload/preview":
                self._handle_upload_preview()
                return

            if parsed.path == "/upload/duplicates":
                self._handle_upload_duplicates()
                return

            if parsed.path == "/catalog/vehicles/match":
                self._handle_vehicle_match()
                return

            if parsed.path == "/documents/delete":
                self._handle_delete_document()
                return

            if parsed.path == "/mini/query":
                self._handle_mini_query()
                return

            if parsed.path == "/technical-card/demo":
                access_error = _technical_card_demo_access_error_for_handler(self)
                if access_error is not None:
                    status, error_code = access_error
                    self._send_json(status, {"error": error_code})
                    return
                try:
                    payload = self._read_json()
                    response_payload = _technical_card_payload(payload, _run_query_pipeline)
                    response_payload["demo_mode"] = True
                    response_payload["notices"] = [
                        "本机演示模式：未接入中台逐来源权利授权，不得用于生产维修决策或对外提供受限资料。",
                        *(response_payload.get("notices") or []),
                    ]
                    self._send_json(HTTPStatus.OK, response_payload)
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except Exception:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": "Local demo technical card failed."},
                    )
                return

            if parsed.path in {"/technical-card", "/technical-card/source-candidates", "/technical-card/authorized-content"}:
                auth_error = _technical_card_internal_auth_error(
                    self.headers.get("Authorization", "")
                )
                if auth_error is not None:
                    status, error_code = auth_error
                    self._send_json(status, {"error": error_code})
                    return
                try:
                    payload = self._read_json()
                    if parsed.path == "/technical-card/source-candidates":
                        response_payload = _technical_card_source_candidates(
                            payload, retriever_holder["document_registry"]
                        )
                    else:
                        response_payload = _technical_card_authorized_content_payload(
                            payload,
                            _run_query_pipeline,
                            retriever_holder["document_registry"],
                        )
                    self._send_json(HTTPStatus.OK, response_payload)
                except TechnicalCardSourceSelectionIncomplete:
                    self._send_json(
                        HTTPStatus.SERVICE_UNAVAILABLE,
                        {"error": "technical_card_source_selection_incomplete"},
                    )
                except StaleTechnicalCardSourceSelection:
                    self._send_json(
                        HTTPStatus.CONFLICT,
                        {"error": "technical_card_candidate_revision_stale"},
                    )
                except PermissionError:
                    self._send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "technical_card_source_not_authorized"},
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except Exception:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": "Authorized technical card request failed."},
                    )
                return

            if parsed.path.startswith("/tenant/workspace/"):
                self._handle_tenant_workspace_post(parsed.path)
                return

            if parsed.path != "/query":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return

            try:
                payload = self._read_json()
                response_payload = _run_query_pipeline(payload)
                self._send_json(
                    HTTPStatus.OK,
                    response_payload,
                )
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Internal server error: {exc}"},
                )

        def _handle_mini_query(self) -> None:
            try:
                payload = self._read_json()
                response_payload = _run_query_pipeline(payload)
                self._send_json(HTTPStatus.OK, _mini_query_response(response_payload))
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Internal server error: {exc}"},
                )

        def _tenant_workspace_context(self, path: str, payload: dict[str, Any]):
            """Resolve the tenant assertion for one workspace request.

            Demo routes use the isolated demo directory and stay loopback-only.
            Production-shaped routes require the internal bearer token AND a
            gateway assertion header; both are fail-closed when absent, so
            real tenant opening stays blocked until a gateway interface exists.
            """
            route = path[len("/tenant/workspace/"):]
            if route.startswith("demo/"):
                gate = _tenant_workspace_demo_gate(self)
                if gate is not None:
                    return None, gate
                try:
                    return resolve_demo_identity(str(payload.get("demo_member") or "")), None
                except TenantWorkspaceError as exc:
                    return None, (HTTPStatus.FORBIDDEN, exc.code)
            auth_error = _tenant_workspace_internal_auth_error(
                self.headers.get("Authorization", "")
            )
            if auth_error is not None:
                return None, auth_error
            try:
                return parse_tenant_assertion(self.headers.get(ASSERTION_HEADER, "")), None
            except TenantWorkspaceError as exc:
                return None, (HTTPStatus.UNAUTHORIZED, exc.code)

        def _handle_tenant_workspace_post(self, path: str) -> None:
            try:
                payload = self._read_json()
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            context, gate = self._tenant_workspace_context(path, payload)
            if context is None:
                status, error_code = gate
                self._send_json(status, {"error": error_code})
                return
            route = path[len("/tenant/workspace/"):].rstrip("/")
            if route.startswith("demo/"):
                route = route[len("demo/"):]
            if payload.get("expected_version") is not None:
                context = {**context, "expected_version": payload.get("expected_version")}
            try:
                response = self._tenant_workspace_action(route, context, payload)
                if response is not None:
                    self._send_json(HTTPStatus.OK, response)
            except TenantWorkspaceError as exc:
                self._send_json(
                    _tenant_workspace_error_status(exc.code),
                    {"error": exc.code, "message": exc.message},
                )
            except LookupError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "tenant_workspace_content_missing"})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": "tenant_workspace_request_failed"},
                )

        def _tenant_workspace_action(
            self, route: str, context: dict[str, Any], payload: dict[str, Any]
        ) -> dict[str, Any] | None:
            task_id = str(payload.get("task_id") or "")
            if route == "identity":
                return {
                    "schema_version": "tenant-workspace.identity.v1",
                    "tenant": {
                        "tenant_id": context["tenant_id"],
                        "tenant_name": context["tenant_name"],
                        "subscription_state": context["subscription_state"],
                    },
                    "store": {
                        "store_id": context["store_id"],
                        "store_name": context["store_name"],
                    },
                    "member": {
                        "member_id": context["member_id"],
                        "member_name": context["member_name"],
                        "roles": context["roles"],
                    },
                    "entitlements": {
                        "knowledge_base": has_knowledge_entitlement(context),
                    },
                    "channel": context["channel"],
                    "demo_mode": context["channel"] == DEMO_CHANNEL,
                    "notices": (
                        [
                            "演示身份：仅限本机回环访问的隔离模拟，不是生产租户接口；"
                            "实际租户开放需中台网关身份/权益接口就绪。"
                        ]
                        if context["channel"] == DEMO_CHANNEL
                        else []
                    ),
                }
            if route == "members":
                if context["channel"] != DEMO_CHANNEL:
                    # 成员名册属于网关能力；没有网关接口时 fail-closed，不伪造名册。
                    raise TenantWorkspaceError(
                        "tenant_member_directory_unavailable",
                        "member directory requires the gateway assertion interface",
                    )
                return demo_members_payload()
            if route == "tasks/create":
                return tenant_tasks.create_task(context, payload)
            if route == "tasks/list":
                return tenant_tasks.list_tasks(context)
            if route == "tasks/get":
                return tenant_tasks.get_task(context, task_id)
            if route == "tasks/facts":
                return tenant_tasks.add_fact(context, task_id, payload)
            if route == "tasks/pending/add":
                return tenant_tasks.add_pending_item(context, task_id, payload)
            if route == "tasks/pending/resolve":
                return tenant_tasks.resolve_pending_item(
                    context, task_id, str(payload.get("item_id") or "")
                )
            if route == "tasks/progress":
                return tenant_tasks.set_progress(context, task_id, payload)
            if route == "tasks/handoff":
                validate_target = None
                if context["channel"] == DEMO_CHANNEL:
                    # 演示模式：目标成员按隔离模拟目录校验（同租户、在职）。
                    validate_target = lambda member_id: validate_demo_handoff_target(
                        member_id, context["tenant_id"]
                    )
                return tenant_tasks.handoff_task(context, task_id, payload, validate_target)
            if route == "tasks/share":
                return tenant_tasks.share_task(context, task_id, payload)
            if route == "tasks/archive":
                return tenant_tasks.archive_task(context, task_id)
            if route == "tasks/link":
                return tenant_tasks.link_external(context, task_id, payload)
            if route == "card":
                return self._tenant_workspace_card(context, payload, task_id)
            if route == "open-original":
                return self._tenant_workspace_open_original(context, payload, task_id)
            if route == "usage-summary":
                return tenant_usage.summary(context)
            raise ValueError(f"Unknown tenant workspace route: {route}")

        def _tenant_workspace_card(
            self, context: dict[str, Any], payload: dict[str, Any], task_id: str
        ) -> dict[str, Any]:
            if not has_knowledge_entitlement(context):
                raise TenantWorkspaceError(
                    "tenant_entitlement_missing", "knowledge-base entitlement is required"
                )
            if context["subscription_state"] != "active":
                # 订阅到期与单份资料许可到期是两种状态，分开拒绝、分开展示。
                raise TenantWorkspaceError(
                    "tenant_subscription_expired", "tenant subscription has expired"
                )
            task = tenant_tasks.get_task(context, task_id)
            brand_id = str(payload.get("brand_id") or "")
            series_id = str(payload.get("series_id") or "")
            doc_type = str(payload.get("doc_type") or "")
            intent_text = str(payload.get("intent_text") or "").strip()
            if brand_id != task["vehicle"]["brand_id"] or series_id != task["vehicle"]["series_id"]:
                raise TenantWorkspaceError(
                    "tenant_task_vehicle_mismatch",
                    "card request vehicle does not match the task vehicle",
                )
            if not doc_type and not intent_text:
                raise ValueError("doc_type or intent_text is required for a technical card")
            operation_id = str(payload.get("operation_id") or "").strip()
            if not operation_id:
                operation_id = f"auto_{uuid.uuid4().hex}"
            fingerprint = tenant_usage.fingerprint_request(
                {
                    "task_id": task_id,
                    "brand_id": brand_id,
                    "series_id": series_id,
                    "doc_type": doc_type,
                    "intent_text": intent_text,
                }
            )

            def build() -> dict[str, Any]:
                card = _technical_card_payload(
                    {
                        "brand_id": brand_id,
                        "series_id": series_id,
                        "doc_type": doc_type,
                        "intent_text": intent_text,
                    },
                    _run_query_pipeline,
                )
                card["tenant_context"] = {
                    "tenant_id": context["tenant_id"],
                    "store_id": context["store_id"],
                    "member_id": context["member_id"],
                    "task_id": task_id,
                    "subscription_state": context["subscription_state"],
                }
                # 独立端当前没有逐来源许可判定接口：如实标记，不伪装已授权。
                card["source_license_state"] = "not_recorded"
                card.setdefault("notices", []).append(
                    "独立端演示：本次卡片未附逐来源许可判定（not_recorded）；"
                    "生产开放前须由网关按 source-candidates + authorized-content 流程给出允许清单。"
                )
                return card

            try:
                card, usage = tenant_usage.run_deduplicated(
                    operation_id,
                    fingerprint,
                    build,
                    kind="card_build",
                    context=context,
                )
            except Exception:
                tenant_usage.record_event(
                    kind="card_build",
                    outcome="failed",
                    context=context,
                    operation_id=operation_id,
                    task_id=task_id,
                )
                raise
            tenant_usage.record_event(
                kind="card_build",
                outcome="success",
                context=context,
                operation_id=operation_id,
                task_id=task_id,
                deduplicated=bool(usage.get("deduplicated")),
            )
            card["usage"] = usage
            return card

        def _tenant_workspace_open_original(
            self, context: dict[str, Any], payload: dict[str, Any], task_id: str
        ) -> None:
            if not has_knowledge_entitlement(context):
                tenant_usage.record_event(
                    kind="manual_open", outcome="denied", context=context,
                    task_id=task_id, detail="tenant_entitlement_missing",
                )
                raise TenantWorkspaceError(
                    "tenant_entitlement_missing", "knowledge-base entitlement is required"
                )
            oss_key = str(payload.get("oss_key") or "").strip()
            if not oss_key:
                raise ValueError("oss_key is required")
            channel = (
                CHANNEL_INDEPENDENT if context["channel"] != CHANNEL_MIDDLE_PLATFORM else CHANNEL_MIDDLE_PLATFORM
            )
            decision = evaluate_document_license(
                DEMO_LICENSES.get(oss_key), context=context, channel=channel
            )
            if decision["state"] != "active":
                tenant_usage.record_event(
                    kind="manual_open", outcome="denied", context=context,
                    task_id=task_id, document_key=oss_key, detail=decision["state"],
                )
                raise TenantWorkspaceError(
                    decision["state"],
                    "document is not licensed for this channel/tenant (fail-closed)",
                )
            if context["subscription_state"] != "active":
                tenant_usage.record_event(
                    kind="manual_open", outcome="denied", context=context,
                    task_id=task_id, document_key=oss_key, detail="tenant_subscription_expired",
                )
                raise TenantWorkspaceError(
                    "tenant_subscription_expired", "tenant subscription has expired"
                )
            base = str(payload.get("base") or "")
            try:
                self._serve_raw_doc(oss_key, base)
            except LookupError:
                tenant_usage.record_event(
                    kind="manual_open", outcome="no_content", context=context,
                    task_id=task_id, document_key=oss_key,
                )
                raise
            except Exception:
                tenant_usage.record_event(
                    kind="manual_open", outcome="failed", context=context,
                    task_id=task_id, document_key=oss_key,
                )
                raise
            tenant_usage.record_event(
                kind="manual_open", outcome="success", context=context,
                task_id=task_id, document_key=oss_key,
            )

        def _handle_upload(self) -> None:
            try:
                content_type = self.headers.get("Content-Type", "")
                if "multipart/form-data" not in content_type:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Content-Type must be multipart/form-data."},
                    )
                    return

                upload = _parse_multipart_upload(
                    self.rfile.read(int(self.headers.get("Content-Length", "0"))),
                    content_type,
                )
                declared_metadata = _clean_upload_metadata(upload.get("fields", {}))
                object_key = _build_upload_object_key(upload["filename"], declared_metadata)
                temp_dir = _upload_temp_dir()
                local_path = temp_dir / upload["filename"]
                try:
                    local_path.write_bytes(upload["content"])
                    destination = f"oss://repair-knowledge-dev/{object_key}"
                    _run_upload(local_path, destination)
                finally:
                    if local_path.exists():
                        local_path.unlink()

                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "uploaded",
                        "filename": upload["filename"],
                        "object_key": object_key,
                        "source_uri": f"oss://repair-knowledge-dev/{object_key}",
                        "document_registry": _upsert_upload_registry_record(
                            filename=upload["filename"],
                            object_key=object_key,
                            metadata=declared_metadata,
                            file_size_bytes=len(upload["content"]),
                        ),
                        "next": "FC will create an ingest report under reports/ingest-tasks/.",
                    },
                )
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except RuntimeError as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Unexpected upload error: {exc}"},
                )

        def _handle_sync(self) -> None:
            try:
                _sync_cloud_chunks(chunks_path)
                retriever_holder["document_registry"] = _load_document_registry(_document_registry_path())
                retriever_holder["retriever"] = _load_retriever_with_registry(
                    chunks_path,
                    retriever_holder["document_registry"],
                )
                retriever_holder["chunk_index"] = _load_chunk_index(chunks_path)
                retriever_holder["material_index"] = _load_material_mapping_index(material_mappings_path)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "synced",
                        "chunks_path": str(chunks_path),
                        "chunk_count": len(retriever_holder["retriever"].chunks),
                        "material_mappings_path": str(material_mappings_path),
                        "material_unit_count": len(retriever_holder["material_index"]["by_unit_id"]),
                    },
                )
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Sync failed: {exc}"},
                )

        def _handle_upload_preview(self) -> None:
            try:
                payload = self._read_json()
                filename = str(payload.get("filename", "")).strip()
                if not filename:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Field 'filename' is required."})
                    return
                metadata = _clean_upload_metadata(payload.get("metadata", {}))
                safe_name = "".join(char if char.isalnum() or char in ".-_" else "-" for char in Path(filename).name)
                prefix = _upload_prefix_for_metadata(metadata)
                object_key = _build_upload_object_key(safe_name, metadata)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "filename": safe_name,
                        "prefix": prefix,
                        "preview_object_key": f"{prefix.rstrip('/')}/{Path(object_key).name}",
                        "object_key_pattern": object_key,
                    },
                )
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Upload preview failed: {exc}"},
                )

        def _handle_upload_duplicates(self) -> None:
            try:
                payload = self._read_json()
                filename = str(payload.get("filename", "")).strip()
                size = _safe_int(payload.get("size"))
                title = str(payload.get("title", "")).strip()
                if not filename:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Field 'filename' is required."})
                    return
                matches = _find_upload_duplicate_candidates(
                    filename=filename,
                    size=size,
                    title=title,
                    registry=_load_document_registry(_document_registry_path()),
                )
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "filename": filename,
                        "size": size,
                        "title": title,
                        "duplicate_count": len(matches),
                        "duplicates": matches,
                    },
                )
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Upload duplicate check failed: {exc}"},
                )

        def _handle_vehicle_match(self) -> None:
            try:
                payload = self._read_json()
                query = str(payload.get("query", "")).strip()
                if not query:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Field 'query' is required."},
                    )
                    return
                self._send_json(HTTPStatus.OK, _match_vehicle_catalog(query))
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Vehicle catalog match failed: {exc}"},
                )

        def _handle_parse_latest(self) -> None:
            try:
                report_uri = _latest_ingest_report_uri()
                result = _run_parse_worker(root, report_uri)
                self._send_json(HTTPStatus.OK, result)
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Parse latest failed: {exc}"},
                )

        def _handle_delete_document(self) -> None:
            try:
                payload = self._read_json()
                document_id = str(payload.get("document_id", "")).strip()
                source_uri = str(payload.get("source_uri", "")).strip()
                if not document_id and not source_uri:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Field 'document_id' or 'source_uri' is required."},
                    )
                    return
                result = _delete_document(
                    document_id=document_id,
                    source_uri=source_uri,
                    chunks_path=chunks_path,
                    root=root,
                    purge_oss=bool(payload.get("purge_oss", True)),
                )
                retriever_holder["document_registry"] = _load_document_registry(_document_registry_path())
                retriever_holder["retriever"] = _load_retriever_with_registry(
                    chunks_path,
                    retriever_holder["document_registry"],
                )
                retriever_holder["chunk_index"] = _load_chunk_index(chunks_path)
                retriever_holder["material_index"] = _load_material_mapping_index(material_mappings_path)
                self._send_json(HTTPStatus.OK, result)
            except FileNotFoundError as exc:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"Delete document failed: {exc}"},
                )

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _serve_page_image(self, request_path: str, root: Path) -> None:
            relative = unquote(request_path.removeprefix("/page-images/"))
            parts = [part for part in relative.split("/") if part]
            if len(parts) != 2:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Page image not found."})
                return

            base_dir = (root / "data" / "page-images").resolve()
            image_path = (base_dir / parts[0] / parts[1]).resolve()
            try:
                image_path.relative_to(base_dir)
            except ValueError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Page image not found."})
                return
            if not image_path.is_file() or image_path.suffix.lower() != ".png":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Page image not found."})
                return

            body = image_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _serve_manual_viewer(self, request_path: str, root: Path, query: str = "") -> None:
            source_file = unquote(request_path.removeprefix("/manual-viewer/")).strip()
            source_path = _find_local_display_pdf(root, source_file)
            if source_path is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Manual PDF not found in local cache."})
                return

            query_params = parse_qs(query)
            requested_page = _safe_int((query_params.get("page") or ["1"])[0]) or 1
            page_number = max(1, requested_page)
            cache_key = _page_image_cache_key(source_path.name, str(source_path))
            image_name = f"page-{page_number:04d}.png"
            image_path = root / "data" / "page-images" / cache_key / image_name
            _ensure_page_image(source_path, image_path, page_number)
            image_url = f"/page-images/{cache_key}/{image_name}" if image_path.is_file() else ""
            pdf_url = f"/manuals/{quote(source_path.name)}"
            open_url = f"/manual-open/{quote(source_path.name)}"
            viewer_url = f"/manual-viewer/{quote(source_path.name)}"
            title = source_path.stem
            image_html = (
                f'<img src="{image_url}" alt="第 {page_number} 页预览" />'
                if image_url
                else '<p class="notice">本页预览生成失败，可使用上方 PDF 原文件入口。</p>'
            )
            previous_link = (
                f'<a href="{viewer_url}?page={page_number - 1}">上一页</a>'
                if page_number > 1
                else '<span>上一页</span>'
            )
            next_link = f'<a href="{viewer_url}?page={page_number + 1}">下一页</a>'
            html = f"""<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{_html_escape(title)}</title>
    <style>
      body {{ margin: 0; background: #f4f1ea; color: #1c2b2a; font-family: sans-serif; }}
      header {{ position: sticky; top: 0; display: flex; gap: 16px; align-items: center; justify-content: space-between; padding: 14px 22px; background: rgba(255,255,255,.94); border-bottom: 1px solid #d7ded8; }}
      h1 {{ margin: 0; font-size: 18px; }}
      a {{ color: #00695f; font-weight: 700; text-decoration: none; }}
      nav {{ display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }}
      nav span {{ color: #8a938f; font-weight: 700; }}
      main {{ max-width: 980px; margin: 24px auto; padding: 0 18px 40px; }}
      .page {{ background: white; border: 1px solid #d7ded8; border-radius: 14px; padding: 18px; box-shadow: 0 12px 40px rgba(33,45,43,.12); }}
      img {{ display: block; width: 100%; height: auto; }}
      .notice {{ padding: 18px; background: #fff8db; border-radius: 10px; }}
    </style>
  </head>
  <body>
    <header>
      <h1>{_html_escape(title)}</h1>
      <nav>
        <span>第 {page_number} 页</span>
        {previous_link}
        {next_link}
        <a href="{open_url}">打开 PDF 原文件</a>
      </nav>
    </header>
    <main>
      <section class="page">
        {image_html}
      </section>
    </main>
  </body>
</html>"""
            body = html.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _serve_manual_open(self, request_path: str, root: Path) -> None:
            source_file = unquote(request_path.removeprefix("/manual-open/")).strip()
            source_path = _find_local_display_pdf(root, source_file)
            if source_path is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Manual PDF not found in local cache."})
                return

            pdf_url = f"/manuals/{quote(source_path.name)}"
            download_url = f"{pdf_url}?download=1"
            title = source_path.stem
            html = f"""<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{_html_escape(title)}</title>
    <style>
      body {{ margin: 0; background: #f7f8f6; color: #172321; font-family: sans-serif; }}
      header {{ display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; padding: 14px 18px; background: #fff; border-bottom: 1px solid #d7ded8; }}
      h1 {{ margin: 0; font-size: 18px; }}
      nav {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }}
      a {{ color: #00695f; font-weight: 700; text-decoration: none; }}
      main {{ height: calc(100vh - 58px); min-height: 520px; }}
      iframe {{ display: block; width: 100%; height: 100%; border: 0; background: #fff; }}
      .fallback {{ padding: 10px 18px; background: #fff8db; border-bottom: 1px solid #eadf9f; color: #4b4300; }}
    </style>
  </head>
  <body>
    <header>
      <h1>{_html_escape(title)}</h1>
      <nav>
        <a href="{pdf_url}">当前页打开 PDF</a>
        <a href="{download_url}">下载 PDF</a>
      </nav>
    </header>
    <div class="fallback">如果下方预览为空，请使用“当前页打开 PDF”或“下载 PDF”。</div>
    <main>
      <iframe src="{pdf_url}" title="{_html_escape(title)}"></iframe>
    </main>
  </body>
</html>"""
            body = html.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _serve_manual(self, request_path: str, root: Path, query: str = "") -> None:
            source_file = unquote(request_path.removeprefix("/manuals/")).strip()
            source_path = _find_local_display_pdf(root, source_file)
            if source_path is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Manual PDF not found in local cache."})
                return

            file_size = source_path.stat().st_size
            range_header = self.headers.get("Range", "")
            byte_range = _parse_http_byte_range(range_header, file_size)
            if range_header and byte_range is None:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{file_size}")
                self.send_header("Accept-Ranges", "bytes")
                self._send_cors_headers()
                self.end_headers()
                return

            query_params = parse_qs(query)
            disposition = "attachment" if query_params.get("download") == ["1"] else "inline"
            if byte_range is None:
                start = 0
                end = file_size - 1
                status = HTTPStatus.OK
            else:
                start, end = byte_range
                status = HTTPStatus.PARTIAL_CONTENT
            body_length = max(0, end - start + 1)

            with source_path.open("rb") as handle:
                handle.seek(start)
                body = handle.read(body_length)

            self.send_response(status)
            self.send_header("Content-Type", "application/pdf")
            self.send_header(
                "Content-Disposition",
                f"{disposition}; filename=\"manual.pdf\"; filename*=UTF-8''{quote(source_path.name)}",
            )
            self.send_header("Accept-Ranges", "bytes")
            if status == HTTPStatus.PARTIAL_CONTENT:
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _serve_document(self, request_path: str, root: Path) -> None:
            source_file = unquote(request_path.removeprefix("/documents/")).strip()
            source_path = _find_local_source_file(root, source_file)
            if source_path is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Source file not found in local cache."})
                return

            body = source_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", _content_type_for_file_path(source_path))
            self.send_header(
                "Content-Disposition",
                f"inline; filename=\"source{source_path.suffix.lower()}\"; filename*=UTF-8''{quote(source_path.name)}",
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            content_length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(content_length)
            if not raw_body:
                return {}
            return json.loads(raw_body.decode("utf-8"))

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Range")
            self.send_header("Access-Control-Expose-Headers", "Accept-Ranges, Content-Range, Content-Length")

        def _serve_raw_doc(self, oss_key: str, base: str = "") -> None:
            """Serve one stored original from OSS (cached locally, unmodified).

            文档直查 criterion (2026-10-07): direct document lookup over the
            catalog-tree-stored originals - no parsing, no chunking. The local
            cache keeps original bytes; HTML rewrites happen at serve time only
            (images routed through our asset endpoint, vendor scripts and
            <base> tags stripped).
            """
            key = _validate_raw_doc_key(oss_key)
            suffix = Path(key).suffix.lower()
            cache_path = RAW_DOCS_CACHE_DIR / f"{hashlib.sha1(key.encode('utf-8')).hexdigest()}{suffix}"
            if not cache_path.exists():
                RAW_DOCS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
                completed = subprocess.run(
                    [
                        _aliyun_cli_path(), "oss", "cp",
                        f"oss://{os.environ.get('OSS_BUCKET', 'repair-knowledge-dev')}/{key}",
                        str(cache_path),
                        "--region", os.environ.get("ALIYUN_REGION", "cn-beijing"),
                        "--force",
                    ],
                    check=False, capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=60,
                )
                if completed.returncode != 0 or not cache_path.exists():
                    raise LookupError(key)
            body = cache_path.read_bytes()
            content_type = "application/pdf" if suffix == ".pdf" else "text/html; charset=utf-8"
            if suffix == ".html":
                body = _rewrite_raw_doc_html(body, key, base)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            if suffix == ".html":
                # defense in depth: nothing executes inside served originals
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'",
                )
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

        def _serve_raw_doc_asset(self, oss_key: str, src: str) -> None:
            """Serve an in-document image: local cache -> our OSS _assets ->
            honest placeholder (assets are harvested alongside docs once the
            vendor account recovers; until then no broken-image icons)."""
            key = _validate_raw_doc_key(oss_key)
            rel = _resolve_asset_path(src, key.split("/")[2] if len(key.split("/")) > 2 else "")
            suffix = Path(rel).suffix.lower()
            if suffix not in {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}:
                raise ValueError("unsupported asset type")
            cache_path = (
                RAW_DOCS_CACHE_DIR / "assets"
                / f"{hashlib.sha1((key + '|' + rel).encode('utf-8')).hexdigest()}{suffix}"
            )
            body = None
            if cache_path.exists():
                body = cache_path.read_bytes()
            else:
                doc_type_index = key.find("/doc_type/")
                if doc_type_index > 0:
                    assets_key = key[:doc_type_index + len("/doc_type/")] + (
                        key[doc_type_index + len("/doc_type/"):].split("/", 1)[0]
                    ) + "/_assets/" + rel
                    RAW_DOCS_CACHE_DIR.joinpath("assets").mkdir(parents=True, exist_ok=True)
                    completed = subprocess.run(
                        [
                            _aliyun_cli_path(), "oss", "cp",
                            f"oss://{os.environ.get('OSS_BUCKET', 'repair-knowledge-dev')}/{assets_key}",
                            str(cache_path),
                            "--region", os.environ.get("ALIYUN_REGION", "cn-beijing"),
                        ],
                        check=False, capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=60,
                    )
                    if completed.returncode == 0 and cache_path.exists():
                        body = cache_path.read_bytes()
            content_type = "image/svg+xml"
            if body is None:
                body = _RAW_DOC_PLACEHOLDER_SVG
            else:
                content_type = {
                    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                    ".gif": "image/gif", ".svg": "image/svg+xml", ".webp": "image/webp",
                }[suffix]
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(body)

    def _run_query_pipeline(payload: dict[str, Any]) -> dict[str, Any]:
        started_at = time.perf_counter()
        question = str(payload.get("question", "")).strip()
        if not question:
            raise ValueError("Field 'question' is required.")

        expanded_question = _expand_query_terms(question)
        core_entities = _match_core_repair_entities(
            expanded_question,
            retriever_holder["repair_entity_registry"],
        )
        query_intent = _parse_query_intent_for_api(expanded_question)
        suggested_filters = _suggest_filters_from_query_intent(query_intent)
        filters = _clean_filters(payload.get("filters", {}))
        allowed_document_ids_raw = payload.get("allowed_document_ids")
        if allowed_document_ids_raw is None:
            allowed_document_ids = None
        else:
            if (
                not isinstance(allowed_document_ids_raw, list)
                or any(
                    not isinstance(value, str)
                    or not value.strip()
                    or value != value.strip()
                    for value in allowed_document_ids_raw
                )
                or len(set(allowed_document_ids_raw)) != len(allowed_document_ids_raw)
            ):
                raise ValueError(
                    "Field 'allowed_document_ids' must contain unique, normalized non-empty strings."
                )
            allowed_document_ids = frozenset(allowed_document_ids_raw)
        if bool(payload.get("auto_override_filters")):
            filters = _merge_filters_with_suggested(
                filters,
                suggested_filters,
                query_intent,
            )
        top_k = int(payload.get("top_k", 5))
        results = retriever_holder["retriever"].search(
            expanded_question,
            filters=filters,
            top_k=top_k,
            allowed_document_ids=allowed_document_ids,
        )
        effective_filters = filters
        relaxed_from_filters: dict[str, str] | None = None
        if not results and filters and bool(payload.get("auto_relax_filters", True)):
            relaxed_filters = _relaxed_filters_for_empty_results(filters, query_intent)
            if relaxed_filters != filters:
                relaxed_results = retriever_holder["retriever"].search(
                    expanded_question,
                    filters=relaxed_filters,
                    top_k=top_k,
                    allowed_document_ids=allowed_document_ids,
                )
                if relaxed_results:
                    results = relaxed_results
                    effective_filters = relaxed_filters
                    relaxed_from_filters = filters
        if not results and bool(payload.get("auto_relax_filters", True)):
            fallback_results = retriever_holder["retriever"].search(
                question,
                filters={},
                top_k=top_k,
                allowed_document_ids=allowed_document_ids,
            )
            if fallback_results:
                results = fallback_results
                relaxed_from_filters = effective_filters
                effective_filters = {}
        evidence = [
            _attach_material_mapping(
                _attach_document_registry(
                    _attach_page_images(result.to_dict(), root),
                    retriever_holder["document_registry"],
                ),
                retriever_holder["material_index"],
            )
            for result in results
        ]
        evidence = _dedupe_evidence_results(evidence, limit=top_k)
        pre_entity_filter_evidence = list(evidence)
        evidence = _filter_evidence_by_core_entities(evidence, core_entities)
        core_entity_blocked = bool(core_entities and pre_entity_filter_evidence and not evidence)
        evidence = _expand_diagnostic_page_group(
            evidence,
            retriever_holder["chunk_index"],
            root,
            retriever_holder["document_registry"],
            retriever_holder["material_index"],
            limit=top_k,
            allowed_document_ids=allowed_document_ids,
        )
        # Derived material units may aggregate content from multiple sources. Until
        # each unit has its own complete source-rights projection, do not return them
        # through the authorized-source path.
        material_units = (
            []
            if allowed_document_ids is not None
            else _material_units_for_evidence(evidence, retriever_holder["material_index"])
        )
        material_units = [
            _attach_document_to_material_unit(unit, retriever_holder["document_registry"])
            for unit in material_units
        ]
        verification = verify_evidence(
            evidence,
            filters=filters,
            min_source_priority=_min_source_priority(payload),
        )
        verification_payload = verification.to_dict()
        if core_entity_blocked:
            verification_payload = {
                **verification_payload,
                "status": "insufficient_evidence",
                "confidence": 0.0,
                "evidence_count": 0,
                "issues": [
                    *verification_payload.get("issues", []),
                    {
                        "code": "core_entity_not_found_in_evidence",
                        "message": "Retrieved candidates only matched broad terms and were blocked by the core-entity gate.",
                        "severity": "error",
                    },
                ],
            }
        if _should_suppress_relaxed_vehicle_mismatch(
            filters=filters,
            relaxed_from_filters=relaxed_from_filters,
            query_intent=query_intent,
            evidence=evidence,
            verification=verification_payload,
        ):
            evidence = []
            material_units = []
            verification_payload = {
                "status": "insufficient_evidence",
                "confidence": 0.0,
                "evidence_count": 0,
                "max_risk_level": verification_payload.get("max_risk_level", "normal"),
                "issues": [
                    *verification_payload.get("issues", []),
                    {
                        "code": "relaxed_results_vehicle_mismatch",
                        "message": "Relaxed retrieval only returned evidence that mismatched explicit vehicle filters.",
                        "severity": "error",
                    },
                ],
            }
        trace = build_query_trace(
            question=question,
            filters=filters,
            top_k=top_k,
            evidence=evidence,
            verification=verification_payload,
            duration_ms=(time.perf_counter() - started_at) * 1000,
            query_intent=query_intent,
            material_units=material_units,
            core_entities=core_entities,
            core_entity_gate={
                "matched_query_entities": len(core_entities),
                "pre_filter_candidate_count": len(pre_entity_filter_evidence),
                "post_filter_candidate_count": len(evidence),
                "blocked_all_candidates": core_entity_blocked,
            },
        )
        _write_query_trace(trace, write_query_trace)
        return {
            "question": question,
            "filters": effective_filters,
            "relaxed_from_filters": relaxed_from_filters,
            "query_intent": query_intent,
            "core_entities": core_entities,
            "suggested_filters": suggested_filters,
            "query_clarification": _query_clarification_hint(question, query_intent, evidence, core_entities),
            "answer_mode": "evidence_only" if evidence else "insufficient_evidence",
            "trace_id": trace["trace_id"],
            "verification": verification_payload,
            "material_units": material_units,
            "evidence": evidence,
        }

    return QueryHandler


def _query_trace_path() -> Path:
    configured = os.environ.get("RETRIEVAL_TRACE_PATH")
    if configured:
        return Path(configured)
    return ROOT / "data" / "observability" / "retrieval_traces.jsonl"


def _write_query_trace(trace: dict[str, Any], writer) -> None:
    try:
        writer(trace, _query_trace_path())
    except Exception:
        return


def _material_mappings_path_for_chunks(chunks_path: Path) -> Path:
    configured = os.environ.get("MATERIAL_MAPPINGS_PATH")
    if configured:
        return Path(configured)
    return chunks_path.with_name("combined_material_mappings.jsonl")


def _document_registry_path() -> Path:
    configured = os.environ.get("DOCUMENT_REGISTRY_PATH")
    if configured:
        return Path(configured)
    return DOCUMENT_REGISTRY_PATH


def _repair_entity_synonyms_path() -> Path:
    configured = os.environ.get("REPAIR_ENTITY_SYNONYMS_PATH")
    if configured:
        return Path(configured)
    return REPAIR_ENTITY_SYNONYMS_PATH


def _load_repair_entity_registry(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"entities": []}
    return json.loads(path.read_text(encoding="utf-8"))


def _load_material_mapping_index(path: Path) -> dict[str, dict[str, Any]]:
    by_chunk_id: dict[str, dict[str, Any]] = {}
    by_unit_id: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return {"by_chunk_id": by_chunk_id, "by_unit_id": by_unit_id}

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        mapping = json.loads(line)
        material_unit_id = str(mapping.get("material_unit_id") or "")
        if not material_unit_id:
            raise ValueError(f"Material mapping missing material_unit_id in {path}")
        by_unit_id[material_unit_id] = mapping
        for ref in mapping.get("content_refs", []):
            chunk_id = str((ref or {}).get("chunk_id") or "")
            if chunk_id:
                by_chunk_id[chunk_id] = mapping
    return {"by_chunk_id": by_chunk_id, "by_unit_id": by_unit_id}


def _load_chunk_index(path: Path) -> dict[str, dict[tuple[str, int], dict[str, Any]]]:
    by_source_page: dict[tuple[str, int], dict[str, Any]] = {}
    if not path.exists():
        return {"by_source_page": by_source_page}

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        chunk = json.loads(line)
        source_uri = str(chunk.get("source_uri") or "")
        page_start = _safe_int(chunk.get("page_start"))
        if not source_uri or page_start is None:
            continue
        key = (source_uri, page_start)
        current = by_source_page.get(key)
        if current is None or len(str(chunk.get("text") or "")) > len(str(current.get("text") or "")):
            by_source_page[key] = chunk
    return {"by_source_page": by_source_page}


def _load_document_registry(path: Path) -> dict[str, dict[str, Any]]:
    by_source_uri: dict[str, dict[str, Any]] = {}
    by_document_id: dict[str, dict[str, Any]] = {}
    records: list[dict[str, Any]] = []
    if not path.exists():
        return {"by_source_uri": by_source_uri, "by_document_id": by_document_id, "records": records}

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        records.append(record)
        document_id = str(record.get("document_id") or "")
        for key in ("source_uri", "original_source_uri", "canonical_source_uri", "manual_link"):
            value = str(record.get(key) or "")
            if value:
                by_source_uri[value] = record
        if document_id:
            by_document_id[document_id] = record
    return {"by_source_uri": by_source_uri, "by_document_id": by_document_id, "records": records}


def _load_retriever_with_registry(
    chunks_path: Path,
    registry: dict[str, dict[str, Any]],
) -> LocalRetriever:
    retriever = LocalRetriever.from_jsonl(chunks_path)
    retriever.chunks = [
        _apply_registry_to_chunk(chunk, registry)
        for chunk in retriever.chunks
    ]
    return retriever


def _apply_registry_to_chunk(
    chunk: dict[str, Any],
    registry: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    chunk = _apply_raw_path_metadata(chunk)
    record = _find_document_registry_record(chunk, registry)
    if not record:
        return chunk
    enriched = dict(chunk)
    for field in ("brand", "model", "year", "system", "doc_type"):
        value = record.get(field)
        if value:
            enriched[field] = value
    metadata = dict(enriched.get("metadata") or {})
    metadata["document_registry"] = {
        "document_id": record.get("document_id"),
        "review_status": record.get("review_status"),
        "classification_source": record.get("classification_source"),
    }
    enriched["metadata"] = metadata
    return enriched


def _apply_raw_path_metadata(chunk: dict[str, Any]) -> dict[str, Any]:
    metadata = _metadata_from_source_uri(str(chunk.get("source_uri") or ""))
    if not metadata:
        return chunk
    enriched = dict(chunk)
    for field in ("brand", "model", "system", "doc_type"):
        value = metadata.get(field)
        if value:
            enriched[field] = value
    chunk_metadata = dict(enriched.get("metadata") or {})
    chunk_metadata["path_metadata"] = metadata
    enriched["metadata"] = chunk_metadata
    return enriched


def _metadata_from_source_uri(source_uri: str) -> dict[str, str]:
    parsed = urlparse(source_uri)
    if parsed.scheme == "oss":
        path = parsed.path.lstrip("/")
    else:
        path = source_uri
    parts = [unquote(part) for part in path.split("/") if part]
    if len(parts) < 2 or parts[0] != "raw" or parts[1] == "inbox":
        return {}

    if len(parts) >= 8 and parts[1] == "brand" and parts[3] == "series" and parts[5] == "system":
        metadata = {
            "brand": parts[2],
            "model": parts[4],
            "system": parts[6],
        }
        if len(parts) >= 10 and parts[7] == "doc_type":
            metadata["doc_type"] = parts[8]
        return metadata

    metadata: dict[str, str] = {}
    for field_name, value in zip(("brand", "model", "system", "doc_type"), parts[1:5]):
        if value:
            metadata[field_name] = value
    return metadata


def _attach_document_registry(
    evidence: dict[str, Any],
    registry: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    record = _find_document_registry_record(evidence, registry)
    enriched = dict(evidence)
    if not record:
        document = _document_summary_from_evidence(evidence)
        if document:
            enriched["document"] = document
        return enriched
    enriched["document"] = _document_registry_summary(record)
    return enriched


def _find_document_registry_record(
    evidence: dict[str, Any],
    registry: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    source_index = registry.get("by_source_uri") or {}
    document_index = registry.get("by_document_id") or {}
    for key in ("source_uri",):
        value = str(evidence.get(key) or "")
        if value and value in source_index:
            return source_index[value]
    document_id = str(evidence.get("document_id") or "")
    if document_id and document_id in document_index:
        return document_index[document_id]
    return None


def _document_registry_summary(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "document_id": record.get("document_id"),
        "title": record.get("title"),
        "source_file": record.get("source_file"),
        "file_size_bytes": record.get("file_size_bytes"),
        "brand": record.get("brand"),
        "brand_slug": record.get("brand_slug"),
        "model": record.get("model"),
        "model_slug": record.get("model_slug"),
        "year": record.get("year"),
        "system": record.get("system"),
        "system_label": record.get("system_label"),
        "doc_type": record.get("doc_type"),
        "doc_type_label": record.get("doc_type_label"),
        "version": record.get("version"),
        "review_status": record.get("review_status"),
        "classification_source": record.get("classification_source"),
        "created_at": record.get("created_at"),
        "manual_link": record.get("manual_link") or record.get("canonical_source_uri") or record.get("source_uri"),
        "canonical_source_uri": record.get("canonical_source_uri"),
        "original_source_uri": record.get("original_source_uri"),
        "source_uri": record.get("source_uri"),
    }


def _document_library_payload() -> dict[str, Any]:
    registry = _load_document_registry(_document_registry_path())
    documents = [
        _document_registry_summary(record)
        for record in registry.get("records", [])
        if isinstance(record, dict)
    ]
    documents.sort(
        key=lambda item: (
            str(item.get("brand") or ""),
            str(item.get("model") or ""),
            str(item.get("system_label") or item.get("system") or ""),
            str(item.get("created_at") or ""),
        ),
        reverse=False,
    )
    return {
        "document_count": len(documents),
        "groups": _group_documents_for_library(documents),
        "documents": documents,
    }


def _group_documents_for_library(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for document in documents:
        brand = str(document.get("brand") or "未分类品牌")
        model = str(document.get("model") or "未分类车系")
        system = str(document.get("system_label") or document.get("system") or "未分类系统")
        grouped.setdefault((brand, model, system), []).append(document)

    groups: list[dict[str, Any]] = []
    for (brand, model, system), items in sorted(grouped.items(), key=lambda item: item[0]):
        ordered_items = sorted(
            items,
            key=lambda doc: (
                str(doc.get("title") or ""),
                str(doc.get("created_at") or ""),
            ),
        )
        groups.append(
            {
                "brand": brand,
                "model": model,
                "system": system,
                "document_count": len(ordered_items),
                "documents": ordered_items,
            }
        )
    return groups


def _document_summary_from_evidence(evidence: dict[str, Any]) -> dict[str, Any] | None:
    source_file = str(evidence.get("source_file") or "").strip()
    source_uri = str(evidence.get("source_uri") or "").strip()
    if not source_file and not source_uri:
        return None

    filename = source_file or unquote(source_uri.rstrip("/").split("/")[-1])
    if not filename:
        return None

    metadata = _metadata_from_source_uri(source_uri)
    return {
        "document_id": evidence.get("document_id"),
        "title": Path(filename).stem,
        "source_file": filename,
        "brand": evidence.get("brand") or metadata.get("brand"),
        "model": evidence.get("model") or metadata.get("model"),
        "year": evidence.get("year"),
        "system": evidence.get("system") or metadata.get("system"),
        "doc_type": evidence.get("doc_type") or metadata.get("doc_type"),
        "manual_link": source_uri,
        "canonical_source_uri": source_uri,
        "original_source_uri": evidence.get("original_source_uri") or source_uri,
    }


def _mini_query_response(payload: dict[str, Any]) -> dict[str, Any]:
    evidence = [
        _mini_evidence_item(item)
        for item in payload.get("evidence", [])
    ]
    verification = payload.get("verification") or {}
    clarification = payload.get("query_clarification")
    return {
        "question": payload.get("question") or "",
        "trace_id": payload.get("trace_id") or "",
        "answer_mode": payload.get("answer_mode") or ("evidence_only" if evidence else "insufficient_evidence"),
        "verification": {
            "status": verification.get("status"),
            "confidence": verification.get("confidence"),
            "evidence_count": verification.get("evidence_count", len(evidence)),
            "issues": verification.get("issues", []),
        },
        "clarification": clarification,
        "evidence": evidence,
    }


def _mini_evidence_item(item: dict[str, Any]) -> dict[str, Any]:
    document = item.get("document") or _document_summary_from_evidence(item) or {}
    page_images = []
    for image in item.get("page_images", []) or []:
        url = str(image.get("url") or "").strip()
        if not url:
            continue
        page_images.append(
            {
                "page": image.get("page"),
                "label": image.get("label") or (
                    f"第 {_safe_int(image.get('page'))} 页" if _safe_int(image.get("page")) else "原文页图"
                ),
                "url": url,
            }
        )
    return {
        "title": document.get("title") or item.get("source_file") or "维修资料页面",
        "source_file": item.get("source_file"),
        "source_uri": item.get("source_uri"),
        "page_start": item.get("page_start"),
        "page_end": item.get("page_end"),
        "text": item.get("text") or "",
        "page_image_notice": item.get("page_image_notice") or "",
        "page_images": page_images,
        "document": {
            "title": document.get("title"),
            "source_file": document.get("source_file"),
            "brand": document.get("brand"),
            "model": document.get("model"),
            "year": document.get("year"),
            "system": document.get("system"),
            "doc_type": document.get("doc_type"),
            "manual_link": document.get("manual_link"),
        },
    }


TECHNICAL_CARD_SCHEMA_VERSION = "technical-card.knowledge.v1"
TECHNICAL_CARD_SECTION_STATUSES = ("ready", "conditional", "missing", "restricted", "error")

# same DTC shape as the chunker entity extractor (P/C/B/U + 4-6 hex)
_TECHNICAL_CARD_DTC_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])([PCBU][0-9A-F]{4}(?:[0-9A-F]{2})?)(?![A-Za-z0-9])",
    re.IGNORECASE,
)


def _technical_card_resolve_repair_intent(intent_text: str) -> dict[str, Any]:
    """Resolve the card's repair item against the repair system tree and
    exact DTC codes. Only unambiguous single hits become strict filters
    (outline rule: 歧义不自动选定 - ambiguous matches stay suggestions)."""
    text = str(intent_text or "").strip()
    result: dict[str, Any] = {"system": None, "system_candidates": [], "dtc_codes": []}
    if not text:
        return result
    repair_match = match_repair_intent(text, _load_repair_catalog().data)
    candidates: list[dict[str, Any]] = []
    seen_systems: set[str] = set()
    for hit in repair_match.get("hits", []):
        context = hit.get("context") or {}
        system_id = context.get("system_id")
        if not system_id or system_id in seen_systems:
            continue
        seen_systems.add(system_id)
        candidates.append(
            {
                "system_id": system_id,
                "system_name_cn": context.get("system_name_cn") or hit.get("name_cn") or system_id,
                "matched_alias": hit.get("alias"),
                "match_level": hit.get("level"),
            }
        )
    result["system_candidates"] = candidates[:5]
    if len(candidates) == 1:
        result["system"] = candidates[0]
    result["dtc_codes"] = sorted(
        {match.group(1).upper() for match in _TECHNICAL_CARD_DTC_PATTERN.finditer(text)}
    )
    return result


def _technical_card_scope_text(value: Any) -> str:
    return str(value or "").strip()


def _technical_card_doc_label(doc_type: str) -> str | None:
    for item in _upload_schema().get("doc_types", []):
        if str(item.get("value") or "") == doc_type:
            return str(item.get("label") or doc_type)
    return None


def _technical_card_series_model_scope(brand_name_en: str, brand_name_cn: str, series_name_cn: str) -> str:
    """Same short-name qualification rule as the client catalog selection:
    a single-latin-letter series name (V/Y) is only safe when brand-qualified."""
    if re.fullmatch(r"[A-Za-z]", series_name_cn):
        return f"{brand_name_en or brand_name_cn} {series_name_cn}"
    return series_name_cn


def _raw_doc_open_state(oss_key: str) -> str:
    """Honest readability of one stored original for the technical card:
    cached -> served locally, oss_fetch -> download attempted on open,
    unavailable -> currently unreadable (no cache, no OSS tool)."""
    suffix = Path(oss_key).suffix.lower()
    cache_path = RAW_DOCS_CACHE_DIR / f"{hashlib.sha1(oss_key.encode('utf-8')).hexdigest()}{suffix}"
    if cache_path.exists():
        return "cached"
    try:
        cli = _aliyun_cli_path()
    except Exception:
        return "unavailable"
    if Path(cli).is_file() or shutil.which(cli) is not None:
        return "oss_fetch"
    return "unavailable"


def _technical_card_vehicle_section(brand_id: str, series_id: str, notices: list[str]) -> dict[str, Any]:
    if not brand_id:
        return {
            "status": "conditional",
            "message": "尚未选择车辆。技术卡严格按目录选择的车型限定检索，请先在品牌库选择品牌与车系。",
            "missing_fields": ["brand_id", "series_id"],
            "identity_source": "none",
            "pending_confirmations": ["品牌与车系未确认，检索未执行"],
        }
    try:
        detail = _catalog_tree_brand(brand_id)
    except LookupError as exc:
        raise ValueError(f"未知的品牌 brand_id：{brand_id}") from exc
    brand = detail["brand"]
    vehicle: dict[str, Any] = {
        "status": "ready",
        "brand_id": brand["brand_id"],
        "brand_name_cn": brand["name_cn"],
        "brand_name_en": brand["name_en"],
        "group_name": brand["group_name"],
        "identity_source": "catalog_selection",
        "missing_fields": [],
        "pending_confirmations": [],
    }
    if not series_id:
        vehicle["status"] = "conditional"
        vehicle["missing_fields"] = ["series_id"]
        vehicle["message"] = "已限定品牌，但车系未确认；结果可能覆盖该品牌多个车系，不视为当前车辆的严格资料。"
        vehicle["pending_confirmations"].append("车系未确认")
        return vehicle
    series = next((item for item in detail["series"] if item["series_id"] == series_id), None)
    if series is None:
        raise ValueError("所选车系不属于该品牌，已拒绝检索以避免串车。")
    vehicle.update(
        {
            "series_id": series["series_id"],
            "series_name_cn": series["name_cn"],
            "year_range": series["year_range"],
            "fuel_types": series["fuel_types"],
            "engines": series["engines"],
            "chassis_codes": series["chassis_codes"],
            "variant_count": series["variant_count"],
        }
    )
    engines = [str(item) for item in series["engines"] if str(item).strip()]
    if len(engines) > 1:
        vehicle["pending_confirmations"].append(
            f"发动机配置存在 {len(engines)} 个候选：{' / '.join(engines[:4])}，需按实车确认"
        )
    fuel_types = [str(item) for item in series["fuel_types"] if str(item).strip()]
    if len(fuel_types) > 1:
        vehicle["pending_confirmations"].append(
            f"动力类型存在 {len(fuel_types)} 个候选：{' / '.join(fuel_types[:4])}，需按实车确认"
        )
    year_range = [str(year) for year in series["year_range"] if str(year).strip()]
    if not year_range:
        vehicle["pending_confirmations"].append("目录未记录年款范围，具体年款需按实车/VIN确认")
    elif len(year_range) == 2 and year_range[0] != year_range[1]:
        vehicle["pending_confirmations"].append(
            f"年款范围 {year_range[0]}–{year_range[1]}，具体年款需按实车确认"
        )
    if not engines:
        vehicle["pending_confirmations"].append("目录未记录发动机/动力总成配置，需按实车/VIN确认")
    if not fuel_types:
        vehicle["pending_confirmations"].append("目录未记录动力类型，需按实车/VIN确认")
    if int(series.get("variant_count") or 0) <= 0:
        vehicle["pending_confirmations"].append("目录未提供细分配置变体，无法核验具体配置/选装适用性")
    if vehicle["pending_confirmations"]:
        vehicle["status"] = "conditional"
        vehicle["message"] = (
            "已按目录选择限定品牌与车系；车辆身份未经 VIN 级核验，"
            "目录中的候选配置需按实车确认，未记录的配置不能推断。"
        )
    else:
        vehicle["message"] = "已按目录选择限定车辆；车辆身份未经 VIN 级核验，具体实车配置仍需核对。"
    notices.append(
        "车辆身份来自目录选择，未做 VIN 级核验；年款、发动机等配置为候选值，关键施工参数需按实车配置确认。"
    )
    return vehicle


def _technical_card_applicability_review(vehicle: dict[str, Any]) -> dict[str, Any]:
    """Report what the catalog can and cannot prove about the selected real vehicle."""
    directory_missing_fields: list[str] = []
    if not vehicle.get("series_id"):
        directory_missing_fields.append("series")
    if not vehicle.get("year_range"):
        directory_missing_fields.append("year_range")
    if not vehicle.get("fuel_types"):
        directory_missing_fields.append("fuel_types")
    if not vehicle.get("engines"):
        directory_missing_fields.append("engines")
    if not vehicle.get("variant_count"):
        directory_missing_fields.append("vehicle_variants")

    labels = {
        "series": "车系",
        "year_range": "年款范围",
        "fuel_types": "动力类型",
        "engines": "发动机/动力总成",
        "vehicle_variants": "细分配置变体",
    }
    missing = [labels[field] for field in directory_missing_fields]
    if missing:
        message = (
            "目录未记录以下配置字段：" + "、".join(missing) + "；"
            "当前只确认到目录品牌/车系，尚未核验 VIN、实车年款、动力总成及具体配置。"
            "资料命中不等于适用于当前实车。"
        )
    else:
        message = (
            "目录提供的是年款/动力候选信息；当前只选择品牌/车系，尚未核验 VIN、实车年款、"
            "动力总成及具体配置。资料命中不等于适用于当前实车。"
        )
    return {
        "status": "conditional",
        "verified": False,
        "scope_level": "brand_series" if vehicle.get("series_id") else "brand_only",
        "directory_missing_fields": directory_missing_fields,
        "unverified_fields": ["vin", "model_year", "fuel_type", "engine", "trim_or_variant"],
        "message": message,
    }


def _technical_card_source_applicability(
    source_year: Any,
    applicability_review: dict[str, Any],
) -> dict[str, Any]:
    """A document's indexed year is provenance, not proof of real-vehicle fit."""
    year = str(source_year or "").strip()
    prefix = f"原件索引标注 {year} 款；" if year else "原件索引未记录明确年款；"
    return {
        "status": "conditional",
        "verified": False,
        "source_year": year or None,
        "message": prefix + str(applicability_review["message"]),
    }


def _technical_card_source_rights_review() -> dict[str, Any]:
    """The current raw-doc index has no authoritative license/permission contract."""
    return {
        "status": "not_recorded",
        "source": "data/raw-docs/index.jsonl",
        "message": (
            "当前原件索引未提供可核验的许可/授权依据，系统尚未核验该资料的可用范围；"
            "不据此认定允许公开发布、转售或向第三方提供。"
        ),
    }


class TechnicalCardSourceSelectionIncomplete(RuntimeError):
    """The provider cannot prove a complete metadata-only candidate set."""


class StaleTechnicalCardSourceSelection(RuntimeError):
    """The candidate list changed or the request context no longer matches."""


def _technical_card_internal_auth_error(
    authorization_header: str,
) -> tuple[HTTPStatus, str] | None:
    expected = os.environ.get("TECHNICAL_CARD_INTERNAL_TOKEN", "").strip()
    if not expected:
        return (HTTPStatus.SERVICE_UNAVAILABLE, "technical_card_internal_auth_unconfigured")
    scheme, separator, supplied = str(authorization_header or "").partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not supplied.strip()
        or not hmac.compare_digest(supplied.strip(), expected)
    ):
        return (HTTPStatus.UNAUTHORIZED, "technical_card_internal_unauthorized")
    return None


def _technical_card_demo_request_allowed(client_address: str, server_address: str) -> bool:
    """Allow the local demo only when both client and server are loopback."""
    try:
        return (
            ipaddress.ip_address(client_address).is_loopback
            and ipaddress.ip_address(server_address).is_loopback
        )
    except ValueError:
        return False


def _technical_card_demo_access_error(
    client_address: str, server_address: str
) -> tuple[HTTPStatus, str] | None:
    if os.environ.get("TECHNICAL_CARD_DEMO_MODE", "").strip().lower() not in {"1", "true"}:
        return (HTTPStatus.SERVICE_UNAVAILABLE, "technical_card_demo_mode_disabled")
    if not _technical_card_demo_request_allowed(client_address, server_address):
        return (HTTPStatus.FORBIDDEN, "technical_card_demo_loopback_only")
    return None


def _technical_card_is_local_demo_content_path(path: str) -> bool:
    if path in {"/query", "/mini/query"}:
        return True
    return path.startswith((
        "/chunks/", "/raw-docs/", "/page-images/", "/manual-viewer/",
        "/manual-open/", "/manuals/", "/documents/",
    ))


def _technical_card_demo_access_error_for_handler(handler: Any) -> tuple[HTTPStatus, str] | None:
    try:
        client_address = handler.client_address[0]
        server_address = handler.server.server_address[0]
    except (AttributeError, IndexError, TypeError):
        return (HTTPStatus.SERVICE_UNAVAILABLE, "technical_card_demo_context_unavailable")
    return _technical_card_demo_access_error(client_address, server_address)


def _tenant_workspace_demo_gate(handler: Any) -> tuple[HTTPStatus, str] | None:
    """Independent-tenant demo gate: env flag + loopback only (isolated)."""
    if os.environ.get("TENANT_WORKSPACE_DEMO_MODE", "").strip().lower() not in {"1", "true"}:
        return (HTTPStatus.SERVICE_UNAVAILABLE, "tenant_workspace_demo_mode_disabled")
    if not _technical_card_demo_request_allowed(
        handler.client_address[0], handler.server.server_address[0]
    ):
        return (HTTPStatus.FORBIDDEN, "tenant_workspace_demo_loopback_only")
    return None


def _tenant_workspace_internal_auth_error(
    authorization_header: str,
) -> tuple[HTTPStatus, str] | None:
    """Production-shaped workspace gate: internal bearer token, fail-closed
    when unconfigured (actual tenant opening stays blocked without a gateway)."""
    expected = os.environ.get("TENANT_WORKSPACE_INTERNAL_TOKEN", "").strip()
    if not expected:
        return (HTTPStatus.SERVICE_UNAVAILABLE, "tenant_workspace_auth_unconfigured")
    scheme, separator, supplied = str(authorization_header or "").partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not supplied.strip()
        or not hmac.compare_digest(supplied.strip(), expected)
    ):
        return (HTTPStatus.UNAUTHORIZED, "tenant_workspace_unauthorized")
    return None


_TENANT_WORKSPACE_ERROR_STATUS = {
    "tenant_assertion_invalid": HTTPStatus.BAD_REQUEST,
    "tenant_member_not_active": HTTPStatus.FORBIDDEN,
    "tenant_entitlement_missing": HTTPStatus.FORBIDDEN,
    "tenant_subscription_expired": HTTPStatus.FORBIDDEN,
    "license_expired": HTTPStatus.FORBIDDEN,
    "license_channel_not_licensed": HTTPStatus.FORBIDDEN,
    "license_tenant_not_licensed": HTTPStatus.FORBIDDEN,
    "license_not_recorded": HTTPStatus.FORBIDDEN,
    "tenant_task_not_found": HTTPStatus.NOT_FOUND,
    "tenant_task_not_visible": HTTPStatus.NOT_FOUND,
    "tenant_task_version_stale": HTTPStatus.CONFLICT,
    "tenant_task_vehicle_mismatch": HTTPStatus.CONFLICT,
    "tenant_operation_conflict": HTTPStatus.CONFLICT,
    "tenant_operation_retry_needed": HTTPStatus.CONFLICT,
    "tenant_member_directory_unavailable": HTTPStatus.SERVICE_UNAVAILABLE,
    "tenant_workspace_auth_unconfigured": HTTPStatus.SERVICE_UNAVAILABLE,
    "demo_member_unknown": HTTPStatus.FORBIDDEN,
    "demo_member_required": HTTPStatus.BAD_REQUEST,
}


def _tenant_workspace_error_status(code: str) -> HTTPStatus:
    return _TENANT_WORKSPACE_ERROR_STATUS.get(code, HTTPStatus.BAD_REQUEST)


def _technical_card_metadata_field_matches(value: Any, expected: str) -> bool:
    left = re.sub(r"[\s_\-·/]+", "", str(value or "")).casefold()
    right = re.sub(r"[\s_\-·/]+", "", str(expected or "")).casefold()
    left = re.sub(r"[（）()【】\[\]{}:：,，.。]+", "", left)
    right = re.sub(r"[（）()【】\[\]{}:：,，.。]+", "", right)
    return bool(left and right and (left in right or right in left))


def _technical_card_source_candidates(
    payload: dict[str, Any],
    document_registry: dict[str, Any],
) -> dict[str, Any]:
    """Return a complete, metadata-only source set; never inspect chunk text."""
    brand_id = _technical_card_scope_text(payload.get("brand_id"))
    series_id = _technical_card_scope_text(payload.get("series_id"))
    doc_type = _technical_card_scope_text(payload.get("doc_type"))
    intent_text = _technical_card_scope_text(payload.get("intent_text"))
    top_k = _safe_int(payload.get("top_k")) or 5
    if not brand_id or not series_id:
        raise ValueError("brand_id and series_id are required for source selection")
    if not doc_type and not intent_text:
        raise ValueError("doc_type or intent_text is required for source selection")
    if doc_type and _technical_card_doc_label(doc_type) is None:
        raise ValueError(f"Unknown document type: {doc_type}")

    try:
        vehicle = _technical_card_vehicle_section(brand_id, series_id, [])
    except LookupError as exc:
        raise ValueError("Selected series does not belong to the selected brand") from exc
    if not vehicle.get("series_id"):
        raise ValueError("A valid catalog series must be selected")
    brand_filter = str(vehicle.get("brand_name_cn") or "").strip()
    model_filter = _technical_card_series_model_scope(
        str(vehicle.get("brand_name_en") or ""),
        brand_filter,
        str(vehicle.get("series_name_cn") or ""),
    )
    if not brand_filter or not model_filter:
        raise TechnicalCardSourceSelectionIncomplete(
            "The selected vehicle does not have complete source-filter metadata"
        )

    records = document_registry.get("records") if isinstance(document_registry, dict) else None
    if not isinstance(records, list) or not records:
        raise TechnicalCardSourceSelectionIncomplete("Document registry is unavailable or empty")

    candidates_by_id: dict[str, dict[str, Any]] = {}
    revision_fields_by_id: dict[str, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            raise TechnicalCardSourceSelectionIncomplete("Document registry contains a non-object row")
        record_brand = str(record.get("brand") or "").strip()
        record_model = str(record.get("model") or "").strip()
        record_doc_type = str(record.get("doc_type") or "").strip()
        if not record_brand or not record_model:
            continue
        if not _technical_card_metadata_field_matches(record_brand, brand_filter):
            continue
        if not _technical_card_metadata_field_matches(record_model, model_filter):
            continue
        if doc_type and record_doc_type != doc_type:
            continue
        document_id = str(record.get("document_id") or "").strip()
        if not document_id:
            raise TechnicalCardSourceSelectionIncomplete(
                "A matching document registry row has no stable document ID"
            )
        public_candidate = {
            "document_id": document_id,
            "title": str(record.get("title") or ""),
            "brand": record_brand,
            "model": record_model,
            "year": str(record.get("year") or ""),
            "system": str(record.get("system") or ""),
            "doc_type": record_doc_type,
            "version": str(record.get("version") or ""),
            "review_status": str(record.get("review_status") or ""),
        }
        revision_fields = {
            **public_candidate,
            "source_uri": str(record.get("source_uri") or ""),
            "canonical_source_uri": str(record.get("canonical_source_uri") or ""),
            "original_source_uri": str(record.get("original_source_uri") or ""),
            "created_at": str(record.get("created_at") or ""),
            "file_size_bytes": record.get("file_size_bytes"),
        }
        previous = revision_fields_by_id.get(document_id)
        if previous is not None and previous != revision_fields:
            raise TechnicalCardSourceSelectionIncomplete(
                "Document registry contains conflicting metadata for one document ID"
            )
        candidates_by_id[document_id] = public_candidate
        revision_fields_by_id[document_id] = revision_fields

    candidates = [candidates_by_id[key] for key in sorted(candidates_by_id)]
    revision_rows = [revision_fields_by_id[key] for key in sorted(revision_fields_by_id)]
    query_context = {
        "brand_id": brand_id,
        "series_id": series_id,
        "doc_type": doc_type,
        "intent_text": intent_text,
        "top_k": top_k,
    }
    query_fingerprint = hashlib.sha256(
        json.dumps(query_context, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    candidate_revision = hashlib.sha256(
        json.dumps(revision_rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return {
        "schema_version": "technical-card.source-candidates.v1",
        "complete": True,
        "query_fingerprint": query_fingerprint,
        "candidate_revision": candidate_revision,
        "candidate_count": len(candidates),
        "candidates": candidates,
    }


def _technical_card_chunk_document_id(chunk: dict[str, Any]) -> str:
    direct = str(chunk.get("document_id") or "").strip()
    if direct:
        return direct
    metadata = chunk.get("metadata")
    if isinstance(metadata, dict):
        registry = metadata.get("document_registry")
        if isinstance(registry, dict):
            return str(registry.get("document_id") or "").strip()
    return ""


def _strip_direct_source_links(value: Any) -> Any:
    blocked_keys = {
        "source_uri",
        "original_source_uri",
        "canonical_source_uri",
        "manual_link",
        "oss_key",
        "source_file",
        "file_url",
        "object_key",
        "signed_url",
        "download_url",
        "material_unit",
        "material_unit_id",
        "material_units",
    }
    if isinstance(value, dict):
        return {
            key: _strip_direct_source_links(item)
            for key, item in value.items()
            if key not in blocked_keys
        }
    if isinstance(value, list):
        return [_strip_direct_source_links(item) for item in value]
    return value


def _technical_card_document_id_from_item(item: dict[str, Any]) -> str:
    direct = str(item.get("document_id") or "").strip()
    if direct:
        return direct
    document = item.get("document")
    if isinstance(document, dict):
        return str(document.get("document_id") or "").strip()
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        registry = metadata.get("document_registry")
        if isinstance(registry, dict):
            return str(registry.get("document_id") or "").strip()
    return ""


def _technical_card_authorized_content_payload(
    payload: dict[str, Any],
    run_query_pipeline,
    document_registry: dict[str, Any],
) -> dict[str, Any]:
    """Read content only for a metadata candidate set approved by the middle platform."""
    selection = _technical_card_source_candidates(payload, document_registry)
    if (
        payload.get("candidate_revision") != selection["candidate_revision"]
        or payload.get("query_fingerprint") != selection["query_fingerprint"]
    ):
        raise StaleTechnicalCardSourceSelection("Candidate set or query context changed")

    raw_allowed_ids = payload.get("allowed_document_ids")
    if (
        not isinstance(raw_allowed_ids, list)
        or any(
            not isinstance(value, str)
            or not value.strip()
            or value != value.strip()
            for value in raw_allowed_ids
        )
        or len(set(raw_allowed_ids)) != len(raw_allowed_ids)
    ):
        raise ValueError("allowed_document_ids must be a list of unique normalized document IDs")
    allowed_ids = frozenset(raw_allowed_ids)
    candidate_ids = {item["document_id"] for item in selection["candidates"]}
    if not allowed_ids.issubset(candidate_ids):
        raise PermissionError("The allowlist contains a document outside the selected candidate set")

    safe_payload = dict(payload)
    safe_payload["allowed_document_ids"] = list(sorted(allowed_ids))
    safe_payload["skip_originals"] = True
    if allowed_ids:
        card = _technical_card_payload(safe_payload, run_query_pipeline)
    else:
        card = _technical_card_payload(
            safe_payload,
            lambda query_payload: {
                "evidence": [],
                "verification": {
                    "status": "insufficient_evidence",
                    "confidence": 0.0,
                    "issues": [{"code": "no_authorized_sources", "severity": "warning"}],
                },
                "material_units": [],
                "filters": query_payload.get("filters") or {},
                "trace_id": "",
            },
        )

    evidence_section = card.get("evidence")
    if not isinstance(evidence_section, dict):
        raise RuntimeError("Technical card evidence section is malformed")
    items = evidence_section.get("items")
    if not isinstance(items, list):
        raise RuntimeError("Technical card evidence items are malformed")
    for item in items:
        if not isinstance(item, dict):
            raise PermissionError("Evidence item has no verifiable document identity")
        document_id = _technical_card_document_id_from_item(item)
        if not document_id or document_id not in allowed_ids:
            raise PermissionError("Evidence response contains a document outside the allowlist")
        item["source_ref"] = {
            "document_id": document_id,
            "page_start": item.get("page_start"),
            "page_end": item.get("page_end"),
        }
    evidence_section["material_units"] = []
    card["originals"] = {
        "status": "restricted",
        "message": "原件内容需经中台逐来源权利核验后通过单独阅读入口访问。",
        "results": [],
        "total": 0,
    }
    if allowed_ids:
        rights_status = "upstream_authorization_asserted"
        rights_message = (
            "知识服务仅返回调用方显式列出的来源；本服务不授予或推断许可。"
            "中台必须在读取前及发布前核验来源权利。"
        )
    elif selection["candidate_count"] == 0:
        rights_status = "no_registered_candidates"
        rights_message = "当前严格车辆范围内没有已登记的来源候选。"
    else:
        rights_status = "no_authorized_sources"
        rights_message = "存在来源候选,但没有来源通过中台当前资料权利核验。"

    card["source_rights_review"] = {
        "status": rights_status,
        "source": "repair-ai-middle-platform",
        "message": rights_message,
    }
    card["authorization_binding"] = {
        "query_fingerprint": selection["query_fingerprint"],
        "candidate_revision": selection["candidate_revision"],
        "authorized_document_count": len(allowed_ids),
    }
    if items:
        card["card_status"] = "ready" if evidence_section.get("status") == "ready" else "partial"
    elif selection["candidate_count"] == 0:
        card["card_status"] = "missing"
        card["originals"]["status"] = "missing"
        card["originals"]["message"] = rights_message
    elif not allowed_ids:
        card["card_status"] = "restricted"
    else:
        card["card_status"] = "missing"
    return _strip_direct_source_links(card)


def _technical_card_payload(payload: dict[str, Any], run_query_pipeline) -> dict[str, Any]:
    """Assemble the knowledge-side minimal technical card.

    Strict by design: vehicle scope comes from catalog selection, retrieval
    runs with auto-relax disabled, and every section reports an honest status
    from TECHNICAL_CARD_SECTION_STATUSES instead of hiding failures.
    """
    brand_id = _technical_card_scope_text(payload.get("brand_id"))
    series_id = _technical_card_scope_text(payload.get("series_id"))
    doc_type = _technical_card_scope_text(payload.get("doc_type"))
    intent_text = _technical_card_scope_text(payload.get("intent_text"))
    top_k = _safe_int(payload.get("top_k")) or 5
    notices = [
        "本卡为知识侧最小闭环：仅汇总严格检索证据与已收录原件，不使用模型生成或补齐步骤、参数与配置；无核验依据的内容以缺口形式显示。",
        "本卡运行在本地演示数据（检索索引 + 原件索引）上，未连接中台工单、权限或结算系统；真实业务数据以中台为准。",
    ]

    vehicle = _technical_card_vehicle_section(brand_id, series_id, notices)
    applicability_review = _technical_card_applicability_review(vehicle)
    source_rights_review = _technical_card_source_rights_review()
    brand_name = str(vehicle.get("brand_name_cn") or "")
    series_name = str(vehicle.get("series_name_cn") or "")

    doc_label: str | None = None
    if doc_type:
        doc_label = _technical_card_doc_label(doc_type)
        if doc_label is None:
            raise ValueError(f"未知的资料类型：{doc_type}")
    has_intent = bool(doc_type or intent_text)
    if doc_type and intent_text:
        base_message = f"维修项目：{intent_text}；资料类型限定：{doc_label}。"
    elif intent_text:
        base_message = f"维修项目：{intent_text}。"
    elif doc_type:
        base_message = f"资料类型限定：{doc_label}（未填写具体维修项目）。"
    else:
        base_message = "请先明确维修项目（选择资料类型或填写自然语言意图）后再生成技术卡。"
    repair_resolution = _technical_card_resolve_repair_intent(intent_text)
    resolved_system = repair_resolution["system"]
    dtc_codes = repair_resolution["dtc_codes"]
    intent: dict[str, Any] = {
        "status": "ready" if has_intent else "conditional",
        "doc_type": doc_type,
        "doc_type_label": doc_label or "",
        "text": intent_text,
        "resolved_system": resolved_system,
        "system_candidates": repair_resolution["system_candidates"],
        "dtc_codes": dtc_codes,
        "missing_fields": [] if has_intent else ["doc_type", "intent_text"],
        "message": base_message,
    }
    applied_notes: list[str] = []
    if resolved_system:
        applied_notes.append(
            f"已映射维修系统：{resolved_system['system_name_cn']}（词表推断，如与实车不符请修改维修项目）"
        )
    elif len(repair_resolution["system_candidates"]) > 1:
        applied_notes.append(
            "匹配到 "
            + "、".join(item["system_name_cn"] for item in repair_resolution["system_candidates"])
            + " 共 "
            + str(len(repair_resolution["system_candidates"]))
            + " 个维修系统，未自动限定，请细化维修项目"
        )
    if len(dtc_codes) == 1:
        applied_notes.append(f"已限定故障码：{dtc_codes[0]}")
    elif len(dtc_codes) > 1:
        applied_notes.append(
            f"检测到 {len(dtc_codes)} 个故障码（{'、'.join(dtc_codes)}），未自动限定"
        )
    if applied_notes:
        intent["message"] = base_message + "".join(note + "。" for note in applied_notes)
    if resolved_system or len(dtc_codes) == 1:
        notices.append(
            "维修系统/故障码限定由维修项目经词表推断，属于推断条件；如与实车不符，请修改维修项目后重新生成技术卡。"
        )

    strict_filters: dict[str, str] = {}
    if brand_id and brand_name:
        strict_filters["brand"] = brand_name
        if series_id and series_name:
            strict_filters["model"] = _technical_card_series_model_scope(
                str(vehicle.get("brand_name_en") or ""),
                brand_name,
                series_name,
            )
        if doc_type:
            strict_filters["doc_type"] = doc_type
    if resolved_system:
        strict_filters["system"] = resolved_system["system_name_cn"]
    if len(dtc_codes) == 1:
        strict_filters["dtc"] = dtc_codes[0]
    # Brand-only scope is not one vehicle. Do not return cross-series results
    # while the selected series remains unconfirmed.
    can_query = bool(vehicle.get("series_id")) and has_intent

    evidence_section: dict[str, Any] = {
        "status": "conditional",
        "message": "",
        "strict": True,
        "filters": strict_filters,
        "items": [],
        "material_units": [],
        "verification": None,
        "trace_id": "",
        "applicability": applicability_review,
    }
    if not vehicle.get("series_id"):
        evidence_section["message"] = "品牌与车系尚未同时确认，严格车型检索未执行。"
    elif not has_intent:
        evidence_section["message"] = "维修项目未明确，检索未执行。"
    else:
        question_parts = [part for part in (brand_name, series_name, intent_text) if part]
        if not intent_text and doc_label:
            question_parts.append(doc_label)
        question = " ".join(question_parts)
        try:
            query_payload = {
                "question": question,
                "filters": strict_filters,
                "top_k": top_k,
                "auto_relax_filters": False,
                "auto_override_filters": False,
            }
            if "allowed_document_ids" in payload:
                query_payload["allowed_document_ids"] = payload["allowed_document_ids"]
            result = run_query_pipeline(query_payload)
        except Exception as exc:
            evidence_section["status"] = "error"
            evidence_section["message"] = f"证据检索失败：{str(exc)[:160]}"
        else:
            verification = result.get("verification") or {}
            items = result.get("evidence") or []
            evidence_section["filters"] = result.get("filters") or strict_filters
            evidence_section["items"] = [
                {
                    **item,
                    "applicability": _technical_card_source_applicability(
                        item.get("year") or (
                            item.get("document", {}).get("year")
                            if isinstance(item.get("document"), dict)
                            else None
                        ),
                        applicability_review,
                    ),
                }
                for item in items
                if isinstance(item, dict)
            ]
            evidence_section["material_units"] = result.get("material_units") or []
            evidence_section["verification"] = verification
            evidence_section["trace_id"] = str(result.get("trace_id") or "")
            if items:
                verification_status = str(verification.get("status") or "unknown")
                evidence_section["status"] = "ready" if verification_status == "verified" else "conditional"
                evidence_section["message"] = (
                    f"严格限定检索命中 {len(items)} 条证据；验证状态 {verification_status}。"
                    + ("证据尚未通过核验，仅供进一步查证，不能据此认定施工步骤或参数。" if verification_status != "verified" else "")
                )
                if verification_status != "verified":
                    notices.append(
                        f"证据验证状态为 {verification_status}：步骤与参数未通过完整核验，"
                        "缺失的数值、单位或条件以原文为准，系统不使用模型补齐。"
                    )
            else:
                evidence_section["status"] = "missing"
                evidence_section["message"] = (
                    "严格限定当前车型与资料类型的检索已完成，未找到可展示证据；"
                    "这不代表该车型没有相关资料，也不会放宽到其他车辆凑数。"
                )
                if "system" in strict_filters or "dtc" in strict_filters:
                    evidence_section["message"] += (
                        "当前检索含维修系统/故障码限定，可修改维修项目后重新生成以调整限定条件。"
                    )

    originals_section: dict[str, Any] = {
        "status": "conditional",
        "message": "",
        "results": [],
        "total": 0,
    }
    if payload.get("skip_originals"):
        originals_section["status"] = "restricted"
        originals_section["message"] = "原件内容需经中台逐来源授权后通过单独阅读入口访问。"
    elif not can_query:
        originals_section["message"] = "车辆或维修项目未确认，原件未检索。"
    else:
        raw_scope: dict[str, str] = {"brand_id": brand_id}
        if series_id:
            raw_scope["series_id"] = series_id
        if doc_type:
            raw_scope["doc_type"] = doc_type
        try:
            rows = _raw_doc_scope_rows(_load_raw_docs_index(), raw_scope)
            if intent_text:
                ranked = _raw_doc_search(intent_text, rows=rows)
                originals_section["results"] = list(ranked["results"][:10])
                originals_section["total"] = int(ranked["total"])
            else:
                ordered = sorted(rows, key=lambda row: str(row.get("oss_key") or ""))
                originals_section["results"] = [
                    {
                        "title": row.get("title"),
                        "brand": row.get("brand"),
                        "series": row.get("series"),
                        "year": row.get("year"),
                        "doc_type": row.get("doc_type"),
                        "chapters": row.get("chapters") or [],
                        "oss_key": row.get("oss_key"),
                    }
                    for row in ordered[:10]
                ]
                originals_section["total"] = len(rows)
            for item in originals_section["results"]:
                item["open_state"] = _raw_doc_open_state(str(item.get("oss_key") or ""))
                item["applicability"] = _technical_card_source_applicability(
                    item.get("year"),
                    applicability_review,
                )
            open_states = {str(item.get("open_state")) for item in originals_section["results"]}
            if not originals_section["results"]:
                originals_section["status"] = "missing"
                originals_section["message"] = (
                    "未在已收录原件索引中命中当前车型与资料类型；索引仅覆盖已按目录树存入 OSS 的原件，"
                    "不代表该车型没有资料。"
                )
            elif open_states & {"cached", "oss_fetch"}:
                originals_section["status"] = "ready"
                originals_section["message"] = (
                    f"命中 {originals_section['total']} 份已收录原件；"
                    "标注“需从 OSS 拉取”的文件在打开时下载，失败会如实显示读取失败。"
                )
            else:
                originals_section["status"] = "restricted"
                originals_section["message"] = (
                    "原件已在索引中命中，但当前环境无本地缓存且 OSS 工具不可用，暂无法读取。"
                )
        except Exception as exc:
            originals_section["status"] = "error"
            originals_section["message"] = f"原件索引读取失败：{str(exc)[:160]}"
        if originals_section["status"] == "ready" and evidence_section["status"] == "missing":
            notices.append(
                "当前车型尚未形成结构化核验证据；以下原件可直接阅读，但其内容未经解析核验，"
                "不能直接作为已核验的施工步骤或参数。"
            )

    section_statuses = (
        vehicle["status"],
        intent["status"],
        evidence_section["status"],
        originals_section["status"],
    )
    if (
        vehicle["status"] == "ready"
        and applicability_review["status"] == "verified"
        and intent["status"] == "ready"
        and evidence_section["status"] == "ready"
        and originals_section["status"] in {"ready", "missing"}
    ):
        card_status = "ready"
    elif "ready" in (evidence_section["status"], originals_section["status"]):
        card_status = "partial"
    elif "error" in section_statuses:
        card_status = "error"
    elif "restricted" in section_statuses:
        card_status = "restricted"
    elif (
        bool(vehicle.get("series_id"))
        and intent["status"] == "ready"
        and evidence_section["status"] == "missing"
        and originals_section["status"] == "missing"
    ):
        card_status = "missing"
    elif "conditional" in section_statuses:
        card_status = "conditional"
    else:
        card_status = "missing"

    return {
        "schema_version": TECHNICAL_CARD_SCHEMA_VERSION,
        "card_status": card_status,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "scope": {
            "brand_id": brand_id,
            "series_id": series_id,
            "doc_type": doc_type,
            "intent_text": intent_text,
        },
        "vehicle": vehicle,
        "applicability": applicability_review,
        "source_rights_review": source_rights_review,
        "intent": intent,
        "evidence": evidence_section,
        "originals": originals_section,
        "notices": notices,
    }


def _dedupe_evidence_results(evidence: list[dict[str, Any]], limit: int | None = None) -> list[dict[str, Any]]:
    deduped: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for item in evidence:
        key = _evidence_dedupe_key(item)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
        if limit is not None and len(deduped) >= limit:
            break
    return deduped


def _expand_diagnostic_page_group(
    evidence: list[dict[str, Any]],
    chunk_index: dict[str, dict[tuple[str, int], dict[str, Any]]],
    root: Path,
    registry: dict[str, dict[str, Any]],
    material_index: dict[str, dict[str, Any]],
    limit: int,
    allowed_document_ids: frozenset[str] | None = None,
) -> list[dict[str, Any]]:
    expanded = list(evidence)
    seen_keys = {_evidence_dedupe_key(item) for item in expanded}
    by_source_page = chunk_index.get("by_source_page") or {}
    for item in list(evidence):
        if not _is_diagnostic_entry_evidence(item):
            continue
        source_uri = str(item.get("source_uri") or "")
        page_end = _safe_int(item.get("page_end"))
        if not source_uri or page_end is None:
            continue
        next_chunk = by_source_page.get((source_uri, page_end + 1))
        if not next_chunk:
            continue
        if (
            allowed_document_ids is not None
            and _technical_card_chunk_document_id(next_chunk) not in allowed_document_ids
        ):
            continue
        enriched = _attach_material_mapping(
            _attach_document_registry(
                _attach_page_images(RetrievalResult(next_chunk, 0.0, []).to_dict(), root),
                registry,
            ),
            material_index,
        )
        key = _evidence_dedupe_key(enriched)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        enriched["page_group_reason"] = "diagnostic_entry_next_page"
        expanded.append(enriched)
        if len(expanded) >= limit:
            break
    return expanded


def _is_diagnostic_entry_evidence(evidence: dict[str, Any]) -> bool:
    text = " ".join(str(evidence.get(field) or "") for field in ("section_title", "text"))
    return "故障症状表" in text


def _match_core_repair_entities(
    query: str,
    registry: dict[str, Any],
) -> list[dict[str, Any]]:
    normalized_query = _normalize_repair_entity_text(query)
    matches: list[dict[str, Any]] = []
    for entity in registry.get("entities", []):
        if not isinstance(entity, dict):
            continue
        synonyms = [
            str(value)
            for value in entity.get("synonyms", [])
            if str(value or "").strip()
        ]
        matched_terms = [
            term
            for term in synonyms
            if _normalize_repair_entity_text(term) in normalized_query
        ]
        if not matched_terms:
            continue
        matches.append(
            {
                "entity_id": entity.get("entity_id"),
                "entity_type": entity.get("entity_type"),
                "canonical_name": entity.get("canonical_name"),
                "system_id": entity.get("system_id"),
                "matched_terms": matched_terms,
                "synonyms": synonyms,
                "broad_terms": entity.get("broad_terms") or [],
            }
        )
    return matches


def _filter_evidence_by_core_entities(
    evidence: list[dict[str, Any]],
    core_entities: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not core_entities:
        return evidence
    filtered = [
        item
        for item in evidence
        if _evidence_matches_any_core_entity(item, core_entities)
    ]
    return filtered


def _evidence_matches_any_core_entity(
    evidence: dict[str, Any],
    core_entities: list[dict[str, Any]],
) -> bool:
    searchable = _normalize_repair_entity_text(_evidence_search_text(evidence))
    for entity in core_entities:
        for synonym in entity.get("synonyms", []):
            normalized = _normalize_repair_entity_text(str(synonym or ""))
            if normalized and normalized in searchable:
                return True
    return False


def _evidence_search_text(evidence: dict[str, Any]) -> str:
    document = evidence.get("document") if isinstance(evidence.get("document"), dict) else {}
    metadata = evidence.get("metadata") if isinstance(evidence.get("metadata"), dict) else {}
    entities = metadata.get("extracted_entities") if isinstance(metadata.get("extracted_entities"), list) else []
    entity_values = [
        str(entity.get("normalized_value") or entity.get("value") or "")
        for entity in entities
        if isinstance(entity, dict)
    ]
    parts = [
        evidence.get("text"),
        evidence.get("section_title"),
        evidence.get("source_file"),
        evidence.get("source_uri"),
        evidence.get("system"),
        evidence.get("subsystem"),
        evidence.get("doc_type"),
        document.get("title"),
        document.get("source_file"),
        document.get("system"),
        " ".join(entity_values),
    ]
    return " ".join(str(part) for part in parts if part)


def _normalize_repair_entity_text(value: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(value or "").casefold())


def _evidence_dedupe_key(evidence: dict[str, Any]) -> tuple[Any, ...]:
    return (
        _evidence_document_family_key(evidence),
        _safe_int(evidence.get("page_start")),
        _safe_int(evidence.get("page_end")),
    )


def _evidence_document_family_key(evidence: dict[str, Any]) -> str:
    document = evidence.get("document") if isinstance(evidence.get("document"), dict) else {}
    for value in (
        document.get("source_file"),
        evidence.get("source_file"),
        document.get("title"),
        evidence.get("source_uri"),
        evidence.get("section_title"),
    ):
        key = _source_file_family_key(str(value or ""))
        if key:
            return key
    return str(evidence.get("chunk_id") or "")


def _source_file_family_key(value: str) -> str:
    if not value:
        return ""
    name = unquote(value.rstrip("/").split("/")[-1])
    stem = Path(name).stem.casefold()
    stem = re.sub(r"20\d{10,14}", "", stem)
    stem = re.sub(r"[0-9a-f]{8}(?:-[0-9a-f]{4})*", "", stem)
    stem = re.sub(r"最新|latest|副本|copy", "", stem)
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", stem)


def _find_upload_duplicate_candidates(
    *,
    filename: str,
    size: int | None,
    title: str = "",
    registry: dict[str, Any],
) -> list[dict[str, Any]]:
    target_name = Path(filename).name
    target_key = _filename_match_key(target_name)
    target_title_key = _filename_match_key(title)
    matches: list[tuple[int, dict[str, Any]]] = []
    for record in registry.get("records", []):
        if not isinstance(record, dict):
            continue
        score = 0
        reasons: list[str] = []
        source_file = str(record.get("source_file") or "")
        record_key = _filename_match_key(source_file)
        if source_file and source_file == target_name:
            score += 100
            reasons.append("文件名完全相同")
        elif record_key and record_key == target_key:
            score += 80
            reasons.append("规范化文件名相同")

        record_title = str(record.get("title") or "")
        record_title_key = _filename_match_key(record_title)
        if target_title_key and record_title_key and record_title_key == target_title_key:
            score += 90
            reasons.append("手册标题相同")

        record_size = _safe_int(record.get("file_size_bytes"))
        if size is not None and record_size is not None and size == record_size:
            score += 45
            reasons.append("文件大小相同")

        if score <= 0:
            continue
        matches.append((score, _duplicate_candidate_summary(record, score, reasons)))

    matches.sort(key=lambda item: (-item[0], str(item[1].get("source_file") or "")))
    return [item for _, item in matches[:8]]


def _duplicate_candidate_summary(
    record: dict[str, Any],
    score: int,
    reasons: list[str],
) -> dict[str, Any]:
    return {
        "document_id": record.get("document_id"),
        "title": record.get("title"),
        "source_file": record.get("source_file"),
        "file_size_bytes": record.get("file_size_bytes"),
        "manual_link": record.get("manual_link") or record.get("source_uri"),
        "brand": record.get("brand"),
        "model": record.get("model"),
        "year": record.get("year"),
        "system": record.get("system_label") or record.get("system"),
        "doc_type": record.get("doc_type_label") or record.get("doc_type"),
        "review_status": record.get("review_status"),
        "created_at": record.get("created_at"),
        "match_score": score,
        "match_reasons": reasons,
    }


def _filename_match_key(filename: str) -> str:
    stem = Path(filename).stem.casefold()
    stem = re.sub(r"20\d{10,14}", "", stem)
    stem = re.sub(r"[0-9a-f]{8}", "", stem)
    stem = re.sub(r"最新|latest|副本|copy", "", stem)
    stem = re.sub(r"维修手册|手册|manual|repair", "", stem)
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", stem)


def _attach_material_mapping(
    evidence: dict[str, Any],
    material_index: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    mapping = material_index["by_chunk_id"].get(str(evidence.get("chunk_id") or ""))
    if not mapping:
        return evidence
    enriched = dict(evidence)
    enriched["material_unit_id"] = mapping["material_unit_id"]
    enriched["material_unit"] = _material_unit_summary(mapping)
    return enriched


def _material_units_for_evidence(
    evidence: list[dict[str, Any]],
    material_index: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    seen: set[str] = set()
    units: list[dict[str, Any]] = []
    for item in evidence:
        material_unit_id = item.get("material_unit_id")
        if not material_unit_id or material_unit_id in seen:
            continue
        mapping = material_index["by_unit_id"].get(str(material_unit_id))
        if not mapping:
            continue
        seen.add(str(material_unit_id))
        units.append(_material_unit_summary(mapping))
    return units


def _material_unit_summary(mapping: dict[str, Any]) -> dict[str, Any]:
    return {
        "material_unit_id": mapping.get("material_unit_id"),
        "source_document_id": mapping.get("source_document_id"),
        "source_file": mapping.get("source_file"),
        "source_uri": mapping.get("source_uri"),
        "document": _document_registry_summary(mapping["document"]) if isinstance(mapping.get("document"), dict) else None,
        "page_start": mapping.get("page_start"),
        "page_end": mapping.get("page_end"),
        "section_title": mapping.get("section_title"),
        "vehicle_refs": mapping.get("vehicle_refs", []),
        "repair_refs": mapping.get("repair_refs", []),
        "content_refs": mapping.get("content_refs", []),
        "completeness": mapping.get("completeness", {}),
        "provenance": mapping.get("provenance", {}),
    }


def _attach_document_to_material_unit(
    unit: dict[str, Any],
    registry: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    record = _find_document_registry_record(
        {
            "document_id": unit.get("source_document_id"),
            "source_uri": unit.get("source_uri"),
        },
        registry,
    )
    if not record:
        return unit
    enriched = dict(unit)
    enriched["document"] = _document_registry_summary(record)
    return enriched


def _resolve_vehicle_catalog_file() -> tuple[str, Path]:
    """Prefer the full-market catalog (Plan-B scope, 2026-10-07); fall back to
    the NEV seed only when the full seed is absent (older checkout / deploy)."""
    if FULL_VEHICLE_CATALOG_PATH.exists():
        return "vehicle_catalog.cn.full.seed.json", FULL_VEHICLE_CATALOG_PATH
    return "vehicle_catalog.cn.nev.seed.json", VEHICLE_CATALOG_PATH


# mtime/size-keyed parse cache: the query service re-parsed + re-validated
# the ~2.9MB seed several times per request (~0.4s/query). Cached objects are
# treated as read-only by all callers; a file change invalidates the entry.
_CATALOG_CACHE: dict[str, dict[str, Any]] = {}
_UPLOAD_SCHEMA_CACHE: dict[str, Any] = {"key": None, "value": None}


def _cached_catalog(name: str, path: Path, loader):
    try:
        stat = path.stat()
        state = (str(path), stat.st_mtime_ns, stat.st_size)
    except OSError:
        return loader(path)
    cached = _CATALOG_CACHE.get(name)
    if cached is not None and cached["state"] == state:
        return cached["value"]
    value = loader(path)
    _CATALOG_CACHE[name] = {"state": state, "value": value}
    return value


def _catalog_cache_state(name: str) -> tuple | None:
    cached = _CATALOG_CACHE.get(name)
    if cached is None:
        return None
    state = cached.get("state")
    return state if isinstance(state, tuple) else None


def _load_vehicle_catalog():
    filename, fallback_path = _resolve_vehicle_catalog_file()
    path = _catalog_path_from_oss_or_local(filename, fallback_path)
    return _cached_catalog("vehicle", path, load_catalog)


def _load_repair_catalog():
    return _cached_catalog(
        "repair",
        _catalog_path_from_oss_or_local("repair_system_tree.cn.json", REPAIR_CATALOG_PATH),
        load_repair_catalog,
    )


def _catalog_path_from_oss_or_local(filename: str, fallback_path: Path) -> Path:
    if os.environ.get("USE_OSS_CATALOG", "").strip().lower() not in {"1", "true", "yes"}:
        return fallback_path
    bucket = os.environ.get("OSS_CATALOG_BUCKET", os.environ.get("OSS_BUCKET", "repair-knowledge-dev")).strip()
    prefix = os.environ.get("OSS_CATALOG_PREFIX", "catalog").strip().strip("/")
    region = os.environ.get("ALIYUN_REGION", "cn-beijing").strip() or "cn-beijing"
    cli = _aliyun_cli_path()
    if not bucket:
        return fallback_path

    cache_dir = Path(os.environ.get("OSS_CATALOG_CACHE_DIR") or OSS_CATALOG_CACHE_DIR)
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / filename
    if _local_catalog_is_newer(fallback_path, target):
        return fallback_path
    source_uri = f"oss://{bucket}/{prefix}/{filename}" if prefix else f"oss://{bucket}/{filename}"
    command = [
        cli,
        "oss",
        "cp",
        source_uri,
        str(target),
        "--region",
        region,
        "--force",
    ]
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return fallback_path
    if completed.returncode != 0 or not target.exists():
        return fallback_path
    if _local_catalog_is_newer(fallback_path, target):
        return fallback_path
    return target


def _local_catalog_is_newer(fallback_path: Path, cache_path: Path) -> bool:
    if not fallback_path.exists() or not cache_path.exists():
        return False
    return fallback_path.stat().st_mtime > cache_path.stat().st_mtime


def _catalog_source_status() -> dict[str, Any]:
    vehicle_filename, vehicle_fallback = _resolve_vehicle_catalog_file()
    vehicle_path = _catalog_path_from_oss_or_local(vehicle_filename, vehicle_fallback)
    repair_path = _catalog_path_from_oss_or_local("repair_system_tree.cn.json", REPAIR_CATALOG_PATH)
    return {
        "vehicle_catalog": {
            "source": "oss_cache" if vehicle_path != vehicle_fallback else "local_fallback",
            "file": vehicle_filename,
            "path": str(vehicle_path),
        },
        "doc_types": {
            "source": "local",
            "path": str(DOC_TYPES_PATH),
        },
        "repair_catalog": {
            "source": "oss_cache" if repair_path != REPAIR_CATALOG_PATH else "local_fallback",
            "path": str(repair_path),
        },
    }


def _parse_query_intent_for_api(question: str) -> dict[str, Any]:
    vehicle_catalog = _load_vehicle_catalog()
    repair_catalog = _load_repair_catalog()
    return parse_query_intent(
        question,
        vehicle_catalog=vehicle_catalog.data,
        repair_catalog=repair_catalog.data,
    ).to_dict()


def _expand_query_terms(question: str) -> str:
    text = str(question or "").strip()
    if not text:
        return text
    aliases = {
        "混合动力": "混合动力 PHEV DM-i 插电混动",
        "插混": "插电混动 PHEV DM-i",
        "多媒体": "多媒体 中控 信息娱乐 IVI 车机",
        "中控": "中控 多媒体 信息娱乐 IVI 车机",
    }
    expanded = text
    for key, value in aliases.items():
        if key in expanded and value not in expanded:
            expanded = f"{expanded} {value}"
    return expanded


def _suggest_filters_from_query_intent(query_intent: dict[str, Any]) -> dict[str, str]:
    suggestions: dict[str, str] = {}
    vehicle = query_intent.get("vehicle_intent") or {}
    best_vehicle = vehicle.get("best") or {}
    if vehicle.get("matched") and best_vehicle and not _is_exact_repair_code_query(query_intent):
        if best_vehicle.get("brand_name_cn"):
            suggestions["brand"] = str(best_vehicle["brand_name_cn"])
        if best_vehicle.get("series_name_cn"):
            suggestions["model"] = str(best_vehicle["series_name_cn"])

    repair = query_intent.get("repair_intent") or {}
    system = repair.get("system") or {}
    if system.get("system_id"):
        suggestions["system"] = str(system["system_id"])

    return suggestions


def _merge_filters_with_suggested(
    filters: dict[str, str],
    suggested_filters: dict[str, str],
    query_intent: dict[str, Any] | None = None,
) -> dict[str, str]:
    merged = dict(filters or {})
    for key in ("brand", "system"):
        current = str(merged.get(key) or "").strip()
        suggested = str((suggested_filters or {}).get(key) or "").strip()
        if current and suggested and current != suggested:
            merged[key] = suggested

    vehicle = (query_intent or {}).get("vehicle_intent") or {}
    best = vehicle.get("best") or {}
    if vehicle.get("matched") and not _is_exact_repair_code_query(query_intent):
        brand_name = str(best.get("brand_name_cn") or "").strip()
        if brand_name and not str(merged.get("brand") or "").strip():
            merged["brand"] = brand_name
    return merged


def _relaxed_filters_for_empty_results(
    filters: dict[str, str],
    query_intent: dict[str, Any] | None = None,
) -> dict[str, str]:
    relaxed = dict(filters or {})
    vehicle = (query_intent or {}).get("vehicle_intent") or {}
    if vehicle.get("matched") and relaxed.get("brand"):
        return {"brand": relaxed["brand"]}
    return {}


OWNERSHIP_ORDER = {
    "domestic_passenger": 0,
    "joint_venture": 1,
    "import": 2,
    "commercial": 3,
}
OWNERSHIP_LABELS = {
    "domestic_passenger": "国产品牌",
    "joint_venture": "合资品牌",
    "import": "进口品牌",
    "commercial": "商用车品牌",
}


def _catalog_tree_brands() -> dict[str, Any]:
    """Brand layer of the browse tree for the mechanic client."""
    catalog = _load_vehicle_catalog()
    brands: list[dict[str, Any]] = []
    for group in catalog.data.get("groups", []):
        ownership = str(group.get("ownership") or "")
        for brand in group.get("brands", []):
            brands.append(
                {
                    "brand_id": brand["brand_id"],
                    "name_cn": brand["name_cn"],
                    "name_en": str(brand.get("name_en") or ""),
                    "initial": str(brand.get("initial") or ""),
                    "ownership": ownership,
                    "group_name": group["name_cn"],
                    "drill_config": list(brand.get("drill_config") or []),
                    "series_count": len(brand.get("series", [])),
                }
            )
    brands.sort(
        key=lambda item: (
            OWNERSHIP_ORDER.get(item["ownership"], 9),
            item["initial"],
            item["name_cn"],
        )
    )
    return {
        "market": catalog.data.get("market"),
        "scope": catalog.data.get("scope"),
        "ownership_labels": OWNERSHIP_LABELS,
        "brands": brands,
    }


def _catalog_tree_brand(brand_id: str) -> dict[str, Any]:
    """Series + model layer of the browse tree for one brand."""
    catalog = _load_vehicle_catalog()
    for group in catalog.data.get("groups", []):
        for brand in group.get("brands", []):
            if brand["brand_id"] != brand_id:
                continue
            series_list: list[dict[str, Any]] = []
            for series in brand.get("series", []):
                variants = series.get("variants") or {}
                years = [str(year) for year in (variants.get("years") or [])]
                series_list.append(
                    {
                        "series_id": series["series_id"],
                        "name_cn": series["name_cn"],
                        "aliases": series.get("aliases", []),
                        "years": years,
                        "year_range": [years[0], years[-1]] if years else [],
                        "fuel_types": variants.get("fuel_types") or [],
                        "engines": variants.get("engines") or [],
                        "chassis_codes": variants.get("chassis_codes") or [],
                        "factories": variants.get("factories") or [],
                        "driving_modes": variants.get("driving_modes") or [],
                        "variant_count": int(variants.get("variant_count") or 0),
                        "models": [
                            {
                                "model_id": model.get("model_id"),
                                "name_cn": model.get("name_cn"),
                                "energy_type": model.get("energy_type"),
                                "vehicle_class": model.get("vehicle_class"),
                            }
                            for model in series.get("models", [])
                        ],
                    }
                )
            series_list.sort(key=lambda item: item["name_cn"])
            return {
                "brand": {
                    "brand_id": brand["brand_id"],
                    "name_cn": brand["name_cn"],
                    "name_en": str(brand.get("name_en") or ""),
                    "initial": str(brand.get("initial") or ""),
                    "ownership": str(group.get("ownership") or ""),
                    "group_name": group["name_cn"],
                    "drill_config": list(brand.get("drill_config") or []),
                    "series_count": len(series_list),
                },
                "series": series_list,
            }
    raise LookupError(brand_id)


def _manual_outline(
    source_file: str,
    retriever: Any,
) -> dict[str, Any]:
    """Chapter outline of one manual, ordered by page, for the client reader."""
    source = str(source_file or "").strip()
    if not source:
        raise ValueError("source_file query parameter is required")
    chunks = [
        chunk
        for chunk in getattr(retriever, "chunks", [])
        if str(chunk.get("source_file") or "") == source
    ]
    if not chunks:
        raise LookupError(source)
    chunks.sort(
        key=lambda chunk: (
            _safe_int(chunk.get("page_start")) or 0,
            _safe_int(chunk.get("page_end")) or 0,
        )
    )

    sections: list[dict[str, Any]] = []
    section_by_title: dict[str, dict[str, Any]] = {}
    last_section: dict[str, Any] | None = None
    for chunk in chunks:
        section_title = str(chunk.get("section_title") or "").strip()
        entry = {
            "chunk_id": chunk.get("chunk_id"),
            "title": (section_title or str(chunk.get("text") or "").strip()[:40])
            or f"P.{chunk.get('page_start')}",
            "chunk_type": chunk.get("chunk_type"),
            "page_start": chunk.get("page_start"),
            "page_end": chunk.get("page_end"),
        }
        if section_title:
            section = section_by_title.get(section_title)
            if section is None:
                section = {
                    "title": section_title,
                    "page_start": entry["page_start"],
                    "page_end": entry["page_end"],
                    "entries": [],
                }
                section_by_title[section_title] = section
                sections.append(section)
            last_section = section
        else:
            # untitled chunks continue the previous section instead of
            # flooding the tree with thousands of "未命名章节" nodes
            if last_section is None:
                last_section = {
                    "title": "正文",
                    "page_start": entry["page_start"],
                    "page_end": entry["page_end"],
                    "entries": [],
                }
                sections.append(last_section)
            section = last_section
        section["entries"].append(entry)
        section["page_end"] = max(
            _safe_int(section["page_end"]) or 0, _safe_int(entry["page_end"]) or 0
        ) or section["page_end"]

    return {
        "source_file": source,
        "chunk_count": len(chunks),
        "sections": sections,
    }


def _chunk_detail(
    chunk_id: str,
    retriever: Any,
    document_registry: dict[str, dict[str, Any]],
    material_index: dict[str, Any],
    root: Path,
) -> dict[str, Any]:
    """Single chunk as reader-ready evidence (page images, doc summary, unit)."""
    chunk = next(
        (item for item in getattr(retriever, "chunks", []) if item.get("chunk_id") == chunk_id),
        None,
    )
    if chunk is None:
        raise LookupError(chunk_id)
    return _attach_material_mapping(
        _attach_document_registry(
            _attach_page_images(dict(chunk), root),
            document_registry,
        ),
        material_index,
    )


class RawDocsIndexError(RuntimeError):
    """A source-index failure, distinct from bad query input or no matches."""


_RAW_DOCS_INDEX_CACHE: dict[str, Any] = {"state": None, "rows": []}


def _load_raw_docs_index() -> list[dict[str, Any]]:
    path = RAW_DOCS_INDEX_PATH
    try:
        stat = path.stat()
    except OSError as exc:
        raise RawDocsIndexError("Raw-document index is unavailable; check the local index file.") from exc
    state = (str(path.resolve()), stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size)
    if _RAW_DOCS_INDEX_CACHE.get("state") == state:
        return _RAW_DOCS_INDEX_CACHE["rows"]
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise RawDocsIndexError("Raw-document index could not be read; check access and UTF-8 encoding.") from exc
    rows = []
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("row must be an object")
            for field in ("oss_key", "brand", "title"):
                if not isinstance(row.get(field), str) or not row[field].strip():
                    raise ValueError(f"{field} must be a non-empty string")
            _validate_raw_doc_key(row["oss_key"])
            for field in ("series", "year", "system", "doc_type"):
                if field in row and not isinstance(row[field], str):
                    raise ValueError(f"{field} must be a string")
            chapters = row.get("chapters", [])
            if not isinstance(chapters, list) or any(not isinstance(part, str) for part in chapters):
                raise ValueError("chapters must be a list of strings")
        except ValueError as exc:
            # Do not classify broken server data as a bad user request, skip
            # damaged rows, or publish a partially loaded index as complete.
            raise RawDocsIndexError(f"Raw-document index has an invalid record at line {line_number}.") from exc
        rows.append(row)
    _RAW_DOCS_INDEX_CACHE.update({"state": state, "rows": rows})
    return rows


def _raw_doc_scope_rows(rows: list[dict[str, Any]], scope: dict[str, str]) -> list[dict[str, Any]]:
    """Use the selected catalog identity before keyword ranking stored originals."""
    def normalized(value: Any) -> str:
        return re.sub(r"[\s_-]+", "", str(value or "")).casefold()

    brand_id, series_id = scope.get("brand_id"), scope.get("series_id")
    if series_id and not brand_id:
        raise ValueError("series_id requires brand_id")
    selected = rows
    if brand_id:
        detail = _catalog_tree_brand(brand_id)
        brand = detail["brand"]
        names = {normalized(brand[key]) for key in ("name_cn", "name_en", "brand_id") if brand.get(key)}
        selected = [r for r in selected if normalized(r.get("brand")) in names]
        if series_id:
            series = next((s for s in detail["series"] if s["series_id"] == series_id), None)
            if series is None:
                raise LookupError("Series does not belong to selected brand")
            names = {normalized(v) for v in [series["name_cn"], *series["aliases"]] if v}
            if brand.get("name_en"):
                names.update(normalized(f'{brand["name_en"]} {v}') for v in [series["name_cn"], *series["aliases"]] if v)
            selected = [r for r in selected if normalized(r.get("series")) in names]
    if scope.get("doc_type"):
        selected = [r for r in selected if r.get("doc_type") == scope["doc_type"]]
    return selected


def _raw_doc_search(query: str, rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """标题/路径直查（文档直查口径）：不走向量与验证，直接命中文档本体。"""
    text = str(query or "").strip()
    if not text:
        return {"query": text, "results": [], "total": 0}
    entries = _load_raw_docs_index() if rows is None else rows
    lowered = text.casefold()
    tokens = [token.casefold() for token in re.split(r"\s+", text) if token.strip()]

    def haystack(row: dict[str, Any]) -> str:
        return " ".join(
            [
                str(row.get("title") or ""),
                "/".join(str(part) for part in row.get("chapters") or []),
                str(row.get("brand") or ""),
                str(row.get("series") or ""),
                str(row.get("year") or ""),
                str(row.get("doc_type") or ""),
            ]
        ).casefold()

    ranked: list[tuple[int, dict[str, Any]]] = []
    for row in entries:
        hay = haystack(row)
        if lowered in hay:
            score = 3
        elif tokens and all(token in hay for token in tokens):
            score = 2
        elif tokens and any(token in hay for token in tokens):
            score = 1
        else:
            continue
        title_hit = lowered in str(row.get("title") or "").casefold()
        ranked.append((score + (1 if title_hit else 0), row))
    ranked.sort(key=lambda pair: (-pair[0], pair[1].get("oss_key", "")))
    top = ranked[:30]
    return {
        "query": text,
        "total": len(ranked),
        "results": [
            {
                "title": row.get("title"),
                "brand": row.get("brand"),
                "series": row.get("series"),
                "year": row.get("year"),
                "doc_type": row.get("doc_type"),
                "chapters": row.get("chapters") or [],
                "oss_key": row.get("oss_key"),
                "score": score,
            }
            for score, row in top
        ],
    }


_RAW_DOC_PLACEHOLDER_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="360" height="120">'
    b'<rect width="100%" height="100%" fill="#f0f3f7"/>'
    b'<text x="50%" y="46%" font-family="sans-serif" font-size="15" fill="#54565a" text-anchor="middle">'
    b"\xe5\x9b\xbe\xe7\x89\x87\xe8\xb5\x84\xe4\xba\xa7\xe6\x9c\xaa\xe6\x94\xb6\xe5\xbd\x95"
    b"</text>"
    b'<text x="50%" y="62%" font-family="sans-serif" font-size="12" fill="#98a3b0" text-anchor="middle">'
    b"\xe8\xb4\xa6\xe5\x8f\xb7\xe6\x81\xa2\xe5\xa4\x8d\xe5\x90\x8e\xe8\xa1\xa5\xe9\x87\x87\xe5\x90\x8e\xe8\x87\xaa\xe5\x8a\xa8\xe6\x98\xbe\xe7\xa4\xba"
    b"</text></svg>"
)


def _validate_asset_base(base: str) -> str:
    text = str(base or "").strip()
    if not text:
        return ""
    if not text.startswith("/") or text.startswith("//") or len(text) > 64:
        raise ValueError("invalid base")
    if any(ch in text for ch in ":?#&="):
        raise ValueError("invalid base")
    return text.rstrip("/")


_ASSET_BRAND_DIRS = {"aion": "AION"}


def _resolve_asset_path(src: str, brand: str) -> str:
    """Resolve a doc-relative asset ref against the vendor doc directory
    (/CarHtml/<Brand>/html/) and return the brand-relative asset key
    ('../graphics/x.jpg' -> 'graphics/x.jpg')."""
    text = str(src or "").replace("\\", "/")
    if not text or text.startswith(("/", "http://", "https://", "data:")):
        raise ValueError("invalid asset path")
    brand_dir = _ASSET_BRAND_DIRS.get(brand, str(brand or "x").title() or "X")
    root = ["CarHtml", brand_dir]
    parts = [*root, "html"]
    for segment in text.split("/"):
        if not segment or segment == ".":
            continue
        if segment == "..":
            if len(parts) <= len(root):
                raise ValueError("asset escapes document root")
            parts.pop()
            continue
        if segment == "...":
            raise ValueError("invalid asset segment")
        parts.append(segment)
    resolved = "/".join(parts)
    prefix = "/".join(root) + "/"
    if not resolved.startswith(prefix):
        raise ValueError("asset escapes brand root")
    return resolved[len(prefix):]


def _asset_endpoint_url(oss_key: str, src: str, base: str) -> str:
    return (
        f"{base}/raw-docs/asset?key={quote(oss_key)}"
        f"&src={quote(str(src), safe='')}"
    )


def _rewrite_raw_doc_html(body: bytes, oss_key: str, base: str = "") -> bytes:
    """Serve-time rewrites for stored original HTML: route in-document
    relative images through our asset endpoint (cache -> our OSS ->
    placeholder) and remove <base> tags plus external scripts/stylesheets.
    A foreign <base> poisons root-relative URLs (rewritten images would be
    requested from an outside origin) and external viewer scripts could
    alter page rendering - stored originals must resolve against our own
    origin only."""
    text = body.decode("utf-8", "replace")

    text = re.sub(r"<base\b[^>]*>", "", text, flags=re.IGNORECASE)

    def is_external_resource(url: str) -> bool:
        normalized = url.strip().lower()
        # stored originals are served self-contained: strip any cross-origin
        # script/stylesheet and the source-site asset directory (CSP also
        # blocks execution as defense in depth)
        return normalized.startswith(("http://", "https://", "../assets/"))

    def drop_if_external(match: "re.Match[str]") -> str:
        return "" if is_external_resource(match.group(1)) else match.group(0)

    text = re.sub(
        r'<script\b[^>]*\bsrc="([^"]+)"[^>]*>(?:\s*</script\s*>)?',
        drop_if_external,
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r'<link\b[^>]*\bhref="([^"]+)"[^>]*>',
        drop_if_external,
        text,
        flags=re.IGNORECASE,
    )

    def replace_img(match: "re.Match[str]") -> str:
        src = match.group(2)
        if src.startswith(("http://", "https://", "data:", "#")):
            return match.group(0)
        brand = oss_key.split("/")[2] if len(oss_key.split("/")) > 2 else ""
        try:
            _resolve_asset_path(src, brand)
        except ValueError:
            return match.group(0)
        return f'{match.group(1)}{_asset_endpoint_url(oss_key, src, base)}"'

    text = re.sub(r'(<img[^>]*?src=")([^"]+)"', replace_img, text)
    return text.encode("utf-8")


def _validate_raw_doc_key(oss_key: str) -> str:
    key = str(oss_key or "").strip()
    if not key.startswith("raw/brand/"):
        raise ValueError("key must start with raw/brand/")
    if ".." in key or "\\" in key or "oss://" in key or "//" in key:
        raise ValueError("invalid key")
    if Path(key).suffix.lower() not in {".html", ".pdf"}:
        raise ValueError("key must end with .html or .pdf")
    if len(key) > 512:
        raise ValueError("key too long")
    return key


def _vehicle_catalog_summary() -> dict[str, Any]:
    catalog = _load_vehicle_catalog()
    group_count = 0
    brand_count = 0
    series_count = 0
    model_count = 0
    for group in catalog.data.get("groups", []):
        group_count += 1
        for brand in group.get("brands", []):
            brand_count += 1
            for series in brand.get("series", []):
                series_count += 1
                model_count += len(series.get("models", []))

    return {
        "market": catalog.data.get("market"),
        "scope": catalog.data.get("scope"),
        "path": str(catalog.path),
        "counts": {
            "groups": group_count,
            "brands": brand_count,
            "series": series_count,
            "models": model_count,
        },
        "energy_types": catalog.data.get("energy_types", []),
    }


def _upload_schema() -> dict[str, Any]:
    vehicle_catalog = _load_vehicle_catalog().data
    repair_catalog = _load_repair_catalog().data
    # derived from the two catalog files only -> cache with them
    schema_key = (_catalog_cache_state("vehicle"), _catalog_cache_state("repair"))
    if (
        _UPLOAD_SCHEMA_CACHE["value"] is not None
        and _UPLOAD_SCHEMA_CACHE["key"] == schema_key
        and all(schema_key)
    ):
        return _UPLOAD_SCHEMA_CACHE["value"]
    brands: list[dict[str, Any]] = []
    families: list[dict[str, Any]] = []
    models: list[dict[str, Any]] = []
    vehicle_classes_by_code = {
        str(item.get("code") or ""): str(item.get("name_cn") or item.get("code") or "")
        for item in vehicle_catalog.get("vehicle_classes", [])
    }
    seen_families: set[tuple[str, str]] = set()
    seen_models: set[tuple[str, str]] = set()

    for group in vehicle_catalog.get("groups", []):
        ownership = str(group.get("ownership") or "").strip()
        brand_origin = _brand_origin_for_ownership(ownership)
        group_vehicle_classes: set[str] = set()
        for brand in group.get("brands", []):
            for series in brand.get("series", []):
                for model in series.get("models", []):
                    vehicle_class = str(model.get("vehicle_class") or "").strip()
                    if vehicle_class:
                        group_vehicle_classes.add(vehicle_class)
        for brand in group.get("brands", []):
            brand_name = str(brand.get("name_cn") or "").strip()
            brand_id = str(brand.get("brand_id") or "").strip()
            if not brand_name:
                continue
            brands.append(
                {
                    "label": brand_name,
                    "value": brand_name,
                    "slug": _slug(brand_name or brand_id),
                    "origin": brand_origin["value"],
                    "origin_label": brand_origin["label"],
                    "ownership": ownership,
                    "vehicle_classes": sorted(group_vehicle_classes),
                }
            )
            for series in brand.get("series", []):
                series_name = str(series.get("name_cn") or "").strip()
                series_id = str(series.get("series_id") or "").strip()
                series_vehicle_classes = sorted(
                    {
                        str(model.get("vehicle_class") or "").strip()
                        for model in series.get("models", [])
                        if str(model.get("vehicle_class") or "").strip()
                    }
                )
                if not series_name:
                    continue
                family_key = (brand_name, series_name)
                if family_key in seen_families:
                    continue
                seen_families.add(family_key)
                family_item = (
                    {
                        "label": series_name,
                        "value": series_name,
                        "slug": _slug(series_name or series_id),
                        "brand": brand_name,
                        "brand_slug": _slug(brand_name or brand_id),
                        "origin": brand_origin["value"],
                        "vehicle_classes": series_vehicle_classes,
                    }
                )
                families.append(family_item)
                for model in series.get("models", []):
                    model_name = str(model.get("name_cn") or "").strip()
                    model_id = str(model.get("model_id") or "").strip()
                    if not model_name:
                        continue
                    model_key = (brand_name, series_name, model_name)
                    if model_key in seen_models:
                        continue
                    seen_models.add(model_key)
                    models.append(
                        {
                            "label": model_name,
                            "value": model_name,
                            "slug": _slug(model_name or model_id),
                            "brand": brand_name,
                            "brand_slug": _slug(brand_name or brand_id),
                            "family": series_name,
                            "family_slug": _slug(series_name or series_id),
                            "origin": brand_origin["value"],
                            "energy_type": str(model.get("energy_type") or "").strip(),
                            "powertrain": str(model.get("powertrain") or "").strip(),
                        }
                    )

    systems: list[dict[str, Any]] = []
    seen_system_ids = {
        UPLOAD_GENERAL_SYSTEM_OPTION["value"],
        UPLOAD_OTHER_SYSTEM_OPTION["value"],
    }
    for group in repair_catalog.get("system_groups", []):
        for system in group.get("systems", []):
            system_id = str(system.get("system_id") or "").strip()
            system_name = str(system.get("name_cn") or "").strip()
            if not system_id or system_id in seen_system_ids:
                continue
            seen_system_ids.add(system_id)
            systems.append(
                {
                    "label": system_name or system_id,
                    "value": system_id,
                    "slug": _slug(system_id),
                }
            )

    doc_types: list[dict[str, Any]] = []
    seen_doc_values: set[str] = set()
    # controlled vocabulary first (aligned codes), then any material unit types
    # from the repair tree that the enum does not cover yet
    doc_type_enum = load_doc_type_catalog(DOC_TYPES_PATH).doc_types()
    for item in doc_type_enum + [
        {"code": unit.get("code"), "name_cn": unit.get("name_cn")}
        for unit in repair_catalog.get("material_unit_types", [])
    ]:
        code = str(item.get("code") or "").strip()
        name_cn = str(item.get("name_cn") or "").strip()
        if not code or code in seen_doc_values:
            continue
        seen_doc_values.add(code)
        doc_types.append(
            {
                "label": name_cn or code,
                "value": code,
                "slug": _slug(code),
            }
        )

    years = [str(year) for year in range(2026, 2009, -1)]
    schema = {
        "brand_origins": _upload_brand_origin_options(),
        "brands": sorted(brands, key=lambda item: _brand_sort_key(item["label"])),
        "families": sorted(families, key=lambda item: (_brand_sort_key(item["brand"]), _model_sort_key(item["label"]))),
        "models": sorted(models, key=lambda item: (_brand_sort_key(item["brand"]), _model_sort_key(item["family"]), _model_sort_key(item["label"]))),
        "years": years,
        "systems": _ordered_upload_systems(systems),
        "doc_types": _ordered_upload_doc_types(doc_types),
        "file_format_support": _file_format_support_matrix(),
        "defaults": {
            "brand": "",
            "family": "",
            "model": "",
            "year": "",
            "system": "",
            "doc_type": "",
        },
    }
    _UPLOAD_SCHEMA_CACHE["key"] = schema_key
    _UPLOAD_SCHEMA_CACHE["value"] = schema
    return schema


def _ordered_upload_systems(systems: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(systems, key=lambda item: item["label"])
    return [
        dict(UPLOAD_GENERAL_SYSTEM_OPTION),
        *ordered,
        dict(UPLOAD_OTHER_SYSTEM_OPTION),
    ]


def _ordered_upload_doc_types(doc_types: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        doc_types,
        key=lambda item: (
            0 if item["value"] == "repair_manual" else 2 if item["value"] == "other_material" else 1,
            item["label"],
        ),
    )


def _brand_origin_for_ownership(ownership: str) -> dict[str, str]:
    mapping = {
        "domestic_passenger": ("domestic", "国产品牌"),
        "joint_venture": ("joint_venture", "合资品牌"),
        "import": ("import", "进口品牌"),
        "commercial": ("commercial", "商用车品牌"),
    }
    value, label = mapping.get(ownership, ("other", "其他品牌"))
    return {"value": value, "label": label}


def _upload_brand_origin_options() -> list[dict[str, str]]:
    return [
        {"label": "国产品牌", "value": "domestic", "slug": "domestic"},
        {"label": "合资品牌", "value": "joint_venture", "slug": "joint_venture"},
        {"label": "进口品牌", "value": "import", "slug": "import"},
        {"label": "商用车品牌", "value": "commercial", "slug": "commercial"},
        {"label": "其他品牌", "value": "other", "slug": "other"},
    ]


def _file_format_support_matrix() -> list[dict[str, str]]:
    return [
        {"extension": ".pdf", "label": "PDF", "upload_status": "supported", "parse_status": "supported", "notes": "主力维修资料格式"},
        {"extension": ".txt", "label": "TXT", "upload_status": "supported", "parse_status": "supported", "notes": "纯文本资料"},
        {"extension": ".md", "label": "Markdown", "upload_status": "supported", "parse_status": "supported", "notes": "结构化文本资料"},
        {"extension": ".docx", "label": "DOCX", "upload_status": "supported", "parse_status": "supported", "notes": "按段落提取文本"},
        {"extension": ".csv", "label": "CSV", "upload_status": "supported", "parse_status": "supported", "notes": "表格文本提取"},
        {"extension": ".tsv", "label": "TSV", "upload_status": "supported", "parse_status": "supported", "notes": "制表符表格文本提取"},
        {"extension": ".xlsx", "label": "XLSX", "upload_status": "supported", "parse_status": "supported", "notes": "按工作表提取文本"},
        {"extension": ".jpg", "label": "JPG", "upload_status": "supported", "parse_status": "placeholder_only", "notes": "已支持上传归档，OCR 待增强"},
        {"extension": ".jpeg", "label": "JPEG", "upload_status": "supported", "parse_status": "placeholder_only", "notes": "已支持上传归档，OCR 待增强"},
        {"extension": ".png", "label": "PNG", "upload_status": "supported", "parse_status": "placeholder_only", "notes": "已支持上传归档，OCR 待增强"},
        {"extension": ".tif", "label": "TIF", "upload_status": "supported", "parse_status": "placeholder_only", "notes": "已支持上传归档，OCR 待增强"},
        {"extension": ".tiff", "label": "TIFF", "upload_status": "supported", "parse_status": "placeholder_only", "notes": "已支持上传归档，OCR 待增强"},
        {"extension": ".doc", "label": "DOC", "upload_status": "planned", "parse_status": "planned", "notes": "后续考虑旧版 Office 兼容"},
        {"extension": ".xls", "label": "XLS", "upload_status": "planned", "parse_status": "planned", "notes": "后续考虑旧版 Excel 兼容"},
        {"extension": ".ppt", "label": "PPT", "upload_status": "planned", "parse_status": "planned", "notes": "后续考虑培训资料演示文稿"},
        {"extension": ".pptx", "label": "PPTX", "upload_status": "planned", "parse_status": "planned", "notes": "后续考虑培训资料演示文稿"},
        {"extension": ".wps", "label": "WPS", "upload_status": "planned", "parse_status": "planned", "notes": "后续考虑国产办公格式兼容"},
        {"extension": ".zip", "label": "ZIP", "upload_status": "planned", "parse_status": "planned", "notes": "压缩包需独立安全策略"},
        {"extension": ".rar", "label": "RAR", "upload_status": "planned", "parse_status": "planned", "notes": "压缩包需独立安全策略"},
        {"extension": ".7z", "label": "7Z", "upload_status": "planned", "parse_status": "planned", "notes": "压缩包需独立安全策略"},
    ]


BRAND_PINYIN_SORT_KEYS = {
    "阿维塔": "aweita",
    "埃安": "aian",
    "AITO问界": "wenjie",
    "问界": "wenjie",
    "比亚迪": "biyadi",
    "奔腾新能源": "bentengxinnengyuan",
    "长安启源": "changanqiyuan",
    "创维汽车": "chuangweiqiche",
    "东风风神新能源": "dongfengfengshenxinnengyuan",
    "东风纳米": "dongfengnami",
    "东风奕派": "dongfengyipai",
    "方程豹": "fangchengbao",
    "飞凡": "feifan",
    "广汽传祺新能源": "guangqichuanqixinnengyuan",
    "合创": "hechuang",
    "红旗新能源": "hongqixinnengyuan",
    "极狐": "jihu",
    "极氪": "jike",
    "极石": "jishi",
    "江淮钇为": "jianghuaiyiwei",
    "江铃新能源": "jianglingxinnengyuan",
    "捷途新能源": "jietuxinnengyuan",
    "岚图": "lantu",
    "乐道": "ledao",
    "理想": "lixiang",
    "领克新能源": "lingkexinnengyuan",
    "零跑": "lingpao",
    "猛士": "mengshi",
    "MG名爵新能源": "mingjuexinnengyuan",
    "哪吒": "nezha",
    "欧拉": "oula",
    "奇瑞新能源": "qiruixinnengyuan",
    "睿蓝汽车": "ruilanqiche",
    "上汽荣威新能源": "shangqirongweixinnengyuan",
    "尚界": "shangjie",
    "深蓝": "shenlan",
    "思皓新能源": "sihaoxinnengyuan",
    "特斯拉": "tesila",
    "腾势": "tengshi",
    "魏牌": "weipai",
    "五菱新能源": "wulingxinnengyuan",
    "小米汽车": "xiaomiqiche",
    "小鹏": "xiaopeng",
    "享界": "xiangjie",
    "星途星纪元": "xingtuxingjiyuan",
    "仰望": "yangwang",
    "智己": "zhiji",
    "智界": "zhijie",
    "尊界": "zunjie",
}


def _brand_sort_key(label: str) -> tuple[str, str]:
    text = str(label or "").strip()
    return (BRAND_PINYIN_SORT_KEYS.get(text, text), text)


def _model_sort_key(label: str) -> tuple[int, str]:
    text = str(label or "").strip()
    song_order = {
        "宋 PLUS": 10,
        "宋 L": 20,
        "宋 PRO": 30,
        "宋 Ultra EV": 40,
    }
    return (song_order.get(text, 1000), text)


def _match_vehicle_catalog(query: str) -> dict[str, Any]:
    catalog = _load_vehicle_catalog()
    result = catalog.match(query)
    best = result.get("best") or {}
    filters = {}
    if best:
        filters = {
            "brand": best.get("brand_name_cn", ""),
            "model": best.get("series_name_cn", ""),
        }
    return {
        "query": query,
        "catalog": {
            "market": catalog.data.get("market"),
            "scope": catalog.data.get("scope"),
            "path": str(catalog.path),
        },
        "vehicle_intent": result,
        "suggested_filters": {key: value for key, value in filters.items() if value},
    }


def _attach_page_images(evidence: dict[str, Any], root: Path) -> dict[str, Any]:
    page_images = _page_images_for_evidence(evidence, root)
    if page_images:
        evidence = dict(evidence)
        evidence["page_images"] = page_images
    else:
        block_reason = _pdf_page_preview_block_reason(evidence, root)
        if not block_reason:
            return evidence
        evidence = dict(evidence)
        evidence["page_image_notice"] = block_reason
    return evidence


def _page_images_for_evidence(evidence: dict[str, Any], root: Path) -> list[dict[str, Any]]:
    source_file = str(evidence.get("source_file") or "")
    if not source_file.lower().endswith(".pdf"):
        return []

    page_start = _safe_int(evidence.get("page_start"))
    page_end = _safe_int(evidence.get("page_end"))
    if page_start is None:
        return []
    if page_end is None or page_end < page_start:
        page_end = page_start

    source_path = _find_local_source_pdf(root, source_file)
    if source_path is None:
        return []

    block_reason = _pdf_page_preview_block_reason(evidence, root, source_path)
    if block_reason:
        return []

    source_key = str(evidence.get("source_uri") or source_path.as_posix())
    cache_key = _page_image_cache_key(source_file, source_key)
    image_dir = root / "data" / "page-images" / cache_key
    images: list[dict[str, Any]] = []
    for page_number in range(page_start, min(page_end, page_start + 5) + 1):
        image_path = image_dir / f"page-{page_number:04d}.png"
        if _ensure_page_image(source_path, image_path, page_number):
            images.append(
                {
                    "page": page_number,
                    "url": f"/page-images/{cache_key}/{image_path.name}",
                    "label": f"Page {page_number}",
                }
            )
    return images


def _pdf_page_preview_block_reason(
    evidence: dict[str, Any],
    root: Path,
    source_path: Path | None = None,
) -> str:
    source_file = str(evidence.get("source_file") or "")
    if not source_file.lower().endswith(".pdf"):
        return ""

    page_start = _safe_int(evidence.get("page_start"))
    if page_start is None:
        return ""

    if source_path is None:
        source_path = _find_local_source_pdf(root, source_file)
    if source_path is None:
        return ""

    if _pdf_page_has_cjk_text(source_path, page_start) and not _has_cjk_render_font():
        return "当前 WSL 环境缺少中文 PDF 渲染字体，页图预览可能显示方框；请先打开整本手册查看原文。"
    return ""


def _pdf_page_has_cjk_text(source_path: Path, page_number: int) -> bool:
    command = [
        "pdftotext",
        "-f",
        str(page_number),
        "-l",
        str(page_number),
        str(source_path),
        "-",
    ]
    try:
        completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    if completed.returncode != 0:
        return False
    return bool(re.search(r"[\u4e00-\u9fff]", completed.stdout))


def _has_cjk_render_font() -> bool:
    candidates = (
        "Noto Sans CJK SC",
        "Noto Serif CJK SC",
        "WenQuanYi Micro Hei",
        "Source Han Sans SC",
        "SimSun",
    )
    for font_name in candidates:
        try:
            completed = subprocess.run(
                ["fc-match", font_name],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if completed.returncode == 0:
            output = completed.stdout.casefold()
            if any(marker in output for marker in ("noto", "wenquanyi", "sourcehan", "simsun")):
                return True
    return False


def _find_local_source_pdf(root: Path, source_file: str) -> Path | None:
    safe_name = Path(source_file).name
    directories = (
        root / "data" / "web-parse-latest",
        root / "data" / "cloud-parse-worker",
        root / "data" / "pdf-smoke",
        root / "data" / "acceptance",
    )
    source_path = _find_local_source_file(root, safe_name)
    if source_path and source_path.suffix.lower() == ".pdf":
        return source_path

    fuzzy_match = _find_local_source_pdf_by_title(safe_name, directories)
    if fuzzy_match:
        return fuzzy_match

    data_dir = root / "data"
    if data_dir.is_dir():
        fuzzy_match = _find_local_source_pdf_by_title(safe_name, (data_dir,))
        if fuzzy_match:
            return fuzzy_match
    downloaded = _download_registered_source_file(root, safe_name)
    if downloaded and downloaded.suffix.lower() == ".pdf":
        return downloaded
    return None


def _find_local_display_pdf(root: Path, source_file: str) -> Path | None:
    return _find_local_source_pdf(root, source_file)


def _find_local_source_file(root: Path, source_file: str) -> Path | None:
    safe_name = Path(source_file).name
    directories = (
        root / "data" / "web-parse-latest",
        root / "data" / "cloud-parse-worker",
        root / "data" / "pdf-smoke",
        root / "data" / "acceptance",
    )
    for directory in directories:
        candidate = directory / safe_name
        if candidate.is_file():
            return candidate

    data_dir = root / "data"
    if data_dir.is_dir():
        for candidate in data_dir.rglob(safe_name):
            if candidate.is_file():
                return candidate
    downloaded = _download_registered_source_file(root, safe_name)
    if downloaded:
        return downloaded
    return None


def _find_local_source_pdf_by_title(source_file: str, directories: tuple[Path, ...]) -> Path | None:
    requested = _manual_title_key(Path(source_file).stem)
    if not requested:
        return None
    candidates: list[Path] = []
    for directory in directories:
        if not directory.is_dir():
            continue
        candidates.extend(path for path in directory.rglob("*.pdf") if path.is_file())

    scored: list[tuple[int, Path]] = []
    for candidate in candidates:
        key = _manual_title_key(candidate.stem)
        if not key:
            continue
        if requested in key or key in requested:
            scored.append((abs(len(key) - len(requested)), candidate))
    if not scored:
        return None
    return sorted(scored, key=lambda item: item[0])[0][1]


def _download_registered_source_file(root: Path, source_file: str) -> Path | None:
    record = _find_document_registry_record_by_source_file(source_file)
    if not record:
        return None
    uris = [
        str(record.get("canonical_source_uri") or "").strip(),
        str(record.get("source_uri") or "").strip(),
        str(record.get("manual_link") or "").strip(),
        str(record.get("original_source_uri") or "").strip(),
    ]
    target_dir = root / "data" / "web-parse-latest" / "manual-cache"
    for uri in uris:
        if not uri.startswith("oss://"):
            continue
        cached = _download_oss_uri_to_local(uri, target_dir, preferred_name=source_file)
        if cached is not None:
            return cached
    return None


def _find_document_registry_record_by_source_file(source_file: str) -> dict[str, Any] | None:
    target_names = {
        Path(source_file).name,
    }
    target_keys = {
        _source_file_family_key(Path(source_file).name),
        _manual_title_key(Path(source_file).stem),
    }
    registry = _load_document_registry(_document_registry_path())
    best_fuzzy_match: tuple[int, dict[str, Any]] | None = None
    for record in registry.get("records", []):
        if not isinstance(record, dict):
            continue
        candidate_names = {
            Path(str(record.get("source_file") or "")).name,
        }
        for key in ("source_uri", "canonical_source_uri", "manual_link", "original_source_uri"):
            value = str(record.get(key) or "").strip()
            if value:
                candidate_names.add(Path(unquote(value.rstrip("/").split("/")[-1])).name)
        if target_names & candidate_names:
            return record
        candidate_title_values = {
            str(record.get("title") or "").strip(),
            *(Path(name).stem for name in candidate_names if name),
        }
        candidate_keys = {
            key
            for value in candidate_title_values
            for key in (_source_file_family_key(value), _manual_title_key(value))
            if key
        }
        overlap = {key for key in target_keys if key and key in candidate_keys}
        if overlap:
            score = max(len(key) for key in overlap)
            if best_fuzzy_match is None or score > best_fuzzy_match[0]:
                best_fuzzy_match = (score, record)
    if best_fuzzy_match is not None:
        return best_fuzzy_match[1]
    return None


def _download_oss_uri_to_local(uri: str, target_dir: Path, *, preferred_name: str = "") -> Path | None:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    filename = Path(preferred_name).name or Path(unquote(uri.rstrip("/").split("/")[-1])).name
    if not filename:
        return None
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / filename
    if target_path.is_file():
        return target_path

    command = [
        aliyun,
        "oss",
        "cp",
        uri,
        str(target_path),
        "--region",
        region,
        "--force",
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0 or not target_path.is_file():
        return None
    return target_path


def _manual_title_key(value: str) -> str:
    text = re.sub(r"20\d{10,14}", "", str(value).casefold())
    text = re.sub(r"[0-9a-f]{8}", "", text)
    text = re.sub(r"最新|latest", "", text)
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", text)


def _ensure_page_image(source_path: Path, image_path: Path, page_number: int) -> bool:
    if image_path.is_file():
        return True
    image_path.parent.mkdir(parents=True, exist_ok=True)
    prefix = image_path.with_suffix("")
    command = [
        "pdftoppm",
        "-f",
        str(page_number),
        "-l",
        str(page_number),
        "-singlefile",
        "-r",
        "144",
        "-png",
        str(source_path),
        str(prefix),
    ]
    try:
        completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=45)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return completed.returncode == 0 and image_path.is_file()


def _page_image_cache_key(source_file: str, source_key: str) -> str:
    stem = Path(source_file).stem.lower()
    safe_stem = "".join(char if char.isascii() and char.isalnum() else "-" for char in stem)
    safe_stem = "-".join(part for part in safe_stem.split("-") if part)[:80] or "pdf"
    digest = hashlib.sha1(source_key.encode("utf-8")).hexdigest()[:12]
    return f"{safe_stem}-{digest}"


def _parse_http_byte_range(range_header: str, file_size: int) -> tuple[int, int] | None:
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", str(range_header or "").strip())
    if not match or file_size < 0:
        return None

    start_text, end_text = match.groups()
    if not start_text and not end_text:
        return None

    if start_text:
        start = int(start_text)
        end = int(end_text) if end_text else file_size - 1
    else:
        suffix_length = int(end_text)
        if suffix_length <= 0:
            return None
        start = max(0, file_size - suffix_length)
        end = file_size - 1

    if start >= file_size or end < start:
        return None
    return start, min(end, file_size - 1)


def _safe_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _html_escape(value: str) -> str:
    return (
        str(value or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#039;")
    )


def _content_type_for_file_path(path: Path) -> str:
    mapping = {
        ".pdf": "application/pdf",
        ".txt": "text/plain; charset=utf-8",
        ".md": "text/markdown; charset=utf-8",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".csv": "text/csv; charset=utf-8",
        ".tsv": "text/tab-separated-values; charset=utf-8",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".tif": "image/tiff",
        ".tiff": "image/tiff",
    }
    return mapping.get(path.suffix.lower(), "application/octet-stream")


def _min_source_priority(payload: dict[str, Any]) -> int | None:
    value = payload.get("min_source_priority")
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError("Field 'min_source_priority' must be an integer.")


def _parse_multipart_upload(body: bytes, content_type: str) -> dict[str, Any]:
    boundary_marker = "boundary="
    if boundary_marker not in content_type:
        raise ValueError("Missing multipart boundary.")
    boundary = content_type.split(boundary_marker, 1)[1].strip().strip('"')
    delimiter = f"--{boundary}".encode("utf-8")

    fields: dict[str, str] = {}
    file_payload: dict[str, Any] | None = None
    for part in body.split(delimiter):
        if b'Content-Disposition:' not in part or b'name="file"' not in part:
            if b'Content-Disposition:' in part and b"\r\n\r\n" in part:
                headers, content = part.split(b"\r\n\r\n", 1)
                content = content.rsplit(b"\r\n", 1)[0]
                disposition = headers.decode("utf-8", errors="ignore")
                field_name = _extract_field_name(disposition)
                if field_name:
                    fields[field_name] = content.decode("utf-8", errors="ignore").strip()
            continue
        headers, content = part.split(b"\r\n\r\n", 1)
        content = content.rsplit(b"\r\n", 1)[0]
        disposition = headers.decode("utf-8", errors="ignore")
        filename = _extract_filename(disposition)
        if not filename:
            raise ValueError("Uploaded file must have a filename.")
        safe_name = Path(filename).name
        suffix = Path(safe_name).suffix.lower()
        if suffix not in SUPPORTED_UPLOAD_SUFFIXES:
            supported = ", ".join(sorted(SUPPORTED_UPLOAD_SUFFIXES))
            raise ValueError(f"Unsupported upload file type. Supported suffixes: {supported}.")
        if not content:
            raise ValueError("Uploaded file is empty.")
        if suffix == ".pdf" and not content.startswith(b"%PDF"):
            raise ValueError("The selected .pdf file does not look like a valid PDF.")
        if len(content) > MAX_UPLOAD_BYTES:
            raise ValueError("File is too large for local upload MVP. Limit is 100MB.")
        file_payload = {"filename": safe_name, "content": content, "fields": fields}

    if file_payload:
        file_payload["fields"] = fields
        return file_payload

    raise ValueError("No file field found in multipart body.")


def _extract_filename(disposition: str) -> str | None:
    disposition_line = next(
        (line for line in disposition.splitlines() if line.lower().startswith("content-disposition:")),
        "",
    )
    for item in disposition_line.split(";"):
        item = item.strip()
        if item.startswith("filename="):
            return item.split("=", 1)[1].strip().strip('"')
    return None


def _extract_field_name(disposition: str) -> str | None:
    disposition_line = next(
        (line for line in disposition.splitlines() if line.lower().startswith("content-disposition:")),
        "",
    )
    for item in disposition_line.split(";"):
        item = item.strip()
        if item.startswith("name="):
            return item.split("=", 1)[1].strip().strip('"')
    return None


def _python_executable() -> str:
    configured = os.environ.get("PYTHON_EXE")
    if configured:
        if configured in {"python", "python3"} or Path(configured).exists():
            return configured
        return configured

    candidates = [
        str(ROOT / ".venv" / "bin" / "python"),
        "python3",
        "/usr/bin/python3",
    ]
    for candidate in candidates:
        if candidate in {"python", "python3"}:
            return candidate
        if Path(candidate).exists():
            return candidate
    return "python3"


def _aliyun_cli_path() -> str:
    configured = os.environ.get("ALIYUN_CLI")
    if configured:
        if configured == "aliyun":
            resolved = shutil.which(configured)
            return resolved or configured
        return configured

    resolved = shutil.which("aliyun")
    if resolved:
        return resolved

    candidates = [
        str(Path.home() / ".local" / "bin" / "aliyun"),
        "/mnt/c/aliyun-cli/aliyun.exe",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    return "aliyun"


def _build_upload_object_key(filename: str, metadata: dict[str, str] | None = None) -> str:
    safe_name = "".join(char if char.isalnum() or char in ".-_" else "-" for char in filename)
    suffix = Path(safe_name).suffix.lower()
    stem = Path(safe_name).stem.lower()
    unique_suffix = f"{time.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8]}"
    prefix = _upload_prefix_for_metadata(metadata or {})
    return f"{prefix.strip('/')}/{stem}-{unique_suffix}{suffix}"


def _upload_prefix_for_metadata(metadata: dict[str, str]) -> str:
    configured = os.environ.get("UPLOAD_PREFIX")
    if configured:
        return configured
    brand = _upload_path_part(metadata.get("brand"))
    family = _upload_path_part(metadata.get("family"))
    model = _upload_path_part(metadata.get("model"))
    system = _upload_path_part(metadata.get("system"))
    doc_type = _upload_path_part(metadata.get("doc_type"))
    if brand and family and system:
        parts = ["raw", "brand", brand, "series", family, "system", system]
        if doc_type:
            parts.extend(["doc_type", doc_type])
        return "/".join(parts)
    return "raw/inbox"


def _upload_path_part(value: str | None) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", text):
        return text
    return _slug(text)


def _slug(value: str | None) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    aliases = {
        "比亚迪": "byd",
        "腾势": "denza",
        "仰望": "yangwang",
        "方程豹": "fangchengbao",
        "蔚来": "nio",
        "小鹏": "xpeng",
        "理想": "li_auto",
        "问界": "aito",
        "极氪": "zeekr",
        "特斯拉": "tesla",
        "奥迪": "audi",
        "宝马": "bmw",
        "奔驰": "benz",
        "秦": "qin",
        "汉": "han",
        "唐": "tang",
        "宋": "song",
        "元": "yuan",
        "海豚": "dolphin",
        "海鸥": "seagull",
        "海豹": "seal",
        "海狮": "sea_lion",
        "电子驻车": "epb",
        "电子驻车系统": "epb",
        "epb电子驻车": "epb",
        "维修手册": "repair_manual",
        "repair manual": "repair_manual",
    }
    text = aliases.get(text, text)
    return "".join(char if char.isalnum() or char in "-_" else "-" for char in text).strip("-")


def _clean_upload_metadata(fields: dict[str, str]) -> dict[str, str]:
    allowed = (
        "vehicle_class",
        "brand_origin",
        "brand",
        "brand_label",
        "family",
        "family_label",
        "model",
        "model_label",
        "year",
        "system",
        "system_label",
        "doc_type",
        "doc_type_label",
        "version",
        "title",
    )
    return {
        key: str(fields.get(key) or "").strip()
        for key in allowed
        if str(fields.get(key) or "").strip()
    }


def _upsert_upload_registry_record(
    *,
    filename: str,
    object_key: str,
    metadata: dict[str, str],
    file_size_bytes: int | None = None,
) -> dict[str, Any]:
    bucket = os.environ.get("OSS_BUCKET", "repair-knowledge-dev")
    source_uri = f"oss://{bucket}/{object_key}"
    document_id = _document_id_from_object_key(object_key)
    record = {
        "document_id": document_id,
        "title": metadata.get("title") or Path(filename).stem,
        "source_file": filename,
        "file_size_bytes": file_size_bytes,
        "source_uri": source_uri,
        "original_source_uri": source_uri,
        "canonical_source_uri": source_uri,
        "manual_link": source_uri,
        "brand": metadata.get("brand_label") or metadata.get("brand"),
        "brand_slug": metadata.get("brand"),
        "model": metadata.get("model_label") or metadata.get("model"),
        "model_slug": metadata.get("model"),
        "year": metadata.get("year"),
        "system": metadata.get("system"),
        "system_label": metadata.get("system_label"),
        "doc_type": metadata.get("doc_type"),
        "doc_type_label": metadata.get("doc_type_label"),
        "version": metadata.get("version"),
        "review_status": "declared_pending_parse_check" if metadata else "uploaded_unclassified",
        "classification_source": "manual_upload" if metadata else "none",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    path = _document_registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = []
    if path.exists():
        existing = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    records = [item for item in existing if item.get("document_id") != document_id]
    records.append(record)
    path.write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records),
        encoding="utf-8",
    )
    return _document_registry_summary(record)


def _document_id_from_object_key(object_key: str) -> str:
    stem = Path(object_key).stem
    normalized = re.sub(r"[^a-zA-Z0-9]+", "_", stem).strip("_").lower()
    digest = hashlib.sha1(object_key.encode("utf-8")).hexdigest()[:8]
    return f"doc_{normalized}_{digest}"


def _upload_timeout_seconds() -> int:
    raw_value = os.environ.get("UPLOAD_TIMEOUT_SECONDS", str(DEFAULT_UPLOAD_TIMEOUT_SECONDS))
    try:
        timeout = int(raw_value)
    except ValueError:
        return DEFAULT_UPLOAD_TIMEOUT_SECONDS
    if timeout <= 0:
        return DEFAULT_UPLOAD_TIMEOUT_SECONDS
    return timeout


def _truncate_cli_output(value: str | bytes | None, limit: int = 1200) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    cleaned = value.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit] + "...<truncated>"


def _run_upload(local_path: Path, destination: str) -> None:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    timeout_seconds = _upload_timeout_seconds()
    source_path = Path(local_path)
    if not source_path.is_absolute():
        source_path = source_path.resolve()
    command = [
        aliyun,
        "oss",
        "cp",
        str(source_path),
        destination,
        "--region",
        region,
        "--force",
    ]
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        partial_stdout = _truncate_cli_output(exc.stdout)
        partial_stderr = _truncate_cli_output(exc.stderr)
        file_size_bytes = source_path.stat().st_size if source_path.exists() else None
        details = [
            f"Aliyun OSS upload timed out after {timeout_seconds}s for {destination}.",
            f"local_path={source_path}",
            f"file_size_bytes={file_size_bytes}",
            f"command={' '.join(command)}",
        ]
        if partial_stdout:
            details.append(f"partial_stdout={partial_stdout}")
        if partial_stderr:
            details.append(f"partial_stderr={partial_stderr}")
        details.append(
            "If no new ingest task appears, treat this as a real upload failure instead of a false timeout."
        )
        raise RuntimeError(" ".join(details)) from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        if not detail:
            detail = f"aliyun oss cp exited with code {completed.returncode} and no output."
        raise RuntimeError(f"Aliyun OSS upload failed: {detail}")


def _upload_temp_dir() -> Path:
    configured = os.environ.get("UPLOAD_TEMP_DIR")
    if configured:
        path = Path(configured)
        path.mkdir(parents=True, exist_ok=True)
        return path

    fallback = ROOT / "data" / "tmp-upload"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def _sync_cloud_chunks(chunks_path: Path) -> None:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    bucket = os.environ.get("OSS_BUCKET", "repair-knowledge-dev")
    chunks_dir = chunks_path.parent / "chunks"
    material_mappings_dir = chunks_path.parent / "material-mappings"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    material_mappings_dir.mkdir(parents=True, exist_ok=True)
    command = [
        aliyun,
        "oss",
        "cp",
        f"oss://{bucket}/chunks/",
        str(chunks_dir),
        "--region",
        region,
        "--recursive",
        "--force",
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)

    mapping_command = [
        aliyun,
        "oss",
        "cp",
        f"oss://{bucket}/material-mappings/",
        str(material_mappings_dir),
        "--region",
        region,
        "--recursive",
        "--force",
    ]
    completed = subprocess.run(mapping_command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)

    merged_by_id: dict[str, str] = {}
    if chunks_path.exists():
        for line in chunks_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            chunk_id = record.get("chunk_id")
            if chunk_id:
                merged_by_id[str(chunk_id)] = json.dumps(record, ensure_ascii=False)

    files = sorted(chunks_dir.glob("*.jsonl"))
    local_parse_dir = ROOT / "data" / "web-parse-latest"
    if local_parse_dir.exists():
        files.extend(sorted(local_parse_dir.glob("*.chunks.jsonl")))
    chunks_path.parent.mkdir(parents=True, exist_ok=True)
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            chunk_id = record.get("chunk_id")
            if chunk_id and str(chunk_id) not in merged_by_id:
                merged_by_id[str(chunk_id)] = json.dumps(record, ensure_ascii=False)

    with chunks_path.open("w", encoding="utf-8") as handle:
        for line in merged_by_id.values():
            handle.write(line + "\n")

    mapping_output = _material_mappings_path_for_chunks(chunks_path)
    with mapping_output.open("w", encoding="utf-8") as handle:
        for path in sorted(material_mappings_dir.glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    handle.write(line + "\n")
        if local_parse_dir.exists():
            for path in sorted(local_parse_dir.glob("*.material-mappings.jsonl")):
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        handle.write(line + "\n")


def _delete_document(
    *,
    document_id: str = "",
    source_uri: str = "",
    chunks_path: Path,
    root: Path,
    purge_oss: bool = True,
) -> dict[str, Any]:
    registry_path = _document_registry_path()
    registry = _load_document_registry(registry_path)
    record = None
    resolved_document_id = document_id
    if document_id:
        record = registry.get("by_document_id", {}).get(document_id)
    if not record and source_uri:
        record = registry.get("by_source_uri", {}).get(source_uri)
        if record:
            resolved_document_id = str(record.get("document_id") or "")
    if not record:
        lookup = document_id or source_uri
        raise FileNotFoundError(f"Document not found for {lookup}.")

    material_mappings_path = _material_mappings_path_for_chunks(chunks_path)
    delete_state = _collect_document_delete_state(
        record=record,
        root=root,
        chunks_path=chunks_path,
        material_mappings_path=material_mappings_path,
    )

    removed_files: list[str] = []
    for file_path in sorted(delete_state["local_files"]):
        path = Path(file_path)
        if not path.exists():
            continue
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink()
        removed_files.append(str(path))

    _rewrite_document_registry_without_document(registry_path, delete_state["document_ids"])
    _filter_combined_chunk_index(
        chunks_path=chunks_path,
        document_ids=delete_state["document_ids"],
        source_uris=delete_state["source_uris"],
    )
    _filter_combined_material_mapping_index(
        path=material_mappings_path,
        document_ids=delete_state["document_ids"],
        source_uris=delete_state["source_uris"],
    )

    oss_deleted: list[str] = []
    warnings: list[str] = []
    if purge_oss:
        for uri in sorted(delete_state["oss_uris"]):
            deleted, warning = _delete_oss_uri(uri)
            if deleted:
                oss_deleted.append(uri)
            elif warning:
                warnings.append(warning)

    return {
        "status": "deleted_with_warnings" if warnings else "deleted",
        "document_id": resolved_document_id,
        "deleted_document_ids": sorted(delete_state["document_ids"]),
        "deleted_source_uris": sorted(delete_state["source_uris"]),
        "removed_local_files": removed_files,
        "removed_oss_uris": oss_deleted,
        "warnings": warnings,
    }


def _collect_document_delete_state(
    *,
    record: dict[str, Any],
    root: Path,
    chunks_path: Path,
    material_mappings_path: Path,
) -> dict[str, set[str]]:
    document_ids = {
        str(value)
        for value in (
            record.get("document_id"),
        )
        if str(value or "").strip()
    }
    source_files = {
        str(record.get("source_file") or "").strip(),
        str(record.get("title") or "").strip(),
    }
    source_uris = {
        str(value)
        for key in ("source_uri", "original_source_uri", "canonical_source_uri", "manual_link")
        for value in (record.get(key),)
        if str(value or "").strip().startswith("oss://")
    }
    local_files: set[str] = set()
    task_ids: set[str] = set()
    registry = _load_document_registry(_document_registry_path())
    for candidate in registry.get("records", []):
        if not isinstance(candidate, dict):
            continue
        candidate_source_file = str(candidate.get("source_file") or "").strip()
        candidate_title = str(candidate.get("title") or "").strip()
        candidate_source_uri = str(candidate.get("source_uri") or "").strip()
        if (
            candidate_source_file
            and candidate_source_file in source_files
        ) or (
            candidate_title
            and candidate_title in source_files
        ):
            candidate_document_id = str(candidate.get("document_id") or "").strip()
            if candidate_document_id:
                document_ids.add(candidate_document_id)
            if candidate_source_uri.startswith("oss://"):
                source_uris.add(candidate_source_uri)

    candidate_paths = [
        root / "data" / "web-parse-latest",
        root / "data" / "cloud-parse-worker",
        root / "data" / "cloud-search" / "chunks",
        root / "data" / "cloud-search" / "material-mappings",
    ]
    suffixes = (
        ".normalized.json",
        ".chunks.jsonl",
        ".material-mappings.jsonl",
        ".parse-status.json",
        ".jsonl",
    )

    changed = True
    while changed:
        changed = False
        for directory in candidate_paths:
            if not directory.exists():
                continue
            for path in directory.rglob("*"):
                if not path.is_file():
                    continue
                if not any(str(path.name).endswith(suffix) for suffix in suffixes):
                    continue
                metadata = _document_artifact_metadata(path)
                if not metadata:
                    continue
                matched = bool(metadata["document_ids"] & document_ids) or bool(metadata["source_uris"] & source_uris)
                if not matched:
                    continue
                local_files.add(str(path))
                previous_doc_count = len(document_ids)
                previous_uri_count = len(source_uris)
                document_ids.update(metadata["document_ids"])
                source_uris.update(metadata["source_uris"])
                if metadata["task_id"]:
                    task_ids.add(metadata["task_id"])
                if len(document_ids) != previous_doc_count or len(source_uris) != previous_uri_count:
                    changed = True

    for source_uri in list(source_uris):
        local_source = _find_local_source_file(root, Path(urlparse(source_uri).path).name)
        if local_source is not None:
            local_files.add(str(local_source))

    for parsed_document_id in list(document_ids):
        for path in (
            root / "data" / "cloud-search" / "chunks" / f"{parsed_document_id}.jsonl",
            root / "data" / "cloud-search" / "material-mappings" / f"{parsed_document_id}.jsonl",
        ):
            if path.exists():
                local_files.add(str(path))

    for source_uri in source_uris:
        cache_key = _page_image_cache_key(str(record.get("source_file") or ""), source_uri)
        page_cache_dir = root / "data" / "page-images" / cache_key
        if page_cache_dir.exists():
            local_files.add(str(page_cache_dir))

    oss_uris = set(source_uris)
    bucket = os.environ.get("OSS_BUCKET", "repair-knowledge-dev")
    for parsed_document_id in document_ids:
        oss_uris.update(
            {
                f"oss://{bucket}/normalized/{parsed_document_id}.json",
                f"oss://{bucket}/chunks/{parsed_document_id}.jsonl",
                f"oss://{bucket}/material-mappings/{parsed_document_id}.jsonl",
            }
        )
    for task_id in task_ids:
        oss_uris.add(f"oss://{bucket}/reports/parse-status/{task_id}.json")

    return {
        "document_ids": document_ids,
        "source_uris": source_uris,
        "local_files": local_files,
        "oss_uris": oss_uris,
    }


def _document_artifact_metadata(path: Path) -> dict[str, Any] | None:
    try:
        if path.name.endswith(".jsonl"):
            first_line = next(
                (line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()),
                "",
            )
            if not first_line:
                return None
            payload = json.loads(first_line)
        else:
            payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, StopIteration):
        return None

    document_ids = {
        str(value)
        for key in ("document_id", "source_document_id")
        for value in (_deep_get(payload, key),)
        if str(value or "").strip()
    }
    source_uris = {
        str(value)
        for value in _deep_collect_values(payload, "source_uri")
        if str(value or "").strip().startswith("oss://")
    }
    source_uris.update(
        str(value)
        for key in ("original_source_uri", "canonical_source_uri", "manual_link")
        for value in _deep_collect_values(payload, key)
        if str(value or "").strip().startswith("oss://")
    )
    task_id = str(_deep_get(payload, "task_id") or "").strip()
    return {
        "document_ids": document_ids,
        "source_uris": source_uris,
        "task_id": task_id,
    }


def _deep_get(payload: Any, key: str) -> Any:
    values = _deep_collect_values(payload, key)
    return values[0] if values else None


def _deep_collect_values(payload: Any, key: str) -> list[Any]:
    values: list[Any] = []
    if isinstance(payload, dict):
        for current_key, current_value in payload.items():
            if current_key == key:
                values.append(current_value)
            values.extend(_deep_collect_values(current_value, key))
    elif isinstance(payload, list):
        for item in payload:
            values.extend(_deep_collect_values(item, key))
    return values


def _rewrite_document_registry_without_document(path: Path, document_ids: set[str]) -> None:
    if not path.exists():
        return
    records = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    filtered = [item for item in records if str(item.get("document_id") or "") not in document_ids]
    path.write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in filtered),
        encoding="utf-8",
    )


def _filter_combined_chunk_index(
    *,
    chunks_path: Path,
    document_ids: set[str],
    source_uris: set[str],
) -> None:
    if not chunks_path.exists():
        return
    kept_lines: list[str] = []
    for line in chunks_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if str(record.get("document_id") or "") in document_ids:
            continue
        if str(record.get("source_uri") or "") in source_uris:
            continue
        kept_lines.append(json.dumps(record, ensure_ascii=False))
    chunks_path.write_text("".join(line + "\n" for line in kept_lines), encoding="utf-8")


def _filter_combined_material_mapping_index(
    *,
    path: Path,
    document_ids: set[str],
    source_uris: set[str],
) -> None:
    if not path.exists():
        return
    kept_lines: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if str(record.get("source_document_id") or "") in document_ids:
            continue
        if str(record.get("source_uri") or "") in source_uris:
            continue
        kept_lines.append(json.dumps(record, ensure_ascii=False))
    path.write_text("".join(line + "\n" for line in kept_lines), encoding="utf-8")


def _delete_oss_uri(uri: str) -> tuple[bool, str | None]:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    command = [
        aliyun,
        "oss",
        "rm",
        uri,
        "--region",
        region,
    ]
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"Delete OSS object failed for {uri}: {exc}"
    if completed.returncode == 0:
        return True, None
    output = (completed.stderr or completed.stdout or "").strip()
    if "NoSuchKey" in output or "not found" in output.lower():
        return False, None
    return False, f"Delete OSS object failed for {uri}: {output or f'code {completed.returncode}'}"


def _latest_ingest_report_uri() -> str:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    bucket = os.environ.get("OSS_BUCKET", "repair-knowledge-dev")
    command = [
        aliyun,
        "oss",
        "ls",
        f"oss://{bucket}/reports/ingest-tasks/",
        "--region",
        region,
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)
    candidates: list[tuple[str, str]] = []
    for line in completed.stdout.splitlines():
        if not line.strip().endswith(".json"):
            continue
        parts = line.split()
        if len(parts) >= 7:
            timestamp = f"{parts[0]} {parts[1]} {parts[2]}"
            candidates.append((timestamp, parts[-1]))
    if not candidates:
        raise RuntimeError("No ingest reports found.")
    return sorted(candidates, key=lambda item: item[0])[-1][1]


def _list_tasks(limit: int = 20) -> list[dict[str, Any]]:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    bucket = os.environ.get("OSS_BUCKET", "repair-knowledge-dev")
    ingest_listing = _oss_ls(aliyun, region, f"oss://{bucket}/reports/ingest-tasks/")
    parse_listing = _oss_ls(aliyun, region, f"oss://{bucket}/reports/parse-status/")

    parsed_task_ids = {
        Path(item["uri"]).stem
        for item in parse_listing
        if item["uri"].endswith(".json")
    }
    tasks: list[dict[str, Any]] = []
    for item in ingest_listing:
        if not item["uri"].endswith(".json"):
            continue
        task_id = Path(item["uri"]).stem
        tasks.append(
            {
                "task_id": task_id,
                "ingest_report_uri": item["uri"],
                "last_modified": item["last_modified"],
                "size": item["size"],
                "parsed": task_id in parsed_task_ids,
            }
        )
    return sorted(tasks, key=lambda task: task["last_modified"], reverse=True)[:limit]


def _load_task_detail(task_id: str) -> dict[str, Any]:
    aliyun = _aliyun_cli_path()
    region = os.environ.get("ALIYUN_REGION", "cn-beijing")
    bucket = os.environ.get("OSS_BUCKET", "repair-knowledge-dev")
    parse_status_uri = f"oss://{bucket}/reports/parse-status/{task_id}.json"

    with tempfile.TemporaryDirectory() as temp_dir:
        local_path = Path(temp_dir) / f"{task_id}.json"
        command = [
            aliyun,
            "oss",
            "cp",
            parse_status_uri,
            str(local_path),
            "--region",
            region,
            "--force",
        ]
        completed = subprocess.run(command, check=False, capture_output=True, text=True)
        if completed.returncode != 0:
            raise FileNotFoundError(f"Task detail not found for {task_id}.")
        detail = json.loads(local_path.read_text(encoding="utf-8"))
    return _enrich_task_detail(detail)


def _enrich_task_detail(detail: dict[str, Any]) -> dict[str, Any]:
    if detail.get("metadata") and detail.get("source_file"):
        return detail

    normalized_uri = detail.get("normalized_uri")
    if not normalized_uri:
        return detail

    normalized_name = Path(str(normalized_uri)).name
    normalized_candidates = {
        normalized_name,
        normalized_name.replace(".json", ".normalized.json"),
    }
    local_candidates = [
        ROOT / parent / candidate
        for parent in (
            Path("data/web-parse-latest"),
            Path("data/cloud-parse-worker"),
            Path("data/local-pipeline-demo"),
            Path("data/pdf-smoke-output"),
        )
        for candidate in normalized_candidates
    ]
    for candidate in local_candidates:
        if not candidate.exists():
            continue
        normalized = json.loads(candidate.read_text(encoding="utf-8"))
        enriched = dict(detail)
        enriched["metadata"] = normalized.get("metadata") or {}
        enriched["source_file"] = normalized.get("source_file")
        enriched["source_uri"] = normalized.get("source_uri", detail.get("source_uri"))
        return enriched
    return detail


def _oss_ls(aliyun: str, region: str, uri: str) -> list[dict[str, Any]]:
    command = [aliyun, "oss", "ls", uri, "--region", region]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)

    items: list[dict[str, Any]] = []
    for line in completed.stdout.splitlines():
        parts = line.split()
        if len(parts) < 7 or not parts[-1].startswith("oss://"):
            continue
        items.append(
            {
                "last_modified": f"{parts[0]} {parts[1]} {parts[2]}",
                "size": int(parts[4]),
                "uri": parts[-1],
            }
        )
    return items


def _run_parse_worker(root: Path, report_uri: str) -> dict[str, Any]:
    python = _python_executable()
    command = [
        python,
        str(root / "infra" / "aliyun" / "cloud_parse_worker.py"),
        report_uri,
        "--work-dir",
        str(root / "data" / "web-parse-latest"),
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)
    return json.loads(completed.stdout)


def _clean_filters(filters: Any) -> dict[str, str]:
    if filters is None:
        return {}
    if not isinstance(filters, dict):
        raise ValueError("Field 'filters' must be an object.")

    allowed = {"brand", "year", "model", "engine", "system", "doc_type", "dtc"}
    return {
        key: str(value)
        for key, value in filters.items()
        if key in allowed and value is not None and str(value).strip()
    }


def _should_suppress_relaxed_vehicle_mismatch(
    filters: dict[str, str],
    relaxed_from_filters: dict[str, str] | None,
    query_intent: dict[str, Any],
    evidence: list[dict[str, Any]],
    verification: dict[str, Any],
) -> bool:
    if not relaxed_from_filters or not evidence:
        return False
    vehicle_intent = (query_intent or {}).get("vehicle_intent") or {}
    if not vehicle_intent.get("matched"):
        return False

    required_vehicle_filters = [
        key
        for key in ("brand", "model", "year")
        if str(filters.get(key) or "").strip()
    ]
    if not required_vehicle_filters:
        return False

    mismatch_codes = {f"metadata_mismatch_{key}" for key in required_vehicle_filters}
    evidence_keys = {_evidence_issue_key(item) for item in evidence}
    mismatched_keys: set[str] = set()
    for issue in verification.get("issues", []):
        if issue.get("code") not in mismatch_codes:
            continue
        issue_key = _issue_evidence_key(issue)
        if issue_key:
            mismatched_keys.add(issue_key)

    return bool(evidence_keys) and evidence_keys.issubset(mismatched_keys)


def _evidence_issue_key(evidence: dict[str, Any]) -> str:
    chunk_id = str(evidence.get("chunk_id") or "").strip()
    if chunk_id:
        return chunk_id
    return "|".join(
        str(evidence.get(field) or "")
        for field in ("source_file", "page_start", "page_end", "text")
    )


def _issue_evidence_key(issue: dict[str, Any]) -> str | None:
    chunk_id = str(issue.get("chunk_id") or "").strip()
    return chunk_id or None


def _query_clarification_hint(
    question: str,
    query_intent: dict[str, Any],
    evidence: list[dict[str, Any]],
    core_entities: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    if evidence:
        return None
    if _looks_like_short_repair_identifier(question):
        return {
            "need_clarification": True,
            "reason": "short_identifier_without_evidence",
            "message": "未找到该短标识的精准资料；请补充完整故障码、系统或车型后再查。",
        }
    if core_entities:
        entity = core_entities[0]
        canonical = entity.get("canonical_name") or "核心部件"
        synonyms = [
            str(term)
            for term in entity.get("synonyms", [])
            if str(term or "").strip()
        ][:5]
        suffix = f"可尝试：{' / '.join(synonyms)}。" if synonyms else ""
        return {
            "need_clarification": True,
            "reason": "core_entity_not_found",
            "message": f"未找到“{canonical}”的精准资料；已拦截只命中弱词的结果。{suffix}",
        }
    vehicle = (query_intent or {}).get("vehicle_intent") or {}
    repair = (query_intent or {}).get("repair_intent") or {}
    has_vehicle = bool(vehicle.get("matched"))
    has_system = bool((repair.get("system") or {}).get("system_id"))
    if has_vehicle and not has_system:
        best = vehicle.get("best") or {}
        brand = best.get("brand_name_cn") or "当前品牌"
        return {
            "need_clarification": True,
            "message": f"已识别到{brand}，但系统范围较泛。请选择要查的系统（如多媒体/电气/防盗）。",
        }
    if not has_vehicle:
        return {
            "need_clarification": True,
            "message": "未识别到明确车型，请补充品牌或车系（例如：奥迪 A6L）。",
        }
    return None


def _looks_like_short_repair_identifier(question: str) -> bool:
    compact = re.sub(r"[^A-Za-z0-9]+", "", str(question or "")).upper()
    return bool(2 <= len(compact) <= 4 and any(char.isdigit() for char in compact))


def _is_exact_repair_code_query(query_intent: dict[str, Any] | None) -> bool:
    normalized = str((query_intent or {}).get("normalized_query") or "").strip().upper()
    if not normalized:
        return False
    compact = re.sub(r"[^A-Z0-9]+", "", normalized)
    if len(compact) < 5:
        return False
    return bool(re.fullmatch(r"[A-Z]\d[A-Z0-9]{3,}", compact) or re.fullmatch(r"[A-Z]\d{5,}", compact))
