from __future__ import annotations

import json
import os
import base64
import hashlib
import hmac
from email.utils import formatdate
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from pathlib import PurePosixPath
from typing import Any
from urllib.request import Request, urlopen
from urllib.parse import unquote_plus


class IngestTaskStatus(str, Enum):
    PENDING = "PENDING"


@dataclass(frozen=True)
class IngestTask:
    task_id: str
    bucket: str
    object_key: str
    etag: str
    file_size: int
    status: IngestTaskStatus
    created_at: str
    updated_at: str
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["status"] = self.status.value
        return payload


SUPPORTED_SUFFIXES = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".csv",
    ".txt",
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
    ".html",
    ".htm",
}


def handler(event: bytes | str | dict[str, Any], context: Any) -> dict[str, Any]:
    payload = _load_event(event)
    task_store = os.environ.get("INGEST_TASK_STORE", "/tmp/repair-ingest/tasks.jsonl")
    repository = JsonlTaskRepository(task_store)
    result = handle_event(payload, repository)
    result["report"] = write_report_if_configured(result, context)
    print(json.dumps(result, ensure_ascii=False))
    return result


def _load_event(event: bytes | str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(event, bytes):
        return json.loads(event.decode("utf-8"))
    if isinstance(event, str):
        return json.loads(event)
    return event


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
        return {"created": False, "task": existing.to_dict()}

    now = datetime.now(timezone.utc).isoformat()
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
    return {"created": True, "task": task.to_dict()}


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

    return {
        "bucket": str(bucket),
        "object_key": unquote_plus(str(object_key)),
        "etag": str(etag).strip('"'),
        "file_size": int(file_size),
    }


def validate_object_key(object_key: str) -> None:
    suffix = PurePosixPath(object_key).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file type for object: {object_key}")


def build_task_id(bucket: str, object_key: str, etag: str) -> str:
    raw = f"{bucket}/{object_key}/{etag}"
    safe = "".join(char if char.isascii() and char.isalnum() else "_" for char in raw.lower())
    return f"tsk_{safe[:160]}"


class JsonlTaskRepository:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def find_by_task_id(self, task_id: str) -> IngestTask | None:
        if not self.path.exists():
            return None

        with self.path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                payload = json.loads(line)
                if payload["task_id"] == task_id:
                    return IngestTask(
                        task_id=payload["task_id"],
                        bucket=payload["bucket"],
                        object_key=payload["object_key"],
                        etag=payload["etag"],
                        file_size=int(payload["file_size"]),
                        status=IngestTaskStatus(payload["status"]),
                        created_at=payload["created_at"],
                        updated_at=payload["updated_at"],
                        error_message=payload.get("error_message"),
                    )
        return None

    def save(self, task: IngestTask) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(task.to_dict(), ensure_ascii=False) + "\n")


def write_report_if_configured(result: dict[str, Any], context: Any) -> dict[str, Any]:
    bucket = os.environ.get("REPORT_BUCKET") or result.get("task", {}).get("bucket")
    prefix = os.environ.get("REPORT_PREFIX", "reports/ingest-tasks/")
    endpoint = os.environ.get("OSS_ENDPOINT", "oss-cn-beijing.aliyuncs.com")
    if not bucket or not result.get("task"):
        return {"written": False, "reason": "missing bucket or task"}

    credentials = _get_credentials(context)
    if not credentials:
        return {
            "written": False,
            "reason": "no FC credentials found",
            "context_type": type(context).__name__ if context is not None else None,
            "context_attrs": sorted(dir(context)) if context is not None else [],
        }

    task_id = result["task"]["task_id"]
    object_key = f"{prefix.rstrip('/')}/{task_id}.json"
    body = json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8")
    try:
        _put_oss_object(
            endpoint=endpoint,
            bucket=bucket,
            object_key=object_key,
            body=body,
            credentials=credentials,
        )
    except Exception as exc:
        return {
            "written": False,
            "reason": str(exc),
            "object_uri": f"oss://{bucket}/{object_key}",
        }
    return {"written": True, "object_uri": f"oss://{bucket}/{object_key}"}


def _get_credentials(context: Any) -> dict[str, str] | None:
    credentials = getattr(context, "credentials", None) if context is not None else None
    if credentials is None:
        return None

    access_key_id = getattr(credentials, "access_key_id", None) or getattr(
        credentials, "accessKeyId", None
    )
    access_key_secret = getattr(credentials, "access_key_secret", None) or getattr(
        credentials, "accessKeySecret", None
    )
    security_token = getattr(credentials, "security_token", None) or getattr(
        credentials, "securityToken", None
    )
    if not access_key_id or not access_key_secret:
        return None
    return {
        "access_key_id": access_key_id,
        "access_key_secret": access_key_secret,
        "security_token": security_token or "",
    }


def _put_oss_object(
    endpoint: str,
    bucket: str,
    object_key: str,
    body: bytes,
    credentials: dict[str, str],
) -> None:
    content_type = "application/json"
    content_md5 = base64.b64encode(hashlib.md5(body).digest()).decode("ascii")
    date = formatdate(usegmt=True)
    canonicalized_headers = ""
    headers = {
        "Content-Type": content_type,
        "Content-MD5": content_md5,
        "Date": date,
    }
    if credentials.get("security_token"):
        token = credentials["security_token"]
        headers["x-oss-security-token"] = token
        canonicalized_headers = f"x-oss-security-token:{token}\n"

    resource = f"/{bucket}/{object_key}"
    string_to_sign = (
        f"PUT\n{content_md5}\n{content_type}\n{date}\n"
        f"{canonicalized_headers}{resource}"
    )
    digest = hmac.new(
        credentials["access_key_secret"].encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    signature = base64.b64encode(digest).decode("ascii")
    headers["Authorization"] = f"OSS {credentials['access_key_id']}:{signature}"

    url = f"https://{bucket}.{endpoint}/{object_key}"
    request = Request(url=url, data=body, headers=headers, method="PUT")
    with urlopen(request, timeout=10) as response:
        response.read()
