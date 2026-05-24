from __future__ import annotations

import concurrent.futures
import csv
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from repair_schema import NormalizedDocument, NormalizedPage

PARSER_VERSION = "0.1.0"
OFFICE_WORD_SUFFIXES = {".docx"}
SPREADSHEET_SUFFIXES = {".csv", ".tsv", ".xlsx"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
OCR_DPI = int(os.environ.get("PDF_OCR_DPI", "140"))
OCR_MAX_WORKERS = max(1, min(4, int(os.environ.get("PDF_OCR_MAX_WORKERS", "4"))))


def parse_document(path: str | Path, source_uri: str | None = None) -> NormalizedDocument:
    file_path = Path(path)
    suffix = file_path.suffix.lower()

    if suffix == ".pdf":
        return _parse_pdf(file_path, source_uri)
    if suffix in {".txt", ".md"}:
        return _parse_text(file_path, source_uri)
    if suffix in OFFICE_WORD_SUFFIXES:
        return _parse_docx(file_path, source_uri)
    if suffix in SPREADSHEET_SUFFIXES:
        return _parse_spreadsheet(file_path, source_uri)
    if suffix in IMAGE_SUFFIXES:
        return _parse_image_placeholder(file_path, source_uri)

    raise ValueError(f"Unsupported parser file type: {file_path.name}")


def _parse_pdf(path: Path, source_uri: str | None) -> NormalizedDocument:
    from pypdf import PdfReader
    from pypdf.errors import DependencyError

    pages: list[NormalizedPage] = []
    try:
        reader = PdfReader(str(path))
        for index, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            pages.append(
                NormalizedPage(
                    page_number=index,
                    text=_clean_text(text),
                    metadata={"extraction_method": "pypdf"},
                )
            )
    except DependencyError as exc:
        pages = _ocr_pdf_pages(path, source_uri, parse_error=str(exc))

    if _needs_pdf_ocr_fallback(pages):
        pages = _fill_pdf_pages_with_ocr(path, source_uri, pages)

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


def _parse_docx(path: Path, source_uri: str | None) -> NormalizedDocument:
    from docx import Document

    document = Document(str(path))
    paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
    text = "\n".join(paragraphs)
    pages = [
        NormalizedPage(
            page_number=1,
            text=_clean_text(text),
            metadata={"extraction_method": "python-docx"},
        )
    ]
    return _build_document(
        path=path,
        source_uri=source_uri,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        pages=pages,
    )


def _parse_spreadsheet(path: Path, source_uri: str | None) -> NormalizedDocument:
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv"}:
        delimiter = "\t" if suffix == ".tsv" else ","
        rows = _read_delimited_rows(path, delimiter=delimiter)
        pages = [
            NormalizedPage(
                page_number=1,
                text=_clean_text(_rows_to_text(rows)),
                metadata={"extraction_method": "csv", "sheet_name": path.stem},
            )
        ]
        content_type = "text/tab-separated-values" if suffix == ".tsv" else "text/csv"
        return _build_document(path=path, source_uri=source_uri, content_type=content_type, pages=pages)

    from openpyxl import load_workbook

    workbook = load_workbook(filename=str(path), data_only=True, read_only=True)
    pages: list[NormalizedPage] = []
    for index, sheet in enumerate(workbook.worksheets, start=1):
        rows: list[list[str]] = []
        for row in sheet.iter_rows(values_only=True):
            rendered = ["" if value is None else str(value).strip() for value in row]
            if any(rendered):
                rows.append(rendered)
        pages.append(
            NormalizedPage(
                page_number=index,
                text=_clean_text(_rows_to_text(rows)),
                metadata={"extraction_method": "openpyxl", "sheet_name": sheet.title},
            )
        )
    return _build_document(
        path=path,
        source_uri=source_uri,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        pages=pages,
    )


def _parse_image_placeholder(path: Path, source_uri: str | None) -> NormalizedDocument:
    from PIL import Image

    with Image.open(path) as image:
        width, height = image.size
        mode = image.mode
    text = (
        f"图片资料占位页\n"
        f"文件名: {path.name}\n"
        f"尺寸: {width}x{height}\n"
        f"模式: {mode}\n"
        f"说明: 当前阶段已支持图片上传归档；OCR 文本抽取待后续增强。"
    )
    pages = [
        NormalizedPage(
            page_number=1,
            text=_clean_text(text),
            metadata={"extraction_method": "image_placeholder", "ocr_status": "pending"},
        )
    ]
    return _build_document(
        path=path,
        source_uri=source_uri,
        content_type=_content_type_for_suffix(path.suffix.lower()),
        pages=pages,
    )


def _ocr_pdf_pages(path: Path, source_uri: str | None, parse_error: str | None = None) -> list[NormalizedPage]:
    if shutil.which("pdftoppm") is None or shutil.which("tesseract") is None:
        return [
            NormalizedPage(
                page_number=1,
                text=_clean_text(
                    "PDF 解析受限\n"
                    f"文件名: {path.name}\n"
                    "说明: 当前 PDF 未提取到可检索文本，且 OCR 运行时不可用。"
                ),
                metadata={
                    "extraction_method": "ocr_unavailable",
                    "ocr_status": "unavailable",
                    "parse_error": parse_error or "",
                },
            )
        ]

    pages: list[NormalizedPage] = []
    with tempfile.TemporaryDirectory(prefix="pdf-ocr-") as temp_dir:
        temp_path = Path(temp_dir)
        image_prefix = temp_path / "page"
        subprocess.run(
            ["pdftoppm", "-r", "200", "-png", str(path), str(image_prefix)],
            check=True,
            capture_output=True,
            text=True,
        )
        image_paths = sorted(temp_path.glob("page-*.png"))
        for index, image_path in enumerate(image_paths, start=1):
            completed = subprocess.run(
                ["tesseract", str(image_path), "stdout", "-l", "chi_sim+eng"],
                check=False,
                capture_output=True,
                text=True,
            )
            text = _clean_text(completed.stdout or "")
            metadata = {
                "extraction_method": "tesseract_ocr",
                "ocr_status": "complete" if text else "empty",
            }
            if parse_error:
                metadata["parse_error"] = parse_error
            pages.append(
                NormalizedPage(
                    page_number=index,
                    text=text,
                    metadata=metadata,
                )
            )

    if pages:
        return pages
    return [
        NormalizedPage(
            page_number=1,
            text=_clean_text(
                "PDF 解析受限\n"
                f"文件名: {path.name}\n"
                "说明: OCR 已执行，但未提取到可检索文本。"
            ),
            metadata={
                "extraction_method": "tesseract_ocr",
                "ocr_status": "empty",
                "parse_error": parse_error or "",
            },
        )
    ]


def _needs_pdf_ocr_fallback(pages: list[NormalizedPage]) -> bool:
    if not pages:
        return True
    return any(len((page.text or "").strip()) < 20 for page in pages)


def _fill_pdf_pages_with_ocr(
    path: Path,
    source_uri: str | None,
    pdf_pages: list[NormalizedPage],
) -> list[NormalizedPage]:
    if not pdf_pages:
        return _ocr_pdf_pages(path, source_uri)

    missing_pages = [
        page.page_number
        for page in pdf_pages
        if len((page.text or "").strip()) < 20
    ]
    if not missing_pages:
        return pdf_pages

    ocr_pages = _ocr_pdf_pages_subset(path, missing_pages)
    if not ocr_pages:
        return pdf_pages

    merged: list[NormalizedPage] = []
    for page in pdf_pages:
        ocr_page = ocr_pages.get(page.page_number)
        if ocr_page and len((ocr_page.text or "").strip()) >= 20:
            merged.append(ocr_page)
            continue
        metadata = dict(page.metadata)
        if ocr_page:
            metadata.update({f"ocr_{key}": value for key, value in ocr_page.metadata.items()})
        merged.append(
            NormalizedPage(
                page_number=page.page_number,
                text=page.text,
                metadata=metadata,
            )
        )
    return merged


def _ocr_pdf_pages_subset(path: Path, page_numbers: list[int]) -> dict[int, NormalizedPage]:
    if not page_numbers:
        return {}
    if shutil.which("pdftoppm") is None or shutil.which("tesseract") is None:
        return {}

    rendered: dict[int, NormalizedPage] = {}
    max_workers = min(OCR_MAX_WORKERS, len(page_numbers))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(_ocr_pdf_page, path, page_number): page_number
            for page_number in page_numbers
        }
        for future in concurrent.futures.as_completed(futures):
            page = future.result()
            if page is not None:
                rendered[page.page_number] = page
    return rendered


