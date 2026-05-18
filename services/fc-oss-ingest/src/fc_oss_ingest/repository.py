from __future__ import annotations

import json
from pathlib import Path

from repair_schema import IngestTask, IngestTaskStatus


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
                    return _task_from_dict(payload)

        return None

    def save(self, task: IngestTask) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(task.to_dict(), ensure_ascii=False) + "\n")


def _task_from_dict(payload: dict) -> IngestTask:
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

