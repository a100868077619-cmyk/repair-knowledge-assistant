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
        self.assertEqual(card["vehicle"]["status"], "ready")
        self.assertEqual(card["vehicle"]["series_name_cn"], "V")
        self.assertEqual(card["intent"]["status"], "ready")
        self.assertEqual(card["intent"]["doc_type_label"], "维修手册")
        self.assertEqual(card["evidence"]["status"], "missing")
        self.assertIn("这不代表该车型没有相关资料", card["evidence"]["message"])
        # originals are strictly scoped: BYD row must not leak in
        self.assertEqual(card["originals"]["status"], "ready")
        self.assertEqual(card["originals"]["total"], 1)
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
        self.assertEqual(card["card_status"], "ready")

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
        self.assertEqual(card["evidence"]["status"], "ready")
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
        self.assertEqual(card["card_status"], "missing")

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
            return _fake_pipeline_result([], payload.get("filters", {}))

        with patch.object(api_module, "_load_raw_docs_index", return_value=[]):
            card = _technical_card_payload(
                {"brand_id": "brand.aion", "intent_text": "保养"}, fake_pipeline
            )
        self.assertEqual(card["vehicle"]["status"], "conditional")
        self.assertEqual(card["vehicle"]["missing_fields"], ["series_id"])
        self.assertEqual(card["evidence"]["filters"], {"brand": "埃安"})
        self.assertEqual(card["card_status"], "conditional")


class TechnicalCardEndpointTest(unittest.TestCase):
    """HTTP-level proof: strict scope end to end, no cross-vehicle fill-in."""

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
            with patch.dict(os.environ, {"RETRIEVAL_TRACE_PATH": str(Path(folder) / "trace.jsonl")}), \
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
                        "/technical-card",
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

                    status, error_body = post("/technical-card", {"brand_id": "brand.unknown"})
                    self.assertEqual(status, 400)
                    self.assertIn("未知的品牌", error_body["error"])
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)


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


if __name__ == "__main__":
    unittest.main()
