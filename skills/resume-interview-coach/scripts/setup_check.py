#!/usr/bin/env python3
"""Check optional and required local dependencies."""
from __future__ import annotations

import importlib.util
import shutil
import sys


def main() -> int:
    checks = {
        "python-docx": importlib.util.find_spec("docx") is not None,
        "PyMuPDF": importlib.util.find_spec("fitz") is not None,
        "Pillow": importlib.util.find_spec("PIL") is not None,
        "RapidOCR (optional)": importlib.util.find_spec("rapidocr_onnxruntime") is not None,
        "LibreOffice (optional)": shutil.which("soffice") is not None or shutil.which("libreoffice") is not None,
    }
    print(f"Python: {sys.version.split()[0]}")
    failed = False
    for name, ok in checks.items():
        status = "OK" if ok else ("MISSING" if name in {"python-docx", "PyMuPDF", "Pillow"} else "OPTIONAL")
        print(f"[{status}] {name}")
        if status == "MISSING":
            failed = True
    if failed:
        print("\n请运行：python -m pip install -r requirements.txt")
        return 1
    print("\n基础依赖检查通过。OCR 和 PDF 导出为可选能力。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