def _ocr_pdf_page(path: Path, page_number: int) -> NormalizedPage | None:
    cached_text = _read_ocr_cache(path, page_number)
    if cached_text is not None:
        return NormalizedPage(
            page_number=page_number,
            text=cached_text,
            metadata={
                "extraction_method": "tesseract_ocr",
                "ocr_status": "complete" if cached_text else "empty",
                "ocr_cache": "hit",
            },
        )

    with tempfile.TemporaryDirectory(prefix="pdf-ocr-page-") as temp_dir:
        temp_path = Path(temp_dir)
        image_prefix = temp_path / f"page-{page_number:04d}"
        subprocess.run(
            ["pdftoppm", "-f", str(page_number), "-l", str(page_number), "-r", str(OCR_DPI), "-png", str(path), str(image_prefix)],
            check=True,
            capture_output=True,
            text=True,
        )
        matches = sorted(temp_path.glob(f"page-{page_number:04d}-*.png"))
        image_path = matches[0] if matches else None
        if image_path is None or not image_path.exists():
            return None
        completed = subprocess.run(
            ["tesseract", str(image_path), "stdout", "-l", "chi_sim+eng"],
            check=False,
            capture_output=True,
            text=True,
        )
        text = _clean_text(completed.stdout or "")
        _write_ocr_cache(path, page_number, text)
        return NormalizedPage(
            page_number=page_number,
            text=text,
            metadata={
                "extraction_method": "tesseract_ocr",
                "ocr_status": "complete" if text else "empty",
                "ocr_cache": "miss",
            },
        )


