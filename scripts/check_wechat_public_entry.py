from __future__ import annotations

import argparse
import json
import ssl
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urljoin, urlparse


USER_AGENT = "repair-knowledge-assistant/check-wechat-public-entry"


def _normalize_base_url(url: str) -> str:
    normalized = url.strip()
    if not normalized:
        raise ValueError("URL is required.")
    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must be an absolute http/https URL.")
    return normalized


def _http_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    timeout: float = 12.0,
) -> dict[str, Any]:
    request_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/html, application/manifest+json, */*",
    }
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, method=method, headers=request_headers)
    context = ssl.create_default_context() if urlparse(url).scheme == "https" else None
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            body = response.read()
            return {
                "ok": 200 <= response.status < 400,
                "status": response.status,
                "reason": getattr(response, "reason", ""),
                "headers": dict(response.headers.items()),
                "body_preview": body[:512].decode("utf-8", errors="replace"),
                "body_bytes": len(body),
            }
    except urllib.error.HTTPError as exc:
        body = exc.read()
        return {
            "ok": False,
            "status": exc.code,
            "reason": str(exc.reason),
            "headers": dict(exc.headers.items()),
            "body_preview": body[:512].decode("utf-8", errors="replace"),
            "body_bytes": len(body),
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
        }


def _header_value(headers: dict[str, str], name: str) -> str:
    lower_name = name.lower()
    for key, value in headers.items():
        if key.lower() == lower_name:
            return value
    return ""


def _contains_html_shell(preview: str) -> bool:
    lowered = preview.lower()
    return "<!doctype html" in lowered or "<html" in lowered


def build_report(page_url: str, api_base: str | None = None, timeout: float = 12.0) -> dict[str, Any]:
    normalized_page_url = _normalize_base_url(page_url)
    normalized_api_base = _normalize_base_url(api_base) if api_base else None

    page = _http_request(normalized_page_url, timeout=timeout)
    manifest_url = urljoin(normalized_page_url, "./manifest.webmanifest")
    sw_url = urljoin(normalized_page_url, "./sw.js")
    config_url = urljoin(normalized_page_url, "./config.js")

    manifest = _http_request(manifest_url, timeout=timeout)
    service_worker = _http_request(sw_url, timeout=timeout)
    config = _http_request(config_url, timeout=timeout)

    api_health = None
    api_options = None
    if normalized_api_base:
        api_health = _http_request(urljoin(normalized_api_base.rstrip("/") + "/", "health"), timeout=timeout)
        api_options = _http_request(
            urljoin(normalized_api_base.rstrip("/") + "/", "query"),
            method="OPTIONS",
            headers={
                "Origin": normalized_page_url,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
            timeout=timeout,
        )

    page_headers = page.get("headers", {})
    manifest_headers = manifest.get("headers", {})
    sw_headers = service_worker.get("headers", {})
    config_headers = config.get("headers", {})

    checks = {
        "page_https": normalized_page_url.startswith("https://"),
        "page_ok": bool(page.get("ok")),
        "page_inline_html": _contains_html_shell(page.get("body_preview", "")),
        "page_not_attachment": "attachment" not in _header_value(page_headers, "Content-Disposition").lower(),
        "page_content_type_html": "text/html" in _header_value(page_headers, "Content-Type").lower(),
        "manifest_ok": bool(manifest.get("ok")),
        "manifest_content_type_ok": "manifest" in _header_value(manifest_headers, "Content-Type").lower()
        or "json" in _header_value(manifest_headers, "Content-Type").lower(),
        "service_worker_ok": bool(service_worker.get("ok")),
        "service_worker_javascript": "javascript" in _header_value(sw_headers, "Content-Type").lower(),
        "config_ok": bool(config.get("ok")),
        "config_javascript": "javascript" in _header_value(config_headers, "Content-Type").lower(),
    }

    if api_health is not None:
        api_health_headers = api_health.get("headers", {})
        api_options_headers = api_options.get("headers", {}) if api_options else {}
        checks.update(
            {
                "api_health_ok": bool(api_health.get("ok")) and api_health.get("status") == 200,
                "api_cors_origin_ok": _header_value(api_options_headers, "Access-Control-Allow-Origin") in {"*", normalized_page_url},
                "api_cors_methods_ok": "OPTIONS" in _header_value(api_options_headers, "Access-Control-Allow-Methods"),
                "api_cors_headers_ok": "content-type" in _header_value(api_options_headers, "Access-Control-Allow-Headers").lower(),
                "api_content_type_json": "json" in _header_value(api_health_headers, "Content-Type").lower(),
            }
        )

    summary = {
        "ready_for_manual_wechat_test": all(checks.values()),
        "failed_checks": [name for name, ok in checks.items() if not ok],
    }

    return {
        "page_url": normalized_page_url,
        "api_base": normalized_api_base,
        "checks": checks,
        "summary": summary,
        "page": page,
        "manifest": manifest,
        "service_worker": service_worker,
        "config": config,
        "api_health": api_health,
        "api_options": api_options,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Check whether a public mobile-web entry is ready for WeChat testing.")
    parser.add_argument("--page-url", required=True, help="Public HTTPS page entry URL, for example https://repair-query-test.example.com/")
    parser.add_argument("--api-base", help="Optional API base URL used by the page.")
    parser.add_argument("--timeout", type=float, default=12.0)
    args = parser.parse_args()

    report = build_report(args.page_url, args.api_base, timeout=args.timeout)
    print(json.dumps(report, ensure_ascii=False, indent=2))

    if not report["summary"]["ready_for_manual_wechat_test"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
