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


def run_aliyun(aliyun: Path, args: list[str], allow_failure: bool = False) -> dict:
    command = [str(aliyun), *args]
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        if allow_failure:
            return {"_failed": True, "stderr": completed.stderr, "stdout": completed.stdout}
        raise SystemExit(
            f"Command failed: {' '.join(command)}\n"
            f"STDOUT:\n{completed.stdout}\n"
            f"STDERR:\n{completed.stderr}"
        )
    if not completed.stdout.strip():
        return {}
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {"stdout": completed.stdout}


def function_body(bucket: str, object_key: str) -> dict:
    return {
        "functionName": "web-query-test",
        "description": "Temporary web/API test endpoint for Repair Knowledge Assistant.",
        "runtime": "python3.10",
        "handler": "index.handler",
        "memorySize": 1024,
        "timeout": 120,
        "instanceConcurrency": 4,
        "code": {
            "ossBucketName": bucket,
            "ossObjectName": object_key,
        },
    }


def trigger_body() -> dict:
    trigger_config = {
        "authType": "anonymous",
        "methods": ["GET", "POST", "OPTIONS"],
    }
    return {
        "triggerName": "http-web-query-test",
        "triggerType": "http",
        "triggerConfig": json.dumps(trigger_config, separators=(",", ":")),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy temporary FC web/query test function.")
    parser.add_argument("--aliyun", type=Path, default=_aliyun_cli_default())
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--service-name", default="repair-knowledge")
    parser.add_argument("--function-name", default="web-query-test")
    parser.add_argument("--code-bucket", default="repair-knowledge-dev")
    parser.add_argument("--code-object", default="deploy/fc-web-query-test.zip")
    parser.add_argument(
        "--zip",
        type=Path,
        default=Path(__file__).resolve().parent / "dist" / "fc-web-query-test.zip",
    )
    args = parser.parse_args()

    if not args.zip.exists():
        raise SystemExit(f"Zip package not found: {args.zip}")

    run_aliyun(
        args.aliyun,
        [
            "oss",
            "cp",
            str(args.zip),
            f"oss://{args.code_bucket}/{args.code_object}",
            "--region",
            args.region,
            "--force",
        ],
    )

    body = function_body(args.code_bucket, args.code_object)
    body["functionName"] = args.function_name
    created = run_aliyun(
        args.aliyun,
        [
            "fc-open",
            "CreateFunction",
            "--region",
            args.region,
            "--serviceName",
            args.service_name,
            "--body",
            json.dumps(body, separators=(",", ":")),
        ],
        allow_failure=True,
    )
    if created.get("_failed"):
        update_body = dict(body)
        update_body.pop("functionName", None)
        function = run_aliyun(
            args.aliyun,
            [
                "fc-open",
                "UpdateFunction",
                "--region",
                args.region,
                "--serviceName",
                args.service_name,
                "--functionName",
                args.function_name,
                "--body",
                json.dumps(update_body, separators=(",", ":")),
            ],
        )
        action = "updated"
    else:
        function = created
        action = "created"

    trigger = run_aliyun(
        args.aliyun,
        [
            "fc-open",
            "CreateTrigger",
            "--region",
            args.region,
            "--serviceName",
            args.service_name,
            "--functionName",
            args.function_name,
            "--body",
            json.dumps(trigger_body(), separators=(",", ":")),
        ],
        allow_failure=True,
    )
    if trigger.get("_failed"):
        print(json.dumps({"create_trigger_failed": trigger}, ensure_ascii=False, indent=2))
        trigger = run_aliyun(
            args.aliyun,
            [
                "fc-open",
                "GetTrigger",
                "--region",
                args.region,
                "--serviceName",
                args.service_name,
                "--functionName",
                args.function_name,
                "--triggerName",
                "http-web-query-test",
            ],
        )

    print(json.dumps({"function_action": action, "function": function, "trigger": trigger}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
