from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages" / "schema"))
sys.path.insert(0, str(ROOT / "packages" / "document-parser"))
sys.path.insert(0, str(ROOT / "packages" / "chunker"))

from chunker import chunk_document
from document_parser import parse_document


def _aliyun_cli_default() -> Path:
    configured = Path.home() / ".local" / "bin" / "aliyun"
    if configured.exists():
        return configured
    return Path("aliyun")


def run(command: list[str]) -> str:
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        raise SystemExit(
            f"Command failed: {' '.join(command)}\n"
            f"STDOUT:\n{completed.stdout}\n"
            f"STDERR:\n{completed.stderr}"
        )
    return completed.stdout


def oss_cp(aliyun: Path, region: str, source: str | Path, destination: str | Path) -> None:
    run(
        [
            str(aliyun),
            "oss",
            "cp",
            str(source),
            str(destination),
            "--region",
            region,
            "--force",
        ]
    )


def parse_report_task(
    aliyun: Path,
    region: str,
    report_uri: str,
    work_dir: Path,
) -> dict:
    work_dir.mkdir(parents=True, exist_ok=True)
    report_path = work_dir / "task-report.json"
    oss_cp(aliyun, region, report_uri, report_path)

    report = json.loads(report_path.read_text(encoding="utf-8"))
    task = report["task"]
    bucket = task["bucket"]
    object_key = task["object_key"]
    source_uri = f"oss://{bucket}/{object_key}"
    source_path = work_dir / Path(object_key).name
    oss_cp(aliyun, region, source_uri, source_path)

    document = parse_document(source_path, source_uri=source_uri)
    document = _with_metadata(document, _infer_metadata(object_key, document))
    chunks = chunk_document(document)

    normalized_path = work_dir / f"{document.document_id}.normalized.json"
    chunks_path = work_dir / f"{document.document_id}.chunks.jsonl"
    normalized_path.write_text(
        json.dumps(document.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    chunks_path.write_text(
        "".join(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n" for chunk in chunks),
        encoding="utf-8",
    )

    normalized_uri = f"oss://{bucket}/normalized/{document.document_id}.json"
    chunks_uri = f"oss://{bucket}/chunks/{document.document_id}.jsonl"
    oss_cp(aliyun, region, normalized_path, normalized_uri)
    oss_cp(aliyun, region, chunks_path, chunks_uri)

    status = {
        "task_id": task["task_id"],
        "source_uri": source_uri,
        "normalized_uri": normalized_uri,
        "chunks_uri": chunks_uri,
        "page_count": len(document.pages),
        "chunk_count": len(chunks),
        "status": "PARSED",
    }
    status_path = work_dir / f"{task['task_id']}.parse-status.json"
    status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    status_uri = f"oss://{bucket}/reports/parse-status/{task['task_id']}.json"
    oss_cp(aliyun, region, status_path, status_uri)
    return status


def _infer_metadata(object_key: str, document) -> dict[str, str]:
    lowered = object_key.lower()
    parts = [part.lower() for part in object_key.split("/")]
    raw_text = "\n".join(page.text for page in document.pages)
    text_body = raw_text.lower()
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    title = lines[0].lower() if lines else ""
    lead_text = "\n".join(lines[:8]).lower()
    metadata: dict[str, str] = {}

    if "bmw" in parts or "bmw" in lowered or "bmw" in text_body:
        metadata["brand"] = "BMW"
    if "byd" in parts or "byd" in lowered or "比亚迪" in text_body:
        metadata["brand"] = "BYD"
    if "volkswagen" in parts or "vw" in parts or "大众" in text_body:
        metadata["brand"] = "Volkswagen"

    for part in parts:
        if part.isdigit() and len(part) == 4:
            metadata["year"] = part
            break
    if "year" not in metadata:
        year_match = re.search(r"\b(19\d{2}|20\d{2}|21\d{2})\b", text_body)
        if year_match:
            metadata["year"] = year_match.group(1)

    for engine in ("b48", "b58", "n20", "n55", "n63", "s58", "ea888", "ea837"):
        if engine in lowered or engine in text_body:
            metadata["engine"] = engine.upper()
            break

    for model in ("x5", "x3", "x1", "3 series", "5 series", "touareg", "tiguan", "汉ev", "汉 ev", "秦plus", "秦 plus"):
        if model in lowered or model in text_body:
            metadata["model"] = model.upper().replace(" ", "") if model.isascii() else model.replace(" ", "")
            break

    dtc_match = re.search(r"\b([PBCU]\d{4})\b", text_body.upper())
    if dtc_match:
        metadata["dtc"] = dtc_match.group(1)

    system_rules = {
        "cooling": ("coolant", "water pump", "thermostat", "radiator", "cooling"),
        "electrical": ("wiring", "can bus", "circuit", "voltage", "relay", "electrical", "电路", "原理图"),
        "fuel": ("fuel", "injector", "rail pressure", "mixture", "燃油"),
        "intake": ("intake", "maf", "boost leak", "进气", "air flow"),
        "engine": ("oil", "engine", "misfire", "timing", "crankcase", "点火", "lubrication"),
    }
    system_scores: dict[str, int] = {}
    for system_name, keywords in system_rules.items():
        score = 0
        for keyword in keywords:
            if keyword in lowered:
                score += 3
            if keyword in title:
                score += 4
            if keyword in lead_text:
                score += 2
            score += text_body.count(keyword)
        if score:
            system_scores[system_name] = score
    if system_scores:
        metadata["system"] = max(sorted(system_scores.items()), key=lambda item: item[1])[0]

    fault_code_mentions = (
        len(re.findall(r"\bfault code\b", text_body))
        + len(re.findall(r"\bdtc\b", text_body))
        + text_body.count("故障码")
        + len(re.findall(r"\b[PBCU]\d{4}\b", text_body.upper()))
    )
    maintenance_hints = (
        _contains_any(title, ("maintenance schedule", "service interval", "保养计划", "保养周期"))
        or _contains_any(lead_text, ("maintenance", "schedule", "interval", "保养", "周期"))
        or _contains_any(text_body, ("maintenance schedule", "service interval", "whichever comes first", "保养计划", "保养周期"))
    )
    procedure_hints = (
        "service" in title
        or "procedure" in lead_text
        or "oil service" in text_body
        or "replacement procedure" in text_body
    )
    wiring_hints = (
        _contains_any(lowered, ("wiring", "diagram"))
        or _contains_any(text_body, ("电路", "原理图", "接线图"))
    )
    explicit_fault_doc = (
        _contains_any(lowered, ("fault-code", "fault_code", "dtc"))
        or title.startswith("fault code")
        or title.startswith("故障码")
    )

    if wiring_hints:
        metadata["doc_type"] = "wiring_diagram"
    elif maintenance_hints and not explicit_fault_doc:
        metadata["doc_type"] = "maintenance_schedule"
    elif explicit_fault_doc or (fault_code_mentions >= 2 and not procedure_hints):
        metadata["doc_type"] = "fault_code"
    else:
        metadata.setdefault("doc_type", "repair_manual")

    return metadata


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in text for keyword in keywords)


def _with_metadata(document, metadata: dict[str, str]):
    from repair_schema import NormalizedDocument

    merged = dict(document.metadata)
    merged.update(metadata)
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
    parser = argparse.ArgumentParser(description="Parse one OSS ingest task report.")
    parser.add_argument("report_uri")
    parser.add_argument("--aliyun", type=Path, default=_aliyun_cli_default())
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--work-dir", type=Path, default=ROOT / "data" / "cloud-parse-worker")
    args = parser.parse_args()

    status = parse_report_task(
        aliyun=args.aliyun,
        region=args.region,
        report_uri=args.report_uri,
        work_dir=args.work_dir,
    )
    print(json.dumps(status, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
