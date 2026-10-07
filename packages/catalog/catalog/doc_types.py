from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any

from .vehicle_catalog import CatalogValidationError


@dataclass(frozen=True)
class DocTypeCatalog:
    path: Path
    data: dict[str, Any]

    def doc_types(self) -> list[dict[str, Any]]:
        return list(self.data.get("doc_types", []))

    def name_for_code(self, code: str) -> str | None:
        for item in self.doc_types():
            if item.get("code") == code:
                return item.get("name_cn")
        return None

    def code_for_name(self, name: str) -> str | None:
        for item in self.doc_types():
            if name in (item.get("name_cn"), *(item.get("aliases", []) or [])):
                return item.get("code")
        return None


def load_doc_type_catalog(path: str | Path) -> DocTypeCatalog:
    catalog_path = Path(path)
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    validate_doc_type_catalog(data)
    return DocTypeCatalog(path=catalog_path, data=data)


def validate_doc_type_catalog(catalog: dict[str, Any]) -> None:
    if catalog.get("market") != "CN":
        raise CatalogValidationError("doc type catalog market must be CN")
    doc_types = catalog.get("doc_types")
    if not doc_types or not isinstance(doc_types, list):
        raise CatalogValidationError("doc type catalog must contain a non-empty doc_types list")

    seen_codes: set[str] = set()
    name_owner: dict[str, str] = {}
    for item in doc_types:
        for field in ("code", "name_cn"):
            if not str(item.get(field) or "").strip():
                raise CatalogValidationError(f"doc type missing {field}: {item}")
        code = item["code"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", code):
            raise CatalogValidationError(f"doc type code must be a stable lowercase id: {code}")
        if code in seen_codes:
            raise CatalogValidationError(f"duplicate doc type code: {code}")
        seen_codes.add(code)

        names = [item["name_cn"], *(item.get("aliases", []) or [])]
        for name in names:
            key = str(name).strip()
            if not key:
                continue
            previous = name_owner.get(key)
            if previous and previous != code:
                raise CatalogValidationError(
                    f"doc type name conflict for {key!r}: {previous} vs {code}"
                )
            name_owner[key] = code
