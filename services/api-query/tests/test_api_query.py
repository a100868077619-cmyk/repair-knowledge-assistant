from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query import create_handler
from api_query.app import (
    DEFAULT_UPLOAD_TIMEOUT_SECONDS,
    _attach_document_registry,
    _aliyun_cli_path,
    _build_upload_object_key,
    _clean_upload_metadata,
    _document_id_from_object_key,
    _load_material_mapping_index,
    _load_document_registry,
    _load_retriever_with_registry,
    _metadata_from_source_uri,
    _pdf_page_preview_block_reason,
    _page_image_cache_key,
    _page_images_for_evidence,
    _enrich_task_detail,
    _material_mappings_path_for_chunks,
    _match_vehicle_catalog,
    _merge_filters_with_suggested,
    _relaxed_filters_for_empty_results,
    _catalog_path_from_oss_or_local,
    _parse_multipart_upload,
    _run_upload,
    _suggest_filters_from_query_intent,
    _upsert_upload_registry_record,
    _vehicle_catalog_summary,
    _upload_timeout_seconds,
)
from retriever import LocalRetriever


CHUNKS_PATH = ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl"
EXPECTED_CHUNK_COUNT = len(LocalRetriever.from_jsonl(CHUNKS_PATH).chunks)


class ApiQueryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.trace_dir = tempfile.TemporaryDirectory()
        cls.old_trace_path = os.environ.get("RETRIEVAL_TRACE_PATH")
        os.environ["RETRIEVAL_TRACE_PATH"] = str(Path(cls.trace_dir.name) / "retrieval_traces.jsonl")
        handler = create_handler(CHUNKS_PATH)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.host, cls.port = cls.server.server_address
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        if cls.old_trace_path is None:
            os.environ.pop("RETRIEVAL_TRACE_PATH", None)
        else:
            os.environ["RETRIEVAL_TRACE_PATH"] = cls.old_trace_path
        cls.trace_dir.cleanup()

    def test_health(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/health")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["chunk_count"], EXPECTED_CHUNK_COUNT)

    def test_catalog_path_falls_back_to_local_when_oss_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            fallback = Path(temp_dir) / "fallback.json"
            fallback.write_text('{"ok":true}', encoding="utf-8")
            with patch("api_query.app.subprocess.run", side_effect=OSError("aliyun not found")):
                path = _catalog_path_from_oss_or_local("vehicle_catalog.cn.nev.seed.json", fallback)
        self.assertEqual(path, fallback)

    def test_aliyun_cli_path_prefers_real_local_binary(self) -> None:
        local_cli = Path.home() / ".local" / "bin" / "aliyun"
        with patch.dict(os.environ, {"PATH": ""}, clear=False), patch(
            "api_query.app.shutil.which", return_value=None
        ):
            resolved = _aliyun_cli_path()

        if local_cli.is_file():
            self.assertEqual(resolved, str(local_cli))
        else:
            self.assertIn(resolved, ("aliyun", "/mnt/c/aliyun-cli/aliyun.exe"))

    def test_query_returns_evidence(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        body = json.dumps(
            {
                "question": "2020 BMW B48 oil capacity",
                "filters": {"brand": "BMW", "year": "2020", "engine": "B48"},
                "top_k": 1,
            }
        )
        conn.request("POST", "/query", body=body, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["answer_mode"], "evidence_only")
        self.assertEqual(payload["evidence"][0]["chunk_type"], "fluid_spec")
        self.assertIn("5.25 L", payload["evidence"][0]["text"])

    def test_query_response_includes_query_intent(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        body = json.dumps(
            {
                "question": "2018年比亚迪秦防盗系统ECU端子图",
                "top_k": 1,
            }
        )
        conn.request("POST", "/query", body=body, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["query_intent"]["vehicle_intent"]["best"]["brand_name_cn"], "比亚迪")
        self.assertEqual(payload["query_intent"]["vehicle_intent"]["best"]["series_name_cn"], "秦")
        self.assertEqual(payload["query_intent"]["repair_intent"]["system"]["system_id"], "anti_theft")
        self.assertEqual(
            payload["query_intent"]["repair_intent"]["material_unit_type"],
            "ecu_terminal_reference",
        )
        self.assertEqual(payload["filters"], {})
        self.assertEqual(payload["suggested_filters"]["brand"], "比亚迪")
        self.assertEqual(payload["suggested_filters"]["model"], "秦")
        self.assertEqual(payload["suggested_filters"]["system"], "anti_theft")

    def test_suggest_filters_from_query_intent_does_not_fabricate_vehicle(self) -> None:
        suggestions = _suggest_filters_from_query_intent(
            {
                "vehicle_intent": {"matched": False, "best": None},
                "repair_intent": {
                    "system": {"system_id": "window_control"},
                    "material_unit_type": "diagnostic_procedure",
                },
            }
        )

        self.assertEqual(suggestions, {"system": "window_control"})

    def test_merge_filters_with_suggested_overrides_conflicting_system(self) -> None:
        merged = _merge_filters_with_suggested(
            {"brand": "比亚迪", "model": "秦", "system": "epb"},
            {"brand": "比亚迪", "model": "秦", "system": "multimedia"},
            None,
        )
        self.assertEqual(merged["system"], "multimedia")
        merged_no_system = _merge_filters_with_suggested(
            {"brand": "BMW", "model": "X5"},
            {"system": "anti_theft"},
            None,
        )
        self.assertNotIn("system", merged_no_system)

    def test_merge_filters_with_suggested_overrides_conflicting_brand_model(self) -> None:
        merged = _merge_filters_with_suggested(
            {"brand": "比亚迪", "model": "秦", "system": "electrical"},
            {"brand": "奥迪", "model": "奥迪", "system": "multimedia"},
            None,
        )
        self.assertEqual(merged["brand"], "奥迪")
        self.assertEqual(merged["model"], "秦")

    def test_merge_filters_with_suggested_autofills_vehicle_when_question_matched(self) -> None:
        merged = _merge_filters_with_suggested(
            {},
            {"system": "multimedia"},
            {
                "vehicle_intent": {
                    "matched": True,
                    "best": {
                        "brand_name_cn": "奥迪进口",
                        "series_name_cn": "奥迪",
                    },
                }
            },
        )
        self.assertEqual(merged.get("brand"), "奥迪进口")
        self.assertNotIn("model", merged)

    def test_relaxed_filters_keep_matched_brand_only(self) -> None:
        relaxed = _relaxed_filters_for_empty_results(
            {"brand": "奥迪", "model": "e-tron-系列", "year": "2011", "system": "electric_drive"},
            {"vehicle_intent": {"matched": True}},
        )

        self.assertEqual(relaxed, {"brand": "奥迪"})

    def test_relaxed_filters_drop_all_without_vehicle_match(self) -> None:
        relaxed = _relaxed_filters_for_empty_results(
            {"system": "electric_drive", "year": "2011"},
            {"vehicle_intent": {"matched": False}},
        )

        self.assertEqual(relaxed, {})

    def test_query_trace_includes_query_intent(self) -> None:
        trace_path = Path(os.environ["RETRIEVAL_TRACE_PATH"])
        trace_path.unlink(missing_ok=True)

        conn = HTTPConnection(self.host, self.port)
        body = json.dumps({"question": "2018年比亚迪秦防盗系统ECU端子图", "top_k": 1})
        conn.request("POST", "/query", body=body, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        response.read()

        self.assertEqual(response.status, 200)
        trace = json.loads(trace_path.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(trace["query_intent"]["vehicle_intent"]["best"]["brand_name_cn"], "比亚迪")
        self.assertEqual(trace["query_intent"]["repair_intent"]["system"]["system_id"], "anti_theft")

    def test_material_mapping_index_attaches_material_units(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            mapping_path = Path(temp_dir) / "combined_material_mappings.jsonl"
            chunk = {
                "chunk_id": "chk_material_1",
                "document_id": "doc_material_1",
                "chunk_type": "system_diagram",
                "text": "比亚迪 秦 防盗系统 ECU端子图 防盗控制器 电源 搭铁 CAN线",
                "source_file": "anti-theft.pdf",
                "source_uri": "oss://repair-knowledge-dev/raw/anti-theft.pdf",
                "page_start": 11,
                "page_end": 12,
                "brand": "比亚迪",
                "model": "秦",
                "system": "anti_theft",
            }
            mapping = {
                "material_unit_id": "material_doc_material_1_0011_0012",
                "source_document_id": "doc_material_1",
                "source_file": "anti-theft.pdf",
                "source_uri": "oss://repair-knowledge-dev/raw/anti-theft.pdf",
                "page_start": 11,
                "page_end": 12,
                "repair_refs": [{"system_id": "anti_theft", "material_unit_type": "ecu_terminal_reference"}],
                "vehicle_refs": [{"brand_id": "brand.byd", "series_id": "series.cn_aec241f9"}],
                "content_refs": [{"chunk_id": "chk_material_1"}],
                "completeness": {"page_grouping": "cross_page_unit", "is_complete_unit": True},
                "provenance": {"source_type": "parser_chunker"},
            }
            chunks_path.write_text(json.dumps(chunk, ensure_ascii=False) + "\n", encoding="utf-8")
            mapping_path.write_text(json.dumps(mapping, ensure_ascii=False) + "\n", encoding="utf-8")

            trace_path = Path(temp_dir) / "traces.jsonl"
            previous_trace = os.environ.get("RETRIEVAL_TRACE_PATH")
            previous_mapping = os.environ.get("MATERIAL_MAPPINGS_PATH")
            os.environ["RETRIEVAL_TRACE_PATH"] = str(trace_path)
            os.environ["MATERIAL_MAPPINGS_PATH"] = str(mapping_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps({"question": "比亚迪秦防盗系统ECU端子图", "top_k": 1})
                    conn.request("POST", "/query", body=body, headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            finally:
                if previous_trace is None:
                    os.environ.pop("RETRIEVAL_TRACE_PATH", None)
                else:
                    os.environ["RETRIEVAL_TRACE_PATH"] = previous_trace
                if previous_mapping is None:
                    os.environ.pop("MATERIAL_MAPPINGS_PATH", None)
                else:
                    os.environ["MATERIAL_MAPPINGS_PATH"] = previous_mapping

            self.assertEqual(response.status, 200)
            self.assertEqual(payload["evidence"][0]["material_unit_id"], mapping["material_unit_id"])
            self.assertEqual(payload["material_units"][0]["material_unit_id"], mapping["material_unit_id"])
            trace = json.loads(trace_path.read_text(encoding="utf-8").splitlines()[-1])
            self.assertEqual(trace["material_units"][0]["material_unit_id"], mapping["material_unit_id"])

    def test_material_mapping_path_and_index_helpers(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            mapping_path = Path(temp_dir) / "combined_material_mappings.jsonl"
            mapping_path.write_text(
                json.dumps(
                    {
                        "material_unit_id": "material_1",
                        "content_refs": [{"chunk_id": "chk_1"}],
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(_material_mappings_path_for_chunks(chunks_path), mapping_path)
            index = _load_material_mapping_index(mapping_path)
            self.assertEqual(index["by_chunk_id"]["chk_1"]["material_unit_id"], "material_1")

    def test_vehicle_catalog_summary_endpoint(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/catalog/vehicles")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["market"], "CN")
        self.assertEqual(payload["scope"], "new_energy_only")
        self.assertGreaterEqual(payload["counts"]["brands"], 1)
        self.assertGreaterEqual(payload["counts"]["models"], 1)

    def test_vehicle_catalog_match_endpoint(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        body = json.dumps({"query": "2018年比亚迪秦防盗系统ECU端子图"})
        conn.request(
            "POST",
            "/catalog/vehicles/match",
            body=body,
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertTrue(payload["vehicle_intent"]["matched"])
        self.assertEqual(payload["suggested_filters"]["brand"], "比亚迪")
        self.assertEqual(payload["suggested_filters"]["model"], "秦")

    def test_vehicle_catalog_helpers(self) -> None:
        summary = _vehicle_catalog_summary()
        match = _match_vehicle_catalog("2018年比亚迪秦防盗系统ECU端子图")

        self.assertEqual(summary["scope"], "new_energy_only")
        self.assertTrue(match["vehicle_intent"]["matched"])
        self.assertEqual(match["suggested_filters"]["brand"], "比亚迪")

    def test_options_returns_cors_headers(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("OPTIONS", "/query")
        response = conn.getresponse()
        response.read()

        self.assertEqual(response.status, 204)
        self.assertEqual(response.getheader("Access-Control-Allow-Origin"), "*")
        self.assertIn("POST", response.getheader("Access-Control-Allow-Methods"))

    def test_page_image_endpoint_serves_cached_png(self) -> None:
        image_dir = ROOT / "data" / "page-images" / "test-cache"
        image_dir.mkdir(parents=True, exist_ok=True)
        image_path = image_dir / "page-0001.png"
        image_path.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.addCleanup(lambda: image_path.unlink(missing_ok=True))

        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/page-images/test-cache/page-0001.png")
        response = conn.getresponse()
        body = response.read()

        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Type"), "image/png")
        self.assertTrue(body.startswith(b"\x89PNG"))

    def test_manual_endpoint_serves_local_pdf(self) -> None:
        source_path = ROOT / "data" / "web-parse-latest" / "manual-open-test.pdf"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(b"%PDF-1.4\nmanual bytes")
        self.addCleanup(lambda: source_path.unlink(missing_ok=True))

        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/manuals/manual-open-test.pdf")
        response = conn.getresponse()
        body = response.read()

        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Type"), "application/pdf")
        self.assertTrue(body.startswith(b"%PDF"))

    def test_pdf_evidence_includes_page_image_urls_when_cached(self) -> None:
        evidence = {
            "source_file": "manual.pdf",
            "source_uri": "oss://repair-knowledge/raw/manual.pdf",
            "page_start": 11,
            "page_end": 12,
        }
        cache_key = _page_image_cache_key(evidence["source_file"], evidence["source_uri"])
        image_dir = ROOT / "data" / "page-images" / cache_key
        image_dir.mkdir(parents=True, exist_ok=True)
        (image_dir / "page-0011.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (image_dir / "page-0012.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        source_path = ROOT / "data" / "web-parse-latest" / "manual.pdf"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(b"%PDF-1.4\n")
        self.addCleanup(lambda: (image_dir / "page-0011.png").unlink(missing_ok=True))
        self.addCleanup(lambda: (image_dir / "page-0012.png").unlink(missing_ok=True))
        self.addCleanup(lambda: source_path.unlink(missing_ok=True))

        images = _page_images_for_evidence(evidence, ROOT)

        self.assertEqual(
            images,
            [
                {
                    "page": 11,
                    "url": f"/page-images/{cache_key}/page-0011.png",
                    "label": "Page 11",
                },
                {
                    "page": 12,
                    "url": f"/page-images/{cache_key}/page-0012.png",
                    "label": "Page 12",
                },
            ],
        )

    def test_pdf_page_preview_reports_missing_cjk_font(self) -> None:
        source_path = ROOT / "data" / "web-parse-latest" / "manual-cjk.pdf"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(b"%PDF-1.4\n")
        self.addCleanup(lambda: source_path.unlink(missing_ok=True))
        evidence = {
            "source_file": "manual-cjk.pdf",
            "source_uri": "oss://repair-knowledge/raw/manual-cjk.pdf",
            "page_start": 1,
        }

        with patch("api_query.app._pdf_page_has_cjk_text", return_value=True), patch(
            "api_query.app._has_cjk_render_font", return_value=False
        ):
            notice = _pdf_page_preview_block_reason(evidence, ROOT)
            images = _page_images_for_evidence(evidence, ROOT)

        self.assertIn("缺少中文 PDF 渲染字体", notice)
        self.assertEqual(images, [])

    def test_parse_multipart_upload(self) -> None:
        boundary = "----repair-boundary"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="sample.txt"\r\n'
            "Content-Type: text/plain\r\n\r\n"
            "hello repair data\r\n"
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        upload = _parse_multipart_upload(
            body,
            f"multipart/form-data; boundary={boundary}",
        )

        self.assertEqual(upload["filename"], "sample.txt")
        self.assertEqual(upload["content"], b"hello repair data")

    def test_parse_multipart_upload_accepts_pdf(self) -> None:
        boundary = "----repair-boundary"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="manual.pdf"\r\n'
            "Content-Type: application/pdf\r\n\r\n"
        ).encode("utf-8") + b"%PDF-1.4\nrepair manual pdf bytes\r\n" + (
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        upload = _parse_multipart_upload(
            body,
            f"multipart/form-data; boundary={boundary}",
        )

        self.assertEqual(upload["filename"], "manual.pdf")
        self.assertTrue(upload["content"].startswith(b"%PDF"))

    def test_parse_multipart_upload_rejects_invalid_pdf(self) -> None:
        boundary = "----repair-boundary"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="manual.pdf"\r\n'
            "Content-Type: application/pdf\r\n\r\n"
            "not a pdf\r\n"
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        with self.assertRaisesRegex(ValueError, "valid PDF"):
            _parse_multipart_upload(
                body,
                f"multipart/form-data; boundary={boundary}",
            )

    def test_build_upload_object_key(self) -> None:
        key = _build_upload_object_key("B48 Oil Service.txt")
        self.assertTrue(key.startswith("raw/inbox/b48-oil-service-"))
        self.assertTrue(key.endswith(".txt"))

    def test_build_upload_object_key_uses_declared_classification(self) -> None:
        key = _build_upload_object_key(
            "HAC-EPB维修手册（最新）.pdf",
            {
                "brand": "byd",
                "model": "qin",
                "system": "epb",
                "doc_type": "repair_manual",
            },
        )

        self.assertTrue(key.startswith("raw/byd/qin/epb/repair_manual/hac-epb维修手册-最新--"))
        self.assertTrue(key.endswith(".pdf"))

    def test_document_registry_record_can_attach_to_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            registry_path = Path(temp_dir) / "document_registry.jsonl"
            previous = os.environ.get("DOCUMENT_REGISTRY_PATH")
            os.environ["DOCUMENT_REGISTRY_PATH"] = str(registry_path)
            try:
                record = _upsert_upload_registry_record(
                    filename="HAC-EPB维修手册（最新）.pdf",
                    object_key="raw/byd/qin/epb/repair_manual/hac-epb.pdf",
                    metadata=_clean_upload_metadata(
                        {
                            "brand": "byd",
                            "brand_label": "比亚迪",
                            "model": "qin",
                            "model_label": "秦",
                            "system": "epb",
                            "system_label": "电子驻车",
                            "doc_type": "repair_manual",
                            "doc_type_label": "维修手册",
                            "title": "HAC-EPB维修手册（最新）",
                        }
                    ),
                )
                registry = _load_document_registry(registry_path)
                evidence = {
                    "chunk_id": "chk_1",
                    "document_id": _document_id_from_object_key("raw/byd/qin/epb/repair_manual/hac-epb.pdf"),
                    "source_uri": record["manual_link"],
                }
                enriched = _attach_document_registry(evidence, registry)
            finally:
                if previous is None:
                    os.environ.pop("DOCUMENT_REGISTRY_PATH", None)
                else:
                    os.environ["DOCUMENT_REGISTRY_PATH"] = previous

        self.assertEqual(enriched["document"]["title"], "HAC-EPB维修手册（最新）")
        self.assertEqual(enriched["document"]["brand"], "比亚迪")
        self.assertEqual(enriched["document"]["model"], "秦")
        self.assertEqual(record["brand_slug"], "byd")
        self.assertEqual(record["model_slug"], "qin")
        self.assertEqual(enriched["document"]["manual_link"], record["manual_link"])

    def test_document_registry_overrides_chunk_classification_for_search(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "chunks.jsonl"
            registry_path = Path(temp_dir) / "document_registry.jsonl"
            chunk = {
                "chunk_id": "chk_c113486",
                "document_id": "doc_hac_epb",
                "chunk_type": "fault_code",
                "text": "DTC C113486 开关释放检测-无效信号",
                "source_file": "hac-epb.pdf",
                "source_uri": "oss://repair-knowledge-dev/raw/inbox/hac-epb.pdf",
                "page_start": 20,
                "page_end": 20,
                "brand": "名爵新能源",
                "model": None,
                "system": "electrical",
                "doc_type": "wiring_diagram",
                "metadata": {"detected_values": {"fault_codes": ["C113486"]}},
            }
            record = {
                "document_id": "doc_hac_epb",
                "title": "HAC-EPB维修手册（最新）",
                "source_uri": "oss://repair-knowledge-dev/raw/inbox/hac-epb.pdf",
                "manual_link": "oss://repair-knowledge-dev/raw/inbox/hac-epb.pdf",
                "brand": "比亚迪",
                "model": "秦",
                "year": "2018",
                "system": "EPB",
                "doc_type": "repair_manual",
                "review_status": "manual_verified",
            }
            chunks_path.write_text(json.dumps(chunk, ensure_ascii=False) + "\n", encoding="utf-8")
            registry_path.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")

            retriever = _load_retriever_with_registry(chunks_path, _load_document_registry(registry_path))
            results = retriever.search(
                "C113486",
                filters={"brand": "比亚迪", "model": "秦", "system": "EPB", "doc_type": "repair_manual"},
                top_k=1,
            )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].chunk["brand"], "比亚迪")
        self.assertEqual(results[0].chunk["model"], "秦")
        self.assertEqual(results[0].chunk["system"], "EPB")
        self.assertEqual(results[0].chunk["doc_type"], "repair_manual")

    def test_raw_path_metadata_overrides_bad_chunk_classification(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "chunks.jsonl"
            chunk = {
                "chunk_id": "chk_audi_hybrid",
                "document_id": "doc_audi_hybrid",
                "chunk_type": "system_overview",
                "text": "Audi Q5 hybrid quattro 混合动力 高压蓄电池 电机",
                "source_file": "ssp489_q5混合动力_cn.pdf",
                "source_uri": "oss://repair-knowledge-dev/raw/奥迪/e-tron-系列/electric_drive/system_overview/ssp489_q5混合动力_cn.pdf",
                "page_start": 12,
                "page_end": 12,
                "brand": "一汽新能源",
                "model": "X5",
                "system": "engine",
                "doc_type": "repair_manual",
            }
            chunks_path.write_text(json.dumps(chunk, ensure_ascii=False) + "\n", encoding="utf-8")
            retriever = _load_retriever_with_registry(chunks_path, {"by_source_uri": {}, "by_document_id": {}})

        self.assertEqual(retriever.chunks[0]["brand"], "奥迪")
        self.assertEqual(retriever.chunks[0]["model"], "e-tron-系列")
        self.assertEqual(retriever.chunks[0]["system"], "electric_drive")
        self.assertEqual(retriever.chunks[0]["doc_type"], "system_overview")

    def test_metadata_from_source_uri_extracts_raw_directory_contract(self) -> None:
        metadata = _metadata_from_source_uri(
            "oss://repair-knowledge-dev/raw/byd/qin/epb/repair_manual/manual.pdf"
        )

        self.assertEqual(metadata["brand"], "byd")
        self.assertEqual(metadata["model"], "qin")
        self.assertEqual(metadata["system"], "epb")
        self.assertEqual(metadata["doc_type"], "repair_manual")

    def test_upload_timeout_seconds_defaults_on_invalid_value(self) -> None:
        with patch.dict(os.environ, {"UPLOAD_TIMEOUT_SECONDS": "oops"}):
            self.assertEqual(_upload_timeout_seconds(), DEFAULT_UPLOAD_TIMEOUT_SECONDS)

    def test_run_upload_timeout_error_includes_diagnostics(self) -> None:
        local_path = ROOT / "data" / "tmp-upload-test.pdf"
        local_path.write_bytes(b"%PDF-1.4\nsmall test pdf")
        self.addCleanup(lambda: local_path.unlink(missing_ok=True))

        timeout_exc = subprocess.TimeoutExpired(
            cmd=["aliyun", "oss", "cp"],
            timeout=75,
            output="partial progress",
            stderr="network still pending",
        )
        with (
            patch.dict(os.environ, {"UPLOAD_TIMEOUT_SECONDS": "75"}, clear=False),
            patch("api_query.app.subprocess.run", side_effect=timeout_exc),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                _run_upload(local_path, "oss://repair-knowledge-dev/raw/test.pdf")

        message = str(ctx.exception)
        self.assertIn("timed out after 75s", message)
        self.assertIn("file_size_bytes=", message)
        self.assertIn("partial_stdout=partial progress", message)
        self.assertIn("partial_stderr=network still pending", message)

    def test_sync_endpoint_exists(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("POST", "/sync")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertIn(response.status, {200, 500})
        self.assertTrue("status" in payload or "error" in payload)

    def test_parse_latest_endpoint_exists(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("POST", "/parse-latest")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertIn(response.status, {200, 500})
        self.assertTrue("status" in payload or "error" in payload)

    def test_tasks_endpoint_exists(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/tasks")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertIn(response.status, {200, 500})
        self.assertTrue("tasks" in payload or "error" in payload)

    def test_enrich_task_detail_reads_local_normalized_suffix_variant(self) -> None:
        detail = {
            "task_id": "tsk_pdf",
            "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-pdf-smoke.pdf",
            "normalized_uri": "oss://repair-knowledge-dev/normalized/doc_b48_pdf_smoke.json",
            "status": "PARSED",
        }

        enriched = _enrich_task_detail(detail)

        self.assertEqual(enriched["source_file"], "b48-pdf-smoke.pdf")
        self.assertEqual(enriched["metadata"]["brand"], "BMW")
        self.assertEqual(enriched["metadata"]["year"], "2020")
        self.assertEqual(enriched["metadata"]["engine"], "B48")
        self.assertEqual(enriched["metadata"]["system"], "engine")
        self.assertEqual(enriched["metadata"]["doc_type"], "repair_manual")
        self.assertEqual(enriched["metadata"]["dtc"], "P0171")


if __name__ == "__main__":
    unittest.main()
