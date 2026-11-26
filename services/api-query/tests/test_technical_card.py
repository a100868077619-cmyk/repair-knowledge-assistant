from __future__ import annotations

import json
import os
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages/retriever"))
sys.path.insert(0, str(ROOT / "services/api-query/src"))

import api_query.app as api_module
from api_query.app import create_handler, _catalog_tree_brand, _technical_card_payload


def _aion_v_series_id() -> str:
    detail = _catalog_tree_brand("brand.aion")
    return next(item["series_id"] for item in detail["series"] if item["name_cn"] == "V")


def _fake_pipeline_result(items, filters, status="insufficient_evidence"):
    return {
        "evidence": items,
        "verification": {"status": status, "confidence": 0.0 if not items else 0.9, "issues": []},
        "material_units": [],
        "filters": filters,
        "trace_id": "trace-fixture",
    }


RAW_ROWS = [
    {
        "oss_key": "raw/brand/aion/series/aion-v/year/2020/system/whole-vehicle/doc_type/repair_manual/保养操作/制动液.html",
        "brand": "aion",
        "series": "aion-v",
        "year": "2020",
        "system": "whole-vehicle",
        "doc_type": "repair_manual",
        "chapters": ["保养操作", "制动液.html"],
        "title": "制动液",
    },
    {
        "oss_key": "raw/brand/byd/series/tang/year/2021/system/whole-vehicle/doc_type/repair_manual/保养操作/制动液.html",
        "brand": "byd",
        "series": "tang",
        "year": "2021",
        "system": "whole-vehicle",
        "doc_type": "repair_manual",
        "chapters": ["保养操作", "制动液.html"],
        "title": "制动液",
    },
]


