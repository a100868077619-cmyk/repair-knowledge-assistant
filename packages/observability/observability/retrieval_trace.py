from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any


def build_query_trace(
    *,
    question: str,
    filters: dict[str, Any],
    top_k: int,
    evidence: list[dict[str, Any]],
    verification: dict[str, Any],
    duration_ms: float,
    status: str = "ok",
    error: str | None = None,
) -> dict[str, Any]:
    return {
        "trace_id": f"qry_{uuid.uuid4().hex}",
        "created_at_epoch": round(time.time(), 3),
        "status": status,
        "question": question,
        "filters": filters,
        "top_k": top_k,
        "duration_ms": round(duration_ms, 3),
        "retrieved_count": len(evidence),
        "top_chunks": [_chunk_summary(chunk) for chunk in evidence],
        "verification": verification,
        "error": error,
    }


def write_query_trace(trace: dict[str, Any], path: str | Path) -> None:
    trace_path = Path(path)
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    with trace_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(trace, ensure_ascii=False, sort_keys=True) + "\n")


def _chunk_summary(chunk: dict[str, Any]) -> dict[str, Any]:
    return {
        "chunk_id": chunk.get("chunk_id"),
        "score": chunk.get("score"),
        "chunk_type": chunk.get("chunk_type"),
        "source_uri": chunk.get("source_uri"),
        "page_start": chunk.get("page_start"),
        "page_end": chunk.get("page_end"),
        "brand": chunk.get("brand"),
        "year": chunk.get("year"),
        "model": chunk.get("model"),
        "engine": chunk.get("engine"),
        "source_priority": chunk.get("source_priority"),
        "matched_terms": chunk.get("matched_terms", []),
    }
