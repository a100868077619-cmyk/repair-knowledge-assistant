from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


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


def sync_chunks(
    aliyun: Path,
    region: str,
    bucket: str,
    work_dir: Path,
    output: Path,
    material_mappings_output: Path | None = None,
) -> dict:
    chunks_dir = work_dir / "chunks"
    material_mappings_dir = work_dir / "material-mappings"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    material_mappings_dir.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    if material_mappings_output is None:
        material_mappings_output = output.with_name("combined_material_mappings.jsonl")
    material_mappings_output.parent.mkdir(parents=True, exist_ok=True)

    run(
        [
            str(aliyun),
            "oss",
            "cp",
            f"oss://{bucket}/chunks/",
            str(chunks_dir),
            "--region",
            region,
            "--recursive",
            "--force",
        ]
    )

    run(
        [
            str(aliyun),
            "oss",
            "cp",
            f"oss://{bucket}/material-mappings/",
            str(material_mappings_dir),
            "--region",
            region,
            "--recursive",
            "--force",
        ]
    )

    files = sorted(chunks_dir.glob("*.jsonl"))
    mapping_files = sorted(material_mappings_dir.glob("*.jsonl"))
    with output.open("w", encoding="utf-8") as handle:
        for path in files:
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    handle.write(line + "\n")
    with material_mappings_output.open("w", encoding="utf-8") as handle:
        for path in mapping_files:
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    handle.write(line + "\n")

    return {
        "downloaded_files": [str(path) for path in files],
        "combined_chunks": str(output),
        "chunk_file_count": len(files),
        "downloaded_material_mapping_files": [str(path) for path in mapping_files],
        "combined_material_mappings": str(material_mappings_output),
        "material_mapping_file_count": len(mapping_files),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Download OSS chunks for local search.")
    parser.add_argument("--aliyun", type=Path, default=_aliyun_cli_default())
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--bucket", default="repair-knowledge-dev")
    parser.add_argument("--work-dir", type=Path, default=Path("data/cloud-search"))
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/cloud-search/combined_chunks.jsonl"),
    )
    parser.add_argument(
        "--material-mappings-output",
        type=Path,
        default=Path("data/cloud-search/combined_material_mappings.jsonl"),
    )
    args = parser.parse_args()

    result = sync_chunks(
        args.aliyun,
        args.region,
        args.bucket,
        args.work_dir,
        args.output,
        args.material_mappings_output,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
