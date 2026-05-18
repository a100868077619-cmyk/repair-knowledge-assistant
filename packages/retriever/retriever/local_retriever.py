from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]+")

INTENT_HINTS = {
    "spec_table": {"capacity", "oil", "torque", "spec", "specification", "加注量", "容量", "扭矩", "规格"},
    "fluid_spec": {"capacity", "oil", "fluid", "coolant", "加注量", "容量", "机油", "冷却液"},
    "torque_spec": {"torque", "tighten", "nm", "扭矩", "拧紧"},
    "procedure": {"procedure", "replace", "remove", "install", "更换", "拆卸", "安装", "步骤"},
    "fault_code": {"fault", "code", "dtc", "故障码", "报码"},
    "warning": {"warning", "caution", "注意", "警告"},
    "wiring": {"wiring", "connector", "pin", "fuse", "relay", "电路", "插头", "针脚"},
    "maintenance_schedule": {"maintenance", "schedule", "service", "interval", "保养", "周期"},
    "parts_catalog": {"part", "parts", "catalog", "零件", "配件"},
}


@dataclass(frozen=True)
class RetrievalResult:
    chunk: dict[str, Any]
    score: float
    matched_terms: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "matched_terms": self.matched_terms,
            "chunk_id": self.chunk["chunk_id"],
            "chunk_type": self.chunk["chunk_type"],
            "text": self.chunk["text"],
            "source_file": self.chunk["source_file"],
            "source_uri": self.chunk["source_uri"],
            "page_start": self.chunk["page_start"],
            "page_end": self.chunk["page_end"],
            "section_title": self.chunk.get("section_title"),
            "brand": self.chunk.get("brand"),
            "year": self.chunk.get("year"),
            "year_start": self.chunk.get("year_start"),
            "year_end": self.chunk.get("year_end"),
            "model": self.chunk.get("model"),
            "engine": self.chunk.get("engine"),
            "engine_generation": self.chunk.get("engine_generation"),
            "transmission": self.chunk.get("transmission"),
            "market": self.chunk.get("market"),
            "language": self.chunk.get("language"),
            "system": self.chunk.get("system"),
            "subsystem": self.chunk.get("subsystem"),
            "doc_type": self.chunk.get("doc_type"),
            "source_type": self.chunk.get("source_type"),
            "source_priority": self.chunk.get("source_priority"),
            "document_confidence": self.chunk.get("document_confidence"),
            "parser_confidence": self.chunk.get("parser_confidence"),
            "ocr_confidence": self.chunk.get("ocr_confidence"),
        }


class LocalRetriever:
    def __init__(self, chunks: list[dict[str, Any]]) -> None:
        self.chunks = chunks

    @classmethod
    def from_jsonl(cls, path: str | Path) -> "LocalRetriever":
        chunks: list[dict[str, Any]] = []
        with Path(path).open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    chunks.append(json.loads(line))
        return cls(chunks)

    def search(
        self,
        query: str,
        filters: dict[str, str | None] | None = None,
        top_k: int = 5,
    ) -> list[RetrievalResult]:
        query_tokens = _tokenize(query)
        filtered_chunks = [
            chunk for chunk in self.chunks if _matches_filters(chunk, filters or {})
        ]

        results = [
            self._score_chunk(chunk, query, query_tokens)
            for chunk in filtered_chunks
        ]
        useful_results = [result for result in results if result.score > 0]
        return sorted(useful_results, key=lambda item: item.score, reverse=True)[:top_k]

    def _score_chunk(
        self,
        chunk: dict[str, Any],
        query: str,
        query_tokens: set[str],
    ) -> RetrievalResult:
        text = _searchable_text(chunk)
        text_tokens = _tokenize(text)
        matched_terms = sorted(query_tokens & text_tokens)

        overlap = len(matched_terms)
        coverage = overlap / max(len(query_tokens), 1)
        density = overlap / math.sqrt(max(len(text_tokens), 1))
        intent_bonus = _intent_bonus(query, chunk.get("chunk_type", ""))
        exact_bonus = _exact_value_bonus(query, text)
        score = round(coverage * 4 + density * 2 + intent_bonus + exact_bonus, 4)

        return RetrievalResult(
            chunk=chunk,
            score=score,
            matched_terms=matched_terms,
        )


def _matches_filters(chunk: dict[str, Any], filters: dict[str, str | None]) -> bool:
    for key, value in filters.items():
        if value is None or value == "":
            continue
        if key == "year" and _matches_year_filter(chunk, str(value)):
            continue
        if key == "dtc":
            if not _matches_dtc_filter(chunk, str(value)):
                return False
            continue
        chunk_value = chunk.get(key)
        if chunk_value is None:
            return False
        if str(chunk_value).lower() != str(value).lower():
            return False
    return True


def _matches_year_filter(chunk: dict[str, Any], year: str) -> bool:
    chunk_year = chunk.get("year")
    if chunk_year is not None and str(chunk_year).lower() == year.lower():
        return True

    query_year = _to_int(year)
    start = _to_int(chunk.get("year_start"))
    end = _to_int(chunk.get("year_end"))
    if query_year is None or start is None:
        return False
    if end is None:
        end = start
    return start <= query_year <= end


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _searchable_text(chunk: dict[str, Any]) -> str:
    metadata = chunk.get("metadata") or {}
    detected = metadata.get("detected_values") or {}
    parts = [
        chunk.get("section_title"),
        chunk.get("chunk_type"),
        chunk.get("text"),
        chunk.get("brand"),
        chunk.get("year"),
        chunk.get("year_start"),
        chunk.get("year_end"),
        chunk.get("model"),
        chunk.get("engine"),
        chunk.get("engine_generation"),
        chunk.get("transmission"),
        chunk.get("market"),
        chunk.get("language"),
        chunk.get("system"),
        chunk.get("subsystem"),
        chunk.get("doc_type"),
        chunk.get("source_type"),
        " ".join(detected.get("fault_codes") or []),
    ]
    return " ".join(str(part) for part in parts if part)


def _tokenize(text: str) -> set[str]:
    return {token.lower() for token in TOKEN_PATTERN.findall(text)}


def _intent_bonus(query: str, chunk_type: str) -> float:
    query_tokens = _tokenize(query)
    hints = INTENT_HINTS.get(chunk_type, set())
    return 1.25 if query_tokens & hints else 0.0


def _exact_value_bonus(query: str, text: str) -> float:
    query_codes = set(re.findall(r"\b[PCBU][0-9A-F]{4}\b", query, re.IGNORECASE))
    if query_codes and query_codes & set(re.findall(r"\b[PCBU][0-9A-F]{4}\b", text, re.IGNORECASE)):
        return 1.5
    return 0.0



def _matches_dtc_filter(chunk: dict[str, Any], value: str) -> bool:
    metadata = chunk.get("metadata") or {}
    detected = metadata.get("detected_values") or {}
    fault_codes = detected.get("fault_codes") or []
    if any(str(code).lower() == value.lower() for code in fault_codes):
        return True
    text = str(chunk.get("text") or "")
    section_title = str(chunk.get("section_title") or "")
    target = value.lower()
    return target in text.lower() or target in section_title.lower()
