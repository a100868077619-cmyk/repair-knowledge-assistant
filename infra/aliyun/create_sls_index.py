from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Create SLS full-text index.")
    parser.add_argument("--aliyun", type=Path, default=Path.home() / ".local" / "bin" / "aliyun")
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--project", default="repair-knowledge-logs-1381476739914857-cn-beijing")
    parser.add_argument("--logstore", default="fc-process-materials")
    args = parser.parse_args()

    body = {
        "line": {
            "token": [
                ",",
                " ",
                "'",
                '"',
                ";",
                "=",
                "(",
                ")",
                "[",
                "]",
                "{",
                "}",
                "?",
                "@",
                "&",
                "<",
                ">",
                "/",
                ":",
                "\n",
                "\t",
                "\r",
            ],
            "caseSensitive": False,
            "chn": False,
        }
    }
    command = [
        str(args.aliyun),
        "sls",
        "CreateIndex",
        "--region",
        args.region,
        "--project",
        args.project,
        "--logstore",
        args.logstore,
        "--body",
        json.dumps(body, separators=(",", ":")),
    ]
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        if "IndexAlreadyExist" not in completed.stderr:
            raise SystemExit(completed.stderr or completed.stdout)
        print(completed.stderr)
        return
    print(completed.stdout or "{}")


if __name__ == "__main__":
    main()
