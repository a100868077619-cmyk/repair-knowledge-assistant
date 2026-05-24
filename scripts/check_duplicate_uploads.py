from __future__ import annotations

import argparse
import json
import urllib.request
from typing import Any


def _post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Check duplicate upload reminder signals without uploading files.")
    parser.add_argument("--api-base", default="http://127.0.0.1:8080")
    args = parser.parse_args()

    same_name = _post_json(
        f"{args.api_base.rstrip('/')}/upload/duplicates",
        {"filename": "HAC-EPB维修手册（最新）.pdf", "size": 123456, "title": "HAC-EPB维修手册（最新）"},
    )
    payload = {
        "same_name": same_name,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))

    if same_name.get("duplicate_count", 0) < 1:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
