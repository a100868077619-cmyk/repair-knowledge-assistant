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


def run_json(command: list[str]) -> dict:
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
    return json.loads(completed.stdout) if completed.stdout.strip() else {}


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or update OSS trigger for FC ingest.")
    parser.add_argument("--aliyun", type=Path, default=_aliyun_cli_default())
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--account-id", default="1381476739914857")
    parser.add_argument("--service-name", default="repair-knowledge")
    parser.add_argument("--function-name", default="process-materials")
    parser.add_argument("--bucket", default="repair-knowledge-dev")
    parser.add_argument("--trigger-name", default="oss-raw-upload")
    parser.add_argument("--prefix", default="raw/")
    parser.add_argument("--suffix", default="")
    parser.add_argument("--update", action="store_true")
    args = parser.parse_args()

    source_arn = f"acs:oss:{args.region}:{args.account_id}:{args.bucket}"
    invocation_role = (
        f"acs:ram::{args.account_id}:role/aliyunosseventnotificationrole"
    )
    key_filter = {
        "prefix": args.prefix,
    }
    if args.suffix:
        key_filter["suffix"] = args.suffix

    trigger_config = {
        "events": ["oss:ObjectCreated:PutObject"],
        "filter": {
            "key": key_filter,
        },
    }
    body = {
        "triggerName": args.trigger_name,
        "triggerType": "oss",
        "invocationRole": invocation_role,
        "sourceArn": source_arn,
        "triggerConfig": json.dumps(trigger_config, separators=(",", ":")),
    }

    command = [
        str(args.aliyun),
        "fc-open",
        "UpdateTrigger" if args.update else "CreateTrigger",
        "--region",
        args.region,
        "--serviceName",
        args.service_name,
        "--functionName",
        args.function_name,
    ]
    if args.update:
        command.extend(["--triggerName", args.trigger_name])
    command.extend([
        "--body",
        json.dumps(body, separators=(",", ":")),
    ])

    result = run_json(command)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()