from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from local_pipeline import run_pipeline


DATASETS = [
    {
        "source": ROOT / "samples" / "bmw-2020-demo" / "b48-oil-service.txt",
        "output_dir": ROOT / "data" / "local-pipeline-demo",
        "source_uri": "oss://repair-knowledge/raw/bmw/2020/b48-oil-service.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48", "model": "X5"},
    },
    {
        "source": ROOT / "samples" / "bmw-2020-demo" / "b48-fault-codes.txt",
        "output_dir": ROOT / "data" / "local-pipeline-demo",
        "source_uri": "oss://repair-knowledge/raw/bmw/2020/b48-fault-codes.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48", "model": "X5"},
    },
    {
        "source": ROOT / "samples" / "bmw-2020-demo" / "maintenance-schedule.txt",
        "output_dir": ROOT / "data" / "local-pipeline-demo",
        "source_uri": "oss://repair-knowledge/raw/bmw/2020/maintenance-schedule.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48", "model": "X5"},
    },
    {
        "source": ROOT / "samples" / "bmw-2020-demo" / "byd-wiring-diagram.txt",
        "output_dir": ROOT / "data" / "local-pipeline-demo",
        "source_uri": "oss://repair-knowledge/raw/byd/2024/wiring-diagram.txt",
        "metadata": {"brand": "BYD", "year": "2024", "model": "HanEV", "system": "electrical"},
    },
    {
        "source": ROOT / "samples" / "bmw-2020-demo" / "vw-cooling-diagnosis.txt",
        "output_dir": ROOT / "data" / "local-pipeline-demo",
        "source_uri": "oss://repair-knowledge/raw/volkswagen/2021/cooling-diagnosis.txt",
        "metadata": {"brand": "Volkswagen", "year": "2021", "model": "Tiguan", "engine": "EA888"},
    },
    {
        "source": ROOT / "samples" / "bmw-2020-demo" / "bmw-torque-specs.txt",
        "output_dir": ROOT / "data" / "local-pipeline-demo",
        "source_uri": "oss://repair-knowledge/raw/bmw/2020/torque-specs.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48", "model": "X5"},
    },
    {
        "source": ROOT / "data" / "cloud-parse-worker" / "b48-oil-service-autotrigger-20260517-1848.txt",
        "output_dir": ROOT / "data" / "cloud-parse-worker",
        "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service-autotrigger-20260517-1848.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48"},
    },
    {
        "source": ROOT / "data" / "cloud-e2e-smoke" / "parse" / "b48-oil-service-smoke-20260517190402.txt",
        "output_dir": ROOT / "data" / "cloud-e2e-smoke" / "parse",
        "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-oil-service-smoke-20260517190402.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48"},
    },
    {
        "source": ROOT / "data" / "cloud-e2e-smoke" / "parse" / "b48-oil-service-smoke-20260517190509.txt",
        "output_dir": ROOT / "data" / "cloud-e2e-smoke" / "parse",
        "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-oil-service-smoke-20260517190509.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48"},
    },
    {
        "source": ROOT / "data" / "cloud-e2e-smoke" / "parse" / "b48-oil-service-smoke-20260517190735.txt",
        "output_dir": ROOT / "data" / "cloud-e2e-smoke" / "parse",
        "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-oil-service-smoke-20260517190735.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48"},
    },
    {
        "source": ROOT / "data" / "web-parse-latest" / "api-upload-test.txt",
        "output_dir": ROOT / "data" / "web-parse-latest",
        "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/api-upload-test.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48"},
    },
    {
        "source": ROOT / "data" / "web-parse-latest" / "upload-smoke-20260517.txt",
        "output_dir": ROOT / "data" / "web-parse-latest",
        "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/upload-smoke-20260517.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48"},
    },
    {
        "source": ROOT / "data" / "web-parse-latest" / "b48-oil-service.txt",
        "output_dir": ROOT / "data" / "web-parse-latest",
        "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-oil-service.txt",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48"},
    },
    {
        "source": ROOT / "data" / "pdf-smoke" / "b48-pdf-smoke.pdf",
        "output_dir": ROOT / "data" / "pdf-smoke-output",
        "source_uri": "oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-pdf-smoke.pdf",
        "metadata": {"brand": "BMW", "year": "2020", "engine": "B48"},
    },
]


def _copy_chunks(summary: dict, aggregate_dir: Path) -> int:
    chunks_path = Path(summary["chunks_path"])
    lines = [line for line in chunks_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    destination = aggregate_dir / f"{summary['document_id']}.jsonl"
    destination.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return len(lines)


def main() -> None:
    aggregate_dir = ROOT / "data" / "local-pipeline-demo" / "chunks"
    aggregate_dir.mkdir(parents=True, exist_ok=True)

    summaries = []
    rebuilt_chunk_files = []
    skipped_sources = []

    for item in DATASETS:
        source = item["source"]
        if not source.exists():
            skipped_sources.append(str(source))
            continue

        summary = run_pipeline(
            source=source,
            output_dir=item["output_dir"],
            source_uri=item["source_uri"],
            metadata=item["metadata"],
        )
        copied_count = _copy_chunks(summary, aggregate_dir)
        summaries.append(summary)
        rebuilt_chunk_files.append(
            {
                "document_id": summary["document_id"],
                "source": str(source),
                "chunk_count": copied_count,
            }
        )

    combined_lines = []
    for path in sorted(aggregate_dir.glob("*.jsonl")):
        combined_lines.extend(
            line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
        )

    output_path = ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl"
    output_path.write_text("".join(line + "\n" for line in combined_lines), encoding="utf-8")

    print(
        json.dumps(
            {
                "rebuilt_documents": len(summaries),
                "combined_chunks": len(combined_lines),
                "output_path": str(output_path),
                "rebuilt_chunk_files": rebuilt_chunk_files,
                "skipped_sources": skipped_sources,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()