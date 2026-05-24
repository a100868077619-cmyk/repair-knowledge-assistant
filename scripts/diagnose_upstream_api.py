from __future__ import annotations

import argparse
import json
import socket
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_host(hostname: str, port: int) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for family, socktype, proto, canonname, sockaddr in socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM):
        key = (family, socktype, proto, canonname, sockaddr)
        if key in seen:
            continue
        seen.add(key)
        address = sockaddr[0]
        records.append(
            {
                "family": "ipv6" if family == socket.AF_INET6 else "ipv4",
                "address": address,
                "port": sockaddr[1],
            }
        )
    return records


def _tcp_probe(hostname: str, port: int, timeout_seconds: float) -> dict[str, Any]:
    started = time.perf_counter()
    with socket.create_connection((hostname, port), timeout=timeout_seconds):
        pass
    return {
        "ok": True,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
    }


def _tls_probe(hostname: str, port: int, timeout_seconds: float) -> dict[str, Any]:
    context = ssl.create_default_context()
    started = time.perf_counter()
    with socket.create_connection((hostname, port), timeout=timeout_seconds) as sock:
        with context.wrap_socket(sock, server_hostname=hostname) as tls_sock:
            cert = tls_sock.getpeercert()
            cipher = tls_sock.cipher()
            return {
                "ok": True,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "version": tls_sock.version(),
                "cipher": cipher[0] if cipher else None,
                "peer_subject": dict(x[0] for x in cert.get("subject", [])) if cert else {},
                "peer_issuer": dict(x[0] for x in cert.get("issuer", [])) if cert else {},
                "not_before": cert.get("notBefore") if cert else None,
                "not_after": cert.get("notAfter") if cert else None,
            }


def _http_attempt(url: str, timeout_seconds: float, method: str) -> dict[str, Any]:
    started = time.perf_counter()
    request = urllib.request.Request(
        url,
        method=method,
        headers={
            "User-Agent": "repair-knowledge-assistant/diagnose-upstream-api",
            "Accept": "application/json, */*",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body = response.read(512).decode("utf-8", errors="replace")
            return {
                "ok": True,
                "status": response.status,
                "reason": getattr(response, "reason", ""),
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "headers": dict(response.headers.items()),
                "body_preview": body,
            }
    except urllib.error.HTTPError as exc:
        body = exc.read(512).decode("utf-8", errors="replace")
        return {
            "ok": False,
            "status": exc.code,
            "reason": str(exc.reason),
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "headers": dict(exc.headers.items()),
            "body_preview": body,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Diagnose DNS/TCP/TLS/HTTP health for an upstream API URL.")
    parser.add_argument("--url", default="https://api.meding.site/v1/responses")
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=8.0)
    parser.add_argument("--delay-seconds", type=float, default=1.5)
    parser.add_argument("--method", default="GET")
    args = parser.parse_args()

    parsed = urlparse(args.url)
    if parsed.scheme not in {"http", "https"}:
        raise SystemExit("Only http/https URLs are supported.")
    if not parsed.hostname:
        raise SystemExit("URL hostname is required.")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    report: dict[str, Any] = {
        "timestamp_utc": _utc_now(),
        "url": args.url,
        "hostname": parsed.hostname,
        "port": port,
        "dns": None,
        "tcp": None,
        "tls": None,
        "http_attempts": [],
    }

    try:
        report["dns"] = {
            "ok": True,
            "records": _resolve_host(parsed.hostname, port),
        }
    except Exception as exc:
        report["dns"] = {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        raise SystemExit(1)

    try:
        report["tcp"] = _tcp_probe(parsed.hostname, port, args.timeout)
    except Exception as exc:
        report["tcp"] = {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        raise SystemExit(2)

    if parsed.scheme == "https":
        try:
            report["tls"] = _tls_probe(parsed.hostname, port, args.timeout)
        except Exception as exc:
            report["tls"] = {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
            print(json.dumps(report, ensure_ascii=False, indent=2))
            raise SystemExit(3)

    for attempt in range(1, max(args.attempts, 1) + 1):
        result = _http_attempt(args.url, args.timeout, args.method.upper())
        result["attempt"] = attempt
        report["http_attempts"].append(result)
        if attempt < args.attempts:
            time.sleep(max(args.delay_seconds, 0.0))

    print(json.dumps(report, ensure_ascii=False, indent=2))

    statuses = [item.get("status") for item in report["http_attempts"] if item.get("status") is not None]
    if any(status == 503 for status in statuses):
        raise SystemExit(10)
    if not statuses and any(not item.get("ok") for item in report["http_attempts"]):
        raise SystemExit(11)


if __name__ == "__main__":
    main()
