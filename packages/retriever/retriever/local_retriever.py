from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]+")
DTC_CODE_PATTERN = re.compile(r"\b[PCBU][0-9A-F]{4}(?:[0-9A-F]{2})?\b", re.IGNORECASE)
DTC_FRAGMENT_PATTERN = re.compile(r"\b[A-Z0-9]{5,8}\b", re.IGNORECASE)
TEXT_FALLBACK_FILTERS = {"model", "system", "subsystem"}

DOMAIN_TERMS = (
    "比亚迪",
    "防盗系统",
    "空调系统",
    "窗控系统",
    "车窗",
    "玻璃升降",
    "门系统",
    "端子图",
    "端子表",
    "系统框图",
    "控制框图",
    "车身控制器",
    "智能钥匙",
    "混合动力",
    "插电混动",
    "高压系统",
    "高压蓄电池",
    "动力电池",
    "电驱动",
    "驱动电机",
    "电机控制器",
    "能量回收",
    "车载电网",
    "传感器",
    "继电器",
    "保险丝",
    "熔断器",
    "连接器",
    "搭铁",
    "搭铁点",
    "接地点",
    "控制器",
    "控制面板",
    "组合仪表",
    "调速模块",
    "鼓风机",
    "压缩机",
    "端子",
    "针脚",
    "插头",
    "线束",
    "行李箱盖调整",
    "行李箱盖",
    "调整",
    "示意图",
    "拆卸",
    "安装",
    "更换",
    "防盗",
    "秦",
)

