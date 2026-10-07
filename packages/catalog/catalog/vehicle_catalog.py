from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Iterable


VALID_ENERGY_TYPES = {"BEV", "PHEV", "EREV", "FCEV", "ICE_GAS", "ICE_DIESEL", "HEV", "UNKNOWN"}
VALID_SCOPES = {"new_energy_only", "all_fuel_types"}
VALID_MARKETS = {"CN"}

# Per-brand drill-down dimension order (survey-informed, e.g. BMW uses
# year -> engine -> model while Mercedes-Benz groups by chassis code first).
VALID_DRILL_DIMENSIONS = {
    "model_year",
    "model",
    "cc",
    "engine_no",
    "fuel_type",
    "Chassis_code",
    "transmission_detail",
    "driving_mode",
    "body_type",
    "factory",
    "notes",
}

VALID_VARIANT_LIST_FIELDS = (
    "years",
    "engines",
    "chassis_codes",
    "fuel_types",
    "factories",
    "model_names",
    "driving_modes",
)


class CatalogValidationError(ValueError):
    """Raised when a catalog asset violates the stable directory contract."""


@dataclass(frozen=True)
class VehicleCatalog:
    path: Path
    data: dict[str, Any]

    def match(self, query: str) -> dict[str, Any]:
        return match_vehicle_intent(query, self.data)


def load_catalog(path: str | Path) -> VehicleCatalog:
    catalog_path = Path(path)
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    validate_catalog(data)
    return VehicleCatalog(path=catalog_path, data=data)


def validate_catalog(catalog: dict[str, Any]) -> None:
    if catalog.get("market") not in VALID_MARKETS:
        raise CatalogValidationError("vehicle catalog market must be CN")
    if catalog.get("scope") not in VALID_SCOPES:
        raise CatalogValidationError(
            f"vehicle catalog scope must be one of {sorted(VALID_SCOPES)}"
        )
    if not catalog.get("groups"):
        raise CatalogValidationError("vehicle catalog must contain at least one group")

    energy_codes = {item.get("code") for item in catalog.get("energy_types", [])}
    missing_energy = {"BEV", "PHEV", "EREV", "FCEV"} - energy_codes
    if missing_energy:
        raise CatalogValidationError(f"missing energy type codes: {sorted(missing_energy)}")

    seen_ids: set[str] = set()
    seen_paths: set[tuple[str, str, str, str]] = set()
    brand_alias_owner: dict[str, str] = {}

    for group in catalog.get("groups", []):
        _require_fields(group, ("group_id", "name_cn", "brands"), "group")
        _check_id(group["group_id"], "group_id", seen_ids)
        _reject_empty_aliases(group.get("aliases", []), group["group_id"])

        for brand in group.get("brands", []):
            _require_fields(brand, ("brand_id", "name_cn", "series"), "brand")
            _check_id(brand["brand_id"], "brand_id", seen_ids)
            _validate_brand_extensions(brand)
            _register_aliases(
                brand_alias_owner,
                brand["brand_id"],
                brand.get("aliases", []) + [brand["name_cn"]],
            )

            for series in brand.get("series", []):
                _require_fields(series, ("series_id", "name_cn", "models"), "series")
                _check_id(series["series_id"], "series_id", seen_ids)
                _reject_empty_aliases(series.get("aliases", []), series["series_id"])
                _validate_series_variants(series)

                for model in series.get("models", []):
                    _require_fields(model, ("model_id", "name_cn", "energy_type", "vehicle_class"), "model")
                    _check_id(model["model_id"], "model_id", seen_ids)
                    if model["energy_type"] not in VALID_ENERGY_TYPES:
                        raise CatalogValidationError(
                            f"invalid energy_type {model['energy_type']} on {model['model_id']}"
                        )
                    path_key = (
                        _norm(group["name_cn"]),
                        _norm(brand["name_cn"]),
                        _norm(series["name_cn"]),
                        _norm(model["name_cn"]),
                    )
                    if path_key in seen_paths:
                        raise CatalogValidationError(f"duplicate vehicle path: {path_key}")
                    seen_paths.add(path_key)
                    _reject_empty_aliases(model.get("aliases", []), model["model_id"])


def _validate_brand_extensions(brand: dict[str, Any]) -> None:
    """Validate optional v0.2 brand fields: initial, name_en, drill_config."""
    initial = brand.get("initial")
    if initial is not None and not re.fullmatch(r"[A-Z]", str(initial)):
        raise CatalogValidationError(f"brand initial must be one A-Z letter: {initial!r}")
    name_en = brand.get("name_en")
    if name_en is not None and not str(name_en).strip():
        raise CatalogValidationError(f"brand name_en must be non-empty: {brand.get('brand_id')}")
    drill = brand.get("drill_config")
    if drill is not None:
        if not isinstance(drill, list) or not drill:
            raise CatalogValidationError(f"brand drill_config must be a non-empty list: {brand.get('brand_id')}")
        unknown = [dim for dim in drill if dim not in VALID_DRILL_DIMENSIONS]
        if unknown:
            raise CatalogValidationError(
                f"brand drill_config has unknown dimensions {unknown} on {brand.get('brand_id')}"
            )


