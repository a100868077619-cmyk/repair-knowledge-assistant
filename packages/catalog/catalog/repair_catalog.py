from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Iterable

from .vehicle_catalog import CatalogValidationError


@dataclass(frozen=True)
class RepairCatalog:
    path: Path
    data: dict[str, Any]

    def match(self, query: str) -> dict[str, Any]:
        return match_repair_intent(query, self.data)


def load_repair_catalog(path: str | Path) -> RepairCatalog:
    catalog_path = Path(path)
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    validate_repair_catalog(data)
    return RepairCatalog(path=catalog_path, data=data)


def validate_repair_catalog(catalog: dict[str, Any]) -> None:
    if catalog.get("market") != "CN":
        raise CatalogValidationError("repair catalog market must be CN")
    if not catalog.get("material_unit_types"):
        raise CatalogValidationError("repair catalog must contain material_unit_types")
    if not catalog.get("system_groups"):
        raise CatalogValidationError("repair catalog must contain system_groups")

    seen_ids: set[str] = set()
    aliases_by_level: dict[str, dict[str, str]] = {
        "material": {},
        "group": {},
        "system": {},
        "subsystem": {},
    }

    for material in catalog.get("material_unit_types", []):
        _require_fields(material, ("code", "name_cn", "aliases"), "material_unit_type")
        _check_id(material["code"], "material_unit_type", seen_ids)
        _register_aliases(aliases_by_level["material"], material["code"], _node_aliases(material))

    for group in catalog.get("system_groups", []):
        _require_fields(group, ("group_id", "name_cn", "systems"), "system_group")
        _check_id(group["group_id"], "system_group", seen_ids)
        _register_aliases(aliases_by_level["group"], group["group_id"], _node_aliases(group))
        for system in group.get("systems", []):
            _require_fields(system, ("system_id", "name_cn", "subsystems"), "system")
            _check_id(system["system_id"], "system", seen_ids)
            _register_aliases(aliases_by_level["system"], system["system_id"], _node_aliases(system))
            for subsystem in system.get("subsystems", []):
                _require_fields(subsystem, ("subsystem_id", "name_cn", "aliases", "components"), "subsystem")
                _check_id(subsystem["subsystem_id"], "subsystem", seen_ids)
                _register_aliases(
                    aliases_by_level["subsystem"],
                    subsystem["subsystem_id"],
                    _node_aliases(subsystem),
                )


def match_repair_intent(query: str, catalog: dict[str, Any]) -> dict[str, Any]:
    validate_repair_catalog(catalog)
    query_norm = _norm(query)
    hits: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for entry in _build_repair_alias_index(catalog):
        alias_norm = entry["alias_norm"]
        if not alias_norm or alias_norm not in query_norm:
            continue
        key = (entry["level"], entry["id"])
        if key in seen:
            continue
        seen.add(key)
        hits.append(entry)

    best_material = next((hit for hit in hits if hit["level"] == "material"), None)
    best_subsystem = next((hit for hit in hits if hit["level"] == "subsystem"), None)
    best_system = next((hit for hit in hits if hit["level"] == "system"), None)
    best_group = next((hit for hit in hits if hit["level"] == "group"), None)

    return {
        "matched": bool(hits),
        "system": _context(best_subsystem or best_system or best_group),
        "material_unit_type": best_material["id"] if best_material else None,
        "hits": hits[:12],
    }


def _build_repair_alias_index(catalog: dict[str, Any]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for material in catalog.get("material_unit_types", []):
        for alias in _node_aliases(material):
            entries.append(
                {
                    "level": "material",
                    "id": material["code"],
                    "name_cn": material["name_cn"],
                    "alias": alias,
                    "alias_norm": _norm(alias),
                    "context": {"material_unit_type": material["code"]},
                }
            )

    for group in catalog.get("system_groups", []):
        group_context = {
            "system_group_id": group["group_id"],
            "system_group_name_cn": group["name_cn"],
        }
        for alias in _node_aliases(group):
            entries.append(_entry("group", group["group_id"], group["name_cn"], alias, group_context))
        for system in group.get("systems", []):
            system_context = {
                **group_context,
                "system_id": system["system_id"],
                "system_name_cn": system["name_cn"],
            }
            for alias in _node_aliases(system):
                entries.append(_entry("system", system["system_id"], system["name_cn"], alias, system_context))
            for subsystem in system.get("subsystems", []):
                subsystem_context = {
                    **system_context,
                    "subsystem_id": subsystem["subsystem_id"],
                    "subsystem_name_cn": subsystem["name_cn"],
                    "components": subsystem.get("components", []),
                }
                for alias in _node_aliases(subsystem):
                    entries.append(
                        _entry(
                            "subsystem",
                            subsystem["subsystem_id"],
                            subsystem["name_cn"],
                            alias,
                            subsystem_context,
                        )
                    )
                for component in subsystem.get("components", []):
                    entries.append(
                        _entry("component", subsystem["subsystem_id"], subsystem["name_cn"], component, subsystem_context)
                    )

    entries.sort(key=lambda item: (len(item["alias_norm"]), item["level"] == "material"), reverse=True)
    return entries


def _entry(level: str, node_id: str, name_cn: str, alias: str, context: dict[str, Any]) -> dict[str, Any]:
    return {
        "level": level,
        "id": node_id,
        "name_cn": name_cn,
        "alias": alias,
        "alias_norm": _norm(alias),
        "context": context,
    }


def _context(hit: dict[str, Any] | None) -> dict[str, Any] | None:
    return hit["context"] if hit else None


def _require_fields(node: dict[str, Any], fields: Iterable[str], label: str) -> None:
    missing = [field for field in fields if field not in node or node[field] in (None, "")]
    if missing:
        raise CatalogValidationError(f"{label} missing required fields: {missing}")


def _check_id(value: str, label: str, seen_ids: set[str]) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", value):
        raise CatalogValidationError(f"{label} id must be stable lowercase: {value}")
    if value in seen_ids:
        raise CatalogValidationError(f"duplicate repair catalog id: {value}")
    seen_ids.add(value)


def _register_aliases(alias_owner: dict[str, str], owner_id: str, aliases: Iterable[str]) -> None:
    for alias in aliases:
        alias_norm = _norm(alias)
        if not alias_norm:
            raise CatalogValidationError(f"empty alias on {owner_id}")
        previous = alias_owner.get(alias_norm)
        if previous and previous != owner_id:
            raise CatalogValidationError(f"repair alias conflict for {alias!r}: {previous} vs {owner_id}")
        alias_owner[alias_norm] = owner_id


def _node_aliases(node: dict[str, Any]) -> list[str]:
    aliases = [node.get("name_cn", "")]
    aliases.extend(node.get("aliases", []))
    return [str(alias) for alias in aliases if alias]


def _norm(value: str) -> str:
    text = str(value or "").casefold()
    text = re.sub(r"[\s_\-·/]+", "", text)
    text = re.sub(r"[（）()【】\[\]{}:：,，.。]+", "", text)
    return text
