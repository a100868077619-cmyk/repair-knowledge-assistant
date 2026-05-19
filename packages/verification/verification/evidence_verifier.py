from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

HIGH_RISK_CHUNK_TYPES = {"torque_spec", "warning", "wiring", "fault_code", "system_diagram"}
MEDIUM_RISK_CHUNK_TYPES = {"fluid_spec", "procedure", "parts_catalog", "spec_table"}
TEXT_FALLBACK_FILTERS = {"model", "system", "subsystem"}


@dataclass(frozen=True)
class VerificationIssue:
    code: str
    message: str
    severity: str = "error"
    chunk_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class VerificationReport:
    status: str
    confidence: float
    issues: list[VerificationIssue] = field(default_factory=list)
    evidence_count: int = 0
    max_risk_level: str = "normal"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "confidence": self.confidence,
            "evidence_count": self.evidence_count,
            "max_risk_level": self.max_risk_level,
            "issues": [issue.to_dict() for issue in self.issues],
        }


def verify_evidence(
    evidence: list[dict[str, Any]],
    filters: dict[str, str | None] | None = None,
    min_source_priority: int | None = None,
) -> VerificationReport:
    filters = filters or {}
    issues: list[VerificationIssue] = []

    if not evidence:
        return VerificationReport(
            status="insufficient_evidence",
            confidence=0.0,
            issues=[
                VerificationIssue(
                    code="no_evidence",
                    message="No retrieved evidence was available.",
                )
            ],
            evidence_count=0,
        )

    max_risk = "normal"
    for chunk in evidence:
        _check_citation_fields(chunk, issues)
        _check_metadata_filters(chunk, filters, issues)
        _check_source_priority(chunk, min_source_priority, issues)
        _check_high_risk_chunk(chunk, issues)
        max_risk = _max_risk(max_risk, _chunk_risk(chunk))

    confidence = _confidence(evidence, issues, max_risk)
    status = "verified" if not _has_error(issues) else "needs_review"
    if any(issue.code == "no_evidence" for issue in issues):
        status = "insufficient_evidence"

    return VerificationReport(
        status=status,
        confidence=confidence,
        issues=issues,
        evidence_count=len(evidence),
        max_risk_level=max_risk,
    )


def _check_citation_fields(chunk: dict[str, Any], issues: list[VerificationIssue]) -> None:
    chunk_id = chunk.get("chunk_id")
    for field_name in ("source_uri", "source_file", "page_start", "page_end"):
        if chunk.get(field_name) in (None, ""):
            issues.append(
                VerificationIssue(
                    code=f"missing_{field_name}",
                    message=f"Evidence chunk is missing {field_name}.",
                    chunk_id=chunk_id,
                )
            )


def _check_metadata_filters(
    chunk: dict[str, Any],
    filters: dict[str, str | None],
    issues: list[VerificationIssue],
) -> None:
    chunk_id = chunk.get("chunk_id")
    metadata = chunk.get("metadata") if isinstance(chunk.get("metadata"), dict) else {}
    detected_values = metadata.get("detected_values") if isinstance(metadata.get("detected_values"), dict) else {}
    for key, expected in filters.items():
        if expected in (None, ""):
            continue
        if key == "year":
            if _matches_year(chunk, str(expected)) or _matches_text_fallback(chunk, str(expected)) or _is_unknown_year(chunk):
                continue
            issues.append(
                VerificationIssue(
                    code="metadata_mismatch_year",
                    message=f"Evidence metadata year does not match query filter {expected!r}.",
                    chunk_id=chunk_id,
                )
            )
            continue
        if key == "dtc":
            if _matches_dtc(chunk, str(expected), detected_values):
                continue
            issues.append(
                VerificationIssue(
                    code="metadata_mismatch_dtc",
                    message=f"Evidence does not match query filter dtc={expected!r}.",
                    chunk_id=chunk_id,
                )
            )
            continue
        actual = chunk.get(key)
        if actual is not None and str(actual).lower() == str(expected).lower():
            continue
        if (actual is None or key in TEXT_FALLBACK_FILTERS) and _matches_text_fallback(chunk, str(expected)):
            continue
        if actual is None:
            issues.append(
                VerificationIssue(
                    code=f"missing_metadata_{key}",
                    message=f"Evidence chunk is missing required metadata field {key}.",
                    chunk_id=chunk_id,
                )
            )
            continue
        issues.append(
            VerificationIssue(
                code=f"metadata_mismatch_{key}",
                message=f"Evidence metadata {key}={actual!r} does not match query filter {expected!r}.",
                chunk_id=chunk_id,
            )
        )


