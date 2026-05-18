from __future__ import annotations

import argparse
import base64
import json
import subprocess
from pathlib import Path


def _aliyun_cli_default() -> Path:
    configured = Path.home() / ".local" / "bin" / "aliyun"
    if configured.exists():
        return configured
    return Path("aliyun")


def run_aliyun(aliyun: Path, args: list[str]) -> dict:
    command = [str(aliyun), *args]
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
    if not completed.stdout.strip():
        return {}
    return json.loads(completed.stdout)


def create_service(aliyun: Path, region: str, service_name: str) -> dict:
    body = {
        "serviceName": service_name,
        "description": "Repair knowledge assistant service",
    }
    return run_aliyun(
        aliyun,
        [
            "fc-open",
            "CreateService",
            "--region",
            region,
            "--body",
            json.dumps(body, separators=(",", ":")),
        ],
    )


def create_function(
    aliyun: Path,
    region: str,
    service_name: str,
    function_name: str,
    zip_path: Path,
) -> dict:
    code = base64.b64encode(zip_path.read_bytes()).decode("ascii")
    body = {
        "functionName": function_name,
        "description": "Process uploaded repair materials from OSS.",
        "runtime": "python3.10",
        "handler": "index.handler",
        "memorySize": 512,
        "timeout": 60,
        "environmentVariables": {
            "INGEST_TASK_STORE": "/tmp/repair-ingest/tasks.jsonl",
            "OSS_ENDPOINT": "oss-cn-beijing.aliyuncs.com",
            "REPORT_BUCKET": "repair-knowledge-dev",
            "REPORT_PREFIX": "reports/ingest-tasks/",
        },
        "code": {
            "zipFile": code,
        },
    }
    return run_aliyun(
        aliyun,
        [
            "fc-open",
            "CreateFunction",
            "--region",
            region,
            "--serviceName",
            service_name,
            "--body",
            json.dumps(body, separators=(",", ":")),
        ],
    )


def update_function(
    aliyun: Path,
    region: str,
    service_name: str,
    function_name: str,
    zip_path: Path,
) -> dict:
    code = base64.b64encode(zip_path.read_bytes()).decode("ascii")
    body = {
        "description": "Process uploaded repair materials from OSS.",
        "runtime": "python3.10",
        "handler": "index.handler",
        "memorySize": 512,
        "timeout": 60,
        "environmentVariables": {
            "INGEST_TASK_STORE": "/tmp/repair-ingest/tasks.jsonl",
            "OSS_ENDPOINT": "oss-cn-beijing.aliyuncs.com",
            "REPORT_BUCKET": "repair-knowledge-dev",
            "REPORT_PREFIX": "reports/ingest-tasks/",
        },
        "code": {
            "zipFile": code,
        },
    }
    return run_aliyun(
        aliyun,
        [
            "fc-open",
            "UpdateFunction",
            "--region",
            region,
            "--serviceName",
            service_name,
            "--functionName",
            function_name,
            "--body",
            json.dumps(body, separators=(",", ":")),
        ],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy FC OSS ingest function.")
    parser.add_argument("--aliyun", type=Path, default=_aliyun_cli_default())
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--service-name", default="repair-knowledge")
    parser.add_argument("--function-name", default="process-materials")
    parser.add_argument(
        "--zip",
        type=Path,
        default=Path(__file__).resolve().parent / "dist" / "fc-oss-ingest.zip",
    )
    parser.add_argument("--skip-service", action="store_true")
    parser.add_argument("--update-function", action="store_true")
    args = parser.parse_args()

    if not args.zip.exists():
        raise SystemExit(f"Zip package not found: {args.zip}")

    if not args.skip_service:
        service = create_service(args.aliyun, args.region, args.service_name)
        print(json.dumps({"service": service}, ensure_ascii=False, indent=2))

    if args.update_function:
        function = update_function(
            args.aliyun,
            args.region,
            args.service_name,
            args.function_name,
            args.zip,
        )
    else:
        function = create_function(
            args.aliyun,
            args.region,
            args.service_name,
            args.function_name,
            args.zip,
        )
    print(json.dumps({"function": function}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
