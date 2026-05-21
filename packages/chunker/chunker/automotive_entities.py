from __future__ import annotations

import re
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class AutomotiveEntity:
    entity_type: str
    value: str
    normalized_value: str
    raw_text: str
    confidence: float
    source: str = "regex"

    def to_dict(self) -> dict[str, str | float]:
        return asdict(self)


_DTC_PATTERN = re.compile(r"(?<![A-Za-z0-9])([PCBU][0-9A-F]{4}(?:[0-9A-F]{2})?)(?![A-Za-z0-9])", re.IGNORECASE)
_TERMINAL_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])([A-Z]{1,4}\d{1,3}[A-Z]?(?:[-/]\d{1,3})?|T\d{1,3}/\d{1,3})(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_PIN_LABEL_PATTERN = re.compile(r"\b(?:pin|terminal)\s*([A-Z]?\d{1,3})\b", re.IGNORECASE)
_CN_PIN_LABEL_PATTERN = re.compile(r"(?:端子|针脚|脚位)\s*([A-Z]?\d{1,3})", re.IGNORECASE)
_CONNECTOR_LABEL_PATTERN = re.compile(
    r"\b(?:connector|plug)\s*([A-Z]{1,4}\d{1,5}|[A-Z]{1,4}-[A-Z0-9]{1,6})\b",
    re.IGNORECASE,
)
_CN_CONNECTOR_LABEL_PATTERN = re.compile(
    r"(?:连接器|接插件|插接器|插头)\s*([A-Z]{1,4}\d{1,5}|[A-Z]{1,4}-[A-Z0-9]{1,6})",
    re.IGNORECASE,
)
_FUSE_PATTERN = re.compile(r"(?<![A-Za-z0-9])((?:EF|F)\d{1,3}[A-Z]?)(?![A-Za-z0-9])", re.IGNORECASE)
_FUSE_LABEL_PATTERN = re.compile(r"(?:保险丝|fuse)\s*((?:EF|F)\d{1,3}[A-Z]?)", re.IGNORECASE)
_RELAY_PATTERN = re.compile(r"(?<![A-Za-z0-9])(R\d{1,3}[A-Z]?)(?![A-Za-z0-9])", re.IGNORECASE)
_RELAY_LABEL_PATTERN = re.compile(r"(?:继电器|relay)\s*(R\d{1,3}[A-Z]?|[A-Za-z ]+relay)", re.IGNORECASE)
_GROUND_PATTERN = re.compile(r"(?<![A-Za-z0-9])(G(?:ND)?\d{0,3}|GND)(?![A-Za-z0-9])", re.IGNORECASE)
_SPLICE_PATTERN = re.compile(r"(?<![A-Za-z0-9])(S\d{1,3})(?![A-Za-z0-9])", re.IGNORECASE)
_WIRE_COLOR_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])([RGBYWVLOP]{1,2}(?:/[RGBYWVLOP]{1,2}){0,2})(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_CN_WIRE_COLOR_PATTERN = re.compile(r"([红黑白绿黄蓝棕灰紫橙粉]{1,2}(?:/[红黑白绿黄蓝棕灰紫橙粉]{1,2})?)")
_WIRE_SIZE_PATTERN = re.compile(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?\s*mm(?:2|²))(?![A-Za-z0-9])", re.IGNORECASE)
_ECU_PATTERN = re.compile(r"\b([A-Z/]?\s*ECU|BCM|VCU|BMS|ABS|ESP)\b", re.IGNORECASE)
_PAGE_CODE_PATTERN = re.compile(r"(?<![A-Za-z0-9])([A-Z]{1,4}[-–—]\d{1,4})(?![A-Za-z0-9])")

_WIRE_COLOR_VALUES = {
    "R",
    "B",
    "W",
    "G",
    "Y",
    "V",
    "L",
    "O",
    "P",
    "BR",
    "GR",
    "R/B",
    "W/R",
    "W/B",
    "B/W",
    "G/Y",
    "Y/B",
    "V/R",
}


def extract_entities(text: str) -> list[dict[str, str | float]]:
    entities: list[AutomotiveEntity] = []
    seen: set[tuple[str, str]] = set()

    def add(entity_type: str, raw_value: str, confidence: float) -> None:
        value = _normalize(raw_value)
        if not value:
            return
        key = (entity_type, value)
        if key in seen:
            return
        seen.add(key)
        entities.append(
            AutomotiveEntity(
                entity_type=entity_type,
                value=value,
                normalized_value=value,
                raw_text=raw_value.strip(),
                confidence=confidence,
            )
        )

    for match in _DTC_PATTERN.finditer(text):
        add("dtc_code", match.group(1), 0.98)
    for match in _TERMINAL_PATTERN.finditer(text):
        add("terminal_id", match.group(1), 0.92)
    for pattern in (_PIN_LABEL_PATTERN, _CN_PIN_LABEL_PATTERN):
        for match in pattern.finditer(text):
            add("pin_id", match.group(1), 0.9)
    for pattern in (_CONNECTOR_LABEL_PATTERN, _CN_CONNECTOR_LABEL_PATTERN):
        for match in pattern.finditer(text):
            add("connector_id", match.group(1), 0.93)
    for pattern in (_FUSE_LABEL_PATTERN, _FUSE_PATTERN):
        for match in pattern.finditer(text):
            add("fuse_id", match.group(1), 0.9)
    for pattern in (_RELAY_LABEL_PATTERN, _RELAY_PATTERN):
        for match in pattern.finditer(text):
            add("relay_id", match.group(1), 0.88)
    for match in _GROUND_PATTERN.finditer(text):
        add("ground_point", match.group(1), 0.86)
    for match in _SPLICE_PATTERN.finditer(text):
        add("splice_id", match.group(1), 0.82)
    for match in _WIRE_COLOR_PATTERN.finditer(text):
        value = _normalize(match.group(1))
        if value in _WIRE_COLOR_VALUES:
            add("wire_color", value, 0.82)
    for match in _CN_WIRE_COLOR_PATTERN.finditer(text):
        add("wire_color", match.group(1), 0.82)
    for match in _WIRE_SIZE_PATTERN.finditer(text):
        add("wire_size", match.group(1), 0.86)
    for match in _ECU_PATTERN.finditer(text):
        add("ecu_id", match.group(1), 0.85)
    for match in _PAGE_CODE_PATTERN.finditer(text):
        add("page_code", match.group(1), 0.88)

    return [entity.to_dict() for entity in entities]


def values_by_type(entities: list[dict[str, str | float]]) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for entity in entities:
        entity_type = str(entity.get("entity_type") or "")
        value = str(entity.get("normalized_value") or entity.get("value") or "")
        if entity_type and value:
            values.setdefault(entity_type, []).append(value)
    return {key: sorted(set(items)) for key, items in values.items()}


def _normalize(value: str) -> str:
    return re.sub(r"\s+", "", value.strip()).upper()