class TechnicalCardPayloadTest(unittest.TestCase):
    """Contract-level tests for the knowledge-side technical card assembly."""

    def test_vehicle_and_intent_required_before_query(self):
        captured = {}

        def fake_pipeline(payload):
            captured.update(payload)
            return _fake_pipeline_result([], payload.get("filters", {}))

        card = _technical_card_payload({}, fake_pipeline)
        self.assertEqual(card["schema_version"], "technical-card.knowledge.v1")
        self.assertEqual(card["card_status"], "conditional")
        self.assertEqual(card["vehicle"]["status"], "conditional")
        self.assertIn("brand_id", card["vehicle"]["missing_fields"])
        self.assertEqual(card["intent"]["status"], "conditional")
        self.assertEqual(card["evidence"]["status"], "conditional")
        self.assertEqual(card["evidence"]["items"], [])
        self.assertEqual(card["originals"]["status"], "conditional")
        self.assertEqual(captured, {})  # strict card refuses to search without scope

    def test_strict_query_never_relaxes_and_reports_missing_honestly(self):
        captured = {}

        def fake_pipeline(payload):
            captured.update(payload)
            return _fake_pipeline_result([], payload.get("filters", {}))

        with patch.object(api_module, "_load_raw_docs_index", return_value=list(RAW_ROWS)):
            card = _technical_card_payload(
                {
                    "brand_id": "brand.aion",
                    "series_id": _aion_v_series_id(),
                    "doc_type": "repair_manual",
                },
                fake_pipeline,
            )
        self.assertEqual(captured["auto_relax_filters"], False)
        self.assertEqual(captured["auto_override_filters"], False)
        self.assertEqual(captured["filters"]["brand"], "埃安")
        self.assertEqual(captured["filters"]["model"], "AION V")
        self.assertEqual(captured["filters"]["doc_type"], "repair_manual")
        self.assertEqual(card["vehicle"]["status"], "conditional")
        self.assertEqual(card["vehicle"]["series_name_cn"], "V")
        self.assertEqual(card["intent"]["status"], "ready")
        self.assertEqual(card["intent"]["doc_type_label"], "维修手册")
        self.assertEqual(card["evidence"]["status"], "missing")
        self.assertIn("这不代表该车型没有相关资料", card["evidence"]["message"])
        # originals are strictly scoped: BYD row must not leak in
        self.assertEqual(card["originals"]["status"], "ready")
        self.assertEqual(card["originals"]["total"], 1)
        self.assertEqual(card["originals"]["results"][0]["applicability"]["source_year"], "2020")
        self.assertFalse(card["originals"]["results"][0]["applicability"]["verified"])
        self.assertEqual(card["source_rights_review"]["status"], "not_recorded")
        self.assertTrue(all(item["series"] == "aion-v" for item in card["originals"]["results"]))
        self.assertEqual(card["card_status"], "partial")
        self.assertTrue(any("未经解析核验" in notice for notice in card["notices"]))

    def test_ready_card_passes_evidence_with_sources(self):
        items = [
            {
                "chunk_id": "chunk-1",
                "text": "制动液更换周期：每 2 年或 4 万公里。",
                "source_file": "aion-v-manual.pdf",
                "page_start": 12,
                "page_end": 12,
                "page_images": [{"page": 12, "url": "/page-images/x/page-0012.png", "label": "Page 12"}],
            }
        ]

        def fake_pipeline(payload):
            return _fake_pipeline_result(items, payload.get("filters", {}), status="verified")

        with patch.object(api_module, "_load_raw_docs_index", return_value=list(RAW_ROWS)):
            card = _technical_card_payload(
                {
                    "brand_id": "brand.aion",
                    "series_id": _aion_v_series_id(),
                    "doc_type": "repair_manual",
                    "intent_text": "制动液更换",
                },
                fake_pipeline,
            )
        self.assertEqual(card["evidence"]["status"], "ready")
        self.assertEqual(card["evidence"]["items"][0]["source_file"], "aion-v-manual.pdf")
        self.assertEqual(card["evidence"]["items"][0]["page_start"], 12)
        self.assertEqual(card["evidence"]["items"][0]["page_images"][0]["page"], 12)
        self.assertEqual(card["evidence"]["verification"]["status"], "verified")
        self.assertEqual(card["evidence"]["trace_id"], "trace-fixture")
        self.assertEqual(card["card_status"], "partial")

    def test_unverified_evidence_gets_explicit_notice(self):
        def fake_pipeline(payload):
            return _fake_pipeline_result(
                [{"chunk_id": "chunk-2", "text": "力矩…", "source_file": "m.pdf", "page_start": 3}],
                payload.get("filters", {}),
                status="needs_review",
            )

        with patch.object(api_module, "_load_raw_docs_index", return_value=[]):
            card = _technical_card_payload(
                {
                    "brand_id": "brand.aion",
                    "series_id": _aion_v_series_id(),
                    "intent_text": "大灯调整",
                },
                fake_pipeline,
            )
        self.assertEqual(card["evidence"]["status"], "conditional")
        self.assertEqual(card["card_status"], "conditional")
        self.assertEqual(len(card["evidence"]["items"]), 1)
        self.assertIn("尚未通过核验", card["evidence"]["message"])
        self.assertTrue(any("needs_review" in notice for notice in card["notices"]))
        self.assertTrue(any("不使用模型补齐" in notice for notice in card["notices"]))

    def test_restricted_originals_when_cache_and_oss_tool_unavailable(self):
        def fake_pipeline(payload):
            return _fake_pipeline_result([], payload.get("filters", {}))

        with tempfile.TemporaryDirectory() as folder:
            with patch.object(api_module, "_load_raw_docs_index", return_value=list(RAW_ROWS)), \
                    patch.object(api_module, "RAW_DOCS_CACHE_DIR", Path(folder)), \
                    patch.object(api_module, "_aliyun_cli_path", return_value="/nonexistent/aliyun"):
                card = _technical_card_payload(
                    {
                        "brand_id": "brand.aion",
                        "series_id": _aion_v_series_id(),
                        "doc_type": "repair_manual",
                    },
                    fake_pipeline,
                )
        self.assertEqual(card["originals"]["status"], "restricted")
        self.assertIn("暂无法读取", card["originals"]["message"])
        self.assertEqual(card["originals"]["results"][0]["open_state"], "unavailable")
        self.assertEqual(card["card_status"], "restricted")

    def test_unconfirmed_vehicle_configuration_is_conditional_but_still_strictly_retrievable(self):
        detail = _catalog_tree_brand("brand.aion")
        series_id = _aion_v_series_id()
        next(item for item in detail["series"] if item["series_id"] == series_id)["year_range"] = [2020, 2024]
        captured = {}

        def fake_pipeline(payload):
            captured.update(payload)
            return _fake_pipeline_result(
                [{"chunk_id": "verified-1", "text": "原文", "source_file": "manual.pdf", "page_start": 8}],
                payload["filters"], status="verified",
            )

        with patch.object(api_module, "_catalog_tree_brand", return_value=detail), \
                patch.object(api_module, "_load_raw_docs_index", return_value=[]):
            card = _technical_card_payload(
                {"brand_id": "brand.aion", "series_id": series_id, "doc_type": "repair_manual"},
                fake_pipeline,
            )
        self.assertEqual(card["vehicle"]["status"], "conditional")
        self.assertTrue(card["vehicle"]["pending_confirmations"])
        self.assertEqual(captured["filters"]["model"], "AION V")
        self.assertEqual(captured["auto_relax_filters"], False)
        self.assertEqual(card["evidence"]["status"], "ready")
        self.assertEqual(card["card_status"], "partial")

    def test_missing_catalog_configuration_and_source_rights_remain_unverified(self):
        item = {
            "chunk_id": "year-tagged",
            "text": "原文证据",
            "source_file": "aion-v-2020.pdf",
            "year": "2020",
            "page_start": 4,
        }

        def fake_pipeline(payload):
            return _fake_pipeline_result([item], payload.get("filters", {}), status="verified")

        with patch.object(api_module, "_load_raw_docs_index", return_value=[]):
            card = _technical_card_payload(
                {
                    "brand_id": "brand.aion",
                    "series_id": _aion_v_series_id(),
                    "doc_type": "repair_manual",
                },
                fake_pipeline,
            )

        self.assertEqual(card["vehicle"]["status"], "conditional")
        self.assertTrue(any("未记录年款范围" in item for item in card["vehicle"]["pending_confirmations"]))
        self.assertTrue(any("未记录动力类型" in item for item in card["vehicle"]["pending_confirmations"]))
        self.assertTrue(any("未记录发动机" in item for item in card["vehicle"]["pending_confirmations"]))
        self.assertEqual(card["applicability"]["status"], "conditional")
        self.assertFalse(card["applicability"]["verified"])
        self.assertIn("year_range", card["applicability"]["directory_missing_fields"])
        self.assertIn("VIN", card["applicability"]["message"])
        self.assertEqual(card["evidence"]["items"][0]["applicability"]["source_year"], "2020")
        self.assertFalse(card["evidence"]["items"][0]["applicability"]["verified"])
        self.assertEqual(card["source_rights_review"]["status"], "not_recorded")
        self.assertIn("未提供可核验的许可/授权依据", card["source_rights_review"]["message"])
        self.assertEqual(card["card_status"], "partial")

    def test_card_cannot_be_fully_ready_without_real_vehicle_applicability(self):
        detail = _catalog_tree_brand("brand.aion")
        series_id = _aion_v_series_id()
        series = next(item for item in detail["series"] if item["series_id"] == series_id)
        series["year_range"] = ["2020", "2020"]
        series["fuel_types"] = ["BEV"]
        series["engines"] = ["electric motor"]
        series["variant_count"] = 1

        def fake_pipeline(payload):
            return _fake_pipeline_result(
                [{"chunk_id": "verified", "text": "核验过的证据", "source_file": "manual.pdf", "year": "2020"}],
                payload.get("filters", {}),
                status="verified",
            )

        with patch.object(api_module, "_catalog_tree_brand", return_value=detail), \
                patch.object(api_module, "_load_raw_docs_index", return_value=[]):
            card = _technical_card_payload(
                {
                    "brand_id": "brand.aion",
                    "series_id": series_id,
                    "doc_type": "repair_manual",
                    "intent_text": "制动液",
                },
                fake_pipeline,
            )

        self.assertEqual(card["vehicle"]["status"], "ready")
        self.assertEqual(card["evidence"]["status"], "ready")
        self.assertEqual(card["applicability"]["status"], "conditional")
        self.assertFalse(card["applicability"]["verified"])
        self.assertEqual(card["card_status"], "partial")

    def test_retrieval_failure_is_error_not_missing(self):
        def broken_pipeline(payload):
            raise RuntimeError("index corrupted")

        with patch.object(api_module, "_load_raw_docs_index", return_value=[]):
            card = _technical_card_payload(
                {
                    "brand_id": "brand.aion",
                    "series_id": _aion_v_series_id(),
                    "doc_type": "repair_manual",
                },
                broken_pipeline,
            )
        self.assertEqual(card["evidence"]["status"], "error")
        self.assertIn("证据检索失败", card["evidence"]["message"])
        self.assertEqual(card["card_status"], "error")

    def test_original_index_failure_keeps_available_cited_evidence(self):
        item = {
            "chunk_id": "chunk-source",
            "text": "手册原文",
            "source_uri": "oss://fixture/manual.pdf",
            "source_file": "manual.pdf",
            "page_start": 12,
            "page_end": 13,
            "page_images": [{"page": 12, "url": "/page-images/fixture/12.png"}],
        }

        def fake_pipeline(payload):
            return _fake_pipeline_result([item], payload["filters"], status="verified")

        with patch.object(api_module, "_load_raw_docs_index", side_effect=api_module.RawDocsIndexError("index unavailable")):
            card = _technical_card_payload(
                {"brand_id": "brand.aion", "series_id": _aion_v_series_id(), "doc_type": "repair_manual"},
                fake_pipeline,
            )
        self.assertEqual(card["originals"]["status"], "error")
        self.assertIn("原件索引读取失败", card["originals"]["message"])
        self.assertEqual(card["evidence"]["status"], "ready")
        self.assertEqual(len(card["evidence"]["items"]), 1)
        preserved = card["evidence"]["items"][0]
        self.assertEqual({key: preserved[key] for key in item}, item)
        self.assertEqual(preserved["applicability"]["status"], "conditional")
        self.assertFalse(preserved["applicability"]["verified"])
        self.assertEqual(card["card_status"], "partial")

    def test_invalid_scope_inputs_are_rejected(self):
        def fake_pipeline(payload):
            return _fake_pipeline_result([], payload.get("filters", {}))

        with self.assertRaises(ValueError):
            _technical_card_payload({"brand_id": "brand.unknown"}, fake_pipeline)
        with self.assertRaises(ValueError):
            _technical_card_payload(
                {"brand_id": "brand.aion", "series_id": "series.does-not-belong"}, fake_pipeline
            )
        with self.assertRaises(ValueError):
            _technical_card_payload(
                {"brand_id": "brand.aion", "series_id": _aion_v_series_id(), "doc_type": "not_a_type"},
                fake_pipeline,
            )

    def test_brand_only_scope_is_conditional(self):
        def fake_pipeline(payload):
            self.fail("brand-only scope must not invoke evidence retrieval")

        with patch.object(api_module, "_load_raw_docs_index", side_effect=AssertionError("must not read originals")):
            card = _technical_card_payload(
                {"brand_id": "brand.aion", "intent_text": "保养"}, fake_pipeline
            )
        self.assertEqual(card["vehicle"]["status"], "conditional")
        self.assertEqual(card["vehicle"]["missing_fields"], ["series_id"])
        self.assertEqual(card["evidence"]["filters"], {"brand": "埃安"})
        self.assertEqual(card["evidence"]["status"], "conditional")
        self.assertEqual(card["originals"]["status"], "conditional")
        self.assertEqual(card["card_status"], "conditional")


