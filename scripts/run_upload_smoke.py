from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "retriever"))
sys.path.insert(0, str(ROOT / "services" / "api-query" / "src"))

from api_query.app import _run_upload


def main() -> None:
    parser = argparse.ArgumentParser(description="Run api_query._run_upload smoke test.")
    parser.add_argument("source", type=Path)
    parser.add_argument("destination")
    args = parser.parse_args()

    _run_upload(args.source, args.destination)
    print("ok")


if __name__ == "__main__":
    main()
