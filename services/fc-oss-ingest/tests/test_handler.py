from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "packages" / "schema"))
sys.path.insert(0, str(ROOT / "services" / "fc-oss-ingest" / "src"))

from fc_oss_ingest.handler import handle_event
from fc_oss_ingest.repository import JsonlTaskRepository


def sample_event() -> dict:
    return {
        "events": [
            {
                "eventName": "ObjectCreated:PutObject",
                "oss": {
                    "bucket": {
                        "name": "repair-knowledge",
                    },
                    "object": {
                        "key": "raw/bmw/2020/x5/service-manual.pdf",
                        "size": 1048576,
                        "eTag": "ABC123",
                    },
                },
            }
        ]
    }


class HandleEventTest(unittest.TestCase):
    def test_creates_ingest_task(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repository = JsonlTaskRepository(Path(temp_dir) / "tasks.jsonl")

            result = handle_event(sample_event(), repository)

            self.assertTrue(result["created"])
            self.assertEqual(result["task"]["bucket"], "repair-knowledge")
            self.assertEqual(
                result["task"]["object_key"],
                "raw/bmw/2020/x5/service-manual.pdf",
            )
            self.assertEqual(result["task"]["etag"], "ABC123")
            self.assertEqual(result["task"]["file_size"], 1048576)
            self.assertEqual(result["task"]["status"], "PENDING")

    def test_duplicate_event_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repository = JsonlTaskRepository(Path(temp_dir) / "tasks.jsonl")

            first = handle_event(sample_event(), repository)
            second = handle_event(sample_event(), repository)

            self.assertTrue(first["created"])
            self.assertFalse(second["created"])
            self.assertEqual(second["task"]["task_id"], first["task"]["task_id"])

    def test_rejects_unsupported_file_type(self) -> None:
        event = sample_event()
        event["events"][0]["oss"]["object"]["key"] = "raw/bmw/readme.exe"

        with tempfile.TemporaryDirectory() as temp_dir:
            repository = JsonlTaskRepository(Path(temp_dir) / "tasks.jsonl")

            with self.assertRaisesRegex(ValueError, "Unsupported file type"):
                handle_event(event, repository)

    def test_decodes_url_encoded_object_key(self) -> None:
        event = sample_event()
        event["events"][0]["oss"]["object"]["key"] = "raw/bmw/2020/B48+service+manual.pdf"

        with tempfile.TemporaryDirectory() as temp_dir:
            repository = JsonlTaskRepository(Path(temp_dir) / "tasks.jsonl")

            result = handle_event(event, repository)

            self.assertEqual(
                result["task"]["object_key"],
                "raw/bmw/2020/B48 service manual.pdf",
            )

    def test_chinese_filename_task_id_is_ascii_safe(self) -> None:
        event = sample_event()
        event["events"][0]["oss"]["bucket"]["name"] = "repair-knowledge-dev"
        event["events"][0]["oss"]["object"]["key"] = (
            "raw/bmw/2020/b48/ea888第二代发动机详解-20260518195936-090e17da.pdf"
        )
        event["events"][0]["oss"]["object"]["eTag"] = "22F8955832BFEDB96A76F27EE73FF454"

        with tempfile.TemporaryDirectory() as temp_dir:
            repository = JsonlTaskRepository(Path(temp_dir) / "tasks.jsonl")

            result = handle_event(event, repository)

            task_id = result["task"]["task_id"]
            self.assertTrue(task_id.isascii())
            self.assertIn("ea888", task_id)
            self.assertIn("090e17da", task_id)
            self.assertTrue(task_id.startswith("tsk_repair_knowledge_dev_raw_bmw_2020_b48_"))


if __name__ == "__main__":
    unittest.main()
