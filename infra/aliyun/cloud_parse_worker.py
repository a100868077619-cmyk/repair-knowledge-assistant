from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages" / "schema"))
sys.path.insert(0, str(ROOT / "packages" / "document-parser"))
sys.path.insert(0, str(ROOT / "packages" / "chunker"))

from chunker import chunk_document
from document_parser import parse_document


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
    document = _with_metadata(document, _infer_metadata(object_key))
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


def _infer_metadata(object_key: str) -> dict[str, str]:
    lowered = object_key.lower()
    parts = [part.lower() for part in object_key.split("/")]
    metadata: dict[str, str] = {}

    if "bmw" in parts or "bmw" in lowered:
        metadata["brand"] = "BMW"

    for part in parts:
        if part.isdigit() and len(part) == 4:
            metadata["year"] = part
            break

    for engine in ("b48", "b58", "n20", "n55", "n63", "s58"):
        if engine in lowered:
            metadata["engine"] = engine.upper()
            break

    if "oil" in lowered or "engine" in lowered:
        metadata["system"] = "engine"
    if "fault" in lowered or "dtc" in lowered:
        metadata["doc_type"] = "fault_code"
    else:
        metadata.setdefault("doc_type", "repair_manual")

    return metadata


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
    parser.add_argument("--aliyun", type=Path, default=Path(r"C:\aliyun-cli\aliyun.exe"))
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