INTENT_HINTS = {
    "spec_table": {"capacity", "oil", "torque", "spec", "specification", "加注量", "容量", "扭矩", "规格"},
    "fluid_spec": {"capacity", "oil", "fluid", "coolant", "加注量", "容量", "机油", "冷却液"},
    "torque_spec": {"torque", "tighten", "nm", "扭矩", "拧紧"},
    "procedure": {"procedure", "replace", "remove", "install", "adjust", "更换", "拆卸", "安装", "调整", "步骤", "行李箱盖调整"},
    "fault_code": {"fault", "code", "dtc", "故障码", "报码"},
    "warning": {"warning", "caution", "注意", "警告"},
    "wiring": {"wiring", "connector", "pin", "fuse", "relay", "电路", "端子图", "端子", "插头", "针脚"},
    "system_diagram": {
        "diagram",
        "system",
        "block",
        "terminal",
        "框图",
        "系统框图",
        "控制框图",
        "端子图",
        "端子表",
        "ecu",
        "can",
    },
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
        # Per-chunk searchable text and tokenizations are query-invariant;
        # caching them removes two full-text tokenization passes per chunk
        # per query. The cache is invalidated when the chunks list is
        # replaced (e.g. registry enrichment in the query service).
        # token index entries: (text, tokens, terms, compact_text, normalized_text)
        self._token_index: list[tuple[str, set[str], list[str], str, str]] | None = None
        self._token_index_owner: list[dict[str, Any]] | None = None

    def _ensure_token_index(self) -> list[tuple[str, set[str], list[str], str, str]]:
        if self._token_index is not None and self._token_index_owner is self.chunks:
            return self._token_index
        index: list[tuple[str, set[str], list[str], str, str]] = []
        for chunk in self.chunks:
            text = _searchable_text(chunk)
            terms = _tokenize_in_order(text)
            index.append((text, set(terms), terms, _compact_match_text(text), " ".join(terms)))
        self._token_index = index
        self._token_index_owner = self.chunks
        return index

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
        allowed_document_ids: set[str] | frozenset[str] | None = None,
    ) -> list[RetrievalResult]:
        query_tokens = _tokenize(query)
        query_terms = _tokenize_in_order(query)
        query_normalized = " ".join(query_terms)
        if allowed_document_ids is None:
            search_chunks = self.chunks
            token_index = self._ensure_token_index()
        else:
            # Do not tokenize or score content from any document outside the
            # caller's explicit allowlist. This path intentionally avoids the
            # global all-document token cache.
            allowed_ids = frozenset(
                value.strip()
                for value in allowed_document_ids
                if isinstance(value, str) and value.strip()
            )
            search_chunks = [
                chunk
                for chunk in self.chunks
                if _document_id_for_chunk(chunk) in allowed_ids
            ]
            token_index = []
            for chunk in search_chunks:
                text = _searchable_text(chunk)
                terms = _tokenize_in_order(text)
                token_index.append(
                    (text, set(terms), terms, _compact_match_text(text), " ".join(terms))
                )
        results = [
            self._score_chunk(
                chunk, query, query_tokens, query_terms,
                text, text_tokens, text_terms, compact_text, normalized_text, query_normalized,
            )
            for chunk, (text, text_tokens, text_terms, compact_text, normalized_text) in zip(search_chunks, token_index)
            if _matches_filters(chunk, filters or {})
        ]
        useful_results = [result for result in results if result.score > 0]
        return sorted(useful_results, key=lambda item: item.score, reverse=True)[:top_k]
    def _score_chunk(
        self,
        chunk: dict[str, Any],
        query: str,
        query_tokens: set[str],
        query_terms: list[str],
        cached_text: str | None = None,
        cached_text_tokens: set[str] | None = None,
        cached_text_terms: list[str] | None = None,
        cached_compact_text: str | None = None,
        cached_normalized_text: str | None = None,
        cached_query_normalized: str | None = None,
    ) -> RetrievalResult:
        text = cached_text if cached_text is not None else _searchable_text(chunk)
        text_tokens = cached_text_tokens if cached_text_tokens is not None else _tokenize(text)
        text_terms = cached_text_terms if cached_text_terms is not None else _tokenize_in_order(text)
        compact_text = cached_compact_text if cached_compact_text is not None else _compact_match_text(text)
        normalized_text = cached_normalized_text if cached_normalized_text is not None else " ".join(text_terms)
        query_normalized = cached_query_normalized if cached_query_normalized is not None else " ".join(_tokenize_in_order(query))
        matched_terms = sorted(query_tokens & text_tokens)

        lexical_score = _lexical_recall_score(query_tokens, text_tokens, query_terms, text_terms)
        rerank_score = _rerank_score(
            query, chunk, text, query_tokens, query_terms, text_tokens,
            query_normalized=query_normalized,
            text_terms=text_terms,
            compact_text=compact_text,
            normalized_text=normalized_text,
        )
        intent_bonus = _intent_bonus(query, chunk.get("chunk_type", ""))
        exact_bonus = _exact_value_bonus(query, text)
        score = round(lexical_score + rerank_score + intent_bonus + exact_bonus, 4)

        return RetrievalResult(
            chunk=chunk,
            score=score,
            matched_terms=matched_terms,
        )


def _document_id_for_chunk(chunk: dict[str, Any]) -> str:
    direct = str(chunk.get("document_id") or "").strip()
    if direct:
        return direct
    metadata = chunk.get("metadata")
    if isinstance(metadata, dict):
        registry = metadata.get("document_registry")
        if isinstance(registry, dict):
            return str(registry.get("document_id") or "").strip()
    return ""


def _matches_filters(chunk: dict[str, Any], filters: dict[str, str | None]) -> bool:
    searchable = ""
    for key, value in filters.items():
        if value is None or value == "":
            continue
        normalized_value = str(value).lower()
        if key == "year":
            if _matches_year_filter(chunk, str(value)):
                continue
            if not searchable:
                searchable = _searchable_text(chunk).lower()
            if normalized_value in searchable:
                continue
            if _is_unknown_year(chunk):
                continue
            return False
        if key == "dtc":
            if not _matches_dtc_filter(chunk, str(value)):
                return False
            continue
        chunk_value = chunk.get(key)
        if chunk_value is not None and str(chunk_value).lower() == normalized_value:
            continue
        if key in {"brand", "model", "system"} and _fuzzy_match_field(chunk_value, str(value)):
            continue
        if not searchable:
            searchable = _searchable_text(chunk).lower()
        if (
            (chunk_value is None or key in TEXT_FALLBACK_FILTERS)
            and normalized_value in searchable
        ):
            continue
        return False
    return True


