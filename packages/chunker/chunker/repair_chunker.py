from __future__ import annotations

import re
from typing import Any

from .automotive_entities import extract_entities, values_by_type
from repair_schema import NormalizedDocument, RetrievalChunk

CHUNKER_VERSION = "0.2.0"
MAX_TEXT_CHARS = 1200

_PROCEDURE_HINTS = (
    "step",
    "procedure",
    "remove",
    "install",
    "replace",
    "inspect",
    "check",
    "维修步骤",
    "拆卸",
    "安装",
    "更换",
    "检查",
)

_WARNING_HINTS = (
    "warning",
    "caution",
    "danger",
    "note:",
    "注意",
    "警告",
    "危险",
    "小心",
)

_FLUID_HINTS = (
    "capacity",
    "oil",
    "fluid",
    "coolant",
    "atf",
    "litre",
    "liter",
    "容量",
    "加注量",
    "机油",
    "冷却液",
    "变速箱油",
)

_TORQUE_HINTS = (
    "torque",
    "tighten",
    "tightening",
    "nm",
    "n m",
    "n·m",
    "扭矩",
    "拧紧",
)

_WIRING_HINTS = (
    "wiring",
    "connector",
    "pin",
    "terminal",
    "fuse",
    "relay",
    "wire color",
    "terminal diagram",
    "ecu terminal",
    "电路",
    "端子图",
    "端子",
    "插头",
    "针脚",
    "端子",
    "保险丝",
    "继电器",
    "线色",
)

_SYSTEM_DIAGRAM_HINTS = (
    "system diagram",
    "system block diagram",
    "block diagram",
    "control diagram",
    "terminal diagram",
    "ecu terminal",
    "系统框图",
    "端子图",
    "端子表",
    "系统方框图",
    "控制框图",
    "框图",
)

_DIAGRAM_COMPONENT_HINTS = (
    "ecu",
    "a/c ecu",
    "传感器",
    "继电器",
    "控制器",
    "控制面板",
    "模块",
    "电机",
    "鼓风机",
    "压缩机",
    "组合仪表",
    "网关",
    "ptc",
    "防盗",
    "防盗系统",
    "智能钥匙",
    "车身控制器",
    "bcm",
)

_DIAGRAM_SIGNAL_HINTS = (
    "can",
    "can线",
    "lin",
    "硬线",
    "驱动信号",
    "反馈信号",
    "控制信号",
    "温度信号",
    "信号",
    "端子",
    "线束",
    "电源",
    "搭铁",
)

_MAINTENANCE_HINTS = (
    "maintenance schedule",
    "service interval",
    "every",
    "miles",
    "km",
    "保养计划",
    "保养周期",
    "每",
    "公里",
)

_PART_HINTS = (
    "part number",
    "parts catalog",
    "replacement part",
    "零件号",
    "配件",
    "替代件",
)

_SPEC_HINTS = (
    "specification",
    "spec",
    "规格",
)

_FAULT_CODE_PATTERN = re.compile(r"\b[PCBU][0-9A-F]{4}(?:[0-9A-F]{2})?\b", re.IGNORECASE)
_NUMBERED_STEP_PATTERN = re.compile(r"(^|\n)\s*(step\s*)?\d+[\.\)]\s+", re.IGNORECASE)
_SPEC_VALUE_PATTERN = re.compile(r"\b\d+(\.\d+)?\s?(l|ml|nm|n·m|bar|kpa|psi|v|a|mm)\b", re.IGNORECASE)
_FLUID_VALUE_PATTERN = re.compile(r"\b\d+(\.\d+)?\s?(l|ml)\b", re.IGNORECASE)
_TORQUE_VALUE_PATTERN = re.compile(r"\b\d+(\.\d+)?\s?(nm|n·m|n m)\b", re.IGNORECASE)
_WIRING_VALUE_PATTERN = re.compile(r"\b(pin|terminal|connector|fuse|relay)\s?[A-Za-z0-9.-]+\b", re.IGNORECASE)
_PAGE_CODE_PATTERN = re.compile(r"\b[A-Z]{1,4}[-–—]\d+\b")


