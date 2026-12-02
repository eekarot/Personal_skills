#!/usr/bin/env python3
"""Convert DOCX to PDF using a locally installed LibreOffice."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def find_libreoffice() -> str | None:
    env_path = os.environ.get("LIBREOFFICE_PATH")
    if env_path and Path(env_path).exists():
        return env_path
    for name in ("soffice", "libreoffice", "soffice.exe"):
        found = shutil.which(name)
        if found:
            return found
    candidates = [
        Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
        Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
        Path("/usr/bin/soffice"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def convert(input_docx: Path, output_pdf: Path) -> Path:
    if not input_docx.exists():
        raise FileNotFoundError(f"找不到 DOCX：{input_docx}")
    if input_docx.suffix.lower() != ".docx":
        raise ValueError("输入文件必须是 .docx")
    executable = find_libreoffice()
    if not executable:
        raise RuntimeError(
            "未找到 LibreOffice。请安装 LibreOffice，并将 soffice 加入 PATH；"
            "Windows 也可设置 LIBREOFFICE_PATH。当前不会生成伪 PDF。"
        )

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="resume_pdf_") as temp_dir:
        temp_path = Path(temp_dir)
        cmd = [
            executable, "--headless", "--convert-to", "pdf",
            "--outdir", str(temp_path), str(input_docx.resolve())
        ]
        completed = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        generated = temp_path / (input_docx.stem + ".pdf")
        if completed.returncode != 0 or not generated.exists():
            details = (completed.stderr or completed.stdout or "").strip()
            raise RuntimeError(f"LibreOffice 转换失败：{details or '无详细错误信息'}")
        shutil.copy2(generated, output_pdf)
    return output_pdf


def main() -> int:
    parser = argparse.ArgumentParser(description="使用本机 LibreOffice 将 DOCX 转为 PDF")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        result = convert(Path(args.input), Path(args.output))
        print(f"已生成 PDF：{result.resolve()}")
        return 0
    except Exception as exc:
        print(f"PDF 导出失败：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