class TechnicalCardEndpointTest(unittest.TestCase):
    """HTTP-level proof: strict scope end to end, no cross-vehicle fill-in."""

    def test_index_faults_are_server_errors_and_recovery_needs_no_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            chunks = Path(folder) / "chunks.jsonl"
            chunks.write_text("", encoding="utf-8")
            index = Path(folder) / "index.jsonl"
            with patch.object(api_module, "RAW_DOCS_INDEX_PATH", index), \
                    patch.object(api_module, "_RAW_DOCS_INDEX_CACHE", {"state": None, "rows": []}), \
                    patch.object(api_module, "_raw_doc_open_state", return_value="cached"), \
                    patch.dict(os.environ, {"RETRIEVAL_TRACE_PATH": str(Path(folder) / "trace.jsonl"), "TECHNICAL_CARD_DEMO_MODE": "1"}):
                server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(chunks))
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    scope = {"brand_id": "brand.aion", "series_id": _aion_v_series_id(), "doc_type": "repair_manual"}

                    def request(method, path, payload=None):
                        connection = HTTPConnection(*server.server_address, timeout=10)
                        try:
                            body = None if payload is None else json.dumps(payload).encode()
                            connection.request(method, path, body, {"Content-Type": "application/json"})
                            response = connection.getresponse()
                            return response.status, json.loads(response.read())
                        finally:
                            connection.close()

                    search_path = "/raw-docs/search?" + urlencode({**scope, "q": "制动液"})
                    # Missing, malformed JSON and structurally invalid data are
                    # server faults; a valid empty index is an honest no-match.
                    cases = (
                        (None, 500, "error"),
                        ("broken-json\n", 500, "error"),
                        ("{}\n", 500, "error"),
                        ("", 200, "missing"),
                        ("".join(json.dumps(row) + "\n" for row in RAW_ROWS), 200, "ready"),
                    )
                    for contents, search_status, original_status in cases:
                        with self.subTest(contents=contents):
                            if contents is not None:
                                index.write_text(contents, encoding="utf-8")
                            status, result = request("GET", search_path)
                            self.assertEqual(status, search_status, result)
                            if status == 500:
                                self.assertIn("error", result)
                            else:
                                self.assertEqual(result["total"], 1 if original_status == "ready" else 0)
                            status, card = request("POST", "/technical-card/demo", scope)
                            self.assertEqual(status, 200, card)
                            self.assertEqual(card["originals"]["status"], original_status)
                            self.assertEqual(card["evidence"]["status"], "missing")
                            if original_status == "error":
                                self.assertEqual(card["card_status"], "error")
                                self.assertIn("原件索引读取失败", card["originals"]["message"])
                            elif original_status == "missing":
                                self.assertEqual(card["card_status"], "missing")
                            else:
                                self.assertEqual(card["card_status"], "partial")
                                self.assertEqual(card["originals"]["total"], 1)
                                self.assertEqual(card["originals"]["results"][0]["series"], "aion-v")
                    status, _ = request("GET", "/raw-docs/search?q=x&brand_id=brand.unknown")
                    self.assertEqual(status, 400)  # bad user scope remains a client error
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)

    def test_endpoint_strict_scope_and_error_mapping(self):
        with tempfile.TemporaryDirectory() as folder:
            chunks = Path(folder) / "chunks.jsonl"
            chunks.write_text(
                json.dumps(
                    {
                        "chunk_id": "other-vehicle",
                        "chunk_type": "procedure",
                        "text": "维修手册 诊断流程 车辆送入维修车间",
                        "brand": "比亚迪",
                        "model": "秦",
                        "doc_type": "repair_manual",
                        "source_file": "other-manual.pdf",
                        "page_start": 1,
                        "page_end": 1,
                        "source_uri": "oss://test-fixture/other-manual.pdf",
                        "document_id": "other-document",
                        "source_priority": 3,
                        "risk_level": "normal",
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"RETRIEVAL_TRACE_PATH": str(Path(folder) / "trace.jsonl"), "TECHNICAL_CARD_DEMO_MODE": "1"}), \
                    patch.object(api_module, "_load_raw_docs_index", return_value=list(RAW_ROWS)):
                server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(chunks))
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    def post(path, payload):
                        connection = HTTPConnection(*server.server_address)
                        connection.request(
                            "POST",
                            path,
                            json.dumps(payload, ensure_ascii=False).encode(),
                            {"Content-Type": "application/json"},
                        )
                        response = connection.getresponse()
                        data = json.loads(response.read())
                        connection.close()
                        return response.status, data

                    status, card = post(
                        "/technical-card/demo",
                        {
                            "brand_id": "brand.aion",
                            "series_id": _aion_v_series_id(),
                            "doc_type": "repair_manual",
                        },
                    )
                    self.assertEqual(status, 200, card)
                    self.assertEqual(card["evidence"]["status"], "missing")
                    self.assertEqual(card["evidence"]["items"], [])
                    # BYD chunk must not leak into an AION V card
                    self.assertEqual(card["originals"]["results"][0]["series"], "aion-v")
                    self.assertEqual(card["card_status"], "partial")

                    status, error_body = post("/technical-card/demo", {"brand_id": "brand.unknown"})
                    self.assertEqual(status, 400)
                    self.assertIn("未知的品牌", error_body["error"])
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)


    def test_demo_route_requires_explicit_enable_and_marks_response(self):
        chunks = ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl"
        with patch.dict(os.environ, {"TECHNICAL_CARD_DEMO_MODE": ""}):
            server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(chunks))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def post_demo():
                    connection = HTTPConnection(*server.server_address, timeout=5)
                    connection.request("POST", "/technical-card/demo", b"{}", {"Content-Type": "application/json"})
                    response = connection.getresponse()
                    result = json.loads(response.read())
                    connection.close()
                    return response.status, result

                status, body = post_demo()
                self.assertEqual(status, 503)
                self.assertEqual(body["error"], "technical_card_demo_mode_disabled")
                with patch.dict(os.environ, {"TECHNICAL_CARD_DEMO_MODE": "1"}):
                    status, body = post_demo()
                self.assertEqual(status, 200, body)
                self.assertTrue(body["demo_mode"])
                self.assertIn("未接入中台逐来源权利授权", body["notices"][0])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_demo_request_requires_loopback_client_and_server(self):
        allowed = api_module._technical_card_demo_request_allowed
        self.assertTrue(allowed("127.0.0.1", "127.0.0.1"))
        self.assertTrue(allowed("::1", "::1"))
        self.assertFalse(allowed("203.0.113.7", "127.0.0.1"))
        self.assertFalse(allowed("127.0.0.1", "0.0.0.0"))
        self.assertFalse(allowed("not-an-ip", "127.0.0.1"))


    def test_source_content_routes_fail_closed_without_local_demo_mode(self):
        chunks = ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl"
        with patch.dict(os.environ, {"TECHNICAL_CARD_DEMO_MODE": ""}):
            server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(chunks))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def request(method, path, payload=None):
                    connection = HTTPConnection(*server.server_address, timeout=5)
                    headers = {"Content-Type": "application/json"} if payload is not None else {}
                    body = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
                    connection.request(method, path, body, headers)
                    response = connection.getresponse()
                    result = json.loads(response.read())
                    connection.close()
                    return response.status, result

                cases = [
                    ("GET", "/raw-docs/open?key=demo&base=demo", None),
                    ("GET", "/raw-docs/asset?key=demo&base=demo", None),
                    ("GET", "/chunks/not-a-real-chunk", None),
                    ("GET", "/manual-open/not-a-real-manual.pdf", None),
                    ("GET", "/page-images/demo/page-0001.png", None),
                    ("POST", "/query", {"question": "P0171"}),
                    ("POST", "/mini/query", {"question": "P0171"}),
                ]
                for method, path, payload in cases:
                    with self.subTest(method=method, path=path):
                        status, body = request(method, path, payload)
                        self.assertEqual(status, 503, body)
                        self.assertEqual(body["error"], "technical_card_demo_mode_disabled")
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