def _fuzzy_match_field(chunk_value: Any, filter_value: str) -> bool:
    left = _norm_field(chunk_value)
    right = _norm_field(filter_value)
    if not left or not right:
        return False
    return left in right or right in left


def _norm_field(value: Any) -> str:
    text = str(value or "").casefold()
    text = re.sub(r"[\s_\-·/]+", "", text)
    text = re.sub(r"[（）()【】\[\]{}:：,，.。]+", "", text)
    return text


def _is_unknown_year(chunk: dict[str, Any]) -> bool:
    return (
        chunk.get("year") in {None, ""}
        and chunk.get("year_start") in {None, ""}
        and chunk.get("year_end") in {None, ""}
    )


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
    entities = metadata.get("extracted_entities") or []
    diagram = metadata.get("diagram") or {}
    entity_values = [
        str(entity.get("normalized_value") or entity.get("value") or "")
        for entity in entities
        if isinstance(entity, dict)
    ]
    entity_types = [
        str(entity.get("entity_type") or "")
        for entity in entities
        if isinstance(entity, dict)
    ]
    parts = [
        chunk.get("section_title"),
        chunk.get("chunk_type"),
        chunk.get("text"),
        chunk.get("source_file"),
        chunk.get("source_uri"),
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
        " ".join(detected.get("wiring_refs") or []),
        " ".join(entity_values),
        " ".join(entity_types),
        " ".join(diagram.get("components") or []),
        " ".join(diagram.get("signals") or []),
        diagram.get("page_code"),
    ]
    return " ".join(str(part) for part in parts if part)


def _tokenize(text: str) -> set[str]:
    return set(_tokenize_in_order(text))


_CJK_LONG_TOKEN_PATTERN = re.compile(r"[\u4e00-\u9fff]{4,}")
_YEAR_PATTERN = re.compile(r"(19\d{2}|20\d{2}|21\d{2})年?")
_COMPACT_MATCH_PATTERN = re.compile(r"[^a-z0-9\u4e00-\u9fff]+")


def _tokenize_in_order(text: str) -> list[str]:
    tokens = [token.lower() for token in TOKEN_PATTERN.findall(text)]
    tokens.extend(_chinese_subterms(tokens))
    lowered = text.lower()
    for term in DOMAIN_TERMS:
        if term.lower() in lowered:
            tokens.append(term.lower())
    for year in _YEAR_PATTERN.findall(text):
        tokens.append(year.lower())
    return tokens


def _chinese_subterms(tokens: list[str]) -> list[str]:
    subterms: list[str] = []
    for token in tokens:
        if not _CJK_LONG_TOKEN_PATTERN.fullmatch(token):
            continue
        for size in (2, 3, 4):
            for index in range(0, len(token) - size + 1):
                subterms.append(token[index:index + size])
    return subterms


def _lexical_recall_score(
    query_tokens: set[str],
    text_tokens: set[str],
    query_terms: list[str],
    text_terms: list[str],
) -> float:
    matched_terms = query_tokens & text_tokens
    overlap = len(matched_terms)
    coverage = overlap / max(len(query_tokens), 1)
    density = overlap / math.sqrt(max(len(text_tokens), 1))
    phrase_bonus = _phrase_overlap_bonus(query_terms, text_terms)
    return coverage * 3.5 + density * 1.5 + phrase_bonus


def _phrase_overlap_bonus(query_terms: list[str], text_terms: list[str]) -> float:
    if len(query_terms) < 2 or len(text_terms) < 2:
        return 0.0

    query_bigrams = {
        f"{query_terms[index]} {query_terms[index + 1]}"
        for index in range(len(query_terms) - 1)
    }
    text_bigrams = {
        f"{text_terms[index]} {text_terms[index + 1]}"
        for index in range(len(text_terms) - 1)
    }
    if not query_bigrams:
        return 0.0
    return len(query_bigrams & text_bigrams) / len(query_bigrams) * 1.75