def chunk_document(document: NormalizedDocument) -> list[RetrievalChunk]:
    chunks: list[RetrievalChunk] = []
    doc_metadata = dict(document.metadata)
    grouped_pages: set[int] = set()

    for start_page, following_page in zip(document.pages, document.pages[1:]):
        if _is_ecu_terminal_start_page(start_page.text) and _is_terminal_measurement_page(following_page.text):
            chunks.append(_build_system_diagram_chunk(document, start_page, doc_metadata, following_page))
            grouped_pages.update({start_page.page_number, following_page.page_number})

    for page in document.pages:
        if page.page_number in grouped_pages:
            continue
        if _is_system_diagram_page(page.text):
            chunks.append(_build_system_diagram_chunk(document, page, doc_metadata))
            continue

        sections = _split_page_into_sections(page.text)
        for section_index, section_text in enumerate(sections, start=1):
            section_title = _detect_section_title(section_text)
            for part_index, part in enumerate(_split_long_text(section_text), start=1):
                chunk_type = _classify_chunk(part)
                chunk_id = _chunk_id(document.document_id, page.page_number, section_index, part_index)
                extracted_entities = extract_entities(part)
                chunks.append(
                    RetrievalChunk(
                        chunk_id=chunk_id,
                        document_id=document.document_id,
                        chunk_type=chunk_type,
                        text=part,
                        source_file=document.source_file,
                        source_uri=document.source_uri,
                        page_start=page.page_number,
                        page_end=page.page_number,
                        section_title=section_title,
                        brand=doc_metadata.get("brand"),
                        year=doc_metadata.get("year"),
                        year_start=doc_metadata.get("year_start"),
                        year_end=doc_metadata.get("year_end"),
                        model=doc_metadata.get("model"),
                        engine=doc_metadata.get("engine"),
                        engine_generation=doc_metadata.get("engine_generation"),
                        transmission=doc_metadata.get("transmission"),
                        market=doc_metadata.get("market"),
                        language=doc_metadata.get("language"),
                        system=doc_metadata.get("system"),
                        subsystem=doc_metadata.get("subsystem"),
                        doc_type=doc_metadata.get("doc_type"),
                        source_type=doc_metadata.get("source_type"),
                        source_priority=_as_int(doc_metadata.get("source_priority")),
                        document_confidence=_as_float(doc_metadata.get("document_confidence")),
                        parser_confidence=_as_float(doc_metadata.get("parser_confidence")),
                        ocr_confidence=_as_float(doc_metadata.get("ocr_confidence")),
                        metadata={
                            "chunker_version": CHUNKER_VERSION,
                            "page_metadata": page.metadata,
                            "risk_level": _risk_level(chunk_type),
                            "detected_values": _detected_values(part, extracted_entities),
                            "extracted_entities": extracted_entities,
                        },
                    )
                )

    return chunks


def _split_page_into_sections(text: str) -> list[str]:
    blocks = [block.strip() for block in re.split(r"\n{2,}", text) if block.strip()]
    if not blocks and text.strip():
        return [text.strip()]
    return blocks


