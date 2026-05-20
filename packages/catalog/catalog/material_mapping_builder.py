from __future__ import annotations

from dataclasses import asdict, is_dataclass
import hashlib
import re
from typing import Any, Iterable

from .material_mapping import validate_material_mapping
from .repair_catalog import match_repair_intent
from .vehicle_catalog import match_vehicle_intent


DEFAULT_VEHICLE_REF = {"group_id": "unknown", "confidence": 0.0}
DEFAULT_REPAIR_REF = {
    "system_group_id": "unknown",
    "system_id": "unknown",
    "material_unit_type": "text_reference",
    "confidence": 0.0,
}

CHUNK_TYPE_TO_MATERIAL = {
    "procedure": "remove_install",
    "system_diagram": "system_overview",
    "wiring": "wiring_diagram",
    "fault_code": "diagnostic_procedure",
    "spec_table": "specification",
    "torque_spec": "specification",
}


class MaterialMappingBuildError(ValueError):
    """Raised when chunks do not contain enough source context for mapping."""


def build_material_mappings(
    chunks: Iterable[Any],
    *,
    vehicle_catalog: dict[str, Any] | None = None,
    repair_catalog: dict[str, Any] | None = None,
    vehicle_intent: dict[str, Any] | None = None,
    repair_intent: dict[str, Any] | None = None,
    page_image_base_uri: str | None = None,
    provenance: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build complete repair material-unit mappings from parser/chunker output.

    The builder is intentionally conservative: catalog-derived references are
    used when available, but it can still emit a valid low-confidence mapping so
    the pipeline keeps complete page groups attached to their source.
    """

    normalized_chunks = [_as_dict(chunk) for chunk in chunks]
    mappings: list[dict[str, Any]] = []
    for chunk in normalized_chunks:
        _require_chunk_fields(chunk)
        unit_vehicle_intent = vehicle_intent or _infer_vehicle_intent(chunk, vehicle_catalog)
        inferred_repair_intent = _infer_repair_intent(chunk, repair_catalog)
        unit_repair_intent = _merge_repair_intents(repair_intent, inferred_repair_intent)
        mapping = _build_mapping(
            chunk,
            vehicle_intent=unit_vehicle_intent,
            repair_intent=unit_repair_intent,
            page_image_base_uri=page_image_base_uri,
            provenance=provenance,
        )
        validate_material_mapping(mapping)
        mappings.append(mapping)
    return mappings


def _build_mapping(
    chunk: dict[str, Any],
    *,
    vehicle_intent: dict[str, Any] | None,
    repair_intent: dict[str, Any] | None,
    page_image_base_uri: str | None,
    provenance: dict[str, Any] | None,
) -> dict[str, Any]:
    page_start = int(chunk["page_start"])
    page_end = int(chunk["page_end"])
    mapping = {
        "material_unit_id": _material_unit_id(chunk),
        "source_document_id": str(chunk["document_id"]),
        "source_file": str(chunk["source_file"]),
        "page_start": page_start,
        "page_end": page_end,
        "vehicle_refs": [_vehicle_ref(vehicle_intent)],
        "repair_refs": [_repair_ref(chunk, repair_intent)],
        "content_refs": _content_refs(chunk, page_start, page_end, page_image_base_uri),
        "completeness": _completeness(chunk, page_start, page_end),
        "provenance": _provenance(chunk, provenance),
    }
    if chunk.get("source_uri"):
        mapping["source_uri"] = str(chunk["source_uri"])
    if chunk.get("section_title"):
        mapping["section_title"] = str(chunk["section_title"])
    return mapping


def _vehicle_ref(vehicle_intent: dict[str, Any] | None) -> dict[str, Any]:
    best = (vehicle_intent or {}).get("best") or {}
    if not best:
        return dict(DEFAULT_VEHICLE_REF)

    ref = {
        field: best[field]
        for field in ("group_id", "brand_id", "series_id", "model_id")
        if best.get(field)
    }
    confidence = {
        "model": 0.9,
        "series": 0.82,
        "brand": 0.72,
    }.get((vehicle_intent or {}).get("best_level"), 0.65)
    ref["confidence"] = confidence
    return ref


def _repair_ref(chunk: dict[str, Any], repair_intent: dict[str, Any] | None) -> dict[str, Any]:
    system = _repair_system_from_intent_and_chunk(repair_intent, chunk)
    material_unit_type = (repair_intent or {}).get("material_unit_type") or _material_type_from_chunk(chunk)
    ref = {
        "system_group_id": system.get("system_group_id", DEFAULT_REPAIR_REF["system_group_id"]),
        "system_id": system.get("system_id", DEFAULT_REPAIR_REF["system_id"]),
        "material_unit_type": material_unit_type,
        "confidence": 0.88 if system else 0.35,
    }
    if system.get("subsystem_id"):
        ref["subsystem_id"] = system["subsystem_id"]
    component = _component_from_intent_or_text(system, chunk)
    if component:
        ref["component"] = component
    return ref


def _repair_system_from_intent_and_chunk(
    repair_intent: dict[str, Any] | None,
    chunk: dict[str, Any],
) -> dict[str, Any]:
    system = dict((repair_intent or {}).get("system") or {})
    if system.get("subsystem_id"):
        return system

    text = _chunk_search_text(chunk)
    for hit in (repair_intent or {}).get("hits", []):
        context = hit.get("context") or {}
        if not context.get("subsystem_id"):
            continue
        aliases = [hit.get("alias"), context.get("subsystem_name_cn"), *context.get("components", [])]
        if any(str(alias) and str(alias) in text for alias in aliases):
            return dict(context)
    return system


def _material_type_from_chunk(chunk: dict[str, Any]) -> str:
    metadata = chunk.get("metadata") or {}
    content_unit = metadata.get("content_unit") or {}
    unit_type = content_unit.get("unit_type")
    if unit_type:
        return str(unit_type)

    text = _chunk_search_text(chunk)
    lowered = text.lower()
    if "ecu" in lowered and "端子" in text:
        return "ecu_terminal_reference"
    if "端子图" in text or "端子表" in text:
        return "ecu_terminal_reference"
    if "调整" in text:
        return "remove_install"
    return CHUNK_TYPE_TO_MATERIAL.get(
        str(chunk.get("chunk_type") or ""),
        DEFAULT_REPAIR_REF["material_unit_type"],
    )


def _component_from_intent_or_text(system: dict[str, Any], chunk: dict[str, Any]) -> str | None:
    components = [str(item) for item in system.get("components", []) if item]
    text = _chunk_search_text(chunk)
    for component in components:
        if component in text:
            return component
    if "防盗" in text and "ECU" in text.upper():
        return "防盗控制器"
    return components[0] if len(components) == 1 else None


def _content_refs(
    chunk: dict[str, Any],
    page_start: int,
    page_end: int,
    page_image_base_uri: str | None,
) -> list[dict[str, str]]:
    refs: list[dict[str, str]] = []
    for page in range(page_start, page_end + 1):
        ref = {"chunk_id": str(chunk["chunk_id"])}
        if page_image_base_uri:
            ref["page_image_uri"] = _page_image_uri(
                page_image_base_uri,
                str(chunk["document_id"]),
                page,
            )
        refs.append(ref)
    return refs


def _completeness(chunk: dict[str, Any], page_start: int, page_end: int) -> dict[str, Any]:
    page_count = page_end - page_start + 1
    content_unit = (chunk.get("metadata") or {}).get("content_unit") or {}
    is_cross_page = page_count > 1 and bool(content_unit.get("unit_type"))
    if page_count == 1:
        grouping = "single_page"
    elif is_cross_page:
        grouping = "cross_page_unit"
    else:
        grouping = "page_range"

    notes = "Generated from parser/chunker output."
    if grouping == "cross_page_unit":
        notes = "Cross-page chunk is treated as one complete repair material unit."
    return {
        "page_grouping": grouping,
        "is_complete_unit": True,
        "expected_page_count": page_count,
        "notes": notes,
    }


def _provenance(chunk: dict[str, Any], provenance: dict[str, Any] | None) -> dict[str, Any]:
    if provenance:
        result = dict(provenance)
    else:
        metadata = chunk.get("metadata") or {}
        result = {
            "source_type": str(chunk.get("source_type") or "parser_chunker"),
            "parser": str(metadata.get("parser_version") or metadata.get("chunker_version") or "unknown"),
            "confidence": _source_confidence(chunk),
            "review_status": "auto",
        }
    result.setdefault("source_type", "parser_chunker")
    result.setdefault("confidence", _source_confidence(chunk))
    return result


def _source_confidence(chunk: dict[str, Any]) -> float:
    candidates = [
        chunk.get("document_confidence"),
        chunk.get("parser_confidence"),
        chunk.get("ocr_confidence"),
    ]
    scores = [float(item) for item in candidates if isinstance(item, (int, float))]
    if not scores:
        return 0.7
    return round(max(0.0, min(sum(scores) / len(scores), 1.0)), 4)


def _infer_vehicle_intent(
    chunk: dict[str, Any],
    vehicle_catalog: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not vehicle_catalog:
        return None
    query = " ".join(
        str(chunk.get(field) or "")
        for field in ("brand", "model", "source_file", "section_title")
    )
    if not query.strip():
        query = _chunk_search_text(chunk)
    return match_vehicle_intent(query, vehicle_catalog)


def _infer_repair_intent(
    chunk: dict[str, Any],
    repair_catalog: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not repair_catalog:
        return None
    return match_repair_intent(_chunk_search_text(chunk), repair_catalog)


def _merge_repair_intents(
    primary: dict[str, Any] | None,
    inferred: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not primary:
        return inferred
    if not inferred:
        return primary

    result = dict(primary)
    primary_system = dict(primary.get("system") or {})
    inferred_system = dict(inferred.get("system") or {})
    same_system = (
        primary_system.get("system_id")
        and primary_system.get("system_id") == inferred_system.get("system_id")
    )
    if same_system and not primary_system.get("subsystem_id") and inferred_system.get("subsystem_id"):
        result["system"] = inferred_system
    result.setdefault("material_unit_type", inferred.get("material_unit_type"))
    result["hits"] = list(primary.get("hits", [])) + list(inferred.get("hits", []))
    return result


def _chunk_search_text(chunk: dict[str, Any]) -> str:
    parts = [
        chunk.get("section_title"),
        chunk.get("system"),
        chunk.get("subsystem"),
        chunk.get("text"),
    ]
    return " ".join(str(part) for part in parts if part)


def _material_unit_id(chunk: dict[str, Any]) -> str:
    base = ":".join(
        str(part)
        for part in (
            "material",
            chunk.get("document_id"),
            chunk.get("page_start"),
            chunk.get("page_end"),
            chunk.get("chunk_type"),
            chunk.get("section_title") or "unit",
        )
    )
    slug = _slug(base)
    if len(slug) > 72:
        digest = hashlib.sha1(base.encode("utf-8")).hexdigest()[:10]
        slug = f"{slug[:61].rstrip('._:-')}-{digest}"
    return slug


def _slug(value: str) -> str:
    text = value.casefold()
    text = re.sub(r"[^a-z0-9_.:-]+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-._:")
    if not text or not re.match(r"[a-z0-9]", text):
        digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:12]
        return f"material.{digest}"
    return text


def _page_image_uri(base_uri: str, document_id: str, page: int) -> str:
    return f"{base_uri.rstrip('/')}/{document_id}/page-{page:04d}.png"


def _require_chunk_fields(chunk: dict[str, Any]) -> None:
    required = ("chunk_id", "document_id", "chunk_type", "source_file", "page_start", "page_end")
    missing = [field for field in required if chunk.get(field) in (None, "")]
    if missing:
        raise MaterialMappingBuildError(f"chunk missing fields for material mapping: {missing}")
    try:
        page_start = int(chunk["page_start"])
        page_end = int(chunk["page_end"])
    except (TypeError, ValueError) as exc:
        raise MaterialMappingBuildError("chunk page_start/page_end must be integers") from exc
    if page_start < 1 or page_end < page_start:
        raise MaterialMappingBuildError("chunk page range must be valid and 1-based")


def _as_dict(chunk: Any) -> dict[str, Any]:
    if isinstance(chunk, dict):
        return dict(chunk)
    if hasattr(chunk, "to_dict"):
        return dict(chunk.to_dict())
    if is_dataclass(chunk):
        return asdict(chunk)
    raise MaterialMappingBuildError("chunk must be a dict, dataclass, or expose to_dict()")
