from __future__ import annotations

import argparse
import json
from pathlib import Path

from pypdf import PdfReader


def inspect_pdf(path: Path, sample_pages: int = 3) -> dict:
    reader = PdfReader(str(path))
    page_count = len(reader.pages)
    samples: list[dict] = []
    total_chars = 0

    for index, page in enumerate(reader.pages[:sample_pages], start=1):
        text = page.extract_text() or ""
        cleaned = " ".join(text.split())
        total_chars += len(cleaned)
        samples.append(
            {
                "page": index,
                "char_count": len(cleaned),
                "sample": cleaned[:500],
            }
        )

    average_sample_chars = total_chars / max(min(page_count, sample_pages), 1)
    return {
        "file": str(path),
        "size_bytes": path.stat().st_size,
        "page_count": page_count,
        "sampled_pages": min(page_count, sample_pages),
        "average_sample_chars": round(average_sample_chars, 2),
        "likely_scanned": average_sample_chars < 50,
        "samples": samples,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect real repair PDFs for text extraction readiness.")
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path("samples/real-pdf"),
    )
    parser.add_argument("--sample-pages", type=int, default=3)
    args = parser.parse_args()

    pdfs = sorted(args.dir.glob("*.pdf"))
    result = {
        "directory": str(args.dir),
        "pdf_count": len(pdfs),
        "pdfs": [inspect_pdf(path, args.sample_pages) for path in pdfs],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

