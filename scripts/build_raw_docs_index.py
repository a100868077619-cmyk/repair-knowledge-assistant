#!/usr/bin/env python3
"""Build the raw-document lookup index from the OSS catalog tree.

The "文档直查" retrieval criterion (user request 2026-10-07) searches stored
originals by title/path without any parsing or chunking. This script lists
objects under raw/brand/ in the private OSS bucket and writes one JSONL row
per document: {oss_key, brand, series, year, system, doc_type, chapters,
title}. Idempotent; safe to re-run after new harvests land in OSS.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUCKET = "repair-knowledge-dev"
DEFAULT_REGION = "cn-beijing"
DEFAULT_PREFIX = "raw/brand/"
DEFAULT_INDEX = ROOT / "data" / "raw-docs" / "index.jsonl"

SUPPORTED_SUFFIXES = (".html", ".pdf")


def _aliyun_cli() -> str:
    return str(Path.home() / ".local" / "bin" / "aliyun")


def list_oss_objects(bucket: str, region: str, prefix: str) -> list[str]:
    objects: list[str] = []
    marker = ""
    while True:
        command = [
            _aliyun_cli(), "oss", "ls", f"oss://{bucket}/{prefix}",
            "--region", region,
        ]
        if marker:
            command += ["--marker", marker]
        completed = subprocess.run(
            command, check=False, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=120,
        )
        if completed.returncode != 0:
            raise RuntimeError(f"aliyun oss ls failed: {completed.stderr.strip()[:200]}")
        for line in completed.stdout.splitlines():
            line = line.strip()
            match = re.search(r"oss://\S+$", line)
            if match:
                objects.append(match.group(0))
        next_marker = re.search(r"NextMarker\s*:\s*(\S+)", completed.stdout)
        if not next_marker:
            break
        marker = next_marker.group(1)
    return objects


def parse_key(oss_key: str, bucket: str) -> dict | None:
    """raw/brand/<brand>/series/<series>/year/<y>/system/<s>/doc_type/<d>/rest..."""
    uri = f"oss://{bucket}/"
    key = oss_key[len(uri):] if oss_key.startswith(uri) else oss_key
    path = Path(key)
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        return None
    if "/_assets/" in key:
        # in-document images and linked fragments are assets, not catalog docs
        return None
    parts = key.split("/")
    brand = series = year = system = doc_type = ""
    chapters: list[str] = []
    for index, part in enumerate(parts):
        if part == "brand" and index + 1 < len(parts):
            brand = parts[index + 1]
        elif part == "series" and index + 1 < len(parts):
            series = parts[index + 1]
        elif part == "year" and index + 1 < len(parts):
            year = parts[index + 1]
        elif part == "system" and index + 1 < len(parts):
            system = parts[index + 1]
        elif part == "doc_type" and index + 1 < len(parts):
            doc_type = parts[index + 1]
            chapters = parts[index + 2 :]
            break
    if not brand:
        return None
    title = path.stem
    return {
        "oss_key": key,
        "brand": brand,
        "series": series,
        "year": year,
        "system": system,
        "doc_type": doc_type,
        "chapters": chapters,
        "title": title,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--region", default=DEFAULT_REGION)
    parser.add_argument("--prefix", default=DEFAULT_PREFIX)
    parser.add_argument("--out", default=str(DEFAULT_INDEX))
    args = parser.parse_args()

    objects = list_oss_objects(args.bucket, args.region, args.prefix)
    entries = []
    seen = set()
    for oss_key in objects:
        entry = parse_key(oss_key, args.bucket)
        if entry is None or entry["oss_key"] in seen:
            continue
        seen.add(entry["oss_key"])
        entries.append(entry)

    entries.sort(key=lambda item: item["oss_key"])
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        "".join(json.dumps(entry, ensure_ascii=False) + "\n" for entry in entries),
        encoding="utf-8",
    )
    print(f"indexed {len(entries)} documents -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
