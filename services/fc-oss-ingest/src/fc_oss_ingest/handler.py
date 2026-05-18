from __future__ import annotations

from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import unquote_plus

from repair_schema import IngestTask, IngestTaskStatus


SUPPORTED_SUFFIXES = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".csv",
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
    ".html",
    ".htm",
}


def handle_event(event: dict[str, Any], repository: Any) -> dict[str, Any]:
    object_event = parse_oss_event(event)
    validate_object_key(object_event["object_key"])

    task_id = build_task_id(
        object_event["bucket"],
        object_event["object_key"],
        object_event["etag"],
    )

    existing = repository.find_by_task_id(task_id)
    if existing is not None:
        return {
            "created": False,
            "task": existing.to_dict(),
        }

    now = datetime.now(UTC).isoformat()
    task = IngestTask(
        task_id=task_id,
        bucket=object_event["bucket"],
        object_key=object_event["object_key"],
        etag=object_event["etag"],
        file_size=object_event["file_size"],
        status=IngestTaskStatus.PENDING,
        created_at=now,
        updated_at=now,
        error_message=None,
    )

    repository.save(task)
    return {
        "created": True,
        "task": task.to_dict(),
    }


def parse_oss_event(event: dict[str, Any]) -> dict[str, Any]:
    events = event.get("events")
    if not isinstance(events, list) or not events:
        raise ValueError("OSS event payload must contain a non-empty events list.")

    record = events[0]
    oss = record.get("oss", {})
    bucket = oss.get("bucket", {}).get("name")
    object_payload = oss.get("object", {})
    object_key = object_payload.get("key")
    etag = object_payload.get("eTag") or object_payload.get("etag")
    file_size = object_payload.get("size", 0)

    if not bucket or not object_key or not etag:
        raise ValueError("OSS event is missing bucket, object key, or etag.")

    try:
        normalized_size = int(file_size)
    except (TypeError, ValueError) as exc:
        raise ValueError("OSS object size must be an integer.") from exc

    return {
        "bucket": str(bucket),
        "object_key": unquote_plus(str(object_key)),
        "etag": str(etag).strip('"'),
        "file_size": normalized_size,
    }


def validate_object_key(object_key: str) -> None:
    suffix = PurePosixPath(object_key).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file type for object: {object_key}")


def build_task_id(bucket: str, object_key: str, etag: str) -> str:
    raw = f"{bucket}/{object_key}/{etag}"
    safe = "".join(char if char.isascii() and char.isalnum() else "_" for char in raw.lower())
    return f"tsk_{safe[:160]}"
