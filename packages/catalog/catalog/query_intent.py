from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Any

from .repair_catalog import match_repair_intent
from .vehicle_catalog import match_vehicle_intent


@dataclass(frozen=True)
class QueryIntent:
    raw_query: str
    normalized_query: str
    vehicle_intent: dict[str, Any]
    repair_intent: dict[str, Any]
    residual_query: str
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_query_intent(
    query: str,
    *,
    vehicle_catalog: dict[str, Any],
    repair_catalog: dict[str, Any],
) -> QueryIntent:
    raw_query = str(query or "").strip()
    normalized_query = _normalize_for_display(raw_query)
    vehicle_intent = match_vehicle_intent(raw_query, vehicle_catalog)
    repair_intent = match_repair_intent(raw_query, repair_catalog)
    residual_query = _build_residual_query(raw_query, vehicle_intent, repair_intent)
    confidence = _score_intent(vehicle_intent, repair_intent)
    return QueryIntent(
        raw_query=raw_query,
        normalized_query=normalized_query,
        vehicle_intent=vehicle_intent,
        repair_intent=repair_intent,
        residual_query=residual_query,
        confidence=confidence,
    )


def _build_residual_query(
    query: str,
    vehicle_intent: dict[str, Any],
    repair_intent: dict[str, Any],
) -> str:
    residual = str(query or "")
    matched_aliases: list[str] = []
    for hit in vehicle_intent.get("hits", []):
        matched_aliases.append(str(hit.get("alias") or ""))
    for hit in repair_intent.get("hits", []):
        matched_aliases.append(str(hit.get("alias") or ""))

    for alias in sorted((item for item in matched_aliases if item), key=len, reverse=True):
        residual = residual.replace(alias, " ")
    residual = re.sub(r"\s+", " ", residual).strip()
    return residual


def _score_intent(vehicle_intent: dict[str, Any], repair_intent: dict[str, Any]) -> float:
    score = 0.0
    best_level = vehicle_intent.get("best_level")
    if best_level == "model":
        score += 0.45
    elif best_level == "series":
        score += 0.35
    elif best_level == "brand":
        score += 0.25
    if repair_intent.get("system"):
        score += 0.35
    if repair_intent.get("material_unit_type"):
        score += 0.2
    return round(min(score, 1.0), 4)


def _normalize_for_display(query: str) -> str:
    return re.sub(r"\s+", " ", query).strip()