def _rerank_score(
    query: str,
    chunk: dict[str, Any],
    text: str,
    query_tokens: set[str],
    query_terms: list[str],
    text_tokens: set[str],
    query_normalized: str | None = None,
    text_terms: list[str] | None = None,
    compact_text: str | None = None,
    normalized_text: str | None = None,
) -> float:
    return round(
        _metadata_query_affinity(query, chunk)
        + _keyword_field_bonus(query_tokens, chunk)
        + _detected_value_bonus(query, chunk)
        + _identifier_family_bonus(query, chunk)
        + _whole_query_substring_bonus(query, text, query_normalized=query_normalized, normalized_text=normalized_text)
        + _compact_chunk_bonus(query_terms, text_tokens)
        + _content_unit_bonus(query_tokens, chunk)
        + _repair_phrase_bonus(query_tokens, text_tokens)
        + _body_phrase_bonus(query_tokens, chunk)
        + _system_entry_page_bonus(query_tokens, chunk)
        + _flow_fragment_penalty(query_tokens, chunk)
        + _local_phrase_similarity_bonus(query, chunk, text, compact_text=compact_text)
        + _sparse_text_penalty(chunk),
        4,
    )


def _metadata_query_affinity(query: str, chunk: dict[str, Any]) -> float:
    query_lower = query.lower()
    bonus = 0.0
    for key, weight in (
        ("brand", 0.35),
        ("year", 0.25),
        ("model", 0.3),
        ("engine", 0.45),
        ("engine_generation", 0.35),
        ("system", 0.35),
        ("doc_type", 0.35),
    ):
        value = chunk.get(key)
        if value and str(value).lower() in query_lower:
            bonus += weight
    return bonus


def _keyword_field_bonus(query_tokens: set[str], chunk: dict[str, Any]) -> float:
    bonus = 0.0
    if "capacity" in query_tokens or "oil" in query_tokens or "coolant" in query_tokens:
        if chunk.get("chunk_type") in {"fluid_spec", "spec_table"}:
            bonus += 0.9
    if "torque" in query_tokens or "nm" in query_tokens:
        if chunk.get("chunk_type") == "torque_spec":
            bonus += 1.0
    if query_tokens & {"fault", "code", "dtc"}:
        if chunk.get("chunk_type") == "fault_code" or chunk.get("doc_type") == "fault_code":
            bonus += 1.0
        # Prefer a fault-code chunk from a document classified specifically as a
        # fault-code reference over a fault-code fragment inside a general manual.
        if chunk.get("chunk_type") == "fault_code" and chunk.get("doc_type") == "fault_code":
            bonus += 0.5
    if query_tokens & {"wiring", "connector", "pin", "fuse", "relay", "电路", "端子图", "端子", "插头", "针脚"}:
        if chunk.get("chunk_type") == "wiring":
            bonus += 0.9
    if query_tokens & {"保险丝", "熔断器", "继电器", "连接器", "搭铁", "搭铁点", "接地点"}:
        if chunk.get("chunk_type") in {"wiring", "system_diagram"}:
            bonus += 1.1
    if query_tokens & {
        "diagram",
        "system",
        "block",
        "terminal",
        "框图",
        "系统框图",
        "控制框图",
        "端子图",
        "端子表",
        "ecu",
        "can",
    }:
        if chunk.get("chunk_type") == "system_diagram":
            bonus += 1.0
    if query_tokens & {"maintenance", "interval", "service"}:
        if chunk.get("doc_type") == "maintenance_schedule":
            bonus += 0.65
    return bonus


def _repair_phrase_bonus(query_tokens: set[str], text_tokens: set[str]) -> float:
    bonus = 0.0
    phrase_groups = (
        ({"行李箱盖调整", "行李箱盖", "调整"}, 2.8),
        ({"窗控系统", "车窗", "玻璃升降"}, 2.6),
        ({"拆卸", "安装"}, 1.1),
        ({"更换"}, 1.1),
    )
    for terms, weight in phrase_groups:
        if query_tokens & terms and text_tokens & terms:
            bonus += weight
    return bonus