def _ocr_cache_dir() -> Path:
    configured = os.environ.get("PDF_OCR_CACHE_DIR")
    if configured:
        return Path(configured)
    return Path(tempfile.gettempdir()) / "repair-knowledge-ocr-cache"


def _ocr_cache_path(path: Path, page_number: int) -> Path:
    cache_dir = _ocr_cache_dir()
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(path.read_bytes(), usedforsecurity=False).hexdigest()
    return cache_dir / f"{digest}-p{page_number:04d}.txt"


def _read_ocr_cache(path: Path, page_number: int) -> str | None:
    cache_path = _ocr_cache_path(path, page_number)
    if not cache_path.exists():
        return None
    return _clean_text(cache_path.read_text(encoding="utf-8"))


def _write_ocr_cache(path: Path, page_number: int, text: str) -> None:
    cache_path = _ocr_cache_path(path, page_number)
    cache_path.write_text(text, encoding="utf-8")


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


def _read_delimited_rows(path: Path, delimiter: str) -> list[list[str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=delimiter)
        return [[cell.strip() for cell in row] for row in reader if any(str(cell).strip() for cell in row)]


def _rows_to_text(rows: list[list[str]]) -> str:
    rendered: list[str] = []
    for row in rows:
        rendered.append(" | ".join(cell for cell in row if cell))
    return "\n".join(rendered)


def _content_type_for_suffix(suffix: str) -> str:
    mapping = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".tif": "image/tiff",
        ".tiff": "image/tiff",
    }
    return mapping.get(suffix, "application/octet-stream")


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
