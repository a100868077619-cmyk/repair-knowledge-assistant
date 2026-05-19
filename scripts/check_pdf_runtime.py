from __future__ import annotations

import importlib.util
import json
import shutil
import sys


PYTHON_MODULES = ["pypdf", "reportlab"]
SYSTEM_COMMANDS = ["pdfinfo", "pdftotext", "pdftoppm"]


def main() -> int:
    modules = {name: importlib.util.find_spec(name) is not None for name in PYTHON_MODULES}
    commands = {name: shutil.which(name) is not None for name in SYSTEM_COMMANDS}
    ok = all(modules.values()) and all(commands.values())
    result = {
        "ok": ok,
        "python": sys.executable,
        "modules": modules,
        "commands": commands,
        "install_wsl": [
            "sudo apt-get update",
            "sudo apt-get install -y poppler-utils",
            ".venv/bin/python -m pip install pypdf reportlab",
        ],
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
