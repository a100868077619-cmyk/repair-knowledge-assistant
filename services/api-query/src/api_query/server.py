from __future__ import annotations

import argparse
import ipaddress
import os
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query import create_handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local repair query API.")
    parser.add_argument(
        "--chunks",
        type=Path,
        default=ROOT / "data" / "local-pipeline-demo" / "doc_b48_oil_service.chunks.jsonl",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument(
        "--local-demo",
        action="store_true",
        help="Enable local source-reading demo routes; only valid on a loopback IP bind.",
    )
    args = parser.parse_args()

    demo_enabled = args.local_demo or os.environ.get("TECHNICAL_CARD_DEMO_MODE", "").strip().lower() in {"1", "true"}
    if demo_enabled:
        try:
            loopback_bind = ipaddress.ip_address(args.host).is_loopback
        except ValueError:
            loopback_bind = False
        if not loopback_bind:
            raise SystemExit("Local demo routes require --host to be a loopback IP such as 127.0.0.1.")
        os.environ["TECHNICAL_CARD_DEMO_MODE"] = "1"

    if not args.chunks.exists():
        raise SystemExit(f"Chunks JSONL not found: {args.chunks}")

    handler = create_handler(args.chunks)
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"Repair Query API listening on http://{args.host}:{args.port}")
    print(f"Using chunks: {args.chunks}")
    server.serve_forever()


if __name__ == "__main__":
    main()
