from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "infra" / "aliyun"))

from cloud_search_sync import sync_chunks


class CloudSearchSyncImportTest(unittest.TestCase):
    def test_sync_entrypoint_is_importable(self) -> None:
        self.assertTrue(callable(sync_chunks))

    def test_sync_downloads_chunks_and_material_mappings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            work_dir = Path(temp_dir) / "cloud-search"
            output = work_dir / "combined_chunks.jsonl"
            mapping_output = work_dir / "combined_material_mappings.jsonl"

            def fake_run(command: list[str]) -> str:
                source = command[3]
                destination = Path(command[4])
                destination.mkdir(parents=True, exist_ok=True)
                if source.endswith("/chunks/"):
                    (destination / "doc_1.jsonl").write_text(
                        json.dumps({"chunk_id": "chk_1"}, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
                    return ""
                if source.endswith("/material-mappings/"):
                    (destination / "doc_1.jsonl").write_text(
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
                    return ""
                raise AssertionError(f"unexpected sync command: {command}")

            with patch("cloud_search_sync.run", side_effect=fake_run):
                result = sync_chunks(
                    aliyun=Path("aliyun"),
                    region="cn-beijing",
                    bucket="repair-knowledge-dev",
                    work_dir=work_dir,
                    output=output,
                    material_mappings_output=mapping_output,
                )

            self.assertEqual(result["chunk_file_count"], 1)
            self.assertEqual(result["material_mapping_file_count"], 1)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["chunk_id"], "chk_1")
            self.assertEqual(
                json.loads(mapping_output.read_text(encoding="utf-8"))["material_unit_id"],
                "material_1",
            )


if __name__ == "__main__":
    unittest.main()