def _validate_series_variants(series: dict[str, Any]) -> None:
    """Validate optional v0.2 series.variants summary (surveyed variant skeleton)."""
    variants = series.get("variants")
    if variants is None:
        return
    if not isinstance(variants, dict):
        raise CatalogValidationError(f"series variants must be an object: {series['series_id']}")
    for field in VALID_VARIANT_LIST_FIELDS:
        values = variants.get(field)
        if values is None:
            continue
        if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
            raise CatalogValidationError(f"series variants.{field} must be a list of non-empty strings: {series['series_id']}")
    count = variants.get("variant_count")
    if count is not None and (not isinstance(count, int) or isinstance(count, bool) or count < 0):
        raise CatalogValidationError(f"series variants.variant_count must be a non-negative int: {series['series_id']}")


def build_alias_index(catalog: dict[str, Any]) -> list[dict[str, Any]]:
    validate_catalog(catalog)
    entries: list[dict[str, Any]] = []
    for group in catalog.get("groups", []):
        for brand in group.get("brands", []):
            for series in brand.get("series", []):
                for model in series.get("models", []):
                    context = {
                        "group_id": group["group_id"],
                        "group_name_cn": group["name_cn"],
                        "brand_id": brand["brand_id"],
                        "brand_name_cn": brand["name_cn"],
                        "series_id": series["series_id"],
                        "series_name_cn": series["name_cn"],
                        "model_id": model["model_id"],
                        "model_name_cn": model["name_cn"],
                        "energy_type": model["energy_type"],
                        "vehicle_class": model["vehicle_class"],
                    }
                    for level, node in (
                        ("brand", brand),
                        ("series", series),
                        ("model", model),
                    ):
                        for alias in _node_aliases(node):
                            entries.append(
                                {
                                    "alias": alias,
                                    "alias_norm": _norm(alias),
                                    "level": level,
                                    "context": context,
                                }
                            )
    entries.sort(key=lambda item: (len(item["alias_norm"]), item["level"] == "model"), reverse=True)
    return entries


def match_vehicle_intent(query: str, catalog: dict[str, Any]) -> dict[str, Any]:
    query_norm = _norm(query)
    hits: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for entry in build_alias_index(catalog):
        alias_norm = entry["alias_norm"]
        if not alias_norm or alias_norm not in query_norm:
            continue
        key = (entry["level"], entry["context"][f"{entry['level']}_id"])
        if key in seen:
            continue
        seen.add(key)
        hits.append(entry)

    best_model = next((hit for hit in hits if hit["level"] == "model"), None)
    best_series = next((hit for hit in hits if hit["level"] == "series"), None)
    best_brand = next((hit for hit in hits if hit["level"] == "brand"), None)
    best = best_model or best_series or best_brand
    return {
        "matched": bool(best),
        "best_level": best["level"] if best else None,
        "best": best["context"] if best else None,
        "hits": hits[:10],
    }


def _require_fields(node: dict[str, Any], fields: Iterable[str], label: str) -> None:
    missing = [field for field in fields if field not in node or node[field] in (None, "")]
    if missing:
        raise CatalogValidationError(f"{label} missing required fields: {missing}")


def _check_id(value: str, label: str, seen_ids: set[str]) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", value):
        raise CatalogValidationError(f"{label} must be a stable lowercase id: {value}")
    if value in seen_ids:
        raise CatalogValidationError(f"duplicate id: {value}")
    seen_ids.add(value)


def _register_aliases(
    alias_owner: dict[str, str],
    owner_id: str,
    aliases: Iterable[str],
    *,
    allow_shared_short: bool = False,
) -> None:
    for alias in aliases:
        alias_norm = _norm(alias)
        if not alias_norm:
            continue
        if allow_shared_short and len(alias_norm) <= 2:
            continue
        previous = alias_owner.get(alias_norm)
        if previous and previous != owner_id:
            raise CatalogValidationError(
                f"alias conflict for {alias!r}: {previous} vs {owner_id}"
            )
        alias_owner[alias_norm] = owner_id


def _reject_empty_aliases(aliases: Iterable[str], owner_id: str) -> None:
    for alias in aliases:
        if alias is None:
            raise CatalogValidationError(f"empty alias on {owner_id}")


def _node_aliases(node: dict[str, Any]) -> list[str]:
    aliases = [node.get("name_cn", "")]
    aliases.extend(node.get("aliases", []))
    return [alias for alias in aliases if alias]


def _norm(value: str) -> str:
    text = str(value or "").casefold()
    text = re.sub(r"[\s_\-·/]+", "", text)
    text = re.sub(r"[（）()【】\[\]{}:：,，.。]+", "", text)
    return text