class TechnicalCardIntentMappingTest(unittest.TestCase):
    """intent_text → repair-system / DTC strict mapping (single hit only)."""

    def _card_with_intent(self, intent_text, captured):
        def fake_pipeline(payload):
            captured.update(payload)
            return _fake_pipeline_result([], payload.get("filters", {}))

        patched = patch.object(api_module, "_load_raw_docs_index", return_value=[])
        with patched:
            card = _technical_card_payload(
                {
                    "brand_id": "brand.aion",
                    "series_id": _aion_v_series_id(),
                    "intent_text": intent_text,
                },
                fake_pipeline,
            )
        return card

    def test_single_system_maps_to_strict_filter(self):
        captured = {}
        card = self._card_with_intent("制动液更换", captured)
        self.assertEqual(captured["filters"].get("system"), "制动系统")
        self.assertEqual(card["intent"]["resolved_system"]["system_name_cn"], "制动系统")
        self.assertIn("已映射维修系统：制动系统", card["intent"]["message"])
        self.assertTrue(any("词表推断" in notice for notice in card["notices"]))
        self.assertEqual(card["evidence"]["status"], "missing")
        self.assertIn("维修系统/故障码限定", card["evidence"]["message"])

    def test_ambiguous_systems_stay_suggestions(self):
        captured = {}
        card = self._card_with_intent("制动 转向", captured)
        self.assertNotIn("system", captured["filters"])
        self.assertIsNone(card["intent"]["resolved_system"])
        self.assertEqual(len(card["intent"]["system_candidates"]), 2)
        self.assertIn("未自动限定", card["intent"]["message"])

    def test_single_dtc_applied_and_multiple_dtc_not(self):
        captured = {}
        card = self._card_with_intent("B1FCD17", captured)
        self.assertEqual(captured["filters"].get("dtc"), "B1FCD17")
        self.assertEqual(card["intent"]["dtc_codes"], ["B1FCD17"])

        captured_multi = {}
        card_multi = self._card_with_intent("C113486 B1FCD17", captured_multi)
        self.assertNotIn("dtc", captured_multi["filters"])
        self.assertEqual(card_multi["intent"]["dtc_codes"], ["B1FCD17", "C113486"])
        self.assertIn("未自动限定", card_multi["intent"]["message"])

    def test_plain_intent_keeps_vehicle_scope_only(self):
        captured = {}
        card = self._card_with_intent("识别信息", captured)
        self.assertEqual(set(captured["filters"]), {"brand", "model"})
        self.assertIsNone(card["intent"]["resolved_system"])
        self.assertEqual(card["intent"]["dtc_codes"], [])
        self.assertFalse(any("词表推断" in notice for notice in card["notices"]))


