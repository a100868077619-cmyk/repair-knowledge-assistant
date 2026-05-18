from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))

from retriever import LocalRetriever


@dataclass(frozen=True)
class BenchmarkOutcome:
    case_id: str
    passed: bool
    reason: str
    top_chunk_id: str | None = None
    top_score: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "passed": self.passed,
            "reason": self.reason,
            "top_chunk_id": self.top_chunk_id,
            "top_score": self.top_score,
        }


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def run_benchmark(
    chunks_path: Path,
    cases_path: Path,
    top_k: int = 5,
) -> list[BenchmarkOutcome]:
    retriever = LocalRetriever.from_jsonl(chunks_path)
    outcomes: list[BenchmarkOutcome] = []
    for case in load_jsonl(cases_path):
        results = retriever.search(
            case["question"],
            filters=case.get("required_filters", {}),
            top_k=top_k,
        )
        outcomes.append(_evaluate_case(case, [result.to_dict() for result in results]))
    return outcomes


def _evaluate_case(case: dict[str, Any], results: list[dict[str, Any]]) -> BenchmarkOutcome:
    if not results:
        return BenchmarkOutcome(case["case_id"], False, "no_results")

    top = results[0]
    expected_chunk_types = set(case.get("expected_chunk_types", []))
    if expected_chunk_types and top.get("chunk_type") not in expected_chunk_types:
        return _fail(case, top, f"unexpected_chunk_type:{top.get('chunk_type')}")

    for expected in case.get("expected_answer_contains", []):
        if expected not in top.get("text", ""):
            return _fail(case, top, f"missing_expected_text:{expected}")

    for key, expected in case.get("expected_metadata", {}).items():
        if str(top.get(key, "")).lower() != str(expected).lower():
            return _fail(case, top, f"metadata_mismatch:{key}")

    source_contains = case.get("expected_source_uri_contains")
    if source_contains and source_contains not in top.get("source_uri", ""):
        return _fail(case, top, f"source_uri_missing:{source_contains}")

    expected_page = case.get("expected_page_start")
    if expected_page is not None and top.get("page_start") != expected_page:
        return _fail(case, top, f"page_start_mismatch:{top.get('page_start')}")

    return BenchmarkOutcome(
        case_id=case["case_id"],
        passed=True,
        reason="ok",
        top_chunk_id=top.get("chunk_id"),
        top_score=top.get("score"),
    )


def _fail(case: dict[str, Any], top: dict[str, Any], reason: str) -> BenchmarkOutcome:
    return BenchmarkOutcome(
        case_id=case["case_id"],
        passed=False,
        reason=reason,
        top_chunk_id=top.get("chunk_id"),
        top_score=top.get("score"),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local retrieval benchmark cases.")
    parser.add_argument(
        "--chunks",
        type=Path,
        default=ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl",
    )
    parser.add_argument(
        "--cases",
        type=Path,
        default=ROOT / "data" / "benchmark" / "retrieval_benchmark.jsonl",
    )
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    outcomes = run_benchmark(args.chunks, args.cases, top_k=args.top_k)
    passed = sum(1 for outcome in outcomes if outcome.passed)
    payload = {
        "passed": passed,
        "total": len(outcomes),
        "pass_rate": round(passed / max(len(outcomes), 1), 4),
        "outcomes": [outcome.to_dict() for outcome in outcomes],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if passed != len(outcomes):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