def _body_phrase_bonus(query_tokens: set[str], chunk: dict[str, Any]) -> float:
    body = " ".join(
        str(chunk.get(field) or "")
        for field in ("section_title", "text")
    ).lower()
    bonus = 0.0
    for term, weight in (
        ("窗控系统", 1.8),
        ("行李箱盖调整", 1.4),
        ("ecu 端子", 1.4),
        ("端子图", 1.2),
        ("保险丝", 1.2),
        ("熔断器", 1.2),
        ("继电器", 1.2),
        ("连接器", 1.2),
        ("搭铁点", 1.2),
    ):
        if term in body and term in query_tokens:
            bonus += weight
    return bonus


def _system_entry_page_bonus(query_tokens: set[str], chunk: dict[str, Any]) -> float:
    if not _is_system_level_query(query_tokens):
        return 0.0
    body = " ".join(
        str(chunk.get(field) or "")
        for field in ("section_title", "text")
    )
    bonus = 0.0
    for marker, weight in (
        ("故障症状表", 3.0),
        ("终端诊断", 2.2),
        ("诊断流程", 1.8),
        ("系统概述", 1.4),
        ("系统框图", 1.2),
    ):
        if marker in body:
            bonus += weight
    if chunk.get("page_start") in {6, 7, 8, 9} and any(marker in body for marker in ("故障", "诊断", "症状")):
        bonus += 0.8
    return bonus


def _flow_fragment_penalty(query_tokens: set[str], chunk: dict[str, Any]) -> float:
    if not _is_system_level_query(query_tokens):
        return 0.0
    text = str(chunk.get("text") or "").strip()
    section_title = str(chunk.get("section_title") or "").strip()
    compact = _compact_match_text(f"{section_title} {text}")
    if len(compact) > 80:
        return 0.0
    fragment_markers = ("正常", "异常", "跳转", "更换线束")
    if sum(1 for marker in fragment_markers if marker in text or marker in section_title) >= 2:
        return -1.2
    return 0.0


def _is_system_level_query(query_tokens: set[str]) -> bool:
    system_terms = {"窗控系统", "防盗系统", "空调系统", "系统"}
    action_terms = {"拆卸", "安装", "更换", "调整", "行李箱盖调整"}
    specific_terms = {"ecu", "端子", "端子图", "端子表", "针脚", "插头", "can", "can通信"}
    return bool(query_tokens & system_terms) and not bool(query_tokens & action_terms) and not bool(query_tokens & specific_terms)


def _local_phrase_similarity_bonus(query: str, chunk: dict[str, Any], text: str, compact_text: str | None = None) -> float:
    compact_query = _compact_match_text(query)
    if compact_text is None:
        compact_text = _compact_match_text(text)
    if not compact_query or not compact_text:
        return 0.0

    bonus = 0.0
    phrases = _query_similarity_phrases(query)
    matched_phrases = [phrase for phrase in phrases if phrase in compact_text]
    if matched_phrases:
        bonus += min(len(matched_phrases) * 0.8, 2.4)

    section_text = _compact_match_text(str(chunk.get("section_title") or "") + " " + str(chunk.get("text") or "")[:80])
    if matched_phrases and any(marker in section_text for marker in ("故障症状表", "可疑部位", "诊断流程")):
        bonus += 2.2

    query_has_network = any(term in compact_query for term in ("can通信", "can通讯", "can线", "can总线", "通信线", "通讯线"))
    text_has_network = any(term in compact_text for term in ("can通信", "can通讯", "can线", "can总线", "通信线", "通讯线"))
    if query_has_network and text_has_network:
        bonus += 1.4

    return bonus


def _query_similarity_phrases(query: str) -> list[str]:
    compact = _compact_match_text(query)
    phrases: list[str] = []
    for match in re.finditer(r"[a-z0-9]+[\u4e00-\u9fff]{2,}|[\u4e00-\u9fff]{2,}[a-z0-9]+|[\u4e00-\u9fff]{2,}", compact):
        value = match.group(0)
        if len(value) >= 2:
            phrases.append(value)
    for match in re.finditer(r"[a-z]{2,}[0-9a-z]*", compact):
        value = match.group(0)
        if value not in phrases:
            phrases.append(value)
    return sorted(set(phrases), key=len, reverse=True)


