from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


DEFAULT_QUERIES = [
    "C113486",
    "比亚迪秦窗控系统",
    "2018年比亚迪秦防盗系统ECU端子图",
]


@dataclass(frozen=True)
class LinkCheck:
    query: str
    source_file: str
    page: int | None
    url: str
    status: int
    content_type: str
    ok: bool
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "source_file": self.source_file,
            "page": self.page,
            "url": self.url,
            "status": self.status,
            "content_type": self.content_type,
            "ok": self.ok,
            "error": self.error,
        }


def run_checks(api_base: str, queries: list[str]) -> list[LinkCheck]:
    checks: list[LinkCheck] = []
    for query in queries:
        response = _query(api_base, query)
        for evidence in response.get("evidence") or []:
            source_file = str(evidence.get("source_file") or "").strip()
            if not source_file.lower().endswith(".pdf"):
                continue
            page = _as_int(evidence.get("page_start"))
            checks.append(_check_url(query, source_file, page, _manual_viewer_url(api_base, source_file, page), "text/html"))
            checks.append(_check_url(query, source_file, page, _manual_pdf_url(api_base, source_file), "application/pdf"))
    return checks


def _query(api_base: str, question: str) -> dict[str, Any]:
    body = json.dumps(
        {
            "question": question,
            "filters": {},
            "top_k": 5,
            "auto_override_filters": True,
            "auto_relax_filters": True,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{api_base.rstrip('/')}/query",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _check_url(query: str, source_file: str, page: int | None, url: str, expected_content_type: str) -> LinkCheck:
    try:
        request = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(request, timeout=30) as response:
            content_type = response.headers.get("Content-Type", "")
            status = response.status
            ok = status == 200 and expected_content_type in content_type
            return LinkCheck(query, source_file, page, url, status, content_type, ok)
    except urllib.error.HTTPError as exc:
        return LinkCheck(query, source_file, page, url, exc.code, exc.headers.get("Content-Type", ""), False, exc.reason)
    except urllib.error.URLError as exc:
        return LinkCheck(query, source_file, page, url, 0, "", False, str(exc.reason))


def _manual_viewer_url(api_base: str, source_file: str, page: int | None) -> str:
    encoded = urllib.parse.quote(source_file)
    suffix = f"?page={page}" if page and page > 0 else ""
    return f"{api_base.rstrip('/')}/manual-viewer/{encoded}{suffix}"


def _manual_pdf_url(api_base: str, source_file: str) -> str:
    return f"{api_base.rstrip('/')}/manuals/{urllib.parse.quote(source_file)}"


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Check manual viewer and PDF links for real query evidence.")
    parser.add_argument("--api-base", default="http://127.0.0.1:8080")
    parser.add_argument("--query", action="append", dest="queries")
    args = parser.parse_args()

    checks = run_checks(args.api_base, args.queries or DEFAULT_QUERIES)
    failed = [check for check in checks if not check.ok]
    print(json.dumps({"passed": len(checks) - len(failed), "total": len(checks), "checks": [check.to_dict() for check in checks]}, ensure_ascii=False, indent=2))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
