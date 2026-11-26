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

from api_query.app import create_handler, _catalog_tree_brand, _raw_doc_scope_rows, _raw_doc_search
from retriever.local_retriever import _matches_filters


class SelectedVehicleScopeTest(unittest.TestCase):
    def test_explicit_vehicle_query_does_not_relax_to_another_brand(self):
        with tempfile.TemporaryDirectory() as folder:
            chunks = Path(folder) / "chunks.jsonl"
            chunks.write_text(json.dumps({
                "chunk_id": "other-vehicle", "chunk_type":"procedure", "text": "维修手册 诊断流程 车辆送入维修车间",
                "brand": "比亚迪", "model": "秦", "doc_type": "repair_manual",
                "source_file": "other-manual.pdf", "page_start": 1, "page_end": 1,
                "source_uri":"oss://test-fixture/other-manual.pdf", "document_id":"other-document",
                "source_priority": 3, "risk_level": "normal",
            }, ensure_ascii=False) + "\n", encoding="utf-8")
            with patch.dict(os.environ, {"RETRIEVAL_TRACE_PATH": str(Path(folder) / "trace.jsonl"), "TECHNICAL_CARD_DEMO_MODE": "1"}):
                server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(chunks))
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    def query(payload):
                        connection = HTTPConnection(*server.server_address)
                        connection.request("POST", "/query", json.dumps(payload, ensure_ascii=False).encode(), {"Content-Type": "application/json"})
                        response = connection.getresponse()
                        data = json.loads(response.read())
                        self.assertEqual(response.status, 200, data)
                        connection.close()
                        return data

                    question = "深蓝 SL03 维修手册"
                    self.assertTrue(query({"question": question})["evidence"])
                    filters = {"brand": "深蓝", "model": "SL03", "doc_type": "repair_manual"}
                    data = query({"question": question, "filters": filters, "auto_relax_filters": False})
                    self.assertEqual(data["filters"], filters)
                    self.assertIsNone(data["relaxed_from_filters"])
                    self.assertEqual(data["evidence"], [])
                    self.assertEqual(data["verification"]["status"], "insufficient_evidence")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)

    def test_original_scope_filters_before_keyword_ranking(self):
        detail = _catalog_tree_brand("brand.aion")
        series = next(s for s in detail["series"] if s["name_cn"] == "V")
        rows = [
            {"brand": "aion", "series": "aion-v", "doc_type": "repair_manual", "title": "制动液", "oss_key": "v.html"},
            {"brand": "aion", "series": "aion-y", "doc_type": "repair_manual", "title": "制动液", "oss_key": "y.html"},
            {"brand": "byd", "series": "tang", "doc_type": "repair_manual", "title": "制动液", "oss_key": "tang.html"},
            {"brand": "aion", "series": "aion-v", "doc_type": "wiring_diagram", "title": "制动液", "oss_key": "circuit.html"},
        ]
        scope = {"brand_id": "brand.aion", "series_id": series["series_id"], "doc_type": "repair_manual"}
        result = _raw_doc_search("制动液", rows=_raw_doc_scope_rows(rows, scope))
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["results"][0]["oss_key"], "v.html")
        self.assertEqual(_raw_doc_scope_rows(rows, {"brand_id": "brand.deepal"}), [])

    def test_original_scope_rejects_unrelated_or_incomplete_identity(self):
        with self.assertRaises(ValueError):
            _raw_doc_scope_rows([], {"series_id": "series.v"})
        with self.assertRaises(LookupError):
            _raw_doc_scope_rows([], {"brand_id": "brand.aion", "series_id": "series.does-not-belong"})

    def test_brand_qualified_short_series_does_not_match_other_ev_models(self):
        detail = _catalog_tree_brand("brand.aion")
        series = next(s for s in detail["series"] if s["name_cn"] == "V")
        model_scope = f'{detail["brand"]["name_en"]} {series["name_cn"]}'
        self.assertEqual(model_scope, "AION V")
        self.assertFalse(_matches_filters({"brand":"埃安", "model":"AION Y EV"}, {"brand":"埃安", "model":model_scope}))
        self.assertTrue(_matches_filters({"brand":"埃安", "model":"AION V EV"}, {"brand":"埃安", "model":model_scope}))


if __name__ == "__main__":
    unittest.main()
