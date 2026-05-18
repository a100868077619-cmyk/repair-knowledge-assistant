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


def main() -> None:
    parser = argparse.ArgumentParser(description="Invoke FC OSS ingest with a local event JSON.")
    parser.add_argument("--aliyun", type=Path, default=_aliyun_cli_default())
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--service-name", default="repair-knowledge")
    parser.add_argument("--function-name", default="process-materials")
    parser.add_argument(
        "--event",
        type=Path,
        default=Path(__file__).resolve().parent / "sample-oss-event.json",
    )
    args = parser.parse_args()

    body = args.event.read_text(encoding="utf-8")
    command = [
        str(args.aliyun),
        "fc-open",
        "InvokeFunction",
        "--region",
        args.region,
        "--serviceName",
        args.service_name,
        "--functionName",
        args.function_name,
        "--body",
        body,
    ]
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        raise SystemExit(completed.stderr or completed.stdout)

    print(json.dumps(json.loads(completed.stdout), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