def _check_source_priority(
    chunk: dict[str, Any],
    min_source_priority: int | None,
    issues: list[VerificationIssue],
) -> None:
    if min_source_priority is None:
        return
    priority = _to_int(chunk.get("source_priority"))
    if priority is None:
        issues.append(
            VerificationIssue(
                code="missing_source_priority",
                message="Evidence chunk is missing source_priority.",
                chunk_id=chunk.get("chunk_id"),
                severity="warning",
            )
        )
        return
    if priority > min_source_priority:
        issues.append(
            VerificationIssue(
                code="weak_source_priority",
                message=f"Evidence source priority {priority} is weaker than required {min_source_priority}.",
                chunk_id=chunk.get("chunk_id"),
                severity="warning",
            )
        )


def _check_high_risk_chunk(chunk: dict[str, Any], issues: list[VerificationIssue]) -> None:
    chunk_type = chunk.get("chunk_type")
    if chunk_type not in HIGH_RISK_CHUNK_TYPES:
        return

    metadata = chunk.get("metadata") if isinstance(chunk.get("metadata"), dict) else {}
    detected_values = metadata.get("detected_values") if isinstance(metadata.get("detected_values"), dict) else {}
    if chunk_type in {"torque_spec", "fault_code", "wiring"} and not detected_values:
        issues.append(
            VerificationIssue(
                code="high_risk_missing_detected_values",
                message=f"High-risk chunk type {chunk_type} has no detected values metadata.",
                chunk_id=chunk.get("chunk_id"),
                severity="warning",
            )
        )


def _matches_text_fallback(chunk: dict[str, Any], expected: str) -> bool:
    target = expected.lower()
    searchable = " ".join(
        str(chunk.get(field) or "")
        for field in ("text", "section_title", "source_file", "source_uri")
    ).lower()
    return target in searchable


def _is_unknown_year(chunk: dict[str, Any]) -> bool:
    return (
        chunk.get("year") in (None, "")
        and chunk.get("year_start") in (None, "")
        and chunk.get("year_end") in (None, "")
    )


def _matches_year(chunk: dict[str, Any], year: str) -> bool:
    actual = chunk.get("year")
    if actual is not None and str(actual).lower() == year.lower():
        return True
    query_year = _to_int(year)
    start = _to_int(chunk.get("year_start"))
    end = _to_int(chunk.get("year_end"))
    if query_year is None or start is None:
        return False
    if end is None:
        end = start
    return start <= query_year <= end


def _matches_dtc(chunk: dict[str, Any], expected: str, detected_values: dict[str, Any]) -> bool:
    actual = chunk.get("dtc")
    if actual is not None and str(actual).lower() == expected.lower():
        return True
    fault_codes = detected_values.get("fault_codes") or []
    if any(str(code).lower() == expected.lower() for code in fault_codes):
        return True
    text = str(chunk.get("text") or "")
    section_title = str(chunk.get("section_title") or "")
    target = expected.lower()
    return target in text.lower() or target in section_title.lower()


def _chunk_risk(chunk: dict[str, Any]) -> str:
    metadata = chunk.get("metadata") if isinstance(chunk.get("metadata"), dict) else {}
    risk = metadata.get("risk_level")
    if risk in {"normal", "medium", "high"}:
        return str(risk)
    chunk_type = chunk.get("chunk_type")
    if chunk_type in HIGH_RISK_CHUNK_TYPES:
        return "high"
    if chunk_type in MEDIUM_RISK_CHUNK_TYPES:
        return "medium"
    return "normal"


def _max_risk(current: str, candidate: str) -> str:
    order = {"normal": 0, "medium": 1, "high": 2}
    return candidate if order[candidate] > order[current] else current


def _confidence(evidence: list[dict[str, Any]], issues: list[VerificationIssue], max_risk: str) -> float:
    confidence = 0.92 if evidence else 0.0
    confidence -= 0.18 * sum(1 for issue in issues if issue.severity == "error")
    confidence -= 0.08 * sum(1 for issue in issues if issue.severity == "warning")
    if max_risk == "high":
        confidence -= 0.05
    elif max_risk == "medium":
        confidence -= 0.02
    return round(max(0.0, min(confidence, 0.99)), 4)


def _has_error(issues: list[VerificationIssue]) -> bool:
    return any(issue.severity == "error" for issue in issues)


def _to_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
