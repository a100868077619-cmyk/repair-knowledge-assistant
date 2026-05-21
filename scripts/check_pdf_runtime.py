from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys


PYTHON_MODULES = ["pypdf", "reportlab"]
SYSTEM_COMMANDS = ["pdfinfo", "pdftotext", "pdftoppm"]
CJK_FONT_CANDIDATES = [
    "Noto Sans CJK SC",
    "Noto Serif CJK SC",
    "WenQuanYi Micro Hei",
    "Source Han Sans SC",
    "SimSun",
]


def main() -> int:
    modules = {name: importlib.util.find_spec(name) is not None for name in PYTHON_MODULES}
    commands = {name: shutil.which(name) is not None for name in SYSTEM_COMMANDS}
    cjk_fonts = _detect_cjk_fonts()
    ok = all(modules.values()) and all(commands.values()) and cjk_fonts["available"]
    result = {
        "ok": ok,
        "python": sys.executable,
        "modules": modules,
        "commands": commands,
        "cjk_pdf_render_font": cjk_fonts,
        "install_wsl": [
            "sudo apt-get update",
            "sudo apt-get install -y poppler-utils fonts-noto-cjk",
            ".venv/bin/python -m pip install pypdf reportlab",
            "fc-cache -fv",
        ],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def _detect_cjk_fonts() -> dict[str, object]:
    if shutil.which("fc-match") is None:
        return {
            "available": False,
            "matched": "",
            "reason": "fontconfig command fc-match is not installed",
        }

    for font_name in CJK_FONT_CANDIDATES:
        try:
            completed = subprocess.run(
                ["fc-match", font_name],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if completed.returncode != 0:
            continue
        matched = completed.stdout.strip()
        lowered = matched.casefold()
        if any(marker in lowered for marker in ("noto", "wenquanyi", "sourcehan", "simsun")):
            return {"available": True, "matched": matched}

    return {
        "available": False,
        "matched": "",
        "reason": "no CJK-capable render font matched",
    }


if __name__ == "__main__":
    raise SystemExit(main())