class TechnicalCardRightsSplitTest(unittest.TestCase):
    def _payload(self):
        return {
            "brand_id": "brand.aion",
            "series_id": _aion_v_series_id(),
            "doc_type": "repair_manual",
            "intent_text": "制动液",
            "top_k": 3,
        }

    def _registry(self):
        payload = self._payload()
        vehicle = api_module._technical_card_vehicle_section(
            payload["brand_id"], payload["series_id"], []
        )
        model_scope = api_module._technical_card_series_model_scope(
            vehicle.get("brand_name_en") or "",
            vehicle.get("brand_name_cn") or "",
            vehicle.get("series_name_cn") or "",
        )
        return {
            "records": [
                {
                    "document_id": "doc-aion-v-manual",
                    "title": "AION V service manual",
                    "brand": vehicle["brand_name_cn"],
                    "model": model_scope,
                    "year": "2022",
                    "system": "brakes",
                    "doc_type": "repair_manual",
                    "version": "v1",
                    "review_status": "manual_verified",
                    "source_uri": "oss://private-bucket/aion-v/manual.pdf",
                    "canonical_source_uri": "oss://private-bucket/aion-v/manual.pdf",
                    "original_source_uri": "oss://private-bucket/aion-v/original.pdf",
                    "created_at": "2026-01-01T00:00:00Z",
                },
                {
                    "document_id": "doc-aion-v-wiring",
                    "title": "AION V wiring diagram",
                    "brand": vehicle["brand_name_cn"],
                    "model": model_scope,
                    "year": "2022",
                    "system": "electrical",
                    "doc_type": "wiring_diagram",
                    "version": "v1",
                    "review_status": "manual_verified",
                    "source_uri": "oss://private-bucket/aion-v/wiring.pdf",
                    "canonical_source_uri": "oss://private-bucket/aion-v/wiring.pdf",
                    "created_at": "2026-01-02T00:00:00Z",
                },
                {
                    "document_id": "doc-byd-other",
                    "title": "Other vehicle manual",
                    "brand": "比亚迪",
                    "model": "秦",
                    "year": "2020",
                    "system": "engine",
                    "doc_type": "repair_manual",
                    "version": "v1",
                    "review_status": "manual_verified",
                    "source_uri": "oss://private-bucket/byd/manual.pdf",
                },
            ]
        }

    def test_source_candidates_are_complete_metadata_only_and_vehicle_scoped(self):
        payload = self._payload()
        selection = api_module._technical_card_source_candidates(payload, self._registry())

        self.assertTrue(selection["complete"])
        self.assertEqual(selection["candidate_count"], 1)
        self.assertEqual(
            [item["document_id"] for item in selection["candidates"]],
            ["doc-aion-v-manual"],
        )
        self.assertNotIn("source_uri", selection["candidates"][0])
        self.assertNotIn("manual_link", selection["candidates"][0])
        self.assertNotIn("text", selection["candidates"][0])
        self.assertEqual(len(selection["candidate_revision"]), 64)
        self.assertEqual(len(selection["query_fingerprint"]), 64)

    def test_matching_registry_row_without_document_id_fails_closed(self):
        payload = self._payload()
        registry = self._registry()
        registry["records"][0].pop("document_id")
        with self.assertRaises(api_module.TechnicalCardSourceSelectionIncomplete):
            api_module._technical_card_source_candidates(payload, registry)

    def test_authorized_content_requires_current_candidate_revision_and_allowlist(self):
        payload = self._payload()
        registry = self._registry()
        selection = api_module._technical_card_source_candidates(payload, registry)
        request = {
            **payload,
            "candidate_revision": selection["candidate_revision"],
            "query_fingerprint": selection["query_fingerprint"],
            "allowed_document_ids": ["doc-aion-v-wiring"],
        }
        with self.assertRaises(PermissionError):
            api_module._technical_card_authorized_content_payload(
                request, lambda _: {}, registry
            )

        request["allowed_document_ids"] = ["doc-aion-v-manual"]
        request["candidate_revision"] = "0" * 64
        with self.assertRaises(api_module.StaleTechnicalCardSourceSelection):
            api_module._technical_card_authorized_content_payload(
                request, lambda _: {}, registry
            )

    def test_authorized_content_filters_and_sanitizes_returned_sources(self):
        payload = self._payload()
        registry = self._registry()
        selection = api_module._technical_card_source_candidates(payload, registry)
        request = {
            **payload,
            "candidate_revision": selection["candidate_revision"],
            "query_fingerprint": selection["query_fingerprint"],
            "allowed_document_ids": ["doc-aion-v-manual"],
        }
        captured = {}

        def fake_pipeline(query_payload):
            captured.update(query_payload)
            return {
                "evidence": [
                    {
                        "document_id": "doc-aion-v-manual",
                        "document": {
                            "document_id": "doc-aion-v-manual",
                            "title": "AION V service manual",
                            "source_uri": "oss://private-bucket/aion-v/manual.pdf",
                            "manual_link": "oss://private-bucket/aion-v/manual.pdf",
                        },
                        "source_uri": "oss://private-bucket/aion-v/manual.pdf",
                        "text": "Authorized evidence excerpt",
                        "page_start": 12,
                        "page_end": 12,
                    }
                ],
                "verification": {"status": "insufficient_evidence", "confidence": 0.5, "issues": []},
                "material_units": [{"document_id": "other-doc", "text": "must not escape"}],
                "filters": query_payload.get("filters") or {},
                "trace_id": "trace-test",
            }

        card = api_module._technical_card_authorized_content_payload(
            request, fake_pipeline, registry
        )

        self.assertEqual(captured["allowed_document_ids"], ["doc-aion-v-manual"])
        self.assertTrue(captured["auto_relax_filters"] is False)
        self.assertNotIn("material_units", card["evidence"])
        self.assertEqual(card["originals"]["results"], [])
        self.assertEqual(card["source_rights_review"]["status"], "upstream_authorization_asserted")
        item = card["evidence"]["items"][0]
        self.assertEqual(item["source_ref"]["document_id"], "doc-aion-v-manual")
        self.assertNotIn("source_uri", item)
        self.assertNotIn("manual_link", item["document"])
        self.assertNotIn("source_uri", item["document"])
        self.assertNotIn("oss_key", card)

    def test_internal_endpoint_auth_fails_closed_without_or_with_wrong_token(self):
        with patch.dict(os.environ, {"TECHNICAL_CARD_INTERNAL_TOKEN": ""}):
            error = api_module._technical_card_internal_auth_error("Bearer anything")
            self.assertEqual(error[0], api_module.HTTPStatus.SERVICE_UNAVAILABLE)

        with patch.dict(os.environ, {"TECHNICAL_CARD_INTERNAL_TOKEN": "test-internal-token"}):
            self.assertEqual(
                api_module._technical_card_internal_auth_error("Bearer wrong-token")[0],
                api_module.HTTPStatus.UNAUTHORIZED,
            )
            self.assertIsNone(
                api_module._technical_card_internal_auth_error("Bearer test-internal-token")
            )


    def test_normal_technical_card_route_delegates_to_authorized_content_gate(self):
        chunks = ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl"
        with patch.dict(os.environ, {"TECHNICAL_CARD_INTERNAL_TOKEN": "test-internal-token"}):
            server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(chunks))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def post():
                    connection = HTTPConnection(*server.server_address, timeout=5)
                    connection.request(
                        "POST", "/technical-card", b"{}",
                        {"Content-Type": "application/json", "Authorization": "Bearer test-internal-token"},
                    )
                    response = connection.getresponse()
                    body = json.loads(response.read())
                    connection.close()
                    return response.status, body

                with patch.object(
                    api_module, "_technical_card_authorized_content_payload",
                    side_effect=api_module.StaleTechnicalCardSourceSelection(),
                ):
                    status, body = post()
                self.assertEqual(status, 409, body)
                self.assertEqual(body["error"], "technical_card_candidate_revision_stale")

                with patch.object(
                    api_module, "_technical_card_authorized_content_payload",
                    side_effect=api_module.TechnicalCardSourceSelectionIncomplete(),
                ):
                    status, body = post()
                self.assertEqual(status, 503, body)
                self.assertEqual(body["error"], "technical_card_source_selection_incomplete")
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_http_source_split_routes_require_internal_token(self):
        chunks = ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl"
        with patch.dict(os.environ, {"TECHNICAL_CARD_INTERNAL_TOKEN": ""}):
            server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(chunks))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for path in (
                    "/technical-card/source-candidates",
                    "/technical-card/authorized-content",
                    "/technical-card",
                ):
                    connection = HTTPConnection(*server.server_address)
                    connection.request(
                        "POST",
                        path,
                        json.dumps({}).encode("utf-8"),
                        {"Content-Type": "application/json"},
                    )
                    response = connection.getresponse()
                    body = json.loads(response.read())
                    connection.close()
                    self.assertEqual(response.status, 503)
                    self.assertEqual(
                        body["error"], "technical_card_internal_auth_unconfigured"
                    )

                with patch.dict(os.environ, {"TECHNICAL_CARD_INTERNAL_TOKEN": "expected-token"}):
                    connection = HTTPConnection(*server.server_address)
                    connection.request(
                        "POST",
                        "/technical-card/source-candidates",
                        json.dumps({}).encode("utf-8"),
                        {
                            "Content-Type": "application/json",
                            "Authorization": "Bearer wrong-token",
                        },
                    )
                    response = connection.getresponse()
                    body = json.loads(response.read())
                    connection.close()
                    self.assertEqual(response.status, 401)
                    self.assertEqual(
                        body["error"], "technical_card_internal_unauthorized"
                    )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


    def test_empty_allowlist_never_invokes_content_query(self):
        payload = self._payload()
        registry = self._registry()
        selection = api_module._technical_card_source_candidates(payload, registry)
        request = {
            **payload,
            "candidate_revision": selection["candidate_revision"],
            "query_fingerprint": selection["query_fingerprint"],
            "allowed_document_ids": [],
        }

        def forbidden_query(_query_payload):
            raise AssertionError("content retrieval must not run with an empty allowlist")

        card = api_module._technical_card_authorized_content_payload(
            request, forbidden_query, registry
        )

        self.assertEqual(card["card_status"], "restricted")
        self.assertEqual(card["evidence"]["items"], [])
        self.assertEqual(card["source_rights_review"]["status"], "no_authorized_sources")
        self.assertEqual(card["originals"]["results"], [])
        self.assertNotIn("material_units", card["evidence"])

    def test_no_registered_candidates_is_missing_not_rights_denied(self):
        payload = self._payload()
        registry = {"records": [{
            "document_id": "doc-other",
            "title": "Other vehicle manual",
            "brand": "比亚迪",
            "model": "秦",
            "doc_type": "repair_manual",
            "source_uri": "oss://private-bucket/other.pdf",
        }]}
        selection = api_module._technical_card_source_candidates(payload, registry)
        request = {
            **payload,
            "candidate_revision": selection["candidate_revision"],
            "query_fingerprint": selection["query_fingerprint"],
            "allowed_document_ids": [],
        }

        card = api_module._technical_card_authorized_content_payload(
            request,
            lambda _query_payload: (_ for _ in ()).throw(
                AssertionError("content retrieval must not run without candidates")
            ),
            registry,
        )

        self.assertEqual(selection["candidate_count"], 0)
        self.assertEqual(card["card_status"], "missing")
        self.assertEqual(card["source_rights_review"]["status"], "no_registered_candidates")
        self.assertEqual(card["originals"]["status"], "missing")
        self.assertEqual(card["originals"]["results"], [])


if __name__ == "__main__":
    unittest.main()
