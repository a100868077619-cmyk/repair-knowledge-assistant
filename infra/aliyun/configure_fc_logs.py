from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def run(command: list[str], allow_conflict: bool = False) -> dict:
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    output = completed.stdout.strip()
    error = completed.stderr.strip()
    if completed.returncode != 0:
        if allow_conflict and ("ProjectAlreadyExist" in error or "LogStoreAlreadyExist" in error):
            return {"already_exists": True, "message": error}
        raise SystemExit(
            f"Command failed: {' '.join(command)}\nSTDOUT:\n{output}\nSTDERR:\n{error}"
        )
    if not output:
        return {}
    return json.loads(output)


def main() -> None:
    parser = argparse.ArgumentParser(description="Configure SLS logs for FC service.")
    parser.add_argument("--aliyun", type=Path, default=Path.home() / ".local" / "bin" / "aliyun")
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--service-name", default="repair-knowledge")
    parser.add_argument("--role", default="acs:ram::1381476739914857:role/fc-oss-role")
    parser.add_argument("--project", default="repair-knowledge-logs-1381476739914857-cn-beijing")
    parser.add_argument("--logstore", default="fc-process-materials")
    args = parser.parse_args()

    project_body = {
        "projectName": args.project,
        "description": "Logs for repair knowledge FC functions",
        "region": args.region,
    }
    print(
        json.dumps(
            {
                "create_project": run(
                    [
                        str(args.aliyun),
                        "sls",
                        "CreateProject",
                        "--region",
                        args.region,
                        "--body",
                        json.dumps(project_body, separators=(",", ":")),
                    ],
                    allow_conflict=True,
                )
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    logstore_body = {
        "logstoreName": args.logstore,
        "ttl": 30,
        "shardCount": 2,
        "autoSplit": True,
        "maxSplitShard": 4,
    }
    print(
        json.dumps(
            {
                "create_logstore": run(
                    [
                        str(args.aliyun),
                        "sls",
                        "CreateLogStore",
                        "--region",
                        args.region,
                        "--project",
                        args.project,
                        "--body",
                        json.dumps(logstore_body, separators=(",", ":")),
                    ],
                    allow_conflict=True,
                )
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    service_body = {
        "role": args.role,
        "logConfig": {
            "project": args.project,
            "logstore": args.logstore,
            "enableRequestMetrics": True,
            "enableInstanceMetrics": True,
        }
    }
    print(
        json.dumps(
            {
                "update_service": run(
                    [
                        str(args.aliyun),
                        "fc-open",
                        "UpdateService",
                        "--region",
                        args.region,
                        "--serviceName",
                        args.service_name,
                        "--body",
                        json.dumps(service_body, separators=(",", ":")),
                    ]
                )
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
