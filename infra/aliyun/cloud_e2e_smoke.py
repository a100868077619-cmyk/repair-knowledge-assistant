from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "infra" / "aliyun"))
sys.path.insert(0, str(ROOT / "packages" / "retriever"))

from cloud_parse_worker import parse_report_task
from cloud_search_sync import sync_chunks
from retriever import LocalRetriever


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


def oss_cp(aliyun: Path, region: str, source: str | Path, destination: str) -> None:
    run(
        [
            str(aliyun),
            "oss",
            "cp",
            str(source),
            destination,
            "--region",
            region,
            "--force",
        ]
    )


def list_reports(aliyun: Path, region: str, bucket: str) -> str:
    return run(
        [
            str(aliyun),
            "oss",
            "ls",
            f"oss://{bucket}/reports/ingest-tasks/",
            "--region",
            region,
        ]
    )


def wait_for_report(
    aliyun: Path,
    region: str,
    bucket: str,
    marker: str,
    timeout_seconds: int,
) -> str:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        listing = list_reports(aliyun, region, bucket)
        for line in listing.splitlines():
            if marker in line and line.strip().endswith(".json"):
                return line.split()[-1]
        time.sleep(3)
    raise TimeoutError(f"No ingest report found for marker {marker}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run real Aliyun ingest-to-search smoke test.")
    parser.add_argument("--aliyun", type=Path, default=_aliyun_cli_default())
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--bucket", default="repair-knowledge-dev")
    parser.add_argument(
        "--source",
        type=Path,
        default=ROOT / "samples" / "bmw-2020-demo" / "b48-oil-service.txt",
    )
    parser.add_argument("--object-key")
    parser.add_argument("--query", default="2020 BMW B48 oil capacity")
    parser.add_argument("--expect-text", default="5.25 L")
    parser.add_argument("--brand", default="BMW")
    parser.add_argument("--year", default="2020")
    parser.add_argument("--engine", default="B48")
    parser.add_argument("--timeout-seconds", type=int, default=60)
    parser.add_argument("--work-dir", type=Path, default=ROOT / "data" / "cloud-e2e-smoke")
    args = parser.parse_args()

    marker = datetime.now().strftime("%Y%m%d%H%M%S")
    default_suffix = args.source.suffix.lower() or ".txt"
    object_key = args.object_key or f"raw/bmw/2020/b48-oil-service-smoke-{marker}{default_suffix}"
    object_key = object_key.replace("{marker}", marker)
    source_uri = f"oss://{args.bucket}/{object_key}"
    report_marker = Path(object_key).stem.replace("-", "_").lower()

    oss_cp(args.aliyun, args.region, args.source, source_uri)
    report_uri = wait_for_report(
        args.aliyun,
        args.region,
        args.bucket,
        report_marker,
        args.timeout_seconds,
    )

    parse_status = parse_report_task(
        aliyun=args.aliyun,
        region=args.region,
        report_uri=report_uri,
        work_dir=args.work_dir / "parse",
    )
    sync_status = sync_chunks(
        aliyun=args.aliyun,
        region=args.region,
        bucket=args.bucket,
        work_dir=args.work_dir / "search",
        output=args.work_dir / "combined_chunks.jsonl",
    )
    retriever = LocalRetriever.from_jsonl(args.work_dir / "combined_chunks.jsonl")
    filters = {
        "brand": args.brand,
        "year": args.year,
        "engine": args.engine,
    }
    results = retriever.search(
        args.query,
        filters=filters,
        top_k=10,
    )
    if not results:
        raise SystemExit("Search returned no results")

    result_payloads = [result.to_dict() for result in results]
    matching_result = next(
        (
            result
            for result in result_payloads
            if result["source_uri"] == source_uri and args.expect_text in result["text"]
        ),
        None,
    )
    if matching_result is None:
        raise SystemExit(
            f"No result matched source {source_uri} with expected text {args.expect_text!r}"
        )

    print(
        json.dumps(
            {
                "status": "PASS",
                "uploaded": source_uri,
                "query": args.query,
                "expect_text": args.expect_text,
                "filters": filters,
                "ingest_report": report_uri,
                "parse_status": parse_status,
                "sync_status": sync_status,
                "matching_result": matching_result,
                "top_result": result_payloads[0],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

