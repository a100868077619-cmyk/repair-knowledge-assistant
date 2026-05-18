from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))

from retriever import LocalRetriever


def main() -> None:
    parser = argparse.ArgumentParser(description="Search local repair chunks JSONL.")
    parser.add_argument("chunks_jsonl", type=Path)
    parser.add_argument("query")
    parser.add_argument("--brand")
    parser.add_argument("--year")
    parser.add_argument("--model")
    parser.add_argument("--engine")
    parser.add_argument("--system")
    parser.add_argument("--doc-type")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    retriever = LocalRetriever.from_jsonl(args.chunks_jsonl)
    results = retriever.search(
        args.query,
        filters={
            "brand": args.brand,
            "year": args.year,
            "model": args.model,
            "engine": args.engine,
            "system": args.system,
            "doc_type": args.doc_type,
        },
        top_k=args.top_k,
    )

    print(json.dumps([result.to_dict() for result in results], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