def _compact_match_text(value: str) -> str:
    return _COMPACT_MATCH_PATTERN.sub("", str(value or "").casefold())


def _sparse_text_penalty(chunk: dict[str, Any]) -> float:
    text = str(chunk.get("text") or "").strip()
    if not text:
        return -0.6
    meaningful = re.sub(r"[\W_]+", "", text, flags=re.UNICODE)
    if len(meaningful) <= 6:
        return -1.2
    if "维修手册" in text and len(meaningful) <= 14:
        return -1.5
    return 0.0


def _content_unit_bonus(query_tokens: set[str], chunk: dict[str, Any]) -> float:
    metadata = chunk.get("metadata") or {}
    content_unit = metadata.get("content_unit") or {}
    unit_type = content_unit.get("unit_type")
    terminal_intent = query_tokens & {
        "ecu",
        "terminal",
        "端子",
        "端子图",
        "端子表",
        "针脚",
        "插头",
    }
    if unit_type == "ecu_terminal_reference" and terminal_intent:
        return 3.75
    return 0.0


def _detected_value_bonus(query: str, chunk: dict[str, Any]) -> float:
    metadata = chunk.get("metadata") or {}
    detected = metadata.get("detected_values") or {}
    entities = metadata.get("extracted_entities") or []
    query_lower = query.lower()
    bonus = 0.0
    if _dtc_suffix_match(query, chunk):
        bonus += 3.2
    for values, weight in (
        ("fault_codes", 0.9),
        ("fluid_values", 0.7),
        ("torque_values", 0.7),
        ("wiring_refs", 0.7),
    ):
        for value in detected.get(values) or []:
            if _query_matches_detected_value(query, str(value)):
                bonus += weight
    for entity in entities:
        if not isinstance(entity, dict):
            continue
        value = str(entity.get("normalized_value") or entity.get("value") or "")
        entity_type = str(entity.get("entity_type") or "")
        if not value or not _query_matches_detected_value(query, value):
            continue
        if entity_type == "dtc_code":
            bonus += 1.8
        elif entity_type in {"terminal_id", "pin_id", "connector_id", "fuse_id", "relay_id", "ground_point"}:
            bonus += 1.35
        else:
            bonus += 0.75
    return bonus


def _identifier_family_bonus(query: str, chunk: dict[str, Any]) -> float:
    compact_query = _compact_match_text(query)
    if not compact_query:
        return 0.0
    body = _compact_match_text(
        " ".join(
            str(chunk.get(field) or "")
            for field in ("section_title", "chunk_type", "doc_type", "text")
        )
    )
    bonus = 0.0
    for terms, weight in (
        (("保险丝", "熔断器", "保险位"), 1.0),
        (("继电器", "主继电器", "控制继电器"), 1.0),
        (("连接器", "插接器", "接插件", "插头"), 0.9),
        (("搭铁点", "搭铁", "接地点"), 0.9),
    ):
        if any(_compact_match_text(term) in compact_query for term in terms) and any(
            _compact_match_text(term) in body for term in terms
        ):
            bonus += weight
    return bonus


def _query_matches_detected_value(query: str, value: str) -> bool:
    normalized_query = re.sub(r"[^A-Z0-9\u4e00-\u9fff]+", "", str(query or "").upper())
    normalized_value = re.sub(r"[^A-Z0-9\u4e00-\u9fff]+", "", str(value or "").upper())
    if not normalized_query or not normalized_value:
        return False
    if normalized_query == normalized_value:
        return True
    if len(normalized_value) < 3:
        return False
    return normalized_value in normalized_query


def _whole_query_substring_bonus(query: str, text: str, *, query_normalized: str | None = None, normalized_text: str | None = None) -> float:
    compact_query = re.sub(r"[^A-Za-z0-9]+", "", str(query or ""))
    if compact_query and compact_query == str(query or "").strip() and len(compact_query) < 5:
        return 0.0
    normalized_query = query_normalized if query_normalized is not None else " ".join(_tokenize_in_order(query))
    normalized_target = normalized_text if normalized_text is not None else " ".join(_tokenize_in_order(text))
    if normalized_query and normalized_query in normalized_target:
        return 1.25
    return 0.0