def _split_long_text(text: str) -> list[str]:
    if len(text) <= MAX_TEXT_CHARS:
        return [text]

    sentences = re.split(r"(?<=[。.!?])\s+", text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        candidate = f"{current} {sentence}".strip()
        if len(candidate) > MAX_TEXT_CHARS and current:
            chunks.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def _detect_section_title(text: str) -> str | None:
    first_line = text.splitlines()[0].strip() if text.splitlines() else ""
    if not first_line:
        return None
    if len(first_line) <= 80 and not _SPEC_VALUE_PATTERN.search(first_line):
        return first_line
    return None


def _classify_chunk(text: str) -> str:
    lowered = text.lower()
    if _is_system_diagram_page(text):
        return "system_diagram"
    if _FAULT_CODE_PATTERN.search(text):
        return "fault_code"
    if _has_hint(lowered, _WARNING_HINTS):
        return "warning"
    if _has_hint(lowered, _WIRING_HINTS) or _WIRING_VALUE_PATTERN.search(text):
        return "wiring"
    if _has_hint(lowered, _TORQUE_HINTS) or _TORQUE_VALUE_PATTERN.search(text):
        return "torque_spec"
    if _has_hint(lowered, _PROCEDURE_HINTS) or _NUMBERED_STEP_PATTERN.search(text):
        return "procedure"
    if _has_hint(lowered, _FLUID_HINTS) or _FLUID_VALUE_PATTERN.search(text):
        return "fluid_spec"
    if _has_hint(lowered, _MAINTENANCE_HINTS):
        return "maintenance_schedule"
    if _has_hint(lowered, _PART_HINTS):
        return "parts_catalog"
    if _has_hint(lowered, _SPEC_HINTS) or _SPEC_VALUE_PATTERN.search(text):
        return "spec_table"
    return "text"


def _is_system_diagram_page(text: str) -> bool:
    lowered = text.lower()
    has_diagram_title = _has_hint(lowered, _SYSTEM_DIAGRAM_HINTS)
    component_hits = sum(1 for hint in _DIAGRAM_COMPONENT_HINTS if hint in lowered)
    signal_hits = sum(1 for hint in _DIAGRAM_SIGNAL_HINTS if hint in lowered)
    return has_diagram_title and (component_hits >= 2 or signal_hits >= 2)


def _is_ecu_terminal_start_page(text: str) -> bool:
    lowered = text.lower()
    return ("ecu" in lowered and ("端子图" in lowered or "端子" in lowered)) or "ecu terminal" in lowered


def _is_terminal_measurement_page(text: str) -> bool:
    return (
        "端子号" in text
        and "线色" in text
        and "端子描述" in text
        and "正常值" in text
    )


def _build_system_diagram_chunk(
    document: NormalizedDocument,
    page: NormalizedPage,
    doc_metadata: dict[str, Any],
    following_page: NormalizedPage | None = None,
) -> RetrievalChunk:
    text = page.text.strip()
    if following_page:
        text = f"{text}\n\n{following_page.text.strip()}"
    page_code = _detect_page_code(text)
    title = _detect_section_title(text) or "System diagram"
    diagram = _diagram_metadata(text)
    extracted_entities = extract_entities(text)
    if page_code:
        diagram["page_code"] = page_code

    return RetrievalChunk(
        chunk_id=_chunk_id(document.document_id, page.page_number, 1, 1),
        document_id=document.document_id,
        chunk_type="system_diagram",
        text=text,
        source_file=document.source_file,
        source_uri=document.source_uri,
        page_start=page.page_number,
        page_end=following_page.page_number if following_page else page.page_number,
        section_title=title,
        brand=doc_metadata.get("brand"),
        year=doc_metadata.get("year"),
        year_start=doc_metadata.get("year_start"),
        year_end=doc_metadata.get("year_end"),
        model=doc_metadata.get("model"),
        engine=doc_metadata.get("engine"),
        engine_generation=doc_metadata.get("engine_generation"),
        transmission=doc_metadata.get("transmission"),
        market=doc_metadata.get("market"),
        language=doc_metadata.get("language"),
        system=doc_metadata.get("system"),
        subsystem=doc_metadata.get("subsystem"),
        doc_type=doc_metadata.get("doc_type"),
        source_type=doc_metadata.get("source_type"),
        source_priority=_as_int(doc_metadata.get("source_priority")),
        document_confidence=_as_float(doc_metadata.get("document_confidence")),
        parser_confidence=_as_float(doc_metadata.get("parser_confidence")),
        ocr_confidence=_as_float(doc_metadata.get("ocr_confidence")),
        metadata={
            "chunker_version": CHUNKER_VERSION,
            "page_metadata": page.metadata,
            "risk_level": _risk_level("system_diagram"),
            "detected_values": _detected_values(text, extracted_entities),
            "extracted_entities": extracted_entities,
            "diagram": diagram,
            "content_unit": {
                "unit_type": "ecu_terminal_reference" if following_page else "page",
                "complete_pages": [page.page_number, following_page.page_number] if following_page else [page.page_number],
            },
        },
    )


def _detect_page_code(text: str) -> str | None:
    match = _PAGE_CODE_PATTERN.search(text)
    return match.group(0) if match else None


def _diagram_metadata(text: str) -> dict[str, Any]:
    lowered = text.lower()
    return {
        "components": sorted({hint for hint in _DIAGRAM_COMPONENT_HINTS if hint in lowered}),
        "signals": sorted({hint for hint in _DIAGRAM_SIGNAL_HINTS if hint in lowered}),
    }


def _has_hint(lowered_text: str, hints: tuple[str, ...]) -> bool:
    return any(hint in lowered_text for hint in hints)


def _detected_values(text: str, extracted_entities: list[dict[str, Any]] | None = None) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    entity_values = values_by_type(extracted_entities or extract_entities(text))
    fault_codes = sorted(set(entity_values.get("dtc_code") or []))
    fluid_values = sorted({match.group(0) for match in _FLUID_VALUE_PATTERN.finditer(text)})
    torque_values = sorted({match.group(0) for match in _TORQUE_VALUE_PATTERN.finditer(text)})
    wiring_refs = sorted({match.group(0) for match in _WIRING_VALUE_PATTERN.finditer(text)})
    for entity_type in ("terminal_id", "pin_id", "connector_id", "fuse_id", "relay_id", "ground_point"):
        wiring_refs.extend(entity_values.get(entity_type) or [])
    if fault_codes:
        values["fault_codes"] = fault_codes
    if fluid_values:
        values["fluid_values"] = fluid_values
    if torque_values:
        values["torque_values"] = torque_values
    if wiring_refs:
        values["wiring_refs"] = sorted(set(wiring_refs))
    return values


def _risk_level(chunk_type: str) -> str:
    if chunk_type in {"torque_spec", "warning", "wiring", "fault_code", "system_diagram"}:
        return "high"
    if chunk_type in {"fluid_spec", "procedure", "parts_catalog"}:
        return "medium"
    return "normal"


def _chunk_id(document_id: str, page_number: int, section_index: int, part_index: int) -> str:
    return f"chk_{document_id}_{page_number:04d}_{section_index:03d}_{part_index:02d}"


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
