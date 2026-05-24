# Document Parser

文档解析包。

## Responsibility

- PDF text extraction
- Table extraction
- Office document extraction
- OCR integration
- Layout metadata extraction

## Current MVP

The first implementation supports:

- PDF text extraction through `pypdf`
- Plain text and Markdown files
- DOCX paragraph extraction through `python-docx`
- CSV / TSV parsing
- XLSX worksheet text extraction through `openpyxl`
- image upload placeholder parsing for `JPG/JPEG/PNG/TIFF`
- Page-aware normalized document output

Current parser status by format:

- `PDF`: upload + parse
- `TXT/MD`: upload + parse
- `DOCX`: upload + parse
- `CSV/TSV`: upload + parse
- `XLSX`: upload + parse
- `JPG/JPEG/PNG/TIFF`: upload + placeholder parse, OCR pending
- `DOC/XLS/PPT/PPTX/WPS/ZIP/RAR/7Z/CHM/DWG/DXF`: not yet supported in parser

PyMuPDF, OCR, and advanced table extraction should be added behind the same `parse_document` interface.