def _compact_chunk_bonus(query_terms: list[str], text_tokens: set[str]) -> float:
    if not query_terms:
        return 0.0
    matched_density = len(set(query_terms) & text_tokens) / max(len(text_tokens), 1)
    return min(matched_density * 3, 0.75)


def _intent_bonus(query: str, chunk_type: str) -> float:
    query_tokens = _tokenize(query)
    hints = INTENT_HINTS.get(chunk_type, set())
    return 1.25 if query_tokens & hints else 0.0


def _exact_value_bonus(query: str, text: str) -> float:
    query_codes = set(DTC_CODE_PATTERN.findall(query))
    bonus = 0.0
    if query_codes and {code.upper() for code in query_codes} & {code.upper() for code in DTC_CODE_PATTERN.findall(text)}:
        bonus += 1.5
    compact_query = _compact_match_text(query)
    compact_text = _compact_match_text(text)
    for value in re.findall(r"\b(?:[A-Z]{1,6}-?[A-Z0-9]{1,6}|[A-Z]{1,3}[0-9]{1,4})\b", str(query or "").upper()):
        normalized = _compact_match_text(value)
        if (
            len(normalized) >= 4
            and any(char.isalpha() for char in normalized)
            and any(char.isdigit() for char in normalized)
            and normalized in compact_text
        ):
            bonus += 0.9
    return bonus



def _matches_dtc_filter(chunk: dict[str, Any], value: str) -> bool:
    target = _normalize_dtc_fragment(value)
    if not target:
        return False
    return any(_dtc_code_matches_fragment(code, target) for code in _chunk_dtc_codes(chunk))


def _dtc_suffix_match(query: str, chunk: dict[str, Any]) -> bool:
    fragments = _query_dtc_fragments(query)
    if not fragments:
        return False
    codes = _chunk_dtc_codes(chunk)
    return any(
        _dtc_code_matches_fragment(code, fragment)
        for fragment in fragments
        for code in codes
    )


def _query_dtc_fragments(query: str) -> set[str]:
    fragments: set[str] = set()
    for value in DTC_FRAGMENT_PATTERN.findall(str(query or "").upper()):
        normalized = _normalize_dtc_fragment(value)
        if len(normalized) >= 5 and any(char.isdigit() for char in normalized):
            fragments.add(normalized)
    return fragments


def _chunk_dtc_codes(chunk: dict[str, Any]) -> set[str]:
    metadata = chunk.get("metadata") or {}
    detected = metadata.get("detected_values") or {}
    entities = metadata.get("extracted_entities") or []
    codes: set[str] = set()
    for value in detected.get("fault_codes") or []:
        normalized = _normalize_dtc_code(str(value))
        if normalized:
            codes.add(normalized)
    for entity in entities:
        if not isinstance(entity, dict):
            continue
        if entity.get("entity_type") != "dtc_code":
            continue
        normalized = _normalize_dtc_code(str(entity.get("normalized_value") or entity.get("value") or ""))
        if normalized:
            codes.add(normalized)
    for field in ("text", "section_title"):
        for value in DTC_FRAGMENT_PATTERN.findall(str(chunk.get(field) or "").upper()):
            normalized = _normalize_dtc_code(value)
            if normalized:
                codes.add(normalized)
    return codes


def _dtc_code_matches_fragment(code: str, fragment: str) -> bool:
    normalized_code = _normalize_dtc_code(code)
    normalized_fragment = _normalize_dtc_fragment(fragment)
    if not normalized_code or not normalized_fragment:
        return False
    if normalized_code == normalized_fragment:
        return True
    return len(normalized_fragment) >= 5 and normalized_code.endswith(normalized_fragment)


def _normalize_dtc_code(value: str) -> str:
    normalized = _normalize_dtc_fragment(value)
    if not normalized or not DTC_CODE_PATTERN.fullmatch(normalized):
        return ""
    return normalized


def _normalize_dtc_fragment(value: str) -> str:
    normalized = re.sub(r"[^A-Z0-9]+", "", str(value or "").upper())
    if len(normalized) > 8:
        return ""
    return normalized
