from __future__ import annotations

import json
from pathlib import Path

from document_parser import parse_document


def parse_to_normalized_json(
    source_path: str | Path,
    output_path: str | Path,
    source_uri: str | None = None,
) -> dict:
    document = parse_document(source_path, source_uri=source_uri)
    payload = document.to_dict()

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload

