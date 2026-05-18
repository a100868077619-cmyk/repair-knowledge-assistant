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
- Page-aware normalized document output

PyMuPDF, OCR, and advanced table extraction should be added behind the same `parse_document` interface.
