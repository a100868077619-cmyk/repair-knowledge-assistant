from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def main() -> None:
    output_dir = Path("data/pdf-smoke")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "b48-pdf-smoke.pdf"

    pdf = canvas.Canvas(str(output_path), pagesize=A4)
    width, height = A4
    lines = [
        "BMW B48 PDF smoke",
        "Engine oil service",
        "Capacity with filter: 5.25 L",
        "Fault code P0171",
        "Check intake leaks and fuel trim values.",
    ]
    y = height - 48
    for line in lines:
        pdf.drawString(36, y, line)
        y -= 22
    pdf.showPage()
    pdf.save()

    print(output_path)


if __name__ == "__main__":
    main()
