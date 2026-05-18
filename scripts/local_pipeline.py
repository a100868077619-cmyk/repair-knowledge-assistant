from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "schema"))
sys.path.insert(0, str(ROOT / "packages" / "document-parser"))
sys.path.insert(0, str(ROOT / "packages" / "chunker"))
sys.path.insert(0, str(ROOT / "infra" / "aliyun"))

from chunker import chunk_document
from document_parser import parse_document
from cloud_parse_worker import _infer_metadata


def infer_metadata_from_document(source: Path, document) -> dict:
    relative_hint = source.name
    return _infer_metadata(relative_hint, document)


def run_pipeline(
    source: Path,
    output_dir: Path,
    source_uri: str | None = None,
    metadata: dict | None = None,
) -> dict:
    document = parse_document(source, source_uri=source_uri)
    inferred_metadata = infer_metadata_from_document(source, document)
    combined_metadata = dict(inferred_metadata)
    if metadata:
        combined_metadata.update({key: value for key, value in metadata.items() if value is not None})
    if combined_metadata:
        document = _with_metadata(document, combined_metadata)

    chunks = chunk_document(document)
    output_dir.mkdir(parents=True, exist_ok=True)

    normalized_path = output_dir / f"{document.document_id}.normalized.json"
    chunks_path = output_dir / f"{document.document_id}.chunks.jsonl"

    normalized_path.write_text(
        json.dumps(document.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    chunks_path.write_text(
        "".join(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n" for chunk in chunks),
        encoding="utf-8",
    )

    return {
        "document_id": document.document_id,
        "normalized_path": str(normalized_path),
        "chunks_path": str(chunks_path),
        "page_count": len(document.pages),
        "chunk_count": len(chunks),
    }


def _with_metadata(document, metadata: dict):
    from repair_schema import NormalizedDocument

    merged = dict(document.metadata)
    merged.update({key: value for key, value in metadata.items() if value is not None})
    return NormalizedDocument(
        document_id=document.document_id,
        source_uri=document.source_uri,
        source_file=document.source_file,
        content_type=document.content_type,
        parser_version=document.parser_version,
        pages=document.pages,
        metadata=merged,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local repair document pipeline.")
    parser.add_argument("source", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("data/local-pipeline"))
    parser.add_argument("--source-uri")
    parser.add_argument("--brand")
    parser.add_argument("--year")
    parser.add_argument("--model")
    parser.add_argument("--engine")
    parser.add_argument("--system")
    parser.add_argument("--doc-type")
    args = parser.parse_args()

    summary = run_pipeline(
        source=args.source,
        output_dir=args.output_dir,
        source_uri=args.source_uri,
        metadata={
            "brand": args.brand,
            "year": args.year,
            "model": args.model,
            "engine": args.engine,
            "system": args.system,
            "doc_type": args.doc_type,
        },
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

