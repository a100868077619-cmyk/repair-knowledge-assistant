from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))

from retriever import LocalRetriever


CHECKS = [
    {
        "name": "system_engine_capacity",
        "question": "2020 BMW B48 oil capacity",
        "filters": {"brand": "BMW", "year": "2020", "engine": "B48", "system": "engine"},
        "expect_text": "5.25 L",
    },
    {
        "name": "doc_type_repair_manual_capacity",
        "question": "2020 BMW B48 oil capacity",
        "filters": {"brand": "BMW", "year": "2020", "engine": "B48", "doc_type": "repair_manual"},
        "expect_text": "5.25 L",
    },
    {
        "name": "dtc_p0171",
        "question": "P0171 intake leak",
        "filters": {"brand": "BMW", "year": "2020", "engine": "B48", "dtc": "P0171"},
        "expect_text": "P0171",
    },
    {
        "name": "wiring_electrical_byd",
        "question": "Han EV connector fuse relay",
        "filters": {"brand": "BYD", "year": "2024", "system": "electrical", "doc_type": "wiring_diagram"},
        "expect_text": "Fuse F18",
    },
    {
        "name": "maintenance_schedule_interval",
        "question": "BMW maintenance interval",
        "filters": {"brand": "BMW", "year": "2020", "doc_type": "maintenance_schedule"},
        "expect_text": "10000 km",
    },
]


def run_checks(chunks_path: Path) -> dict:
    retriever = LocalRetriever.from_jsonl(chunks_path)
    results = []
    passed = True

    for check in CHECKS:
        evidence = [result.to_dict() for result in retriever.search(check["question"], filters=check["filters"], top_k=5)]
        hit = next((item for item in evidence if check["expect_text"].lower() in item["text"].lower()), None)
        ok = hit is not None
        passed = passed and ok
        results.append(
            {
                "name": check["name"],
                "ok": ok,
                "filters": check["filters"],
                "question": check["question"],
                "expect_text": check["expect_text"],
                "top_result": evidence[0] if evidence else None,
                "match": hit,
            }
        )

    return {
        "status": "PASS" if passed else "FAIL",
        "chunks_path": str(chunks_path),
        "chunk_count": len(retriever.chunks),
        "checks": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local filter regression checks.")
    parser.add_argument(
        "--chunks",
        type=Path,
        default=ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl",
    )
    args = parser.parse_args()
    print(json.dumps(run_checks(args.chunks), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()