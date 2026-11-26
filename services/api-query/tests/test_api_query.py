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
    _delete_document,
    _mini_query_response,
    _aliyun_cli_path,
    _build_upload_object_key,
    _clean_upload_metadata,
    _dedupe_evidence_results,
    _document_id_from_object_key,
    _expand_diagnostic_page_group,
    _find_upload_duplicate_candidates,
    _filter_evidence_by_core_entities,
    _load_chunk_index,
    _load_material_mapping_index,
    _load_document_registry,
    _match_core_repair_entities,
    _load_retriever_with_registry,
    _metadata_from_source_uri,
    _pdf_page_preview_block_reason,
    _parse_http_byte_range,
    _page_image_cache_key,
    _page_images_for_evidence,
    _enrich_task_detail,
    _material_mappings_path_for_chunks,
    _is_exact_repair_code_query,
    _match_vehicle_catalog,
    _merge_filters_with_suggested,
    _metadata_from_source_uri,
    _relaxed_filters_for_empty_results,
    _catalog_path_from_oss_or_local,
    _parse_multipart_upload,
    _run_upload,
    _suggest_filters_from_query_intent,
    _sync_cloud_chunks,
    _upsert_upload_registry_record,
    _upload_schema,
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
        cls.old_demo_mode = os.environ.get("TECHNICAL_CARD_DEMO_MODE")
        os.environ["TECHNICAL_CARD_DEMO_MODE"] = "1"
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
        if cls.old_demo_mode is None:
            os.environ.pop("TECHNICAL_CARD_DEMO_MODE", None)
        else:
            os.environ["TECHNICAL_CARD_DEMO_MODE"] = cls.old_demo_mode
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
            with patch.dict(os.environ, {"USE_OSS_CATALOG": "1"}), patch(
                "api_query.app.subprocess.run", side_effect=OSError("aliyun not found")
            ):
                path = _catalog_path_from_oss_or_local("vehicle_catalog.cn.nev.seed.json", fallback)
        self.assertEqual(path, fallback)

    def test_catalog_path_uses_local_config_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            fallback = Path(temp_dir) / "fallback.json"
            fallback.write_text('{"ok":true}', encoding="utf-8")

            with patch.dict(os.environ, {}, clear=True):
                path = _catalog_path_from_oss_or_local("vehicle_catalog.cn.nev.seed.json", fallback)

        self.assertEqual(path, fallback)

    def test_catalog_path_prefers_newer_local_config_over_stale_cache(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_dir = Path(temp_dir) / "cache"
            fallback = Path(temp_dir) / "repair_system_tree.cn.json"
            cache_file = cache_dir / "repair_system_tree.cn.json"
            cache_dir.mkdir()
            cache_file.write_text('{"source":"cache"}', encoding="utf-8")
            fallback.write_text('{"source":"local"}', encoding="utf-8")
            os.utime(cache_file, (1, 1))
            os.utime(fallback, (2, 2))

            with patch.dict(os.environ, {"USE_OSS_CATALOG": "1", "OSS_CATALOG_CACHE_DIR": str(cache_dir)}):
                path = _catalog_path_from_oss_or_local("repair_system_tree.cn.json", fallback)

        self.assertEqual(path, fallback)

    def test_upload_schema_includes_file_format_support_matrix(self) -> None:
        schema = _upload_schema()
        formats = {item["extension"]: item for item in schema["file_format_support"]}

        self.assertEqual(formats[".pdf"]["parse_status"], "supported")
        self.assertEqual(formats[".docx"]["parse_status"], "supported")
        self.assertEqual(formats[".png"]["parse_status"], "placeholder_only")
        self.assertEqual(formats[".pptx"]["upload_status"], "planned")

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

    def test_find_local_source_file_downloads_registered_manual_when_cache_missing(self) -> None:
        from api_query.app import _find_local_source_file

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            registry_path = temp_root / "document_registry.jsonl"
            manual_cache_dir = temp_root / "data" / "web-parse-latest" / "manual-cache"
            manual_cache_dir.mkdir(parents=True, exist_ok=True)
            record = {
                "document_id": "doc_dl_qin",
                "title": "DL秦-电路图识图",
                "source_file": "DL秦-电路图识图.pdf",
                "source_uri": "oss://repair-knowledge-dev/raw/inbox/DL秦-电路图识图.pdf",
                "canonical_source_uri": "oss://repair-knowledge-dev/raw/inbox/DL秦-电路图识图.pdf",
                "original_source_uri": "oss://repair-knowledge-dev/raw/inbox/DL秦-电路图识图.pdf",
                "manual_link": "oss://repair-knowledge-dev/raw/inbox/DL秦-电路图识图.pdf",
            }
            registry_path.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")

            def fake_run(command, check=False, capture_output=True, text=True, **kwargs):
                target_path = Path(command[4])
                target_path.write_bytes(b"%PDF-1.4 cached")
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.dict(os.environ, {"DOCUMENT_REGISTRY_PATH": str(registry_path)}), patch(
                "api_query.app.subprocess.run",
                side_effect=fake_run,
            ):
                found = _find_local_source_file(temp_root, "DL秦-电路图识图.pdf")

            self.assertIsNotNone(found)
            self.assertTrue(found.is_file())
            self.assertEqual(found.name, "DL秦-电路图识图.pdf")

    def test_find_local_source_file_fuzzy_matches_registry_title_when_filename_differs(self) -> None:
        from api_query.app import _find_local_source_file

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            registry_path = temp_root / "document_registry.jsonl"
            record = {
                "document_id": "doc_dl_qin_timestamped",
                "title": "DL秦-电路图识图",
                "source_file": "dl秦-电路图识图-20260606175400-a0d73295.pdf",
                "source_uri": "oss://repair-knowledge-dev/raw/inbox/dl秦-电路图识图-20260606175400-a0d73295.pdf",
                "canonical_source_uri": "oss://repair-knowledge-dev/raw/inbox/dl秦-电路图识图-20260606175400-a0d73295.pdf",
                "original_source_uri": "oss://repair-knowledge-dev/raw/inbox/dl秦-电路图识图-20260606175400-a0d73295.pdf",
                "manual_link": "oss://repair-knowledge-dev/raw/inbox/dl秦-电路图识图-20260606175400-a0d73295.pdf",
            }
            registry_path.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")

            def fake_run(command, check=False, capture_output=True, text=True, **kwargs):
                target_path = Path(command[4])
                target_path.write_bytes(b"%PDF-1.4 cached")
                return subprocess.CompletedProcess(command, 0, "", "")

            with patch.dict(os.environ, {"DOCUMENT_REGISTRY_PATH": str(registry_path)}), patch(
                "api_query.app.subprocess.run",
                side_effect=fake_run,
            ):
                found = _find_local_source_file(temp_root, "DL秦-电路图识图.pdf")

            self.assertIsNotNone(found)
            self.assertTrue(found.is_file())
            self.assertEqual(found.name, "DL秦-电路图识图.pdf")

    def test_delete_document_removes_registry_and_local_indexes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            registry_path = temp_root / "document_registry.jsonl"
            combined_chunks_path = temp_root / "combined_chunks.jsonl"
            combined_materials_path = temp_root / "combined_material_mappings.jsonl"
            web_parse_dir = temp_root / "data" / "web-parse-latest"
            cloud_chunks_dir = temp_root / "data" / "cloud-search" / "chunks"
            cloud_mappings_dir = temp_root / "data" / "cloud-search" / "material-mappings"
            for path in (web_parse_dir, cloud_chunks_dir, cloud_mappings_dir):
                path.mkdir(parents=True, exist_ok=True)

            registry_record = {
                "document_id": "doc_registry_a",
                "title": "测试资料",
                "source_file": "test-manual.pdf",
                "source_uri": "oss://repair-knowledge-dev/raw/inbox/test-manual.pdf",
                "original_source_uri": "oss://repair-knowledge-dev/raw/inbox/test-manual.pdf",
                "canonical_source_uri": "oss://repair-knowledge-dev/raw/inbox/test-manual.pdf",
                "manual_link": "oss://repair-knowledge-dev/raw/inbox/test-manual.pdf",
            }
            registry_path.write_text(json.dumps(registry_record, ensure_ascii=False) + "\n", encoding="utf-8")

            parsed_document_id = "doc_test_manual_20260606"
            normalized_payload = {
                "document_id": parsed_document_id,
                "source_uri": registry_record["source_uri"],
                "source_file": registry_record["source_file"],
            }
            (web_parse_dir / f"{parsed_document_id}.normalized.json").write_text(
                json.dumps(normalized_payload, ensure_ascii=False),
                encoding="utf-8",
            )
            (web_parse_dir / f"{parsed_document_id}.chunks.jsonl").write_text(
                json.dumps(
                    {
                        "chunk_id": "chk_1",
                        "document_id": parsed_document_id,
                        "source_uri": registry_record["source_uri"],
                        "source_file": registry_record["source_file"],
                        "text": "删除目标",
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            (web_parse_dir / f"{parsed_document_id}.material-mappings.jsonl").write_text(
                json.dumps(
                    {
                        "material_unit_id": "mu_1",
                        "source_document_id": parsed_document_id,
                        "source_uri": registry_record["source_uri"],
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            combined_chunks_path.write_text(
                json.dumps(
                    {
                        "chunk_id": "chk_1",
                        "document_id": parsed_document_id,
                        "source_uri": registry_record["source_uri"],
                        "text": "删除目标",
                    },
                    ensure_ascii=False,
                )
                + "\n"
                + json.dumps(
                    {
                        "chunk_id": "chk_keep",
                        "document_id": "doc_keep",
                        "source_uri": "oss://repair-knowledge-dev/raw/inbox/keep.pdf",
                        "text": "保留内容",
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            combined_materials_path.write_text(
                json.dumps(
                    {
                        "material_unit_id": "mu_1",
                        "source_document_id": parsed_document_id,
                        "source_uri": registry_record["source_uri"],
                    },
                    ensure_ascii=False,
                )
                + "\n"
                + json.dumps(
                    {
                        "material_unit_id": "mu_keep",
                        "source_document_id": "doc_keep",
                        "source_uri": "oss://repair-knowledge-dev/raw/inbox/keep.pdf",
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            (cloud_chunks_dir / f"{parsed_document_id}.jsonl").write_text("temp\n", encoding="utf-8")
            (cloud_mappings_dir / f"{parsed_document_id}.jsonl").write_text("temp\n", encoding="utf-8")

            with patch.dict(
                os.environ,
                {
                    "DOCUMENT_REGISTRY_PATH": str(registry_path),
                    "MATERIAL_MAPPINGS_PATH": str(combined_materials_path),
                },
                clear=False,
            ), patch("api_query.app._delete_oss_uri", return_value=(True, None)), patch(
                "api_query.app._download_oss_uri_to_local", return_value=None
            ):
                result = _delete_document(
                    document_id="doc_registry_a",
                    chunks_path=combined_chunks_path,
                    root=temp_root,
                    purge_oss=True,
                )

            self.assertEqual(result["status"], "deleted")
            self.assertFalse((web_parse_dir / f"{parsed_document_id}.normalized.json").exists())
            self.assertFalse((web_parse_dir / f"{parsed_document_id}.chunks.jsonl").exists())
            self.assertFalse((web_parse_dir / f"{parsed_document_id}.material-mappings.jsonl").exists())
            self.assertFalse((cloud_chunks_dir / f"{parsed_document_id}.jsonl").exists())
            self.assertFalse((cloud_mappings_dir / f"{parsed_document_id}.jsonl").exists())
            self.assertNotIn("doc_registry_a", registry_path.read_text(encoding="utf-8"))
            self.assertNotIn(parsed_document_id, combined_chunks_path.read_text(encoding="utf-8"))
            self.assertIn("doc_keep", combined_chunks_path.read_text(encoding="utf-8"))
            self.assertNotIn(parsed_document_id, combined_materials_path.read_text(encoding="utf-8"))
            self.assertIn("mu_keep", combined_materials_path.read_text(encoding="utf-8"))

    def test_delete_document_also_removes_same_file_unclassified_registry_entry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            registry_path = temp_root / "document_registry.jsonl"
            combined_chunks_path = temp_root / "combined_chunks.jsonl"
            combined_materials_path = temp_root / "combined_material_mappings.jsonl"
            registry_records = [
                {
                    "document_id": "doc_classified",
                    "title": "DL秦-电路图识图",
                    "source_file": "DL秦-电路图识图.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/other_system/doc_type/repair_manual/dl秦-电路图识图-20260606120832-cf2bb6f4.pdf",
                    "original_source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/other_system/doc_type/repair_manual/dl秦-电路图识图-20260606120832-cf2bb6f4.pdf",
                    "canonical_source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/other_system/doc_type/repair_manual/dl秦-电路图识图-20260606120832-cf2bb6f4.pdf",
                    "manual_link": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/other_system/doc_type/repair_manual/dl秦-电路图识图-20260606120832-cf2bb6f4.pdf",
                },
                {
                    "document_id": "doc_inbox",
                    "title": "DL秦-电路图识图",
                    "source_file": "DL秦-电路图识图.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/inbox/dl秦-电路图识图-20260606171033-0676370b.pdf",
                    "original_source_uri": "oss://repair-knowledge-dev/raw/inbox/dl秦-电路图识图-20260606171033-0676370b.pdf",
                    "canonical_source_uri": "oss://repair-knowledge-dev/raw/inbox/dl秦-电路图识图-20260606171033-0676370b.pdf",
                    "manual_link": "oss://repair-knowledge-dev/raw/inbox/dl秦-电路图识图-20260606171033-0676370b.pdf",
                    "review_status": "uploaded_unclassified",
                    "classification_source": "none",
                },
            ]
            registry_path.write_text(
                "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in registry_records),
                encoding="utf-8",
            )
            combined_chunks_path.write_text("", encoding="utf-8")
            combined_materials_path.write_text("", encoding="utf-8")

            with patch.dict(
                os.environ,
                {
                    "DOCUMENT_REGISTRY_PATH": str(registry_path),
                    "MATERIAL_MAPPINGS_PATH": str(combined_materials_path),
                },
                clear=False,
            ), patch("api_query.app._delete_oss_uri", return_value=(True, None)), patch(
                "api_query.app._download_oss_uri_to_local", return_value=None
            ):
                _delete_document(
                    document_id="doc_classified",
                    chunks_path=combined_chunks_path,
                    root=temp_root,
                    purge_oss=True,
                )

            remaining = registry_path.read_text(encoding="utf-8")
            self.assertNotIn("doc_classified", remaining)
            self.assertNotIn("doc_inbox", remaining)

    def test_documents_endpoint_groups_registry_by_brand_model_system(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            registry_path = Path(temp_dir) / "document_registry.jsonl"
            records = [
                {
                    "document_id": "doc_a",
                    "title": "唐底盘资料A",
                    "source_file": "a.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/chassis_general/doc_type/repair_manual/a.pdf",
                    "original_source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/chassis_general/doc_type/repair_manual/a.pdf",
                    "canonical_source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/chassis_general/doc_type/repair_manual/a.pdf",
                    "manual_link": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/chassis_general/doc_type/repair_manual/a.pdf",
                    "brand": "比亚迪",
                    "model": "唐 DM",
                    "system": "chassis_general",
                    "system_label": "底盘",
                    "doc_type": "repair_manual",
                    "doc_type_label": "维修手册",
                },
                {
                    "document_id": "doc_b",
                    "title": "唐底盘资料B",
                    "source_file": "b.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/chassis_general/doc_type/repair_manual/b.pdf",
                    "original_source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/chassis_general/doc_type/repair_manual/b.pdf",
                    "canonical_source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/chassis_general/doc_type/repair_manual/b.pdf",
                    "manual_link": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/chassis_general/doc_type/repair_manual/b.pdf",
                    "brand": "比亚迪",
                    "model": "唐 DM",
                    "system": "chassis_general",
                    "system_label": "底盘",
                    "doc_type": "repair_manual",
                    "doc_type_label": "维修手册",
                },
            ]
            registry_path.write_text(
                "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records),
                encoding="utf-8",
            )

            with patch.dict(os.environ, {"DOCUMENT_REGISTRY_PATH": str(registry_path)}, clear=False):
                conn = HTTPConnection(self.host, self.port)
                conn.request("GET", "/documents")
                response = conn.getresponse()
                payload = json.loads(response.read().decode("utf-8"))

            self.assertEqual(response.status, 200)
            self.assertEqual(payload["document_count"], 2)
            self.assertEqual(len(payload["groups"]), 1)
            self.assertEqual(payload["groups"][0]["brand"], "比亚迪")
            self.assertEqual(payload["groups"][0]["model"], "唐 DM")
            self.assertEqual(payload["groups"][0]["system"], "底盘")
            self.assertEqual(payload["groups"][0]["document_count"], 2)

    def test_mini_health(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/mini/health")
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["mode"], "mini")
        self.assertEqual(payload["chunk_count"], EXPECTED_CHUNK_COUNT)

    def test_mini_query_returns_lightweight_payload(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        body = json.dumps(
            {
                "question": "2020 BMW B48 oil capacity",
                "filters": {"brand": "BMW", "year": "2020", "engine": "B48"},
                "top_k": 1,
            }
        )
        conn.request("POST", "/mini/query", body=body, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["answer_mode"], "evidence_only")
        self.assertIn("verification", payload)
        self.assertIn("evidence", payload)
        self.assertNotIn("material_units", payload)
        self.assertNotIn("query_intent", payload)
        self.assertTrue(payload["evidence"])
        evidence = payload["evidence"][0]
        self.assertIn("title", evidence)
        self.assertIn("document", evidence)
        self.assertIn("text", evidence)

    def test_mini_query_response_shapes_page_images(self) -> None:
        payload = _mini_query_response(
            {
                "question": "test",
                "trace_id": "trace-1",
                "answer_mode": "evidence_only",
                "verification": {"status": "ok", "confidence": 0.9, "evidence_count": 1, "issues": []},
                "evidence": [
                    {
                        "source_file": "manual.pdf",
                        "source_uri": "oss://bucket/raw/manual.pdf",
                        "page_start": 7,
                        "page_end": 7,
                        "text": "摘要",
                        "page_images": [
                            {"page": 7, "url": "/page-images/demo/page-0007.png", "label": "Page 7"}
                        ],
                    }
                ],
            }
        )

        self.assertEqual(payload["question"], "test")
        self.assertEqual(payload["evidence"][0]["page_images"][0]["url"], "/page-images/demo/page-0007.png")
        self.assertEqual(payload["evidence"][0]["document"]["title"], "manual")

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

    def test_short_identifier_without_evidence_asks_for_full_code_or_context(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        body = json.dumps({"question": "D17", "top_k": 1})
        conn.request("POST", "/query", body=body, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["answer_mode"], "insufficient_evidence")
        self.assertEqual(payload["query_clarification"]["reason"], "short_identifier_without_evidence")
        self.assertIn("完整故障码", payload["query_clarification"]["message"])

    def test_core_entity_filter_blocks_weak_battery_match(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "component.low_voltage_starter_lfp_battery",
                    "entity_type": "component",
                    "canonical_name": "起动型铁电池",
                    "synonyms": ["起动型铁电池", "铁电池", "低压电池"],
                    "broad_terms": ["电池", "起动"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("起动型铁电池", registry)
        evidence = [
            {
                "text": "Audi Q5 hybrid quattro 混合动力 起动 高压蓄电池 电机",
                "source_file": "ssp489_q5混合动力_cn.pdf",
                "page_start": 23,
                "page_end": 23,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(len(core_entities), 1)
        self.assertEqual(filtered, [])

    def test_core_entity_filter_keeps_exact_battery_page(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "component.low_voltage_starter_lfp_battery",
                    "entity_type": "component",
                    "canonical_name": "起动型铁电池",
                    "synonyms": ["起动型铁电池", "铁电池", "低压电池"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("起动型铁电池", registry)
        evidence = [
            {
                "text": "秦乘用车维修手册\n铁电池是起动型铁电池及电池管理器（BMS）的简称。",
                "source_file": "hac-铁电池.pdf",
                "page_start": 3,
                "page_end": 3,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(filtered, evidence)

    def test_core_entity_filter_blocks_wrong_battery_family(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "component.high_voltage_traction_battery",
                    "entity_type": "component",
                    "canonical_name": "动力电池",
                    "synonyms": ["动力电池", "高压蓄电池", "电池包"],
                    "broad_terms": ["电池", "蓄电池", "混合动力"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("动力电池", registry)
        evidence = [
            {
                "text": "铁电池是起动型铁电池及电池管理器（BMS）的简称。",
                "source_file": "hac-铁电池.pdf",
                "page_start": 3,
                "page_end": 3,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(len(core_entities), 1)
        self.assertEqual(filtered, [])

    def test_core_entity_filter_keeps_exact_high_voltage_battery_page(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "component.high_voltage_traction_battery",
                    "entity_type": "component",
                    "canonical_name": "动力电池",
                    "synonyms": ["动力电池", "高压蓄电池", "电池包"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("动力电池", registry)
        evidence = [
            {
                "text": "比亚迪唐动力电池介绍，动力电池特性，保养维护介绍。",
                "source_file": "比亚迪-唐动力电池介绍.pdf",
                "page_start": 2,
                "page_end": 2,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(filtered, evidence)

    def test_core_entity_filter_blocks_weak_can_match(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "communication.can_bus",
                    "entity_type": "communication_bus",
                    "canonical_name": "CAN通信",
                    "synonyms": ["CAN通信", "CAN总线", "通信总线", "CAN网络"],
                    "broad_terms": ["CAN", "通信", "总线"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("CAN通信", registry)
        evidence = [
            {
                "text": "车身网络包含 CAN 线束与供电检查步骤。",
                "source_file": "general-body-network.pdf",
                "page_start": 6,
                "page_end": 6,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(len(core_entities), 1)
        self.assertEqual(filtered, [])

    def test_core_entity_filter_keeps_exact_can_communication_page(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "communication.can_bus",
                    "entity_type": "communication_bus",
                    "canonical_name": "CAN通信",
                    "synonyms": ["CAN通信", "CAN总线", "通信总线", "CAN网络"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("CAN通信", registry)
        evidence = [
            {
                "text": "秦防盗 CAN通信 故障诊断，检查 CAN通信 线路与节点状态。",
                "source_file": "ha-16--防盗系统.pdf",
                "page_start": 14,
                "page_end": 14,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(filtered, evidence)

    def test_core_entity_filter_blocks_weak_high_voltage_match(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "safety.high_voltage_interlock",
                    "entity_type": "safety_feature",
                    "canonical_name": "高压互锁",
                    "synonyms": ["高压互锁", "HVIL", "高压互锁回路", "互锁回路"],
                    "broad_terms": ["高压", "互锁", "高压电器"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("高压互锁", registry)
        evidence = [
            {
                "text": "高压电器系统分布与高压部件概览。",
                "source_file": "tang-high-voltage-overview.pdf",
                "page_start": 3,
                "page_end": 3,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(len(core_entities), 1)
        self.assertEqual(filtered, [])

    def test_core_entity_filter_keeps_exact_high_voltage_interlock_page(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "safety.high_voltage_interlock",
                    "entity_type": "safety_feature",
                    "canonical_name": "高压互锁",
                    "synonyms": ["高压互锁", "HVIL", "高压互锁回路", "互锁回路"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("高压互锁", registry)
        evidence = [
            {
                "text": "电池包高压互锁回路，检查高压互锁输入输出状态。",
                "source_file": "比亚迪-唐高压电器系统技术培训课件-2.pdf",
                "page_start": 21,
                "page_end": 21,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(filtered, evidence)

    def test_core_entity_filter_blocks_weak_terminal_match(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "reference.ecu_terminal_diagram",
                    "entity_type": "reference",
                    "canonical_name": "ECU端子图",
                    "synonyms": ["ECU端子图", "ECU端子表", "ECU端子", "端子图", "端子表"],
                    "broad_terms": ["ECU", "端子", "针脚"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("ECU端子图", registry)
        evidence = [
            {
                "text": "门锁控制器端子电压检查步骤，检查端子是否松动。",
                "source_file": "door-lock-check.pdf",
                "page_start": 4,
                "page_end": 4,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(len(core_entities), 1)
        self.assertEqual(filtered, [])

    def test_core_entity_filter_keeps_exact_terminal_reference_page(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "reference.ecu_terminal_diagram",
                    "entity_type": "reference",
                    "canonical_name": "ECU端子图",
                    "synonyms": ["ECU端子图", "ECU端子表", "ECU端子", "端子图", "端子表"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("ECU端子图", registry)
        evidence = [
            {
                "text": "防盗系统 ECU端子图 端子号 线色 端子描述 条件 正常值。",
                "source_file": "ha-16--防盗系统.pdf",
                "page_start": 11,
                "page_end": 12,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(filtered, evidence)

    def test_core_entity_filter_blocks_weak_fuse_match(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "reference.fuse_reference",
                    "entity_type": "reference",
                    "canonical_name": "保险丝",
                    "synonyms": ["保险丝", "熔断器", "保险位"],
                    "broad_terms": ["供电", "电源", "电路"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("保险丝", registry)
        evidence = [
            {
                "text": "车身电源分配与供电概览，检查电源与电路状态。",
                "source_file": "power-overview.pdf",
                "page_start": 2,
                "page_end": 2,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(len(core_entities), 1)
        self.assertEqual(filtered, [])

    def test_core_entity_filter_keeps_exact_fuse_reference_page(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "reference.fuse_reference",
                    "entity_type": "reference",
                    "canonical_name": "保险丝",
                    "synonyms": ["保险丝", "熔断器", "保险位"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("保险丝", registry)
        evidence = [
            {
                "text": "保险丝 F10 为 EPB 控制器供电，保险丝盒位置与额定电流见下表。",
                "source_file": "epb-fuse.pdf",
                "page_start": 4,
                "page_end": 4,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(filtered, evidence)

    def test_core_entity_filter_blocks_weak_connector_match(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "reference.connector_reference",
                    "entity_type": "reference",
                    "canonical_name": "连接器",
                    "synonyms": ["连接器", "插接器", "接插件", "插头"],
                    "broad_terms": ["端子", "线束", "电路"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("连接器", registry)
        evidence = [
            {
                "text": "检查线束与端子压接状态，确认电路无松脱。",
                "source_file": "harness-check.pdf",
                "page_start": 5,
                "page_end": 5,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(len(core_entities), 1)
        self.assertEqual(filtered, [])

    def test_core_entity_filter_keeps_exact_connector_reference_page(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "reference.connector_reference",
                    "entity_type": "reference",
                    "canonical_name": "连接器",
                    "synonyms": ["连接器", "插接器", "接插件", "插头"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("连接器", registry)
        evidence = [
            {
                "text": "连接器 EPB-C1 端子 A12 通过保险丝 F10 供电，继电器 R1 控制。",
                "source_file": "epb-connector.pdf",
                "page_start": 4,
                "page_end": 4,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(filtered, evidence)

    def test_core_entity_filter_blocks_weak_relay_match(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "reference.relay_reference",
                    "entity_type": "reference",
                    "canonical_name": "继电器",
                    "synonyms": ["继电器", "主继电器", "控制继电器"],
                    "broad_terms": ["供电", "控制", "电路"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("继电器", registry)
        evidence = [
            {
                "text": "控制电路逻辑说明，确认供电与控制信号时序。",
                "source_file": "control-logic.pdf",
                "page_start": 8,
                "page_end": 8,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(len(core_entities), 1)
        self.assertEqual(filtered, [])

    def test_core_entity_filter_keeps_exact_relay_reference_page(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "reference.relay_reference",
                    "entity_type": "reference",
                    "canonical_name": "继电器",
                    "synonyms": ["继电器", "主继电器", "控制继电器"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("继电器", registry)
        evidence = [
            {
                "text": "继电器 R1 控制 EPB 电机供电，继电器线圈搭铁由控制器驱动。",
                "source_file": "epb-relay.pdf",
                "page_start": 6,
                "page_end": 6,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(filtered, evidence)

    def test_core_entity_filter_blocks_weak_ground_point_match(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "reference.ground_point_reference",
                    "entity_type": "reference",
                    "canonical_name": "搭铁点",
                    "synonyms": ["搭铁点", "搭铁", "接地点", "地线点"],
                    "broad_terms": ["电路", "线束", "供电"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("搭铁点", registry)
        evidence = [
            {
                "text": "检查供电与接地线路是否正常，确认线束无腐蚀。",
                "source_file": "generic-ground-check.pdf",
                "page_start": 7,
                "page_end": 7,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(len(core_entities), 1)
        self.assertEqual(filtered, [])

    def test_core_entity_filter_keeps_exact_ground_point_reference_page(self) -> None:
        registry = {
            "entities": [
                {
                    "entity_id": "reference.ground_point_reference",
                    "entity_type": "reference",
                    "canonical_name": "搭铁点",
                    "synonyms": ["搭铁点", "搭铁", "接地点", "地线点"],
                }
            ]
        }
        core_entities = _match_core_repair_entities("搭铁点", registry)
        evidence = [
            {
                "text": "搭铁点 G104 位于左前纵梁内侧，检查搭铁点 G104 电阻与紧固状态。",
                "source_file": "ground-point.pdf",
                "page_start": 9,
                "page_end": 9,
            }
        ]

        filtered = _filter_evidence_by_core_entities(evidence, core_entities)

        self.assertEqual(filtered, evidence)

    def test_query_blocks_weak_match_when_core_entity_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            entity_path = Path(temp_dir) / "repair_entity_synonyms.cn.json"
            chunks_path.write_text(
                json.dumps(
                    {
                        "chunk_id": "chk_audi_battery",
                        "document_id": "doc_audi",
                        "chunk_type": "system_overview",
                        "text": "Audi Q5 hybrid quattro 混合动力 起动 高压蓄电池 电机",
                        "source_file": "ssp489_q5混合动力_cn.pdf",
                        "source_uri": "oss://repair-knowledge-dev/raw/audi/q5/electric_drive/system_overview/ssp489_q5.pdf",
                        "page_start": 23,
                        "page_end": 23,
                        "brand": "奥迪",
                        "model": "Q5",
                        "system": "electric_drive",
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            entity_path.write_text(
                json.dumps(
                    {
                        "entities": [
                            {
                                "entity_id": "component.low_voltage_starter_lfp_battery",
                                "entity_type": "component",
                                "canonical_name": "起动型铁电池",
                                "synonyms": ["起动型铁电池", "铁电池", "低压电池"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("REPAIR_ENTITY_SYNONYMS_PATH")
            os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = str(entity_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps({"question": "起动型铁电池", "top_k": 5}, ensure_ascii=False)
                    conn.request("POST", "/query", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            finally:
                if previous is None:
                    os.environ.pop("REPAIR_ENTITY_SYNONYMS_PATH", None)
                else:
                    os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = previous

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["answer_mode"], "insufficient_evidence")
        self.assertEqual(payload["evidence"], [])
        self.assertEqual(payload["verification"]["status"], "insufficient_evidence")
        self.assertIn(
            "core_entity_not_found_in_evidence",
            [item["code"] for item in payload["verification"]["issues"]],
        )
        self.assertEqual(payload["query_clarification"]["reason"], "core_entity_not_found")
        self.assertIn("精准资料", payload["query_clarification"]["message"])

    @patch("api_query.app._download_oss_uri_to_local", return_value=None)
    def test_query_prefers_anti_theft_can_entity_hit(self, _download) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            entity_path = Path(temp_dir) / "repair_entity_synonyms.cn.json"
            chunks = [
                {
                    "chunk_id": "chk_anti_theft_can",
                    "document_id": "doc_anti_theft_can",
                    "chunk_type": "wiring",
                    "text": "秦防盗 CAN通信 故障诊断，检查 CAN通信 线路与节点状态。",
                    "source_file": "ha-16--防盗系统.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/anti_theft/doc_type/repair_manual/anti-theft.pdf",
                    "page_start": 14,
                    "page_end": 14,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "anti_theft",
                },
                {
                    "chunk_id": "chk_general_can",
                    "document_id": "doc_general_can",
                    "chunk_type": "wiring",
                    "text": "车身网络包含 CAN 线束与供电检查步骤。",
                    "source_file": "general-body-network.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/inbox/general-body-network.pdf",
                    "page_start": 6,
                    "page_end": 6,
                    "brand": "奥迪",
                    "model": "Q5",
                    "system": "electrical",
                },
            ]
            chunks_path.write_text(
                "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in chunks),
                encoding="utf-8",
            )
            entity_path.write_text(
                json.dumps(
                    {
                        "entities": [
                            {
                                "entity_id": "communication.can_bus",
                                "entity_type": "communication_bus",
                                "canonical_name": "CAN通信",
                                "synonyms": ["CAN通信", "CAN总线", "通信总线", "CAN网络"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("REPAIR_ENTITY_SYNONYMS_PATH")
            os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = str(entity_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps({"question": "秦防盗CAN通信", "top_k": 5}, ensure_ascii=False)
                    conn.request("POST", "/query", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            finally:
                if previous is None:
                    os.environ.pop("REPAIR_ENTITY_SYNONYMS_PATH", None)
                else:
                    os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = previous

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["answer_mode"], "evidence_only")
        self.assertTrue(payload["evidence"])
        self.assertEqual(payload["evidence"][0]["chunk_id"], "chk_anti_theft_can")

    @patch("api_query.app._download_oss_uri_to_local", return_value=None)
    def test_query_prefers_terminal_reference_entity_hit(self, _download) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            entity_path = Path(temp_dir) / "repair_entity_synonyms.cn.json"
            chunks = [
                {
                    "chunk_id": "chk_terminal_reference",
                    "document_id": "doc_terminal_reference",
                    "chunk_type": "system_diagram",
                    "text": "防盗系统 ECU端子图 端子号 线色 端子描述 条件 正常值。",
                    "source_file": "ha-16--防盗系统.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/anti_theft/doc_type/repair_manual/anti-theft.pdf",
                    "page_start": 11,
                    "page_end": 12,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "anti_theft",
                },
                {
                    "chunk_id": "chk_terminal_check",
                    "document_id": "doc_terminal_check",
                    "chunk_type": "procedure",
                    "text": "门锁控制器端子电压检查步骤，检查端子是否松动。",
                    "source_file": "door-lock-check.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/inbox/door-lock-check.pdf",
                    "page_start": 4,
                    "page_end": 4,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "door_system",
                },
            ]
            chunks_path.write_text(
                "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in chunks),
                encoding="utf-8",
            )
            entity_path.write_text(
                json.dumps(
                    {
                        "entities": [
                            {
                                "entity_id": "reference.ecu_terminal_diagram",
                                "entity_type": "reference",
                                "canonical_name": "ECU端子图",
                                "synonyms": ["ECU端子图", "ECU端子表", "ECU端子", "端子图", "端子表"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("REPAIR_ENTITY_SYNONYMS_PATH")
            os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = str(entity_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps({"question": "2018年比亚迪秦防盗系统ECU端子图", "top_k": 5}, ensure_ascii=False)
                    conn.request("POST", "/query", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            finally:
                if previous is None:
                    os.environ.pop("REPAIR_ENTITY_SYNONYMS_PATH", None)
                else:
                    os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = previous

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["answer_mode"], "evidence_only")
        self.assertTrue(payload["evidence"])
        self.assertEqual(payload["evidence"][0]["chunk_id"], "chk_terminal_reference")

    def test_query_trace_records_core_entity_gate(self) -> None:
        trace_path = Path(os.environ["RETRIEVAL_TRACE_PATH"])
        trace_path.unlink(missing_ok=True)

        conn = HTTPConnection(self.host, self.port)
        body = json.dumps({"question": "起动型铁电池", "top_k": 3}, ensure_ascii=False)
        conn.request("POST", "/query", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        response.read()

        self.assertEqual(response.status, 200)
        trace = json.loads(trace_path.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(
            trace["retrieval"]["core_entities"][0]["canonical_name"],
            "起动型铁电池",
        )
        self.assertEqual(trace["retrieval"]["core_entity_gate"]["matched_query_entities"], 1)
        self.assertIn("blocked_all_candidates", trace["retrieval"]["core_entity_gate"])

    @patch("api_query.app._download_oss_uri_to_local", return_value=None)
    def test_query_prefers_tang_constant_deceleration_entity_hit(self, _download) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            entity_path = Path(temp_dir) / "repair_entity_synonyms.cn.json"
            chunks = [
                {
                    "chunk_id": "chk_tang_constant_deceleration",
                    "document_id": "doc_tang_chassis",
                    "chunk_type": "repair_manual",
                    "text": "车辆速度大于5KM/H，EPB发出制动请求及恒定减速度，ESP接到后执行恒定减速度制动。",
                    "source_file": "比亚迪-唐车身底盘技术培训教材.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/chassis_general/doc_type/repair_manual/tang-chassis.pdf",
                    "page_start": 18,
                    "page_end": 19,
                    "brand": "比亚迪",
                    "model": "唐",
                    "system": "chassis_general",
                },
                {
                    "chunk_id": "chk_tang_battery",
                    "document_id": "doc_tang_battery",
                    "chunk_type": "system_overview",
                    "text": "比亚迪唐动力电池介绍，动力电池特性，保养维护介绍。",
                    "source_file": "比亚迪-唐动力电池介绍.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/inbox/tang-battery.pdf",
                    "page_start": 2,
                    "page_end": 2,
                    "brand": "比亚迪",
                    "model": "唐",
                    "system": "traction_battery",
                },
            ]
            chunks_path.write_text(
                "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in chunks),
                encoding="utf-8",
            )
            entity_path.write_text(
                json.dumps(
                    {
                        "entities": [
                            {
                                "entity_id": "concept.constant_deceleration_braking",
                                "entity_type": "concept",
                                "canonical_name": "恒定减速度",
                                "synonyms": ["恒定减速度", "恒定减速度制动", "减速度控制"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("REPAIR_ENTITY_SYNONYMS_PATH")
            os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = str(entity_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps({"question": "唐恒定减速度", "top_k": 5}, ensure_ascii=False)
                    conn.request("POST", "/query", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            finally:
                if previous is None:
                    os.environ.pop("REPAIR_ENTITY_SYNONYMS_PATH", None)
                else:
                    os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = previous

            self.assertEqual(response.status, 200)
            self.assertEqual(payload["answer_mode"], "evidence_only")
            self.assertTrue(payload["evidence"])
            self.assertEqual(payload["evidence"][0]["chunk_id"], "chk_tang_constant_deceleration")
            self.assertIn("恒定减速度", payload["evidence"][0]["text"])

    def test_query_prefers_high_voltage_interlock_entity_hit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            entity_path = Path(temp_dir) / "repair_entity_synonyms.cn.json"
            chunks = [
                {
                    "chunk_id": "chk_tang_hvil",
                    "document_id": "doc_tang_hvil",
                    "chunk_type": "wiring",
                    "text": "电池包高压互锁回路，检查高压互锁输入输出状态。",
                    "source_file": "比亚迪-唐高压电器系统技术培训课件-2.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/traction_battery/doc_type/repair_manual/tang-hvil.pdf",
                    "page_start": 21,
                    "page_end": 21,
                    "brand": "比亚迪",
                    "model": "唐",
                    "system": "traction_battery",
                },
                {
                    "chunk_id": "chk_tang_high_voltage_overview",
                    "document_id": "doc_tang_overview",
                    "chunk_type": "system_overview",
                    "text": "高压电器系统分布与高压部件概览。",
                    "source_file": "比亚迪-唐高压电器系统技术培训课件-1.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/tang/system/traction_battery/doc_type/repair_manual/tang-high-voltage-overview.pdf",
                    "page_start": 3,
                    "page_end": 3,
                    "brand": "比亚迪",
                    "model": "唐",
                    "system": "traction_battery",
                },
            ]
            chunks_path.write_text(
                "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in chunks),
                encoding="utf-8",
            )
            entity_path.write_text(
                json.dumps(
                    {
                        "entities": [
                            {
                                "entity_id": "safety.high_voltage_interlock",
                                "entity_type": "safety_feature",
                                "canonical_name": "高压互锁",
                                "synonyms": ["高压互锁", "HVIL", "高压互锁回路", "互锁回路"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("REPAIR_ENTITY_SYNONYMS_PATH")
            os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = str(entity_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps({"question": "唐高压互锁", "top_k": 5}, ensure_ascii=False)
                    conn.request("POST", "/query", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            finally:
                if previous is None:
                    os.environ.pop("REPAIR_ENTITY_SYNONYMS_PATH", None)
                else:
                    os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = previous

            self.assertEqual(response.status, 200)
            self.assertEqual(payload["answer_mode"], "evidence_only")
            self.assertTrue(payload["evidence"])
            self.assertEqual(payload["evidence"][0]["chunk_id"], "chk_tang_hvil")
            self.assertIn("高压互锁", payload["evidence"][0]["text"])

    def test_query_prefers_fuse_reference_entity_hit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            entity_path = Path(temp_dir) / "repair_entity_synonyms.cn.json"
            chunks = [
                {
                    "chunk_id": "chk_fuse_reference",
                    "document_id": "doc_fuse_reference",
                    "chunk_type": "wiring",
                    "text": "保险丝 F10 为 EPB 控制器供电，保险丝盒位置与额定电流见下表。",
                    "section_title": "保险丝盒",
                    "source_file": "epb-fuse.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/electrical/doc_type/repair_manual/epb-fuse.pdf",
                    "page_start": 4,
                    "page_end": 4,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "electrical",
                    "metadata": {
                        "detected_values": {"wiring_refs": ["F10"]},
                        "extracted_entities": [
                            {"entity_type": "fuse_id", "value": "F10", "normalized_value": "F10", "raw_text": "F10", "confidence": 0.9, "source": "regex"},
                        ],
                    },
                },
                {
                    "chunk_id": "chk_power_overview",
                    "document_id": "doc_power_overview",
                    "chunk_type": "system_overview",
                    "text": "车身电源分配与供电概览，检查电源与电路状态。",
                    "source_file": "power-overview.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/inbox/power-overview.pdf",
                    "page_start": 2,
                    "page_end": 2,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "electrical",
                },
            ]
            chunks_path.write_text(
                "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in chunks),
                encoding="utf-8",
            )
            entity_path.write_text(
                json.dumps(
                    {
                        "entities": [
                            {
                                "entity_id": "reference.fuse_reference",
                                "entity_type": "reference",
                                "canonical_name": "保险丝",
                                "synonyms": ["保险丝", "熔断器", "保险位"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("REPAIR_ENTITY_SYNONYMS_PATH")
            os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = str(entity_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps({"question": "秦保险丝F10", "top_k": 5}, ensure_ascii=False)
                    conn.request("POST", "/query", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            finally:
                if previous is None:
                    os.environ.pop("REPAIR_ENTITY_SYNONYMS_PATH", None)
                else:
                    os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = previous

            self.assertEqual(response.status, 200)
            self.assertEqual(payload["answer_mode"], "evidence_only")
            self.assertTrue(payload["evidence"])
            self.assertEqual(payload["evidence"][0]["chunk_id"], "chk_fuse_reference")

    def test_query_prefers_connector_reference_entity_hit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            entity_path = Path(temp_dir) / "repair_entity_synonyms.cn.json"
            chunks = [
                {
                    "chunk_id": "chk_connector_reference",
                    "document_id": "doc_connector_reference",
                    "chunk_type": "wiring",
                    "text": "连接器 EPB-C1 端子 A12 通过保险丝 F10 供电，继电器 R1 控制。",
                    "section_title": "连接器视图",
                    "source_file": "epb-connector.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/electrical/doc_type/repair_manual/epb-connector.pdf",
                    "page_start": 4,
                    "page_end": 4,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "electrical",
                    "metadata": {
                        "detected_values": {"wiring_refs": ["EPB-C1", "A12"]},
                        "extracted_entities": [
                            {"entity_type": "connector_id", "value": "EPB-C1", "normalized_value": "EPB-C1", "raw_text": "EPB-C1", "confidence": 0.93, "source": "regex"},
                            {"entity_type": "terminal_id", "value": "A12", "normalized_value": "A12", "raw_text": "A12", "confidence": 0.92, "source": "regex"},
                        ],
                    },
                },
                {
                    "chunk_id": "chk_harness_check",
                    "document_id": "doc_harness_check",
                    "chunk_type": "procedure",
                    "text": "检查线束与端子压接状态，确认电路无松脱。",
                    "source_file": "harness-check.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/inbox/harness-check.pdf",
                    "page_start": 5,
                    "page_end": 5,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "electrical",
                },
            ]
            chunks_path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in chunks), encoding="utf-8")
            entity_path.write_text(
                json.dumps(
                    {
                        "entities": [
                            {
                                "entity_id": "reference.connector_reference",
                                "entity_type": "reference",
                                "canonical_name": "连接器",
                                "synonyms": ["连接器", "插接器", "接插件", "插头"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("REPAIR_ENTITY_SYNONYMS_PATH")
            os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = str(entity_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps({"question": "秦连接器EPB-C1", "top_k": 5}, ensure_ascii=False)
                    conn.request("POST", "/query", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            finally:
                if previous is None:
                    os.environ.pop("REPAIR_ENTITY_SYNONYMS_PATH", None)
                else:
                    os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = previous

            self.assertEqual(response.status, 200)
            self.assertEqual(payload["answer_mode"], "evidence_only")
            self.assertTrue(payload["evidence"])
            self.assertEqual(payload["evidence"][0]["chunk_id"], "chk_connector_reference")

    def test_query_prefers_relay_reference_entity_hit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            entity_path = Path(temp_dir) / "repair_entity_synonyms.cn.json"
            chunks = [
                {
                    "chunk_id": "chk_relay_reference",
                    "document_id": "doc_relay_reference",
                    "chunk_type": "wiring",
                    "text": "继电器 R1 控制 EPB 电机供电，继电器线圈搭铁由控制器驱动。",
                    "section_title": "继电器控制回路",
                    "source_file": "epb-relay.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/electrical/doc_type/repair_manual/epb-relay.pdf",
                    "page_start": 6,
                    "page_end": 6,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "electrical",
                    "metadata": {
                        "detected_values": {"wiring_refs": ["R1"]},
                        "extracted_entities": [
                            {"entity_type": "relay_id", "value": "R1", "normalized_value": "R1", "raw_text": "R1", "confidence": 0.88, "source": "regex"},
                        ],
                    },
                },
                {
                    "chunk_id": "chk_control_logic",
                    "document_id": "doc_control_logic",
                    "chunk_type": "system_overview",
                    "text": "控制电路逻辑说明，确认供电与控制信号时序。",
                    "source_file": "control-logic.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/inbox/control-logic.pdf",
                    "page_start": 8,
                    "page_end": 8,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "electrical",
                },
            ]
            chunks_path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in chunks), encoding="utf-8")
            entity_path.write_text(
                json.dumps(
                    {
                        "entities": [
                            {
                                "entity_id": "reference.relay_reference",
                                "entity_type": "reference",
                                "canonical_name": "继电器",
                                "synonyms": ["继电器", "主继电器", "控制继电器"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("REPAIR_ENTITY_SYNONYMS_PATH")
            os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = str(entity_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps({"question": "秦继电器R1", "top_k": 5}, ensure_ascii=False)
                    conn.request("POST", "/query", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            finally:
                if previous is None:
                    os.environ.pop("REPAIR_ENTITY_SYNONYMS_PATH", None)
                else:
                    os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = previous

            self.assertEqual(response.status, 200)
            self.assertEqual(payload["answer_mode"], "evidence_only")
            self.assertTrue(payload["evidence"])
            self.assertEqual(payload["evidence"][0]["chunk_id"], "chk_relay_reference")

    def test_query_prefers_ground_point_reference_entity_hit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            entity_path = Path(temp_dir) / "repair_entity_synonyms.cn.json"
            chunks = [
                {
                    "chunk_id": "chk_ground_point_reference",
                    "document_id": "doc_ground_point_reference",
                    "chunk_type": "wiring",
                    "text": "搭铁点 G104 位于左前纵梁内侧，检查搭铁点 G104 电阻与紧固状态。",
                    "section_title": "搭铁点位置图",
                    "source_file": "ground-point.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/electrical/doc_type/repair_manual/ground-point.pdf",
                    "page_start": 9,
                    "page_end": 9,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "electrical",
                    "metadata": {
                        "detected_values": {"wiring_refs": ["G104"]},
                        "extracted_entities": [
                            {"entity_type": "ground_point", "value": "G104", "normalized_value": "G104", "raw_text": "G104", "confidence": 0.9, "source": "regex"},
                        ],
                    },
                },
                {
                    "chunk_id": "chk_generic_ground",
                    "document_id": "doc_generic_ground",
                    "chunk_type": "procedure",
                    "text": "检查供电与接地线路是否正常，确认线束无腐蚀。",
                    "source_file": "generic-ground.pdf",
                    "source_uri": "oss://repair-knowledge-dev/raw/inbox/generic-ground.pdf",
                    "page_start": 7,
                    "page_end": 7,
                    "brand": "比亚迪",
                    "model": "秦",
                    "system": "electrical",
                },
            ]
            chunks_path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in chunks), encoding="utf-8")
            entity_path.write_text(
                json.dumps(
                    {
                        "entities": [
                            {
                                "entity_id": "reference.ground_point_reference",
                                "entity_type": "reference",
                                "canonical_name": "搭铁点",
                                "synonyms": ["搭铁点", "搭铁", "接地点", "地线点"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("REPAIR_ENTITY_SYNONYMS_PATH")
            os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = str(entity_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps({"question": "秦搭铁点G104", "top_k": 5}, ensure_ascii=False)
                    conn.request("POST", "/query", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            finally:
                if previous is None:
                    os.environ.pop("REPAIR_ENTITY_SYNONYMS_PATH", None)
                else:
                    os.environ["REPAIR_ENTITY_SYNONYMS_PATH"] = previous

            self.assertEqual(response.status, 200)
            self.assertEqual(payload["answer_mode"], "evidence_only")
            self.assertTrue(payload["evidence"])
            self.assertEqual(payload["evidence"][0]["chunk_id"], "chk_ground_point_reference")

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

    def test_exact_repair_code_query_does_not_suggest_vehicle_filters(self) -> None:
        query_intent = {
            "normalized_query": "C113486",
            "vehicle_intent": {
                "matched": True,
                "best": {
                    "brand_name_cn": "零跑",
                    "series_name_cn": "C11",
                },
            },
            "repair_intent": {"system": None, "material_unit_type": None},
        }

        self.assertTrue(_is_exact_repair_code_query(query_intent))
        self.assertEqual(_suggest_filters_from_query_intent(query_intent), {})
        self.assertEqual(_merge_filters_with_suggested({}, {}, query_intent), {})

    def test_non_code_vehicle_query_still_suggests_brand(self) -> None:
        query_intent = {
            "normalized_query": "埃安Y识别信息",
            "vehicle_intent": {
                "matched": True,
                "best": {
                    "brand_name_cn": "埃安",
                    "series_name_cn": "Y",
                },
            },
            "repair_intent": {"system": None, "material_unit_type": None},
        }

        self.assertFalse(_is_exact_repair_code_query(query_intent))
        self.assertEqual(_suggest_filters_from_query_intent(query_intent), {"brand": "埃安", "model": "Y"})
        self.assertEqual(_merge_filters_with_suggested({}, {}, query_intent), {"brand": "埃安"})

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

    def test_query_suppresses_relaxed_wrong_brand_results_for_explicit_vehicle(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            chunks_path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "chunk_id": "chk_wrong_byd_manual",
                                "document_id": "doc_wrong_byd_manual",
                                "chunk_type": "warning",
                                "text": "如何使用本手册 使用本手册前请先阅读注意事项。",
                                "source_file": "5aev-srs系统-1.pdf",
                                "source_uri": "oss://repair-knowledge-dev/raw/byd/qin/electrical/5aev-srs系统-1.pdf",
                                "page_start": 10,
                                "page_end": 10,
                                "brand": "比亚迪",
                                "model": "秦",
                                "system": "electrical",
                                "year": "2018",
                            },
                            ensure_ascii=False,
                        ),
                        json.dumps(
                            {
                                "chunk_id": "chk_wrong_bmw_manual",
                                "document_id": "doc_wrong_bmw_manual",
                                "chunk_type": "text",
                                "text": "本手册说明如何使用诊断资料。",
                                "source_file": "bmw-manual.pdf",
                                "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/bmw-manual.pdf",
                                "page_start": 3,
                                "page_end": 3,
                                "brand": "bmw",
                                "model": "2020",
                                "system": "b48",
                                "year": "2020",
                            },
                            ensure_ascii=False,
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            trace_path = Path(temp_dir) / "traces.jsonl"
            previous_trace = os.environ.get("RETRIEVAL_TRACE_PATH")
            os.environ["RETRIEVAL_TRACE_PATH"] = str(trace_path)
            try:
                handler = create_handler(chunks_path)
                server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
                host, port = server.server_address
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    conn = HTTPConnection(host, port)
                    body = json.dumps(
                        {
                            "question": "埃安y21年如何使用本手册",
                            "filters": {"brand": "埃安"},
                            "top_k": 5,
                        },
                        ensure_ascii=False,
                    )
                    conn.request(
                        "POST",
                        "/query",
                        body=body.encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                    )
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

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["answer_mode"], "insufficient_evidence")
        self.assertEqual(payload["evidence"], [])
        self.assertEqual(payload["material_units"], [])
        self.assertEqual(payload["verification"]["status"], "insufficient_evidence")
        self.assertIn("relaxed_results_vehicle_mismatch", [item["code"] for item in payload["verification"]["issues"]])
        self.assertEqual(payload["relaxed_from_filters"], {"brand": "埃安"})
        self.assertTrue(payload["query_clarification"]["need_clarification"])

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
        self.assertEqual(payload["scope"], "all_fuel_types")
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

        self.assertEqual(summary["scope"], "all_fuel_types")
        self.assertTrue(match["vehicle_intent"]["matched"])
        self.assertEqual(match["suggested_filters"]["brand"], "比亚迪")

    def test_upload_schema_keeps_brand_origin_and_hides_vehicle_class(self) -> None:
        schema = _upload_schema()

        self.assertNotIn("vehicle_classes", schema)
        self.assertIn("国产品牌", [item["label"] for item in schema["brand_origins"]])

    def test_upload_schema_sorts_brands_by_pinyin_key(self) -> None:
        schema = _upload_schema()
        labels = [item["label"] for item in schema["brands"]]

        self.assertLess(labels.index("比亚迪"), labels.index("特斯拉"))

    def test_upload_schema_splits_family_and_model_options(self) -> None:
        schema = _upload_schema()
        families = [item for item in schema["families"] if item["brand"] == "比亚迪"]
        qin_models = [
            item["label"]
            for item in schema["models"]
            if item["brand"] == "比亚迪" and item["family"] == "秦"
        ]

        self.assertIn("秦", [item["label"] for item in families])
        self.assertIn("秦 PLUS DM-i", qin_models)
        self.assertTrue(all(item.get("family") for item in schema["models"]))

    def test_upload_schema_orders_doc_type_and_system_fallback_options(self) -> None:
        schema = _upload_schema()
        system_values = [item["value"] for item in schema["systems"]]
        doc_type_values = [item["value"] for item in schema["doc_types"]]

        self.assertEqual(system_values[0], "general_material")
        self.assertEqual(system_values[-1], "other_system")
        self.assertEqual(doc_type_values[0], "repair_manual")
        self.assertEqual(doc_type_values[-1], "other_material")

    def test_options_returns_cors_headers(self) -> None:
        conn = HTTPConnection(self.host, self.port)
        conn.request("OPTIONS", "/query")
        response = conn.getresponse()
        response.read()

        self.assertEqual(response.status, 204)
        self.assertEqual(response.getheader("Access-Control-Allow-Origin"), "*")
        self.assertIn("POST", response.getheader("Access-Control-Allow-Methods"))
        self.assertIn("Range", response.getheader("Access-Control-Allow-Headers"))
        self.assertIn("Content-Range", response.getheader("Access-Control-Expose-Headers"))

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
        self.assertTrue(response.getheader("Content-Disposition", "").startswith("inline;"))
        self.assertEqual(response.getheader("Accept-Ranges"), "bytes")
        self.assertTrue(body.startswith(b"%PDF"))

    def test_manual_endpoint_supports_pdf_range_requests(self) -> None:
        source_path = ROOT / "data" / "web-parse-latest" / "manual-range-test.pdf"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(b"%PDF-1.4\nmanual bytes")
        self.addCleanup(lambda: source_path.unlink(missing_ok=True))

        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/manuals/manual-range-test.pdf", headers={"Range": "bytes=0-7"})
        response = conn.getresponse()
        body = response.read()

        self.assertEqual(response.status, 206)
        self.assertEqual(response.getheader("Content-Type"), "application/pdf")
        self.assertEqual(response.getheader("Content-Range"), f"bytes 0-7/{source_path.stat().st_size}")
        self.assertEqual(response.getheader("Accept-Ranges"), "bytes")
        self.assertEqual(body, b"%PDF-1.4")

    def test_manual_endpoint_download_query_uses_attachment(self) -> None:
        source_path = ROOT / "data" / "web-parse-latest" / "manual-download-test.pdf"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(b"%PDF-1.4\nmanual bytes")
        self.addCleanup(lambda: source_path.unlink(missing_ok=True))

        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/manuals/manual-download-test.pdf?download=1")
        response = conn.getresponse()
        response.read()

        self.assertEqual(response.status, 200)
        self.assertTrue(response.getheader("Content-Disposition", "").startswith("attachment;"))

    def test_document_endpoint_serves_local_docx(self) -> None:
        source_path = ROOT / "data" / "web-parse-latest" / "manual-open-test.docx"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(b"PK\x03\x04docx-bytes")
        self.addCleanup(lambda: source_path.unlink(missing_ok=True))

        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/documents/manual-open-test.docx")
        response = conn.getresponse()
        body = response.read()

        self.assertEqual(response.status, 200)
        self.assertEqual(
            response.getheader("Content-Type"),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        self.assertTrue(body.startswith(b"PK\x03\x04"))

    def test_manual_viewer_serves_html_page_reader(self) -> None:
        source_path = ROOT / "data" / "web-parse-latest" / "manual-viewer-test.pdf"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(b"%PDF-1.4\nmanual bytes")
        cache_key = _page_image_cache_key(source_path.name, str(source_path))
        image_dir = ROOT / "data" / "page-images" / cache_key
        image_dir.mkdir(parents=True, exist_ok=True)
        image_path = image_dir / "page-0003.png"
        image_path.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.addCleanup(lambda: source_path.unlink(missing_ok=True))
        self.addCleanup(lambda: image_path.unlink(missing_ok=True))

        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/manual-viewer/manual-viewer-test.pdf?page=3")
        response = conn.getresponse()
        body = response.read().decode("utf-8")

        self.assertEqual(response.status, 200)
        self.assertIn("text/html", response.getheader("Content-Type"))
        self.assertIn("第 3 页", body)
        self.assertIn(f"/page-images/{cache_key}/page-0003.png", body)
        self.assertIn("/manual-open/manual-viewer-test.pdf", body)
        self.assertIn(">打开 PDF 原文件</a>", body)
        self.assertNotIn('target="_blank"', body)

    def test_manual_open_endpoint_serves_stable_html_wrapper(self) -> None:
        source_path = ROOT / "data" / "web-parse-latest" / "manual-open-wrapper-test.pdf"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(b"%PDF-1.4\nmanual bytes")
        self.addCleanup(lambda: source_path.unlink(missing_ok=True))

        conn = HTTPConnection(self.host, self.port)
        conn.request("GET", "/manual-open/manual-open-wrapper-test.pdf")
        response = conn.getresponse()
        body = response.read().decode("utf-8")

        self.assertEqual(response.status, 200)
        self.assertIn("text/html", response.getheader("Content-Type"))
        self.assertIn('<iframe src="/manuals/manual-open-wrapper-test.pdf"', body)
        self.assertIn('href="/manuals/manual-open-wrapper-test.pdf"', body)
        self.assertIn('href="/manuals/manual-open-wrapper-test.pdf?download=1"', body)

    def test_parse_http_byte_range(self) -> None:
        self.assertEqual(_parse_http_byte_range("bytes=0-99", 1000), (0, 99))
        self.assertEqual(_parse_http_byte_range("bytes=100-", 1000), (100, 999))
        self.assertEqual(_parse_http_byte_range("bytes=-50", 1000), (950, 999))
        self.assertIsNone(_parse_http_byte_range("items=0-99", 1000))
        self.assertIsNone(_parse_http_byte_range("bytes=1000-1001", 1000))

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

    def test_parse_multipart_upload_accepts_docx(self) -> None:
        boundary = "----repair-boundary"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="manual.docx"\r\n'
            "Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document\r\n\r\n"
        ).encode("utf-8") + b"PK\x03\x04docx bytes\r\n" + (
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        upload = _parse_multipart_upload(
            body,
            f"multipart/form-data; boundary={boundary}",
        )

        self.assertEqual(upload["filename"], "manual.docx")
        self.assertTrue(upload["content"].startswith(b"PK\x03\x04"))

    def test_parse_multipart_upload_accepts_png(self) -> None:
        boundary = "----repair-boundary"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="diagram.png"\r\n'
            "Content-Type: image/png\r\n\r\n"
        ).encode("utf-8") + b"\x89PNG\r\n\x1a\nmock image bytes\r\n" + (
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        upload = _parse_multipart_upload(
            body,
            f"multipart/form-data; boundary={boundary}",
        )

        self.assertEqual(upload["filename"], "diagram.png")
        self.assertTrue(upload["content"].startswith(b"\x89PNG"))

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

    def test_parse_multipart_upload_reports_supported_suffixes(self) -> None:
        boundary = "----repair-boundary"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="slides.pptx"\r\n'
            "Content-Type: application/vnd.openxmlformats-officedocument.presentationml.presentation\r\n\r\n"
            "fake pptx\r\n"
            f"--{boundary}--\r\n"
        ).encode("utf-8")

        with self.assertRaisesRegex(ValueError, r"Supported suffixes: .*\.docx.*\.png.*\.xlsx"):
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
                "family": "qin",
                "model": "qin",
                "system": "epb",
                "doc_type": "repair_manual",
            },
        )

        self.assertTrue(key.startswith("raw/brand/byd/series/qin/system/epb/doc_type/repair_manual/hac-epb维修手册-最新--"))
        self.assertTrue(key.endswith(".pdf"))

    def test_build_upload_object_key_falls_back_to_inbox_without_family(self) -> None:
        key = _build_upload_object_key(
            "HAC-EPB维修手册（最新）.pdf",
            {
                "brand": "byd",
                "system": "epb",
                "doc_type": "repair_manual",
            },
        )

        self.assertTrue(key.startswith("raw/inbox/hac-epb维修手册-最新--"))

    def test_document_registry_record_can_attach_to_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            registry_path = Path(temp_dir) / "document_registry.jsonl"
            previous = os.environ.get("DOCUMENT_REGISTRY_PATH")
            os.environ["DOCUMENT_REGISTRY_PATH"] = str(registry_path)
            try:
                record = _upsert_upload_registry_record(
                    filename="HAC-EPB维修手册（最新）.pdf",
                    object_key="raw/brand/byd/series/qin/system/epb/doc_type/repair_manual/hac-epb.pdf",
                    file_size_bytes=123456,
                    metadata=_clean_upload_metadata(
                        {
                            "brand": "byd",
                            "brand_label": "比亚迪",
                            "family": "qin",
                            "family_label": "秦",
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
                    "document_id": _document_id_from_object_key("raw/brand/byd/series/qin/system/epb/doc_type/repair_manual/hac-epb.pdf"),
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
        self.assertEqual(record["file_size_bytes"], 123456)
        self.assertEqual(enriched["document"]["manual_link"], record["manual_link"])

    def test_document_registry_falls_back_to_evidence_manual_summary(self) -> None:
        evidence = {
            "source_file": "SSP489_Q5混合动力_CN.pdf",
            "source_uri": "oss://repair-knowledge-dev/raw/brand-audi/q5/electric_drive/system_overview/SSP489_Q5混合动力_CN.pdf",
            "page_start": 44,
            "page_end": 44,
            "brand": "奥迪",
            "model": "Q5",
            "system": "混合动力",
            "doc_type": "系统说明",
        }

        enriched = _attach_document_registry(evidence, {"by_source_uri": {}, "by_document_id": {}})

        self.assertEqual(enriched["document"]["source_file"], "SSP489_Q5混合动力_CN.pdf")
        self.assertEqual(enriched["document"]["title"], "SSP489_Q5混合动力_CN")
        self.assertEqual(enriched["document"]["manual_link"], evidence["source_uri"])

    def test_metadata_from_source_uri_supports_new_canonical_prefix(self) -> None:
        metadata = _metadata_from_source_uri(
            "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/epb/doc_type/repair_manual/manual.pdf"
        )

        self.assertEqual(
            metadata,
            {
                "brand": "byd",
                "model": "qin",
                "system": "epb",
                "doc_type": "repair_manual",
            },
        )

    def test_metadata_from_source_uri_keeps_legacy_prefix_compatibility(self) -> None:
        metadata = _metadata_from_source_uri(
            "oss://repair-knowledge-dev/raw/byd/qin/epb/repair_manual/manual.pdf"
        )

        self.assertEqual(
            metadata,
            {
                "brand": "byd",
                "model": "qin",
                "system": "epb",
                "doc_type": "repair_manual",
            },
        )

    def test_dedupe_evidence_results_collapses_same_manual_page_uploads(self) -> None:
        evidence = [
            {
                "chunk_id": "a",
                "source_file": "SSP489_Q5混合动力_CN.pdf",
                "source_uri": "oss://bucket/raw/a/SSP489_Q5混合动力_CN.pdf",
                "page_start": 44,
                "page_end": 44,
                "score": 10,
            },
            {
                "chunk_id": "b",
                "source_file": "ssp489_q5混合动力_cn--20260521120000-74c885fb.pdf",
                "source_uri": "oss://bucket/raw/b/ssp489_q5混合动力_cn--20260521120000-74c885fb.pdf",
                "page_start": 44,
                "page_end": 44,
                "score": 9,
            },
            {
                "chunk_id": "c",
                "source_file": "SSP489_Q5混合动力_CN.pdf",
                "source_uri": "oss://bucket/raw/a/SSP489_Q5混合动力_CN.pdf",
                "page_start": 45,
                "page_end": 45,
                "score": 8,
            },
        ]

        deduped = _dedupe_evidence_results(evidence)

        self.assertEqual([item["chunk_id"] for item in deduped], ["a", "c"])

    def test_expand_diagnostic_page_group_adds_next_page(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            chunks_path = Path(temp_dir) / "combined_chunks.jsonl"
            source_uri = "oss://repair-knowledge-dev/raw/byd/qin/window_control/repair_manual/window.pdf"
            page7 = {
                "chunk_id": "chk_window_page_7",
                "document_id": "doc_window",
                "chunk_type": "wiring",
                "text": "故障症状表 整个窗控系统不工作 玻璃升降器电机电源电路",
                "source_file": "window.pdf",
                "source_uri": source_uri,
                "page_start": 7,
                "page_end": 7,
            }
            page8 = {
                "chunk_id": "chk_window_page_8",
                "document_id": "doc_window",
                "chunk_type": "spec_table",
                "text": "终端诊断 11~14V 小于 1V",
                "source_file": "window.pdf",
                "source_uri": source_uri,
                "page_start": 8,
                "page_end": 8,
            }
            chunks_path.write_text(
                "\n".join(json.dumps(item, ensure_ascii=False) for item in (page7, page8)),
                encoding="utf-8",
            )

            expanded = _expand_diagnostic_page_group(
                [page7],
                _load_chunk_index(chunks_path),
                ROOT,
                {"by_source_uri": {}, "by_document_id": {}, "records": []},
                {"by_chunk_id": {}, "by_unit_id": {}},
                limit=5,
            )

        self.assertEqual([item["page_start"] for item in expanded], [7, 8])
        self.assertEqual(expanded[1]["page_group_reason"], "diagnostic_entry_next_page")

    def test_find_upload_duplicate_candidates_by_name_and_size(self) -> None:
        registry = {
            "records": [
                {
                    "document_id": "doc_hac_epb",
                    "title": "HAC-EPB维修手册（最新）",
                    "source_file": "HAC-EPB维修手册（最新）.pdf",
                    "file_size_bytes": 123456,
                    "manual_link": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/epb/doc_type/repair_manual/manual.pdf",
                    "brand": "比亚迪",
                    "model": "秦",
                    "system_label": "电子驻车",
                    "doc_type_label": "维修手册",
                    "review_status": "declared_pending_parse_check",
                }
            ]
        }

        matches = _find_upload_duplicate_candidates(
            filename="HAC-EPB维修手册（最新）.pdf",
            size=123456,
            registry=registry,
        )

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["document_id"], "doc_hac_epb")
        self.assertIn("文件名完全相同", matches[0]["match_reasons"])
        self.assertIn("文件大小相同", matches[0]["match_reasons"])

    def test_find_upload_duplicate_candidates_by_title_even_when_filename_changes(self) -> None:
        registry = {
            "records": [
                {
                    "document_id": "doc_hac_epb",
                    "title": "HAC-EPB维修手册（最新）",
                    "source_file": "manual-renamed.pdf",
                    "file_size_bytes": 123456,
                    "manual_link": "oss://repair-knowledge-dev/raw/brand/byd/series/qin/system/epb/doc_type/repair_manual/manual.pdf",
                }
            ]
        }

        matches = _find_upload_duplicate_candidates(
            filename="completely-different-name.pdf",
            size=None,
            title="HAC-EPB维修手册（最新）",
            registry=registry,
        )

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["document_id"], "doc_hac_epb")
        self.assertIn("手册标题相同", matches[0]["match_reasons"])

    def test_upload_duplicates_endpoint_returns_registry_matches(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            registry_path = Path(temp_dir) / "document_registry.jsonl"
            registry_path.write_text(
                json.dumps(
                    {
                        "document_id": "doc_existing",
                        "title": "HAC-EPB维修手册（最新）",
                        "source_file": "HAC-EPB维修手册（最新）.pdf",
                        "file_size_bytes": 123456,
                        "manual_link": "oss://repair-knowledge-dev/raw/byd/qin/epb/manual.pdf",
                        "brand": "比亚迪",
                        "model": "秦",
                        "system_label": "电子驻车",
                        "doc_type_label": "维修手册",
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            previous = os.environ.get("DOCUMENT_REGISTRY_PATH")
            os.environ["DOCUMENT_REGISTRY_PATH"] = str(registry_path)
            try:
                conn = HTTPConnection(self.host, self.port)
                body = json.dumps(
                    {
                        "filename": "HAC-EPB维修手册（最新）.pdf",
                        "size": 123456,
                        "title": "HAC-EPB维修手册（最新）",
                    },
                    ensure_ascii=False,
                )
                conn.request("POST", "/upload/duplicates", body=body.encode("utf-8"), headers={"Content-Type": "application/json"})
                response = conn.getresponse()
                payload = json.loads(response.read().decode("utf-8"))
            finally:
                if previous is None:
                    os.environ.pop("DOCUMENT_REGISTRY_PATH", None)
                else:
                    os.environ["DOCUMENT_REGISTRY_PATH"] = previous

        self.assertEqual(response.status, 200)
        self.assertEqual(payload["duplicate_count"], 1)
        self.assertEqual(payload["title"], "HAC-EPB维修手册（最新）")
        self.assertEqual(payload["duplicates"][0]["document_id"], "doc_existing")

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
        # Unit tests must not download real cloud indexes into the demo data.
        for failure, expected_status in ((None, 200), (RuntimeError("fixture sync failure"), 500)):
            with self.subTest(status=expected_status), patch(
                "api_query.app._sync_cloud_chunks", side_effect=failure
            ) as sync:
                conn = HTTPConnection(self.host, self.port, timeout=10)
                try:
                    conn.request("POST", "/sync")
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    conn.close()
                self.assertEqual(response.status, expected_status)
                sync.assert_called_once_with(CHUNKS_PATH)
                if failure is None:
                    self.assertEqual(payload["status"], "synced")
                    self.assertEqual(payload["chunk_count"], EXPECTED_CHUNK_COUNT)
                else:
                    self.assertIn("fixture sync failure", payload["error"])

    def test_sync_cloud_chunks_merges_local_parsed_chunks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            chunks_path = temp_root / "data" / "cloud-search" / "combined_chunks.jsonl"
            cloud_chunks_dir = chunks_path.parent / "chunks"
            local_parse_dir = temp_root / "data" / "web-parse-latest"
            cloud_chunks_dir.mkdir(parents=True)
            local_parse_dir.mkdir(parents=True)
            (cloud_chunks_dir / "cloud.chunks.jsonl").write_text(
                json.dumps(
                    {
                        "chunk_id": "chk_cloud",
                        "chunk_type": "text",
                        "text": "云端旧资料",
                        "source_file": "cloud.pdf",
                        "source_uri": "oss://bucket/chunks/cloud.pdf",
                        "page_start": 1,
                        "page_end": 1,
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            (local_parse_dir / "doc_hac_铁电池.chunks.jsonl").write_text(
                json.dumps(
                    {
                        "chunk_id": "chk_local_battery",
                        "chunk_type": "text",
                        "text": "秦乘用车维修手册 起动型铁电池",
                        "source_file": "hac-铁电池.pdf",
                        "source_uri": "oss://bucket/raw/hac-铁电池.pdf",
                        "page_start": 1,
                        "page_end": 1,
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

            with (
                patch("api_query.app.ROOT", temp_root),
                patch("api_query.app.subprocess.run") as run_mock,
            ):
                run_mock.return_value.returncode = 0
                run_mock.return_value.stdout = ""
                run_mock.return_value.stderr = ""
                _sync_cloud_chunks(chunks_path)

            merged = chunks_path.read_text(encoding="utf-8")

        self.assertIn("云端旧资料", merged)
        self.assertIn("起动型铁电池", merged)

    def test_parse_latest_endpoint_exists(self) -> None:
        report_uri = "oss://fixture/reports/task.json"
        parsed = {"status": "PARSED", "task_id": "fixture-task", "chunk_count": 1}
        for failure, expected_status in ((None, 200), (RuntimeError("fixture parse failure"), 500)):
            with self.subTest(status=expected_status), patch(
                "api_query.app._latest_ingest_report_uri", return_value=report_uri
            ) as latest, patch(
                "api_query.app._run_parse_worker", return_value=parsed, side_effect=failure
            ) as worker:
                conn = HTTPConnection(self.host, self.port, timeout=10)
                try:
                    conn.request("POST", "/parse-latest")
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    conn.close()
                self.assertEqual(response.status, expected_status)
                latest.assert_called_once_with()
                worker.assert_called_once_with(ROOT, report_uri)
                if failure is None:
                    self.assertEqual(payload, parsed)
                else:
                    self.assertIn("fixture parse failure", payload["error"])

    def test_tasks_endpoint_exists(self) -> None:
        tasks = [{"task_id": "fixture-task", "status": "PARSED"}]
        for failure, expected_status in ((None, 200), (RuntimeError("fixture task failure"), 500)):
            with self.subTest(status=expected_status), patch(
                "api_query.app._list_tasks", return_value=tasks, side_effect=failure
            ) as listing:
                conn = HTTPConnection(self.host, self.port, timeout=10)
                try:
                    conn.request("GET", "/tasks")
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    conn.close()
                self.assertEqual(response.status, expected_status)
                listing.assert_called_once_with()
                if failure is None:
                    self.assertEqual(payload["tasks"], tasks)
                else:
                    self.assertIn("fixture task failure", payload["error"])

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
