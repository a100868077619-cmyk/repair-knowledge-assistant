from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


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
    parser = argparse.ArgumentParser(description="Create OSS trigger for FC ingest.")
    parser.add_argument("--aliyun", type=Path, default=Path(r"C:\aliyun-cli\aliyun.exe"))
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--account-id", default="1381476739914857")
    parser.add_argument("--service-name", default="repair-knowledge")
    parser.add_argument("--function-name", default="process-materials")
    parser.add_argument("--bucket", default="repair-knowledge-dev")
    parser.add_argument("--trigger-name", default="oss-raw-upload")
    parser.add_argument("--prefix", default="raw/")
    parser.add_argument("--suffix", default=".txt")
    args = parser.parse_args()

    source_arn = f"acs:oss:{args.region}:{args.account_id}:{args.bucket}"
    invocation_role = (
        f"acs:ram::{args.account_id}:role/aliyunosseventnotificationrole"
    )
    trigger_config = {
        "events": ["oss:ObjectCreated:PutObject"],
        "filter": {
            "key": {
                "prefix": args.prefix,
                "suffix": args.suffix,
            }
        },
    }
    body = {
        "triggerName": args.trigger_name,
        "triggerType": "oss",
        "invocationRole": invocation_role,
        "sourceArn": source_arn,
        "triggerConfig": json.dumps(trigger_config, separators=(",", ":")),
    }

    result = run_json(
        [
            str(args.aliyun),
            "fc-open",
            "CreateTrigger",
            "--region",
            args.region,
            "--serviceName",
            args.service_name,
            "--functionName",
            args.function_name,
            "--body",
            json.dumps(body, separators=(",", ":")),
        ]
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
