from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class RetrievalChunk:
    chunk_id: str
    document_id: str
    chunk_type: str
    text: str
    source_file: str
    source_uri: str
    page_start: int
    page_end: int
    section_title: str | None = None
    brand: str | None = None
    year: str | None = None
    year_start: str | None = None
    year_end: str | None = None
    model: str | None = None
    engine: str | None = None
    engine_generation: str | None = None
    transmission: str | None = None
    market: str | None = None
    language: str | None = None
    system: str | None = None
    subsystem: str | None = None
    doc_type: str | None = None
    source_type: str | None = None
    source_priority: int | None = None
    document_confidence: float | None = None
    parser_confidence: float | None = None
    ocr_confidence: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

