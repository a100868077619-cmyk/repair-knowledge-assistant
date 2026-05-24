from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any


class BenchmarkCaseValidationError(ValueError):
    """Raised when a benchmark/failure case cannot be used as regression data."""


REQUIRED_FIELDS = {
    "case_id",
    "question",
    "case_type",
    "expected_behavior",
    "risk_level",
    "expected_intent",
    "evidence_requirements",
}

VALID_CASE_TYPES = {"positive", "negative", "regression", "failure", "acceptance"}
VALID_EXPECTED_BEHAVIORS = {
    "verified_answer",
    "evidence_only",
    "insufficient_evidence",
    "no_answer",
    "clarify_or_precise_fuzzy_match",
    "verified_answer_or_clarification",
}
VALID_RISK_LEVELS = {"low", "normal", "medium", "high", "critical"}


def load_benchmark_cases(path: str | Path) -> list[dict[str, Any]]:
    cases = []
    for line_number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        case = json.loads(line)
        validate_benchmark_case(case, line_number=line_number)
        cases.append(case)
    return cases


def validate_benchmark_case(case: dict[str, Any], *, line_number: int | None = None) -> None:
    label = f"line {line_number}: " if line_number else ""
    missing = sorted(field for field in REQUIRED_FIELDS if field not in case)
    if missing:
        raise BenchmarkCaseValidationError(f"{label}missing fields: {missing}")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.:-]*", str(case["case_id"])):
        raise BenchmarkCaseValidationError(f"{label}case_id must be stable lowercase")
    if case["case_type"] not in VALID_CASE_TYPES:
        raise BenchmarkCaseValidationError(f"{label}invalid case_type")
    if case["expected_behavior"] not in VALID_EXPECTED_BEHAVIORS:
        raise BenchmarkCaseValidationError(f"{label}invalid expected_behavior")
    if case["risk_level"] not in VALID_RISK_LEVELS:
        raise BenchmarkCaseValidationError(f"{label}invalid risk_level")
    evidence = case["evidence_requirements"]
    if not isinstance(evidence, dict):
        raise BenchmarkCaseValidationError(f"{label}evidence_requirements must be an object")
    min_count = evidence.get("min_evidence_count")
    if not isinstance(min_count, int) or min_count < 0:
        raise BenchmarkCaseValidationError(f"{label}min_evidence_count must be a non-negative integer")
    for page_range in evidence.get("required_page_ranges", []):
        if page_range.get("page_start", 0) < 1 or page_range.get("page_end", 0) < page_range.get("page_start", 0):
            raise BenchmarkCaseValidationError(f"{label}invalid required page range")
