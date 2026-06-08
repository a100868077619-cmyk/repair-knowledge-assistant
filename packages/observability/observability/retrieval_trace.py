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
    query_intent: dict[str, Any] | None = None,
    candidate_counts: dict[str, int] | None = None,
    material_units: list[dict[str, Any]] | None = None,
    core_entities: list[dict[str, Any]] | None = None,
    core_entity_gate: dict[str, Any] | None = None,
    status: str = "ok",
    error: str | None = None,
) -> dict[str, Any]:
    return {
        "trace_id": f"qry_{uuid.uuid4().hex}",
        "created_at_epoch": round(time.time(), 3),
        "status": status,
        "question": question,
        "query_intent": query_intent or {},
        "filters": filters,
        "duration_ms": round(duration_ms, 3),
        "retrieval": {
            "top_k": top_k,
            "retrieved_count": len(evidence),
            "candidate_counts": _candidate_counts(candidate_counts),
            "core_entities": _core_entity_summaries(core_entities),
            "core_entity_gate": _core_entity_gate_summary(core_entity_gate),
            "top_chunks": [_chunk_summary(chunk) for chunk in evidence],
        },
        "verification": verification,
        "material_units": material_units or [],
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
        "document_id": chunk.get("document_id"),
        "score": chunk.get("score"),
        "rerank_score": chunk.get("rerank_score"),
        "rerank_reasons": chunk.get("rerank_reasons", []),
        "material_unit_id": chunk.get("material_unit_id"),
        "chunk_type": chunk.get("chunk_type"),
        "source_uri": chunk.get("source_uri"),
        "source_file": chunk.get("source_file"),
        "page_start": chunk.get("page_start"),
        "page_end": chunk.get("page_end"),
        "brand": chunk.get("brand"),
        "year": chunk.get("year"),
        "model": chunk.get("model"),
        "engine": chunk.get("engine"),
        "system": chunk.get("system"),
        "source_priority": chunk.get("source_priority"),
        "matched_terms": chunk.get("matched_terms", []),
    }


def _candidate_counts(candidate_counts: dict[str, int] | None) -> dict[str, int]:
    counts = {
        "metadata_filtered": 0,
        "sparse": 0,
        "vector": 0,
        "material_unit": 0,
        "reranked": 0,
    }
    if candidate_counts:
        for key in counts:
            counts[key] = int(candidate_counts.get(key, 0))
    return counts


def _core_entity_summaries(core_entities: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for entity in core_entities or []:
        summaries.append(
            {
                "entity_id": entity.get("entity_id"),
                "entity_type": entity.get("entity_type"),
                "canonical_name": entity.get("canonical_name"),
                "system_id": entity.get("system_id"),
                "matched_terms": entity.get("matched_terms", []),
            }
        )
    return summaries


def _core_entity_gate_summary(core_entity_gate: dict[str, Any] | None) -> dict[str, Any]:
    gate = core_entity_gate or {}
    return {
        "matched_query_entities": int(gate.get("matched_query_entities", 0)),
        "pre_filter_candidate_count": int(gate.get("pre_filter_candidate_count", 0)),
        "post_filter_candidate_count": int(gate.get("post_filter_candidate_count", 0)),
        "blocked_all_candidates": bool(gate.get("blocked_all_candidates", False)),
    }
