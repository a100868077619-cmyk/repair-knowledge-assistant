from __future__ import annotations

import re
from typing import Any


class MaterialMappingValidationError(ValueError):
    """Raised when a repair material unit cannot be safely attached to catalog nodes."""


REQUIRED_FIELDS = {
    "material_unit_id",
    "source_document_id",
    "source_file",
    "page_start",
    "page_end",
    "vehicle_refs",
    "repair_refs",
    "provenance",
}

REQUIRED_REPAIR_REF_FIELDS = {"system_group_id", "system_id", "material_unit_type"}
REQUIRED_PROVENANCE_FIELDS = {"source_type", "confidence"}


def validate_material_mapping(mapping: dict[str, Any]) -> None:
    missing = sorted(field for field in REQUIRED_FIELDS if field not in mapping)
    if missing:
        raise MaterialMappingValidationError(f"material mapping missing fields: {missing}")

    _check_id(mapping["material_unit_id"], "material_unit_id")
    _check_non_empty(mapping["source_document_id"], "source_document_id")
    _check_non_empty(mapping["source_file"], "source_file")
    _check_pages(mapping["page_start"], mapping["page_end"])
    _check_refs(mapping["vehicle_refs"], "vehicle_refs")
    _check_refs(mapping["repair_refs"], "repair_refs")
    _check_provenance(mapping["provenance"])

    for repair_ref in mapping["repair_refs"]:
        missing_repair = sorted(field for field in REQUIRED_REPAIR_REF_FIELDS if field not in repair_ref)
        if missing_repair:
            raise MaterialMappingValidationError(f"repair_ref missing fields: {missing_repair}")

    completeness = mapping.get("completeness", {})
    if completeness:
        if completeness.get("page_grouping") not in {"single_page", "page_range", "cross_page_unit"}:
            raise MaterialMappingValidationError("invalid completeness.page_grouping")
        if not isinstance(completeness.get("is_complete_unit", True), bool):
            raise MaterialMappingValidationError("completeness.is_complete_unit must be boolean")


def _check_id(value: Any, label: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_.:-]*", value):
        raise MaterialMappingValidationError(f"{label} must be a stable lowercase id")


def _check_non_empty(value: Any, label: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise MaterialMappingValidationError(f"{label} must be non-empty")


def _check_pages(page_start: Any, page_end: Any) -> None:
    if not isinstance(page_start, int) or not isinstance(page_end, int):
        raise MaterialMappingValidationError("page_start and page_end must be integers")
    if page_start < 1 or page_end < page_start:
        raise MaterialMappingValidationError("page range must be valid and 1-based")


def _check_refs(refs: Any, label: str) -> None:
    if not isinstance(refs, list) or not refs:
        raise MaterialMappingValidationError(f"{label} must be a non-empty list")
    for ref in refs:
        if not isinstance(ref, dict):
            raise MaterialMappingValidationError(f"{label} entries must be objects")
        confidence = ref.get("confidence")
        if confidence is not None and not isinstance(confidence, (int, float)):
            raise MaterialMappingValidationError(f"{label}.confidence must be numeric")
        if confidence is not None and not 0 <= confidence <= 1:
            raise MaterialMappingValidationError(f"{label}.confidence must be between 0 and 1")


def _check_provenance(provenance: Any) -> None:
    if not isinstance(provenance, dict):
        raise MaterialMappingValidationError("provenance must be an object")
    missing = sorted(field for field in REQUIRED_PROVENANCE_FIELDS if field not in provenance)
    if missing:
        raise MaterialMappingValidationError(f"provenance missing fields: {missing}")
    confidence = provenance["confidence"]
    if not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise MaterialMappingValidationError("provenance.confidence must be between 0 and 1")
