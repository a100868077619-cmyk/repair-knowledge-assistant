from __future__ import annotations

from pathlib import Path

from repair_schema import NormalizedDocument, NormalizedPage

PARSER_VERSION = "0.1.0"


def parse_document(path: str | Path, source_uri: str | None = None) -> NormalizedDocument:
    file_path = Path(path)
    suffix = file_path.suffix.lower()

    if suffix == ".pdf":
        return _parse_pdf(file_path, source_uri)
    if suffix in {".txt", ".md"}:
        return _parse_text(file_path, source_uri)

    raise ValueError(f"Unsupported parser file type: {file_path.name}")


def _parse_pdf(path: Path, source_uri: str | None) -> NormalizedDocument:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages: list[NormalizedPage] = []
    for index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        pages.append(
            NormalizedPage(
                page_number=index,
                text=_clean_text(text),
                metadata={"extraction_method": "pypdf"},
            )
        )

    return _build_document(
        path=path,
        source_uri=source_uri,
        content_type="application/pdf",
        pages=pages,
    )


def _parse_text(path: Path, source_uri: str | None) -> NormalizedDocument:
    text = path.read_text(encoding="utf-8")
    pages = [
        NormalizedPage(
            page_number=1,
            text=_clean_text(text),
            metadata={"extraction_method": "plain_text"},
        )
    ]
    return _build_document(
        path=path,
        source_uri=source_uri,
        content_type="text/plain",
        pages=pages,
    )


def _build_document(
    path: Path,
    source_uri: str | None,
    content_type: str,
    pages: list[NormalizedPage],
) -> NormalizedDocument:
    return NormalizedDocument(
        document_id=_document_id(path),
        source_uri=source_uri or path.as_posix(),
        source_file=path.name,
        content_type=content_type,
        parser_version=PARSER_VERSION,
        pages=pages,
        metadata={"page_count": len(pages)},
    )


def _document_id(path: Path) -> str:
    stem = "".join(char if char.isalnum() else "_" for char in path.stem.lower())
    return f"doc_{stem}"


def _clean_text(text: str) -> str:
    normalized_lines: list[str] = []
    previous_blank = False

    for raw_line in text.splitlines():
        line = " ".join(raw_line.split())
        if not line:
            if not previous_blank:
                normalized_lines.append("")
            previous_blank = True
            continue

        normalized_lines.append(line)
        previous_blank = False

    return "\n".join(normalized_lines).strip()
