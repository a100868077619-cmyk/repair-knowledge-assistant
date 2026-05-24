from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "eval"))

from eval_case import load_benchmark_cases


@dataclass(frozen=True)
class AcceptanceOutcome:
    case_id: str
    question: str
    passed: bool
    reason: str
    answer_mode: str | None = None
    evidence_count: int = 0
    top_source_file: str | None = None
    top_page_start: int | None = None
    top_page_end: int | None = None
    evidence_pages: list[str] | None = None
    clarification: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "question": self.question,
            "passed": self.passed,
            "reason": self.reason,
            "answer_mode": self.answer_mode,
            "evidence_count": self.evidence_count,
            "top_source_file": self.top_source_file,
            "top_page_start": self.top_page_start,
            "top_page_end": self.top_page_end,
            "evidence_pages": self.evidence_pages or [],
            "clarification": self.clarification,
        }


def run_acceptance_cases(api_base: str, cases_path: Path, top_k: int = 5) -> list[AcceptanceOutcome]:
    outcomes: list[AcceptanceOutcome] = []
    for case in load_benchmark_cases(cases_path):
        payload = {
            "question": case["question"],
            "filters": {},
            "top_k": top_k,
            "auto_override_filters": True,
            "auto_relax_filters": True,
        }
        response = _post_json(f"{api_base.rstrip('/')}/query", payload)
        outcomes.append(_evaluate_case(case, response))
    return outcomes


def _post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"API request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"API request failed: {exc.reason}") from exc


def _evaluate_case(case: dict[str, Any], response: dict[str, Any]) -> AcceptanceOutcome:
    evidence = response.get("evidence") or []
    clarification = response.get("query_clarification") or {}
    top = evidence[0] if evidence else {}
    requirements = case["evidence_requirements"]
    expected_behavior = case["expected_behavior"]

    if expected_behavior in {"verified_answer_or_clarification", "clarify_or_precise_fuzzy_match"}:
        if _has_clarification(clarification) and not _violates_negative_constraints(evidence, requirements):
            return _outcome(case, response, True, "clarification_ok")

    min_count = int(requirements.get("min_evidence_count", 0))
    if len(evidence) < min_count:
        return _outcome(case, response, False, f"evidence_count:{len(evidence)}<{min_count}")

    if not evidence:
        if expected_behavior in {"insufficient_evidence", "no_answer"}:
            return _outcome(case, response, True, "no_evidence_ok")
        return _outcome(case, response, False, "no_evidence")

    negative_violation = _violates_negative_constraints(evidence, requirements)
    if negative_violation:
        return _outcome(case, response, False, negative_violation)

    for expected in requirements.get("expected_answer_contains", []):
        if not any(str(expected) in _evidence_text(item) for item in evidence):
            return _outcome(case, response, False, f"missing_expected_text:{expected}")

    for expected in requirements.get("required_source_file_contains", []):
        if not any(str(expected).lower() in _source_text(item).lower() for item in evidence):
            return _outcome(case, response, False, f"missing_source_text:{expected}")

    for page_range in requirements.get("required_page_ranges", []):
        if not _page_range_covered(evidence, page_range):
            return _outcome(
                case,
                response,
                False,
                f"missing_page_range:{page_range.get('page_start')}-{page_range.get('page_end')}",
            )

    if requirements.get("must_include_page_images") and not any(item.get("page_images") for item in evidence):
        return _outcome(case, response, False, "missing_page_images")

    if requirements.get("must_be_complete_material_unit") and not response.get("material_units"):
        return _outcome(case, response, False, "missing_material_unit")

    return _outcome(case, response, True, "ok")


def _outcome(case: dict[str, Any], response: dict[str, Any], passed: bool, reason: str) -> AcceptanceOutcome:
    evidence = response.get("evidence") or []
    top = evidence[0] if evidence else {}
    clarification = response.get("query_clarification") or {}
    return AcceptanceOutcome(
        case_id=case["case_id"],
        question=case["question"],
        passed=passed,
        reason=reason,
        answer_mode=response.get("answer_mode"),
        evidence_count=len(evidence),
        top_source_file=top.get("source_file"),
        top_page_start=top.get("page_start"),
        top_page_end=top.get("page_end"),
        evidence_pages=[
            f"{item.get('page_start')}-{item.get('page_end')}"
            for item in evidence
            if item.get("page_start") is not None and item.get("page_end") is not None
        ],
        clarification=clarification.get("message") if isinstance(clarification, dict) else None,
    )


def _has_clarification(clarification: Any) -> bool:
    return isinstance(clarification, dict) and bool(clarification.get("need_clarification") or clarification.get("message"))


def _violates_negative_constraints(evidence: list[dict[str, Any]], requirements: dict[str, Any]) -> str:
    forbidden_brand = str(requirements.get("must_not_return_brand") or "").strip()
    if forbidden_brand:
        for item in evidence:
            if forbidden_brand.lower() in _source_text(item).lower() or forbidden_brand.lower() in str(item.get("brand") or "").lower():
                return f"forbidden_brand:{forbidden_brand}"
    return ""


def _evidence_text(item: dict[str, Any]) -> str:
    return " ".join(
        str(value or "")
        for value in (
            item.get("text"),
            item.get("section_title"),
            item.get("source_file"),
            item.get("source_uri"),
        )
    )


def _source_text(item: dict[str, Any]) -> str:
    document = item.get("document") or {}
    return " ".join(
        str(value or "")
        for value in (
            item.get("source_file"),
            item.get("source_uri"),
            document.get("title"),
            document.get("source_file"),
            document.get("manual_link"),
        )
    )


def _page_range_covered(evidence: list[dict[str, Any]], page_range: dict[str, Any]) -> bool:
    required_start = page_range.get("page_start")
    required_end = page_range.get("page_end")
    if not isinstance(required_start, int) or not isinstance(required_end, int):
        return False
    for item in evidence:
        if item.get("page_start") == required_start and item.get("page_end") == required_end:
            return True

    by_source: dict[str, set[int]] = {}
    for item in evidence:
        source = str(item.get("source_uri") or item.get("source_file") or "")
        page_start = item.get("page_start")
        page_end = item.get("page_end")
        if not source or not isinstance(page_start, int) or not isinstance(page_end, int):
            continue
        by_source.setdefault(source, set()).update(range(page_start, page_end + 1))
    required_pages = set(range(required_start, required_end + 1))
    return any(required_pages <= pages for pages in by_source.values())


def main() -> None:
    parser = argparse.ArgumentParser(description="Run mechanic-facing web MVP acceptance cases against the local API.")
    parser.add_argument("--api-base", default="http://127.0.0.1:8080")
    parser.add_argument("--cases", type=Path, default=ROOT / "data" / "benchmark" / "web_repair_acceptance_cases.jsonl")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    outcomes = run_acceptance_cases(args.api_base, args.cases, top_k=args.top_k)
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
